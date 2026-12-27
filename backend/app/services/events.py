"""Shared post-persistence event hook and non-blocking AI background tasks."""

import asyncio
import logging
import os
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.db import session as db_session
from app.models.ball import Ball
from app.models.match import Match
from app.routers.ws import serialize_ball
from app.services import ai_service
from app.services.cricket_engine import compute_scorecard
from app.services.scoring import is_over_complete, score_completed_over
from app.services.ws_manager import ws_manager

logger = logging.getLogger(__name__)

# Retain strong references to background tasks until completion (prevents GC).
_background_tasks: set[asyncio.Task[Any]] = set()

# In-memory cache of completed innings summaries: {match_id: {"1": [...], "2": [...]}}.
_innings_summaries: dict[str, dict[str, list[str]]] = {}
_scheduled_summaries: set[tuple[str, int]] = set()


def get_cached_innings_summaries(match_id: str) -> dict[str, list[str]]:
    """Return cached 3-highlight innings summaries for `match_id`."""
    cached = _innings_summaries.get(match_id, {})
    return {innings_key: list(items) for innings_key, items in cached.items()}


def clear_cached_innings_summaries(match_id: str) -> None:
    """Clear cached innings summaries (e.g. when the demo match resets)."""
    _innings_summaries.pop(match_id, None)
    for key in [k for k in _scheduled_summaries if k[0] == match_id]:
        _scheduled_summaries.discard(key)


def _is_commentary_disabled() -> bool:
    env_val = os.getenv("DISABLE_AI_COMMENTARY")
    if env_val is not None:
        return env_val.strip().lower() in {"1", "true", "yes"}
    return bool(settings.disable_ai_commentary)


def _did_innings_just_end(
    match: Match | None,
    match_balls: list[Ball],
    current_ball_seq: int,
    innings: int,
) -> bool:
    """Return True if the delivery with `current_ball_seq` just completed `innings`."""
    innings_balls = [b for b in match_balls if int(b.innings) == innings]
    if not innings_balls:
        return False

    sc = compute_scorecard(innings_balls)
    max_legal_balls = max(1, int(match.overs_per_innings if match else 20)) * 6
    current_ball = next((b for b in innings_balls if int(b.seq) == current_ball_seq), None)
    if current_ball is None:
        return False

    # Check if 10th wicket fell on this delivery.
    if bool(current_ball.is_wicket) and int(sc["wickets"]) >= 10:
        return True

    # Check if the final legal ball of the innings was just bowled.
    extra_type = (current_ball.extra_type or "").strip().lower().replace("-", "_").replace(" ", "_")
    is_legal = False if extra_type in {"wide", "noball", "no_ball"} else bool(current_ball.is_legal)
    if is_legal and int(sc["legal_balls"]) >= max_legal_balls:
        return True

    return False


async def generate_and_broadcast_commentary(
    ball_id: int,
    match_id: str,
    seq: int,
    ball_data: dict[str, Any],
    *,
    use_llm: bool = True,
) -> None:
    """Generate one grounded commentary line, persist it, and broadcast it live."""
    try:
        if use_llm and not _is_commentary_disabled():
            line = await ai_service.generate_ball_commentary(ball_data)
        else:
            line = ai_service.build_fallback_commentary(ball_data)

        async with db_session.AsyncSessionLocal() as session:
            ball = await session.get(Ball, ball_id)
            if ball is not None:
                ball.commentary = line
                await session.commit()

        await ws_manager.broadcast_event(
            match_id,
            {
                "type": "commentary",
                "match_id": match_id,
                "seq": int(seq),
                "commentary": line,
            },
        )
    except asyncio.CancelledError:
        raise
    except Exception:
        logger.exception(
            "Background AI commentary failed for match '%s' ball_id=%s seq=%s",
            match_id,
            ball_id,
            seq,
        )


