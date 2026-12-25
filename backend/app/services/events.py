"""Shared post-persistence event hook and non-blocking AI commentary task."""

import asyncio
import logging
import os
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.db import session as db_session
from app.models.ball import Ball
from app.routers.ws import serialize_ball
from app.services import ai_service
from app.services.cricket_engine import compute_scorecard
from app.services.scoring import is_over_complete, score_completed_over
from app.services.ws_manager import ws_manager

logger = logging.getLogger(__name__)

# Retain strong references to background tasks until completion (prevents GC).
_background_tasks: set[asyncio.Task[Any]] = set()


def _is_commentary_disabled() -> bool:
    env_val = os.getenv("DISABLE_AI_COMMENTARY")
    if env_val is not None:
        return env_val.strip().lower() in {"1", "true", "yes"}
    return bool(settings.disable_ai_commentary)


async def generate_and_broadcast_commentary(
    ball_id: int,
    match_id: str,
    seq: int,
    ball_data: dict[str, Any],
) -> None:
    """Generate one grounded commentary line, persist it, and broadcast it live."""
    try:
        line = await ai_service.generate_ball_commentary(ball_data)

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


async def on_ball_persisted(db: AsyncSession, ball: Ball) -> dict[str, Any]:
    """Broadcast a saved ball immediately, schedule AI commentary, and score completed overs.

    Both AI commentary and prediction scoring run strictly after `broadcast_ball`
    so live score updates stay sub-second.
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

    if not _is_commentary_disabled():
        task = asyncio.create_task(
            generate_and_broadcast_commentary(
                ball_id=int(ball_payload["id"]),
                match_id=match_id,
                seq=int(ball_payload["seq"]),
                ball_data=dict(ball_payload),
            ),
            name=f"commentary-{match_id}-{ball_payload['seq']}",
        )
        _background_tasks.add(task)
        task.add_done_callback(_background_tasks.discard)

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
