"""In-memory WebSocket room manager with optional Redis Pub/Sub event bus."""

import asyncio
import logging
from dataclasses import dataclass, field
from typing import Any

from fastapi import WebSocket

logger = logging.getLogger(__name__)

DEFAULT_QUEUE_MAXSIZE = 512


@dataclass(eq=False)
class ClientSession:
    """State wrapper for a single connected WebSocket client.

    `eq=False` preserves object-identity hashing so sessions can live in a set
    for O(1) registration and removal.
    """

    websocket: WebSocket
    queue: asyncio.Queue[dict[str, Any]] = field(
        default_factory=lambda: asyncio.Queue(maxsize=DEFAULT_QUEUE_MAXSIZE)
    )
    last_sent_seq: int = 0
    is_replaying: bool = True


class ConnectionManager:
    """Manages WebSocket client sessions grouped by `match_id`."""

    def __init__(self, queue_maxsize: int = DEFAULT_QUEUE_MAXSIZE) -> None:
        self.queue_maxsize = queue_maxsize
        self._rooms: dict[str, set[ClientSession]] = {}
        self._event_bus: Any | None = None

    def set_event_bus(self, event_bus: Any | None) -> None:
        """Attach or detach the optional `MatchEventBus` used for fan-out."""
        self._event_bus = event_bus

    def register(
        self,
        match_id: str,
        websocket: WebSocket,
        last_sent_seq: int = 0,
    ) -> ClientSession:
        """Immediately add a client to `match_id`'s room in replay-buffering mode."""
        session = ClientSession(
            websocket=websocket,
            queue=asyncio.Queue(maxsize=self.queue_maxsize),
            last_sent_seq=int(last_sent_seq),
            is_replaying=True,
        )
        self._rooms.setdefault(match_id, set()).add(session)
        return session

    def disconnect(self, match_id: str, session: ClientSession) -> None:
        """Remove a client session from `match_id`'s room and prune empty rooms."""
        room = self._rooms.get(match_id)
        if room is None:
            return
        room.discard(session)
        if not room:
            self._rooms.pop(match_id, None)

    def active_count(self, match_id: str | None = None) -> int:
        """Return the number of active sessions for one match or all matches."""
        if match_id is not None:
            return len(self._rooms.get(match_id, ()))
        return sum(len(room) for room in self._rooms.values())

    def dispatch_local(self, match_id: str, payload: dict[str, Any]) -> None:
        """Enqueue `payload` to every locally connected session in `match_id`."""
        self._enqueue(match_id, payload)

    def _enqueue(self, match_id: str, message: dict[str, Any]) -> None:
        """Enqueue `message` to every session in `match_id` without blocking."""
        room = self._rooms.get(match_id)
        if not room:
            return

        for session in list(room):
            try:
                session.queue.put_nowait(message)
            except asyncio.QueueFull:
                logger.warning(
                    "WebSocket client queue full for match '%s' (last_sent_seq=%d); dropping oldest event.",
                    match_id,
                    session.last_sent_seq,
                )
                try:
                    session.queue.get_nowait()
                except asyncio.QueueEmpty:
                    pass
                try:
                    session.queue.put_nowait(message)
                except asyncio.QueueFull:
                    pass

    async def broadcast_ball(
        self,
        match_id: str,
        ball_payload: dict[str, Any],
    ) -> dict[str, Any]:
        """Format and publish a ball delivery event to all instances serving `match_id`."""
        if "seq" not in ball_payload:
            raise ValueError("ball_payload must include an integer 'seq' field")

        message: dict[str, Any] = {
            **ball_payload,
            "type": "ball",
            "seq": int(ball_payload["seq"]),
        }
        if self._event_bus is not None:
            await self._event_bus.publish(match_id, message)
        else:
            self.dispatch_local(match_id, message)
        return message

    async def broadcast_event(
        self,
        match_id: str,
        payload: dict[str, Any],
    ) -> dict[str, Any]:
        """Publish a generic event payload (chat, leaderboard, commentary) for `match_id`."""
        message = dict(payload)
        if self._event_bus is not None:
            await self._event_bus.publish(match_id, message)
        else:
            self.dispatch_local(match_id, message)
        return message


ws_manager = ConnectionManager()
