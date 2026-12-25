"""M3 load & reconnect-replay test with 50 concurrent WebSocket clients."""

import asyncio
import json
import socket
import time
from dataclasses import dataclass, field

import httpx
import uvicorn
import websockets
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

import app.main as main_module
from app.core.config import settings
from app.db import session as db_session
from app.services.ws_manager import ws_manager

TOTAL_CLIENTS = 50
DISCONNECT_COUNT = 10
INITIAL_BALLS = 5
OFFLINE_BALLS = 4
CONCURRENT_LIVE_BALLS = 2
EXPECTED_FINAL_SEQS = list(range(1, INITIAL_BALLS + OFFLINE_BALLS + CONCURRENT_LIVE_BALLS + 1))


@dataclass
class TrackedClient:
    client_id: int
    seqs: list[int] = field(default_factory=list)
    received_at: dict[int, float] = field(default_factory=dict)
    ws: object | None = None
    reader_task: asyncio.Task[None] | None = None
    _updated: asyncio.Event = field(default_factory=asyncio.Event)

    async def connect(self, base_ws_url: str, since: int = 0) -> None:
        url = f"{base_ws_url}?matchId=demo&since={since}"
        self.ws = await websockets.connect(url)
        self.reader_task = asyncio.create_task(self._read_loop())

    async def _read_loop(self) -> None:
        assert self.ws is not None
        try:
            async for raw in self.ws:
                msg = json.loads(raw)
                if msg.get("type") == "ball":
                    seq = int(msg["seq"])
                    self.seqs.append(seq)
                    self.received_at[seq] = time.perf_counter()
                    self._updated.set()
        except (websockets.ConnectionClosed, asyncio.CancelledError):
            pass

    async def wait_for_seq(self, target_seq: int, timeout: float = 5.0) -> None:
        deadline = time.perf_counter() + timeout
        while target_seq not in self.received_at:
            remaining = deadline - time.perf_counter()
            if remaining <= 0:
                raise TimeoutError(
                    f"Client {self.client_id} timed out waiting for seq={target_seq}; "
                    f"got {self.seqs}"
                )
            self._updated.clear()
            if target_seq in self.received_at:
                return
            await asyncio.wait_for(self._updated.wait(), timeout=remaining)

    async def wait_for_count(self, count: int, timeout: float = 5.0) -> None:
        deadline = time.perf_counter() + timeout
        while len(self.seqs) < count:
            remaining = deadline - time.perf_counter()
            if remaining <= 0:
                raise TimeoutError(
                    f"Client {self.client_id} timed out waiting for {count} balls; "
                    f"got {self.seqs}"
                )
            self._updated.clear()
            if len(self.seqs) >= count:
                return
            await asyncio.wait_for(self._updated.wait(), timeout=remaining)

    async def disconnect(self) -> None:
        if self.reader_task is not None:
            self.reader_task.cancel()
            try:
                await self.reader_task
            except asyncio.CancelledError:
                pass
            self.reader_task = None
        if self.ws is not None:
            await self.ws.close()
            self.ws = None


async def _wait_for_active_count(expected: int, timeout: float = 5.0) -> None:
    deadline = time.perf_counter() + timeout
    while ws_manager.active_count("demo") != expected:
        if time.perf_counter() >= deadline:
            raise TimeoutError(
                f"Expected {expected} active WS clients, got {ws_manager.active_count('demo')}"
            )
        await asyncio.sleep(0.01)


