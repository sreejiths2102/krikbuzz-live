"""Cricket ball delivery generator, persistence helper, and background simulator."""

import asyncio
import logging
import random
from collections.abc import Awaitable, Callable, Mapping, Sequence
from typing import Any

from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.db.session import AsyncSessionLocal
from app.models.ball import Ball
from app.models.match import Match
from app.services.cricket_engine import compute_scorecard

logger = logging.getLogger(__name__)

TEAM_A_SQUAD: tuple[str, ...] = (
    "Rohit Sharma",
    "Shubman Gill",
    "Virat Kohli",
    "Suryakumar Yadav",
    "Rishabh Pant",
    "Hardik Pandya",
    "Ravindra Jadeja",
    "Kuldeep Yadav",
    "Jasprit Bumrah",
    "Mohammed Siraj",
    "Arshdeep Singh",
)

TEAM_B_SQUAD: tuple[str, ...] = (
    "Travis Head",
    "David Warner",
    "Mitchell Marsh",
    "Steve Smith",
    "Glenn Maxwell",
    "Marcus Stoinis",
    "Alex Carey",
    "Pat Cummins",
    "Mitchell Starc",
    "Adam Zampa",
    "Josh Hazlewood",
)

_WIDE_TYPES = frozenset({"wide"})
_NOBALL_TYPES = frozenset({"noball", "no_ball", "no-ball"})

_OUTCOME_CHOICES: tuple[str, ...] = (
    "dot",
    "single",
    "double",
    "triple",
    "four",
    "six",
    "wicket",
    "wide",
    "noball",
)
_OUTCOME_WEIGHTS: tuple[int, ...] = (30, 32, 9, 1, 12, 6, 4, 4, 2)

_WICKET_KINDS: tuple[str, ...] = ("caught", "bowled", "lbw", "run_out", "stumped")
_WICKET_WEIGHTS: tuple[int, ...] = (48, 22, 16, 8, 6)

_NOBALL_BAT_RUNS: tuple[int, ...] = (0, 1, 4, 6)
_NOBALL_BAT_WEIGHTS: tuple[int, ...] = (40, 30, 20, 10)

_MAX_SEQ_RETRIES = 5


def _normalize_extra_type(value: Any) -> str | None:
    if value is None:
        return None
    cleaned = str(value).strip().lower().replace("-", "_").replace(" ", "_")
    if cleaned == "no_ball":
        return "noball"
    return cleaned or None


def _squads_for_innings(innings: int) -> tuple[tuple[str, ...], tuple[str, ...]]:
    """Return (batting_squad, bowling_squad) for the given innings."""
    if innings == 1:
        return TEAM_A_SQUAD, TEAM_B_SQUAD
    return TEAM_B_SQUAD, TEAM_A_SQUAD


def _is_innings_complete(scorecard: Mapping[str, Any], overs_per_innings: int) -> bool:
    max_legal_balls = max(1, overs_per_innings) * 6
    return (
        int(scorecard["wickets"]) >= 10
        or int(scorecard["legal_balls"]) >= max_legal_balls
    )


def _first_innings_runs(balls: Sequence[Ball]) -> int:
    return sum(
        int(ball.runs_bat) + int(ball.extras)
        for ball in balls
        if int(ball.innings) == 1
    )


def _current_striker_and_bowler(
    innings_balls: Sequence[Ball],
    batting_squad: Sequence[str],
    bowling_squad: Sequence[str],
    current_over: int,
) -> tuple[str, str]:
    """Derive current striker and bowler deterministically from innings history."""
    bowlers = bowling_squad[-5:] if len(bowling_squad) >= 5 else bowling_squad
    bowler = bowlers[(max(1, current_over) - 1) % len(bowlers)]

    striker = batting_squad[0]
    non_striker = batting_squad[1] if len(batting_squad) > 1 else batting_squad[0]
    next_batter_idx = 2
    legal_in_innings = 0

    for ball in innings_balls:
        extra_type = _normalize_extra_type(ball.extra_type)
        is_legal = (
            False
            if extra_type in (_WIDE_TYPES | _NOBALL_TYPES)
            else bool(ball.is_legal)
        )

        if ball.is_wicket:
            if next_batter_idx < len(batting_squad):
                striker = batting_squad[next_batter_idx]
                next_batter_idx += 1
        elif int(ball.runs_bat) % 2 == 1:
            striker, non_striker = non_striker, striker

        if is_legal:
            legal_in_innings += 1
            if legal_in_innings % 6 == 0:
                striker, non_striker = non_striker, striker

    return striker, bowler


