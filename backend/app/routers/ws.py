"""WebSocket hub endpoint for live ball-by-ball updates and reconnect replay."""

import asyncio
import json
import logging
from typing import Any

from fastapi import APIRouter, Query, WebSocket, WebSocketDisconnect
from sqlalchemy import select

from app.db import session as db_session
from app.models.ball import Ball
from app.services.ws_manager import ClientSession, ws_manager

logger = logging.getLogger(__name__)

router = APIRouter(tags=["ws"])


def serialize_ball(ball: Ball) -> dict[str, Any]:
    """Serialize a `Ball` ORM row into the WebSocket ball message contract."""
    return {
        "type": "ball",
        "id": ball.id,
        "match_id": ball.match_id,
        "seq": int(ball.seq),
        "innings": ball.innings,
        "over": ball.over,
        "ball_in_over": ball.ball_in_over,
        "batter": ball.batter,
        "bowler": ball.bowler,
        "runs_bat": ball.runs_bat,
        "extras": ball.extras,
        "extra_type": ball.extra_type,
        "is_legal": ball.is_legal,
        "is_wicket": ball.is_wicket,
        "wicket_kind": ball.wicket_kind,
        "commentary": ball.commentary,
        "created_at": ball.created_at.isoformat() if ball.created_at is not None else None,
    }


def _is_ping_message(raw: str) -> bool:
    stripped = raw.strip()
    if stripped.lower() == "ping":
        return True
    if stripped.startswith("{"):
        try:
            data = json.loads(stripped)
            return isinstance(data, dict) and data.get("type") == "ping"
        except json.JSONDecodeError:
            return False
    return False


async def _send_loop(session: ClientSession) -> None:
    """Drain queued events to the client, skipping duplicate ball sequences."""
    while True:
        msg = await session.queue.get()
        if msg.get("type") == "ball":
            seq = int(msg["seq"])
            if seq <= session.last_sent_seq:
                continue
            await session.websocket.send_json(msg)
            session.last_sent_seq = seq
        else:
            await session.websocket.send_json(msg)


async def _receive_loop(session: ClientSession) -> None:
    """Monitor client frames to handle pings and detect disconnects promptly."""
    while True:
        raw = await session.websocket.receive_text()
        if _is_ping_message(raw):
            # Route pong through the session queue so all outbound sends stay serialized.
            try:
                session.queue.put_nowait({"type": "pong"})
            except asyncio.QueueFull:
                pass


@router.websocket("/ws")
async def match_websocket(
    websocket: WebSocket,
    matchId: str = Query(..., description="Target match identifier"),
    since: int | None = Query(
        default=None,
        description="Replay all deliveries with seq strictly greater than since before streaming live events",
    ),
) -> None:
    """Stream live match updates with gap-free reconnect replay."""
    await websocket.accept()
    session = ws_manager.register(
        matchId,
        websocket,
        last_sent_seq=since if since is not None else 0,
    )

    try:
        if since is not None:
            # Use a short-lived DB session only for replay so idle sockets hold no pooled connection.
            async with db_session.AsyncSessionLocal() as db:
                result = await db.execute(
                    select(Ball)
                    .where(Ball.match_id == matchId, Ball.seq > since)
                    .order_by(Ball.seq.asc())
                )
                missed_balls = list(result.scalars().all())

            for ball in missed_balls:
                payload = serialize_ball(ball)
                await websocket.send_json(payload)
                session.last_sent_seq = payload["seq"]

        session.is_replaying = False

        sender_task = asyncio.create_task(_send_loop(session), name=f"ws-send-{matchId}")
        receiver_task = asyncio.create_task(_receive_loop(session), name=f"ws-recv-{matchId}")

        done, pending = await asyncio.wait(
            {sender_task, receiver_task},
            return_when=asyncio.FIRST_COMPLETED,
        )

        for task in pending:
            task.cancel()
        for task in pending:
            try:
                await task
            except (asyncio.CancelledError, WebSocketDisconnect):
                pass
            except Exception:
                pass

        for task in done:
            exc = task.exception()
            if exc is not None and not isinstance(exc, (WebSocketDisconnect, asyncio.CancelledError)):
                logger.debug("WebSocket task ended for match '%s': %s", matchId, exc)
    except WebSocketDisconnect:
        pass
    except Exception:
        logger.exception("Unhandled error in WebSocket handler for match '%s'", matchId)
    finally:
        ws_manager.disconnect(matchId, session)