async def test_50_clients_fanout_under_1s_and_reconnect_replay(monkeypatch) -> None:
    monkeypatch.setenv("DISABLE_SIMULATOR", "1")

    test_engine = create_async_engine(
        "sqlite+aiosqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    test_session_factory = async_sessionmaker(
        bind=test_engine,
        class_=AsyncSession,
        expire_on_commit=False,
    )

    orig_db_engine = db_session.engine
    orig_db_sf = db_session.AsyncSessionLocal
    orig_main_engine = main_module.engine
    orig_main_sf = main_module.AsyncSessionLocal

    db_session.engine = test_engine
    db_session.AsyncSessionLocal = test_session_factory
    main_module.engine = test_engine
    main_module.AsyncSessionLocal = test_session_factory

    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.listen(128)
    sock.setblocking(False)

    config = uvicorn.Config(
        main_module.app,
        host="127.0.0.1",
        port=port,
        log_level="warning",
        ws="websockets-sansio",
    )
    server = uvicorn.Server(config)
    server_task = asyncio.create_task(server.serve(sockets=[sock]))

    base_http_url = f"http://127.0.0.1:{port}"
    base_ws_url = f"ws://127.0.0.1:{port}/ws"
    clients = [TrackedClient(client_id=i) for i in range(TOTAL_CLIENTS)]

    try:
        # Wait for server startup + lifespan init/seed.
        startup_deadline = time.perf_counter() + 10.0
        while not server.started:
            if server_task.done():
                raise RuntimeError(f"Uvicorn server failed to start: {server_task.exception()}")
            if time.perf_counter() >= startup_deadline:
                raise TimeoutError("Timed out waiting for uvicorn server startup")
            await asyncio.sleep(0.02)

        async with httpx.AsyncClient(base_url=base_http_url, timeout=10.0) as http:
            login_resp = await http.post(
                "/api/auth/login",
                json={"email": settings.admin_email, "password": settings.admin_password},
            )
            assert login_resp.status_code == 200, login_resp.text
            admin_headers = {"Authorization": f"Bearer {login_resp.json()['token']}"}

            # 1. Connect 50 concurrent WebSocket clients to /ws?matchId=demo&since=0.
            await asyncio.gather(*(c.connect(base_ws_url, since=0) for c in clients))
            await _wait_for_active_count(TOTAL_CLIENTS)
            # Ensure initial replay completed for every session before measuring live fan-out.
            room_deadline = time.perf_counter() + 5.0
            while any(s.is_replaying for s in ws_manager._rooms.get("demo", ())):
                if time.perf_counter() >= room_deadline:
                    raise TimeoutError("Timed out waiting for initial replay completion")
                await asyncio.sleep(0.01)

            # 2. Push 5 balls and verify every client gets each ball in < 1.0s, strictly ordered.
            latencies: list[float] = []
            for expected_seq in range(1, INITIAL_BALLS + 1):
                t_start = time.perf_counter()
                sim_resp = await http.post(
                    "/api/matches/demo/simulate",
                    headers=admin_headers,
                    json={"runs_bat": expected_seq % 5},
                )
                assert sim_resp.status_code in (200, 201), sim_resp.text
                assert sim_resp.json()["seq"] == expected_seq

                await asyncio.gather(*(c.wait_for_seq(expected_seq, timeout=2.0) for c in clients))
                for c in clients:
                    latency = c.received_at[expected_seq] - t_start
                    latencies.append(latency)
                    assert latency < 1.0, (
                        f"Client {c.client_id} received seq={expected_seq} in {latency:.3f}s (>= 1.0s)"
                    )

            for c in clients:
                assert c.seqs == [1, 2, 3, 4, 5], f"Client {c.client_id} got {c.seqs}"

            # 3. Disconnect 10 clients and record each one's last_seq.
            offline_clients = clients[:DISCONNECT_COUNT]
            last_seqs = {c.client_id: c.seqs[-1] for c in offline_clients}
            await asyncio.gather(*(c.disconnect() for c in offline_clients))
            await _wait_for_active_count(TOTAL_CLIENTS - DISCONNECT_COUNT)

            # 4. Push 4 more balls while those 10 clients are offline.
            for expected_seq in range(INITIAL_BALLS + 1, INITIAL_BALLS + OFFLINE_BALLS + 1):
                sim_resp = await http.post(
                    "/api/matches/demo/simulate",
                    headers=admin_headers,
                    json={"runs_bat": 1},
                )
                assert sim_resp.status_code in (200, 201), sim_resp.text
                assert sim_resp.json()["seq"] == expected_seq

            online_clients = clients[DISCONNECT_COUNT:]
            await asyncio.gather(
                *(
                    c.wait_for_seq(INITIAL_BALLS + OFFLINE_BALLS, timeout=3.0)
                    for c in online_clients
                )
            )

            # 5. Reconnect the 10 clients with since={last_seq} while pushing 2 more live balls.
            async def _push_live_balls() -> None:
                for offset in range(1, CONCURRENT_LIVE_BALLS + 1):
                    expected_seq = INITIAL_BALLS + OFFLINE_BALLS + offset
                    resp = await http.post(
                        "/api/matches/demo/simulate",
                        headers=admin_headers,
                        json={"runs_bat": 4},
                    )
                    assert resp.status_code in (200, 201), resp.text
                    assert resp.json()["seq"] == expected_seq

            await asyncio.gather(
                *(c.connect(base_ws_url, since=last_seqs[c.client_id]) for c in offline_clients),
                _push_live_balls(),
            )

            # 6. Wait for all 50 clients to receive every ball; assert exact order, no gaps/dupes.
            await asyncio.gather(
                *(c.wait_for_count(len(EXPECTED_FINAL_SEQS), timeout=5.0) for c in clients)
            )
            # Briefly yield to ensure no late duplicate deliveries arrive.
            await asyncio.sleep(0.15)

            for c in clients:
                assert c.seqs == EXPECTED_FINAL_SEQS, (
                    f"Client {c.client_id} mismatch: expected {EXPECTED_FINAL_SEQS}, got {c.seqs}"
                )

            max_latency = max(latencies)
            avg_latency = sum(latencies) / len(latencies)
            print(
                f"\n[M3 load] 50 clients x {INITIAL_BALLS} balls: "
                f"avg={avg_latency * 1000:.1f}ms max={max_latency * 1000:.1f}ms (<1000ms); "
                f"all 50 clients ended with exact seqs 1..{EXPECTED_FINAL_SEQS[-1]}"
            )
    finally:
        await asyncio.gather(*(c.disconnect() for c in clients), return_exceptions=True)
        server.should_exit = True
        try:
            await asyncio.wait_for(server_task, timeout=5.0)
        except TimeoutError:
            server_task.cancel()
            try:
                await server_task
            except asyncio.CancelledError:
                pass
        sock.close()

        db_session.engine = orig_db_engine
        db_session.AsyncSessionLocal = orig_db_sf
        main_module.engine = orig_main_engine
        main_module.AsyncSessionLocal = orig_main_sf
        await test_engine.dispose()