def generate_delivery(
    *,
    innings: int,
    over: int,
    ball_in_over: int,
    batter: str,
    bowler: str,
    rng: random.Random | None = None,
) -> dict[str, Any]:
    """Generate a realistic weighted cricket delivery payload."""
    chooser = rng or random
    outcome = chooser.choices(_OUTCOME_CHOICES, weights=_OUTCOME_WEIGHTS, k=1)[0]

    payload: dict[str, Any] = {
        "innings": innings,
        "over": over,
        "ball_in_over": ball_in_over,
        "batter": batter,
        "bowler": bowler,
        "runs_bat": 0,
        "extras": 0,
        "extra_type": None,
        "is_legal": True,
        "is_wicket": False,
        "wicket_kind": None,
        "commentary": None,
    }

    if outcome == "single":
        payload["runs_bat"] = 1
    elif outcome == "double":
        payload["runs_bat"] = 2
    elif outcome == "triple":
        payload["runs_bat"] = 3
    elif outcome == "four":
        payload["runs_bat"] = 4
    elif outcome == "six":
        payload["runs_bat"] = 6
    elif outcome == "wicket":
        payload["is_wicket"] = True
        payload["wicket_kind"] = chooser.choices(
            _WICKET_KINDS, weights=_WICKET_WEIGHTS, k=1
        )[0]
    elif outcome == "wide":
        payload["extras"] = 1
        payload["extra_type"] = "wide"
        payload["is_legal"] = False
    elif outcome == "noball":
        payload["runs_bat"] = chooser.choices(
            _NOBALL_BAT_RUNS, weights=_NOBALL_BAT_WEIGHTS, k=1
        )[0]
        payload["extras"] = 1
        payload["extra_type"] = "noball"
        payload["is_legal"] = False

    return payload


def _resolve_next_delivery_state(
    match: Match,
    existing_balls: Sequence[Ball],
    rng: random.Random | None = None,
) -> dict[str, Any]:
    """Determine the next delivery fields from the current match state."""
    scorecard = compute_scorecard(existing_balls)
    innings = int(scorecard["current_innings"])
    innings_balls = [b for b in existing_balls if int(b.innings) == innings]

    if innings == 1 and _is_innings_complete(scorecard, match.overs_per_innings):
        innings = 2
        innings_balls = []
        over = 1
        ball_in_over = 1
    else:
        over = int(scorecard["current_over"])
        ball_in_over = (int(scorecard["legal_balls"]) % 6) + 1

    batting_squad, bowling_squad = _squads_for_innings(innings)
    striker, bowler = _current_striker_and_bowler(
        innings_balls=innings_balls,
        batting_squad=batting_squad,
        bowling_squad=bowling_squad,
        current_over=over,
    )

    return generate_delivery(
        innings=innings,
        over=over,
        ball_in_over=ball_in_over,
        batter=striker,
        bowler=bowler,
        rng=rng,
    )


