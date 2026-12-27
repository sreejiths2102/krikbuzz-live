"""G1 tests and manual verification guide for 2-instance Redis Pub/Sub scaling.

Manual 2-instance verification (requires a running Redis server, e.g.
`docker run -p 6379:6379 -d redis:7`):

  Terminal 1 (instance 1 — bowls the demo match):
    $env:REDIS_URL="redis://localhost:6379/0"
    backend\\.venv\\Scripts\\uvicorn.exe app.main:app --port 8000

  Terminal 2 (instance 2 — DISABLE_SIMULATOR=1 so only instance 1 bowls):
    $env:REDIS_URL="redis://localhost:6379/0"
    $env:DISABLE_SIMULATOR="1"
    backend\\.venv\\Scripts\\uvicorn.exe app.main:app --port 8001

  Verify:
    Connect a WebSocket client to ws://localhost:8001/ws?matchId=demo&since=0,
    then trigger POST http://localhost:8000/api/matches/demo/simulate as admin.
    The ball event arrives on the instance-2 WebSocket in under 1 second via
    Redis channel `krikbuzz:match:demo`.
"""

import asyncio
import json
import os
import time
from typing import Any

import pytest

from app.services.pubsub import CHANNEL_PREFIX, MatchEventBus, channel_for_match
from app.services.ws_manager import ConnectionManager


class _FakePubSub:
    def __init__(self, broker: "_FakeRedisBroker") -> None:
        self._broker = broker
        self._queue: asyncio.Queue[dict[str, Any]] = asyncio.Queue()
        self._subscribed = False

    async def psubscribe(self, pattern: str) -> None:
        self._subscribed = True
        self._broker.subscribers.append((pattern, self._queue))

    async def punsubscribe(self, pattern: str) -> None:
        self._broker.subscribers = [
            (p, q) for (p, q) in self._broker.subscribers if q is not self._queue
        ]

    async def aclose(self) -> None:
        await self.punsubscribe(f"{CHANNEL_PREFIX}*")

    async def listen(self):
        while True:
            item = await self._queue.get()
            yield item


class _FakeRedisBroker:
    def __init__(self) -> None:
        self.subscribers: list[tuple[str, asyncio.Queue[dict[str, Any]]]] = []

    async def ping(self) -> bool:
        return True

    def pubsub(self) -> _FakePubSub:
        return _FakePubSub(self)

    async def publish(self, channel: str, data: str) -> int:
        count = 0
        for pattern, queue in list(self.subscribers):
            prefix = pattern.rstrip("*")
            if channel.startswith(prefix):
                await queue.put({"type": "pmessage", "channel": channel, "data": data})
                count += 1
        return count

    async def aclose(self) -> None:
        pass


async def test_event_bus_falls_back_to_in_memory_without_redis_url() -> None:
    mgr = ConnectionManager()
    bus = MatchEventBus(redis_url=None, on_message=mgr.dispatch_local)
    mgr.set_event_bus(bus)
    await bus.start()
    session = mgr.register("demo", websocket=object())
    try:
        assert bus.is_redis_active is False
        await mgr.broadcast_ball("demo", {"seq": 1, "runs_bat": 4})
        msg = session.queue.get_nowait()
        assert msg == {"type": "ball", "seq": 1, "runs_bat": 4}
    finally:
        mgr.disconnect("demo", session)
        await bus.stop()


async def test_two_instances_fan_out_under_1s_via_pubsub_broker(monkeypatch) -> None:
    """Simulates instance 1 publishing and instance 2 receiving via Redis Pub/Sub."""
    broker = _FakeRedisBroker()

    class _FakeRedisModule:
        @staticmethod
        def from_url(_url: str, decode_responses: bool = True) -> _FakeRedisBroker:
            return broker

    import redis.asyncio as real_aioredis

    monkeypatch.setattr(real_aioredis, "from_url", _FakeRedisModule.from_url)

    # Instance 1 (simulates/publishes) & Instance 2 (holds WS client)
    mgr_1 = ConnectionManager()
    bus_1 = MatchEventBus(redis_url="redis://fake:6379/0", on_message=mgr_1.dispatch_local)
    mgr_1.set_event_bus(bus_1)

    mgr_2 = ConnectionManager()
    bus_2 = MatchEventBus(redis_url="redis://fake:6379/0", on_message=mgr_2.dispatch_local)
    mgr_2.set_event_bus(bus_2)

    await bus_1.start()
    await bus_2.start()
    client_on_instance_1 = mgr_1.register("demo", websocket=object())
    client_on_instance_2 = mgr_2.register("demo", websocket=object())

    try:
        assert channel_for_match("demo") == "krikbuzz:match:demo"
        t0 = time.perf_counter()
        await mgr_1.broadcast_ball("demo", {"seq": 7, "runs_bat": 6})
        received_1 = await asyncio.wait_for(client_on_instance_1.queue.get(), timeout=1.0)
        received_2 = await asyncio.wait_for(client_on_instance_2.queue.get(), timeout=1.0)
        elapsed = time.perf_counter() - t0

        assert elapsed < 1.0
        assert received_1 == {"type": "ball", "seq": 7, "runs_bat": 6}
        assert received_2 == {"type": "ball", "seq": 7, "runs_bat": 6}
        # Ensure zero double-delivery on publishing instance.
        assert client_on_instance_1.queue.empty()
        assert client_on_instance_2.queue.empty()
    finally:
        mgr_1.disconnect("demo", client_on_instance_1)
        mgr_2.disconnect("demo", client_on_instance_2)
        await bus_1.stop()
        await bus_2.stop()


@pytest.mark.skipif(
    not os.getenv("TEST_REDIS_URL"),
    reason="Set TEST_REDIS_URL (e.g. redis://localhost:6379/0) to run live Redis test.",
)
async def test_live_redis_two_instance_pubsub() -> None:
    redis_url = os.environ["TEST_REDIS_URL"]
    mgr_1 = ConnectionManager()
    bus_1 = MatchEventBus(redis_url=redis_url, on_message=mgr_1.dispatch_local)
    mgr_1.set_event_bus(bus_1)

    mgr_2 = ConnectionManager()
    bus_2 = MatchEventBus(redis_url=redis_url, on_message=mgr_2.dispatch_local)
    mgr_2.set_event_bus(bus_2)

    await bus_1.start()
    await bus_2.start()
    client_on_instance_2 = mgr_2.register("demo", websocket=object())

    try:
        await asyncio.sleep(0.05)
        t0 = time.perf_counter()
        await mgr_1.broadcast_ball("demo", {"seq": 42, "runs_bat": 4})
        received = await asyncio.wait_for(client_on_instance_2.queue.get(), timeout=1.0)
        elapsed = time.perf_counter() - t0

        assert elapsed < 1.0
        assert received["type"] == "ball" and received["seq"] == 42
        # Sanity check raw JSON compatibility
        assert json.loads(json.dumps(received))["seq"] == 42
    finally:
        mgr_2.disconnect("demo", client_on_instance_2)
        await bus_1.stop()
        await bus_2.stop()
