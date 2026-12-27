"""Redis Pub/Sub event bus for scaling WebSocket broadcasts across instances."""

import asyncio
import inspect
import json
import logging
from collections.abc import Callable
from typing import Any

logger = logging.getLogger(__name__)

CHANNEL_PREFIX = "krikbuzz:match:"
CHANNEL_PATTERN = f"{CHANNEL_PREFIX}*"


def channel_for_match(match_id: str) -> str:
    """Return the Redis Pub/Sub channel name for a given match."""
    return f"{CHANNEL_PREFIX}{match_id}"


class MatchEventBus:
    """Publishes match events through Redis Pub/Sub or directly in memory.

    - When `redis_url` is configured, `publish()` sends JSON to Redis channel
      `krikbuzz:match:{match_id}` and a background subscriber forwards every
      received message to `on_message(match_id, payload)` (typically
      `ws_manager.dispatch_local`).
    - When `redis_url` is `None`/blank, `publish()` calls `on_message` directly
      in memory with zero external dependency.
    """

    def __init__(
        self,
        redis_url: str | None = None,
        on_message: Callable[[str, dict[str, Any]], Any] | None = None,
    ) -> None:
        self.redis_url = (redis_url or "").strip() or None
        self._on_message = on_message
        self._redis: Any | None = None
        self._pubsub: Any | None = None
        self._subscriber_task: asyncio.Task[None] | None = None
        self._stop_event = asyncio.Event()

    @property
    def is_redis_active(self) -> bool:
        return self._redis is not None

    def set_handler(self, on_message: Callable[[str, dict[str, Any]], Any] | None) -> None:
        self._on_message = on_message

    async def _dispatch(self, match_id: str, payload: dict[str, Any]) -> None:
        if self._on_message is None:
            return
        result = self._on_message(match_id, payload)
        if inspect.isawaitable(result):
            await result

    async def _connect_and_subscribe(self) -> Any:
        import redis.asyncio as aioredis

        assert self.redis_url is not None
        client = aioredis.from_url(
            self.redis_url,
            decode_responses=True,
            health_check_interval=30,
            retry_on_timeout=True,
        )
        await client.ping()

        pubsub = client.pubsub()
        await pubsub.psubscribe(CHANNEL_PATTERN)

        self._redis = client
        self._pubsub = pubsub
        return pubsub

    async def _close_clients(self) -> None:
        pubsub = self._pubsub
        self._pubsub = None
        if pubsub is not None:
            try:
                await pubsub.punsubscribe(CHANNEL_PATTERN)
            except Exception:
                pass
            try:
                await pubsub.aclose()
            except Exception:
                pass

        redis_client = self._redis
        self._redis = None
        if redis_client is not None:
            try:
                await redis_client.aclose()
            except Exception:
                pass

    async def start(self) -> None:
        """Connect to Redis (including TLS `rediss://`) and start subscriber with auto-reconnect."""
        if not self.redis_url:
            logger.info("MatchEventBus running in-memory (REDIS_URL not configured).")
            return
        if self._subscriber_task is not None and not self._subscriber_task.done():
            return

        self._stop_event.clear()
        await self._connect_and_subscribe()

        self._subscriber_task = asyncio.create_task(
            self._listen_loop(),
            name="redis-match-pubsub",
        )
        logger.info("MatchEventBus connected to Redis Pub/Sub (%s).", CHANNEL_PATTERN)

    async def stop(self) -> None:
        """Stop the background subscriber and close Redis connections cleanly."""
        self._stop_event.set()
        task = self._subscriber_task
        self._subscriber_task = None
        if task is not None and not task.done():
            task.cancel()
            try:
                await task
            except asyncio.CancelledError:
                pass

        await self._close_clients()

    async def publish(self, match_id: str, payload: dict[str, Any]) -> None:
        """Publish an event to Redis (if active) or dispatch locally in memory."""
        if self._redis is not None:
            await self._redis.publish(channel_for_match(match_id), json.dumps(payload))
            return
        await self._dispatch(match_id, payload)

    async def _listen_loop(self) -> None:
        backoff = 1.0
        try:
            while not self._stop_event.is_set():
                try:
                    pubsub = self._pubsub
                    if pubsub is None:
                        pubsub = await self._connect_and_subscribe()
                        logger.info("MatchEventBus reconnected to Redis Pub/Sub.")
                    backoff = 1.0

                    async for message in pubsub.listen():
                        if self._stop_event.is_set():
                            return
                        if not message or message.get("type") != "pmessage":
                            continue

                        raw_channel = message.get("channel", "")
                        channel = (
                            raw_channel.decode("utf-8")
                            if isinstance(raw_channel, (bytes, bytearray))
                            else str(raw_channel)
                        )
                        if not channel.startswith(CHANNEL_PREFIX):
                            continue
                        match_id = channel[len(CHANNEL_PREFIX) :]

                        raw_data = message.get("data")
                        if isinstance(raw_data, (bytes, bytearray)):
                            raw_data = raw_data.decode("utf-8")
                        try:
                            payload = json.loads(raw_data)
                        except (TypeError, json.JSONDecodeError):
                            logger.warning("Ignoring invalid JSON pub/sub message on %s", channel)
                            continue

                        if isinstance(payload, dict):
                            try:
                                await self._dispatch(match_id, payload)
                            except Exception:
                                logger.exception(
                                    "Failed dispatching pub/sub event for match '%s'", match_id
                                )
                except asyncio.CancelledError:
                    raise
                except Exception:
                    if self._stop_event.is_set():
                        return
                    logger.warning(
                        "Redis Pub/Sub connection dropped; reconnecting in %.1fs...",
                        backoff,
                    )
                    await self._close_clients()
                    try:
                        await asyncio.wait_for(self._stop_event.wait(), timeout=backoff)
                        return
                    except TimeoutError:
                        pass
                    backoff = min(10.0, backoff * 2.0)
        except asyncio.CancelledError:
            raise
