"""Prediction scoring, over lock checks, and leaderboard computation."""

from typing import Any

from sqlalchemy import and_, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.ball import Ball
from app.models.match import Match
from app.models.prediction import Prediction
from app.models.user import User

BUCKETS: tuple[str, ...] = ("0-5", "6-10", "11+")

_ILLEGAL_EXTRA_TYPES = frozenset({"wide", "noball", "no_ball", "no-ball"})


def _normalize_extra_type(value: str | None) -> str | None:
    if value is None:
        return None
    cleaned = str(value).strip().lower().replace("-", "_").replace(" ", "_")
    return cleaned or None


def _is_legal_ball(ball: Ball) -> bool:
    """Match cricket_engine legality rules: wides and no-balls are never legal."""
    extra_type = _normalize_extra_type(ball.extra_type)
    if extra_type in _ILLEGAL_EXTRA_TYPES:
        return False
    return bool(ball.is_legal)


def runs_to_bucket(runs: int) -> str:
    """Map an over's total runs to its prediction bucket."""
    if runs < 0:
        raise ValueError("runs must be non-negative")
    if runs <= 5:
        return "0-5"
    if runs <= 10:
        return "6-10"
    return "11+"


def calculate_points(predicted_bucket: str, actual_bucket: str) -> int:
    """Award 10 points for exact bucket, 3 for adjacent bucket, else 0."""
    if predicted_bucket not in BUCKETS:
        raise ValueError(f"Invalid predicted bucket: {predicted_bucket!r}")
    if actual_bucket not in BUCKETS:
        raise ValueError(f"Invalid actual bucket: {actual_bucket!r}")

    diff = abs(BUCKETS.index(predicted_bucket) - BUCKETS.index(actual_bucket))
    if diff == 0:
        return 10
    if diff == 1:
        return 3
    return 0


async def is_over_started(
    db: AsyncSession,
    match_id: str,
    innings: int,
    over: int,
) -> bool:
    """Return True if any delivery exists for or past (match_id, innings, over)."""
    match = await db.get(Match, match_id)
    if match is not None:
        if match.status == "completed" or int(match.current_innings) > innings:
            return True

    ball_check = await db.execute(
        select(Ball.id)
        .where(
            Ball.match_id == match_id,
            or_(
                Ball.innings > innings,
                and_(Ball.innings == innings, Ball.over >= over),
            ),
        )
        .limit(1)
    )
    return ball_check.scalar_one_or_none() is not None


async def is_over_complete(
    db: AsyncSession,
    match_id: str,
    innings: int,
    over: int,
) -> bool:
    """Return True when 6 legal balls are bowled in the over or the 10th wicket fell in it."""
    result = await db.execute(
        select(Ball)
        .where(Ball.match_id == match_id, Ball.innings == innings, Ball.over <= over)
        .order_by(Ball.seq.asc())
    )
    balls_up_to_over = list(result.scalars().all())
    over_balls = [b for b in balls_up_to_over if int(b.over) == over]
    if not over_balls:
        return False

    legal_in_over = sum(1 for b in over_balls if _is_legal_ball(b))
    if legal_in_over >= 6:
        return True

    wickets_in_over = sum(1 for b in over_balls if bool(b.is_wicket))
    if wickets_in_over > 0:
        total_wickets = sum(1 for b in balls_up_to_over if bool(b.is_wicket))
        if total_wickets >= 10:
            return True

    # Handle mid-over run chase in innings 2 (match ends before 6th legal ball).
    if innings == 2:
        match = await db.get(Match, match_id)
        if match is not None and match.status == "completed":
            later_ball = await db.execute(
                select(Ball.id)
                .where(
                    Ball.match_id == match_id,
                    Ball.innings == innings,
                    Ball.over > over,
                )
                .limit(1)
            )
            if later_ball.scalar_one_or_none() is None:
                return True

    return False


async def get_user_predictions(
    db: AsyncSession,
    match_id: str,
    user_id: str,
) -> list[Prediction]:
    """Return all predictions made by `user_id` for `match_id`, newest over first."""
    result = await db.execute(
        select(Prediction)
        .where(Prediction.match_id == match_id, Prediction.user_id == user_id)
        .order_by(Prediction.innings.desc(), Prediction.over.desc())
    )
    return list(result.scalars().all())


async def get_leaderboard(
    db: AsyncSession,
    match_id: str,
) -> list[dict[str, Any]]:
    """Return scored prediction leaderboard ordered by points DESC, user_id ASC."""
    total_points = func.coalesce(func.sum(Prediction.points), 0)
    stmt = (
        select(
            User.id.label("user_id"),
            User.name.label("name"),
            total_points.label("points"),
        )
        .join(Prediction, Prediction.user_id == User.id)
        .where(Prediction.match_id == match_id, Prediction.points.is_not(None))
        .group_by(User.id, User.name)
        .order_by(total_points.desc(), User.id.asc())
    )
    result = await db.execute(stmt)
    return [
        {
            "user_id": str(row.user_id),
            "name": str(row.name),
            "points": int(row.points),
        }
        for row in result.all()
    ]


async def score_completed_over(
    db: AsyncSession,
    match_id: str,
    innings: int,
    over: int,
) -> list[dict[str, Any]]:
    """Score all unscored predictions for a completed over and return the leaderboard."""
    balls_result = await db.execute(
        select(Ball).where(
            Ball.match_id == match_id,
            Ball.innings == innings,
            Ball.over == over,
        )
    )
    over_balls = list(balls_result.scalars().all())
    total_runs = sum(int(b.runs_bat) + int(b.extras) for b in over_balls)
    actual_bucket = runs_to_bucket(total_runs)

    preds_result = await db.execute(
        select(Prediction).where(
            Prediction.match_id == match_id,
            Prediction.innings == innings,
            Prediction.over == over,
            Prediction.points.is_(None),
        )
    )
    unscored = list(preds_result.scalars().all())

    if unscored:
        for pred in unscored:
            pred.points = calculate_points(pred.bucket, actual_bucket)
        await db.commit()

    return await get_leaderboard(db, match_id)