def _normalize_ball_payload(
    base_payload: Mapping[str, Any],
    custom_ball: Mapping[str, Any] | None,
) -> dict[str, Any]:
    data = dict(base_payload)
    if custom_ball is not None:
        allowed_keys = {
            "innings",
            "over",
            "ball_in_over",
            "batter",
            "bowler",
            "runs_bat",
            "extras",
            "extra_type",
            "is_legal",
            "is_wicket",
            "wicket_kind",
            "commentary",
        }
        for key, value in custom_ball.items():
            if key in allowed_keys:
                data[key] = value

    extra_type = _normalize_extra_type(data.get("extra_type"))
    data["extra_type"] = extra_type

    # Enforce scoring invariant: wides and no-balls are never legal deliveries.
    if extra_type in (_WIDE_TYPES | _NOBALL_TYPES):
        data["is_legal"] = False
    else:
        data["is_legal"] = bool(data.get("is_legal", True))

    data["innings"] = int(data["innings"])
    data["over"] = int(data["over"])
    data["ball_in_over"] = int(data["ball_in_over"])
    data["runs_bat"] = int(data.get("runs_bat", 0) or 0)
    data["extras"] = int(data.get("extras", 0) or 0)
    data["is_wicket"] = bool(data.get("is_wicket", False))
    if not data["is_wicket"]:
        data["wicket_kind"] = None

    return data


async def reset_match(db: AsyncSession, match_id: str) -> Match:
    """Clear all deliveries for a match and reset it to live innings 1."""
    match = await db.get(Match, match_id)
    if match is None:
        raise LookupError(f"Match '{match_id}' not found")

    await db.execute(delete(Ball).where(Ball.match_id == match_id))
    match.status = "live"
    match.current_innings = 1
    await db.commit()
    await db.refresh(match)
    return match


async def create_next_ball(
    db: AsyncSession,
    match_id: str,
    custom_ball: Mapping[str, Any] | None = None,
    *,
    rng: random.Random | None = None,
    reset_if_completed: bool = False,
) -> Ball:
    """Persist the next monotonically sequenced ball for `match_id` and return it.

    Locks the parent match row (`SELECT ... FOR UPDATE` on PostgreSQL) and retries
    on unique-constraint collisions to safely allocate `max(seq) + 1`.
    """
    for attempt in range(1, _MAX_SEQ_RETRIES + 1):
        match_result = await db.execute(
            select(Match).where(Match.id == match_id).with_for_update()
        )
        match = match_result.scalar_one_or_none()
        if match is None:
            raise LookupError(f"Match '{match_id}' not found")

        if match.status == "completed":
            if reset_if_completed and custom_ball is None:
                await db.execute(delete(Ball).where(Ball.match_id == match_id))
                match.status = "live"
                match.current_innings = 1
                await db.flush()
            elif custom_ball is None:
                raise ValueError(f"Match '{match_id}' is already completed")

        balls_result = await db.execute(
            select(Ball).where(Ball.match_id == match_id).order_by(Ball.seq.asc())
        )
        existing_balls = list(balls_result.scalars().all())

        max_seq_result = await db.execute(
            select(func.coalesce(func.max(Ball.seq), 0)).where(Ball.match_id == match_id)
        )
        next_seq = int(max_seq_result.scalar_one()) + 1

        if custom_ball is not None:
            # Fill any omitted fields from current match state.
            scorecard = compute_scorecard(existing_balls)
            default_innings = int(scorecard["current_innings"])
            default_over = int(scorecard["current_over"])
            default_ball_in_over = (int(scorecard["legal_balls"]) % 6) + 1
            bat_squad, bowl_squad = _squads_for_innings(default_innings)
            innings_balls = [b for b in existing_balls if int(b.innings) == default_innings]
            default_batter, default_bowler = _current_striker_and_bowler(
                innings_balls, bat_squad, bowl_squad, default_over
            )
            base_payload: dict[str, Any] = {
                "innings": default_innings,
                "over": default_over,
                "ball_in_over": default_ball_in_over,
                "batter": default_batter,
                "bowler": default_bowler,
                "runs_bat": 0,
                "extras": 0,
                "extra_type": None,
                "is_legal": True,
                "is_wicket": False,
                "wicket_kind": None,
                "commentary": None,
            }
            payload = _normalize_ball_payload(base_payload, custom_ball)
        else:
            payload = _normalize_ball_payload(
                _resolve_next_delivery_state(match, existing_balls, rng=rng),
                None,
            )

        ball = Ball(match_id=match_id, seq=next_seq, **payload)
        db.add(ball)

        # Update match lifecycle state based on the new delivery.
        all_balls = [*existing_balls, ball]
        updated_scorecard = compute_scorecard(all_balls)
        if ball.innings == 1 and _is_innings_complete(
            updated_scorecard, match.overs_per_innings
        ):
            match.current_innings = 2
            match.status = "live"
        elif ball.innings == 2:
            match.current_innings = 2
            target = _first_innings_runs(existing_balls) + 1
            chased = (
                any(int(b.innings) == 1 for b in existing_balls)
                and int(updated_scorecard["runs"]) >= target
            )
            if chased or _is_innings_complete(updated_scorecard, match.overs_per_innings):
                match.status = "completed"
            else:
                match.status = "live"
        else:
            match.current_innings = ball.innings
            match.status = "live"

        try:
            await db.commit()
        except IntegrityError:
            await db.rollback()
            if attempt == _MAX_SEQ_RETRIES:
                raise
            logger.debug(
                "Retrying seq allocation for match '%s' after integrity conflict (attempt %d)",
                match_id,
                attempt,
            )
            continue

        await db.refresh(ball)
        return ball

    raise RuntimeError(f"Failed to allocate sequence number for match '{match_id}'")


