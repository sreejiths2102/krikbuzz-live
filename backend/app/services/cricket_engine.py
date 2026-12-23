"""Pure-Python cricket scoring engine for computing match scorecards."""

from collections.abc import Iterable, Mapping
from typing import Any

_WIDE_TYPES = frozenset({"wide"})
_NOBALL_TYPES = frozenset({"noball", "no_ball", "no-ball"})
_BYE_TYPES = frozenset({"bye", "legbye", "leg_bye", "leg-bye"})
_NON_BOWLER_WICKETS = frozenset(
    {"run_out", "retired_hurt", "retired_out", "obstructing_the_field"}
)


def _get_field(ball: Any, name: str, default: Any = None) -> Any:
    """Read a field from either an ORM/dataclass object or a mapping."""
    if isinstance(ball, Mapping):
        return ball.get(name, default)
    return getattr(ball, name, default)


def _normalize_token(value: Any) -> str | None:
    if value is None:
        return None
    cleaned = str(value).strip().lower().replace("-", "_").replace(" ", "_")
    return cleaned or None


def _format_overs(legal_balls: int) -> str:
    return f"{legal_balls // 6}.{legal_balls % 6}"


def compute_scorecard(balls: Iterable[Any]) -> dict[str, Any]:
    """Compute a live scorecard for the active innings from a sequence of deliveries.

    Accepts either `Ball` model instances or plain dicts matching its fields.
    Wides and no-balls contribute their runs (including extras) to the total and
    bowler figures, but never increment `legal_balls` or batter `balls_faced`.
    """
    ball_list = list(balls)
    if not ball_list:
        return {
            "runs": 0,
            "wickets": 0,
            "legal_balls": 0,
            "overs": "0.0",
            "run_rate": 0.0,
            "current_innings": 1,
            "current_over": 1,
            "batters": {},
            "bowlers": {},
        }

    ordered_balls = sorted(
        ball_list,
        key=lambda b: int(_get_field(b, "seq", 0) or 0),
    )
    current_innings = int(_get_field(ordered_balls[-1], "innings", 1) or 1)
    innings_balls = [
        b
        for b in ordered_balls
        if int(_get_field(b, "innings", 1) or 1) == current_innings
    ]

    runs = 0
    wickets = 0
    legal_balls = 0
    batters: dict[str, dict[str, Any]] = {}
    bowlers: dict[str, dict[str, Any]] = {}

    for ball in innings_balls:
        batter_name = str(_get_field(ball, "batter", ""))
        bowler_name = str(_get_field(ball, "bowler", ""))
        runs_bat = int(_get_field(ball, "runs_bat", 0) or 0)
        extras = int(_get_field(ball, "extras", 0) or 0)
        extra_type = _normalize_token(_get_field(ball, "extra_type"))
        is_wicket = bool(_get_field(ball, "is_wicket", False))
        wicket_kind = _normalize_token(_get_field(ball, "wicket_kind"))

        is_wide = extra_type in _WIDE_TYPES
        is_noball = extra_type in _NOBALL_TYPES
        is_bye = extra_type in _BYE_TYPES
        is_legal = False if (is_wide or is_noball) else bool(_get_field(ball, "is_legal", True))

        total_runs = runs_bat + extras
        runs += total_runs

        batter_stats = batters.setdefault(
            batter_name,
            {
                "runs": 0,
                "balls_faced": 0,
                "fours": 0,
                "sixes": 0,
                "out": False,
            },
        )
        batter_stats["runs"] += runs_bat
        if is_legal:
            batter_stats["balls_faced"] += 1
        if runs_bat == 4:
            batter_stats["fours"] += 1
        elif runs_bat == 6:
            batter_stats["sixes"] += 1

        bowler_stats = bowlers.setdefault(
            bowler_name,
            {
                "runs_conceded": 0,
                "legal_balls": 0,
                "overs": "0.0",
                "wickets": 0,
            },
        )
        bowler_stats["runs_conceded"] += runs_bat if is_bye else total_runs

        if is_legal:
            legal_balls += 1
            bowler_stats["legal_balls"] += 1

        if is_wicket:
            wickets += 1
            batter_stats["out"] = True
            if wicket_kind not in _NON_BOWLER_WICKETS:
                bowler_stats["wickets"] += 1

    for stats in bowlers.values():
        stats["overs"] = _format_overs(stats["legal_balls"])

    run_rate = round((runs * 6) / legal_balls, 2) if legal_balls > 0 else 0.0

    return {
        "runs": runs,
        "wickets": wickets,
        "legal_balls": legal_balls,
        "overs": _format_overs(legal_balls),
        "run_rate": run_rate,
        "current_innings": current_innings,
        "current_over": (legal_balls // 6) + 1,
        "batters": batters,
        "bowlers": bowlers,
    }
