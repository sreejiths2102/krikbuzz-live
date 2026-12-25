"""Shared post-persistence event hook for newly saved deliveries."""

import logging
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.ball import Ball
from app.routers.ws import serialize_ball
from app.services.cricket_engine import compute_scorecard
from app.services.scoring import is_over_complete, score_completed_over
from app.services.ws_manager import ws_manager

logger = logging.getLogger(__name__)


async def on_ball_persisted(db: AsyncSession, ball: Ball) -> dict[str, Any]:
    """Broadcast a saved ball immediately, then score predictions if the over ended.

    Prediction scoring runs strictly after `broadcast_ball` so live score updates
    are never delayed by post-over aggregation.
    """
    match_id = ball.match_id
    innings = int(ball.innings)
    over = int(ball.over)
    ball_payload = serialize_ball(ball)

    result = await db.execute(
        select(Ball)
        .where(Ball.match_id == match_id)
        .order_by(Ball.seq.asc())
    )
    scorecard = compute_scorecard(list(result.scalars().all()))

    # Broadcast the ball first so connected fans stay sub-second.
    await ws_manager.broadcast_ball(match_id, {**ball_payload, "scorecard": scorecard})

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
            ball_payload["seq"],
        )

    return ball_payload