class MatchSimulator:
    """Async background loop that continuously simulates a live cricket match."""

    def __init__(
        self,
        match_id: str = "demo",
        interval_seconds: float = 2.5,
        session_factory: async_sessionmaker[AsyncSession] = AsyncSessionLocal,
        on_ball_saved: Callable[[Ball], Awaitable[Any]] | None = None,
        rng: random.Random | None = None,
    ) -> None:
        self.match_id = match_id
        self.interval_seconds = interval_seconds
        self.session_factory = session_factory
        self.on_ball_saved = on_ball_saved
        self._rng = rng
        self._stop_event = asyncio.Event()
        self._task: asyncio.Task[None] | None = None

    @property
    def is_running(self) -> bool:
        return self._task is not None and not self._task.done()

    def start(self) -> None:
        """Start the background delivery simulation loop if not already running."""
        if self.is_running:
            return
        self._stop_event.clear()
        self._task = asyncio.create_task(
            self._run_loop(),
            name=f"match-simulator-{self.match_id}",
        )

    async def stop(self) -> None:
        """Stop the background delivery simulation loop gracefully."""
        if self._task is None:
            return
        self._stop_event.set()
        task = self._task
        self._task = None
        if not task.done():
            task.cancel()
            try:
                await task
            except asyncio.CancelledError:
                pass

    async def _run_loop(self) -> None:
        logger.info(
            "MatchSimulator started for match '%s' (interval=%.2fs)",
            self.match_id,
            self.interval_seconds,
        )
        try:
            while not self._stop_event.is_set():
                try:
                    async with self.session_factory() as db:
                        ball = await create_next_ball(
                            db,
                            self.match_id,
                            rng=self._rng,
                            reset_if_completed=True,
                        )
                except asyncio.CancelledError:
                    raise
                except LookupError:
                    logger.warning(
                        "MatchSimulator waiting: match '%s' not found", self.match_id
                    )
                    ball = None
                except Exception:
                    logger.exception(
                        "MatchSimulator error creating ball for match '%s'",
                        self.match_id,
                    )
                    ball = None

                if ball is not None and self.on_ball_saved is not None:
                    try:
                        await self.on_ball_saved(ball)
                    except asyncio.CancelledError:
                        raise
                    except Exception:
                        logger.exception(
                            "MatchSimulator on_ball_saved hook failed for match '%s' seq=%s",
                            self.match_id,
                            ball.seq,
                        )

                try:
                    await asyncio.wait_for(
                        self._stop_event.wait(),
                        timeout=self.interval_seconds,
                    )
                except TimeoutError:
                    pass
        except asyncio.CancelledError:
            raise
        finally:
            logger.info("MatchSimulator stopped for match '%s'", self.match_id)