async def generate_and_broadcast_innings_summary(
    match_id: str,
    innings: int,
) -> None:
    """Build stats snapshot for a finished innings, generate 3 highlights, persist, and broadcast."""
    try:
        async with db_session.AsyncSessionLocal() as session:
            match = await session.get(Match, match_id)
            result = await session.execute(
                select(Ball)
                .where(Ball.match_id == match_id, Ball.innings == innings)
                .order_by(Ball.seq.asc())
            )
            innings_balls = list(result.scalars().all())

        snapshot = ai_service.build_match_stats_snapshot(match, innings_balls)
        highlights = await ai_service.generate_innings_summary(snapshot)

        # Update in-memory cache AND persist onto Match.innings_summaries so refreshes/other instances see it.
        _innings_summaries.setdefault(match_id, {})[str(innings)] = list(highlights)
        async with db_session.AsyncSessionLocal() as session:
            match_to_update = await session.get(Match, match_id)
            if match_to_update is not None:
                merged = dict(match_to_update.innings_summaries or {})
                merged[str(innings)] = list(highlights)
                match_to_update.innings_summaries = merged
                await session.commit()

        await ws_manager.broadcast_event(
            match_id,
            {
                "type": "innings_summary",
                "match_id": match_id,
                "innings": int(innings),
                "highlights": highlights,
            },
        )
    except asyncio.CancelledError:
        raise
    except Exception:
        _scheduled_summaries.discard((match_id, int(innings)))
        logger.exception(
            "Background AI innings summary failed for match '%s' innings=%d",
            match_id,
            innings,
        )


async def on_ball_persisted(
    db: AsyncSession,
    ball: Ball,
    *,
    use_ai_commentary: bool = True,
) -> dict[str, Any]:
    """Broadcast a saved ball immediately, then trigger background tasks and scoring.

    AI commentary, innings summary, and prediction scoring all run strictly after
    `broadcast_ball` so live score updates stay sub-second.
    """
    match_id = ball.match_id
    innings = int(ball.innings)
    over = int(ball.over)
    ball_payload = serialize_ball(ball)
    seq = int(ball_payload["seq"])

    if seq == 1:
        clear_cached_innings_summaries(match_id)

    match = await db.get(Match, match_id)
    if seq == 1 and match is not None and match.innings_summaries:
        match.innings_summaries = None
        await db.commit()
    result = await db.execute(
        select(Ball)
        .where(Ball.match_id == match_id)
        .order_by(Ball.seq.asc())
    )
    match_balls = list(result.scalars().all())
    scorecard = compute_scorecard(match_balls)

    # Broadcast the ball first so connected fans stay sub-second.
    await ws_manager.broadcast_ball(match_id, {**ball_payload, "scorecard": scorecard})

    should_schedule_commentary = (not _is_commentary_disabled()) or (not use_ai_commentary)
    if should_schedule_commentary:
        task = asyncio.create_task(
            generate_and_broadcast_commentary(
                ball_id=int(ball_payload["id"]),
                match_id=match_id,
                seq=seq,
                ball_data=dict(ball_payload),
                use_llm=use_ai_commentary,
            ),
            name=f"commentary-{match_id}-{seq}",
        )
        _background_tasks.add(task)
        task.add_done_callback(_background_tasks.discard)

    summary_key = (match_id, innings)
    if summary_key not in _scheduled_summaries and _did_innings_just_end(
        match, match_balls, seq, innings
    ):
        _scheduled_summaries.add(summary_key)
        summary_task = asyncio.create_task(
            generate_and_broadcast_innings_summary(match_id=match_id, innings=innings),
            name=f"innings-summary-{match_id}-{innings}",
        )
        _background_tasks.add(summary_task)
        summary_task.add_done_callback(_background_tasks.discard)

    try:
        if await is_over_complete(db, match_id, innings, over):
            leaderboard = await score_completed_over(db, match_id, innings, over)
            await ws_manager.broadcast_event(
                match_id,
                {
                    "type": "leaderboard",
                    "match_id": match_id,
                    "innings": innings,
                    "over": over,
                    "leaderboard": leaderboard,
                },
            )
    except Exception:
        logger.exception(
            "Post-ball scoring hook failed for match '%s' innings=%d over=%d seq=%s",
            match_id,
            innings,
            over,
            seq,
        )

    return ball_payload
