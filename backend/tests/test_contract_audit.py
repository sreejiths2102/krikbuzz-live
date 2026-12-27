"""End-to-end contract audit covering every required endpoint and behavior in SPEC.md."""

import asyncio
import json
import socket
import time
from unittest.mock import AsyncMock

import httpx
import uvicorn
import websockets
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

import app.main as main_module
from app.core.config import settings
from app.db import session as db_session
from app.services import ai_service
from app.services.rate_limiter import chat_rate_limiter


async def test_full_spec_contract_audit(monkeypatch) -> None:
    monkeypatch.setenv("DISABLE_SIMULATOR", "1")
    monkeypatch.setenv("DISABLE_AI_COMMENTARY", "1")
    chat_rate_limiter.reset()

    # Mock LLM calls for deterministic, zero-network execution.
    async def _deterministic_moderate(text: str) -> tuple[bool, str]:
        if "abuse" in text.lower() or "idiot" in text.lower():
            return False, "abusive language"
        return True, "Allowed"

    monkeypatch.setattr(ai_service, "moderate_chat", _deterministic_moderate)
    monkeypatch.setattr(
        ai_service,
        "answer_match_question",
        AsyncMock(return_value="Rohit Sharma is the top scorer with 6 runs."),
    )

    test_engine = create_async_engine(
        "sqlite+aiosqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    test_sf = async_sessionmaker(
        bind=test_engine,
        class_=AsyncSession,
        expire_on_commit=False,
    )

    orig_db_engine = db_session.engine
    orig_db_sf = db_session.AsyncSessionLocal
    orig_main_engine = main_module.engine
    orig_main_sf = main_module.AsyncSessionLocal

    db_session.engine = test_engine
    db_session.AsyncSessionLocal = test_sf
    main_module.engine = test_engine
    main_module.AsyncSessionLocal = test_sf

    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.listen(64)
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

    base_http = f"http://127.0.0.1:{port}"
    base_ws = f"ws://127.0.0.1:{port}/ws"

    try:
        deadline = time.perf_counter() + 10.0
        while not server.started:
            if server_task.done():
                raise RuntimeError(f"Server failed to start: {server_task.exception()}")
            if time.perf_counter() >= deadline:
                raise TimeoutError("Timed out waiting for FastAPI server startup")
            await asyncio.sleep(0.02)

        async with httpx.AsyncClient(base_url=base_http, timeout=10.0) as client:
            # 1. GET /api/health -> {"status": "ok"}
            health = await client.get("/api/health")
            assert health.status_code == 200
            assert health.json() == {"status": "ok"}

            # 2. Signup & Login -> {"token": "...", "user": {...}} + Bearer auth
            fan_signup = await client.post(
                "/api/auth/signup",
                json={
                    "email": "contract.fan@example.com",
                    "password": "password123",
                    "name": "Contract Fan",
                },
            )
            assert fan_signup.status_code == 201, fan_signup.text
            signup_body = fan_signup.json()
            assert isinstance(signup_body["token"], str) and signup_body["token"]
            assert signup_body["user"]["role"] == "fan"

            fan_login = await client.post(
                "/api/auth/login",
                json={"email": "contract.fan@example.com", "password": "password123"},
            )
            assert fan_login.status_code == 200, fan_login.text
            fan_token = fan_login.json()["token"]
            fan_user_id = fan_login.json()["user"]["id"]
            fan_headers = {"Authorization": f"Bearer {fan_token}"}

            me = await client.get("/api/auth/me", headers=fan_headers)
            assert me.status_code == 200
            assert me.json()["id"] == fan_user_id

            admin_login = await client.post(
                "/api/auth/login",
                json={"email": settings.admin_email, "password": settings.admin_password},
            )
            assert admin_login.status_code == 200, admin_login.text
            admin_body = admin_login.json()
            assert isinstance(admin_body["token"], str) and admin_body["token"]
            assert admin_body["user"]["role"] == "admin"
            admin_headers = {"Authorization": f"Bearer {admin_body['token']}"}

            # 3. Role enforcement on POST /api/matches/demo/simulate
            unauth_sim = await client.post("/api/matches/demo/simulate")
            assert unauth_sim.status_code == 401
            fan_sim = await client.post("/api/matches/demo/simulate", headers=fan_headers)
            assert fan_sim.status_code == 403

            # 4. GET /api/matches includes "demo"
            matches_resp = await client.get("/api/matches")
            assert matches_resp.status_code == 200
            assert any(m["id"] == "demo" for m in matches_resp.json())

            # 6a. Predictions before over 1 starts: accept valid, reject duplicate
            pred_ok = await client.post(
                "/api/matches/demo/predictions",
                headers=fan_headers,
                json={"innings": 1, "over": 1, "bucket": "6-10"},
            )
            assert pred_ok.status_code == 201, pred_ok.text

            pred_dup = await client.post(
                "/api/matches/demo/predictions",
                headers=fan_headers,
                json={"innings": 1, "over": 1, "bucket": "11+"},
            )
            assert pred_dup.status_code == 409

            # Admin simulates 6 legal balls totaling 8 runs ("6-10") -> scores fan prediction (10 pts)
            admin_pred = await client.post(
                "/api/matches/demo/predictions",
                headers=admin_headers,
                json={"innings": 1, "over": 1, "bucket": "11+"},
            )
            assert admin_pred.status_code == 201

            ball_runs = [1, 1, 2, 0, 2, 2]
            for idx, runs in enumerate(ball_runs, start=1):
                sim = await client.post(
                    "/api/matches/demo/simulate",
                    headers=admin_headers,
                    json={"batter": "Rohit Sharma", "bowler": "Mitchell Starc", "runs_bat": runs},
                )
                assert sim.status_code in (200, 201), sim.text
                assert sim.json()["seq"] == idx

                if idx == 1:
                    # 6b. Locked over rejection once ball 1 of over 1 is bowled
                    locked = await client.post(
                        "/api/matches/demo/predictions",
                        headers=admin_headers,
                        json={"innings": 1, "over": 1, "bucket": "0-5"},
                    )
                    assert locked.status_code in (400, 409)
                    assert "locked" in locked.json()["detail"].lower()

            # 4b. GET /api/matches/demo/balls?since=N -> {"balls": [...]} strictly after N
            balls_resp = await client.get("/api/matches/demo/balls?since=2")
            assert balls_resp.status_code == 200
            balls_data = balls_resp.json()
            assert "balls" in balls_data
            seqs = [b["seq"] for b in balls_data["balls"]]
            assert seqs == [3, 4, 5, 6]
            assert all(s > 2 for s in seqs)

            # 6c. GET /api/matches/demo/leaderboard returns ranked scores
            lb_resp = await client.get("/api/matches/demo/leaderboard")
            assert lb_resp.status_code == 200
            lb = lb_resp.json()
            assert len(lb) == 2
            assert lb[0]["user_id"] == fan_user_id and lb[0]["points"] == 10
            assert lb[1]["user_id"] == admin_body["user"]["id"] and lb[1]["points"] == 3

            # 5. WebSocket /ws?matchId=demo&since=4 replays seq 5,6 and streams live seq 7
            async with websockets.connect(f"{base_ws}?matchId=demo&since=4") as ws:
                replayed = [json.loads(await asyncio.wait_for(ws.recv(), timeout=3.0)) for _ in range(2)]
                for msg in replayed:
                    assert msg["type"] == "ball"
                    assert type(msg["seq"]) is int
                assert [m["seq"] for m in replayed] == [5, 6]

                live_sim = await client.post(
                    "/api/matches/demo/simulate",
                    headers=admin_headers,
                    json={"runs_bat": 4},
                )
                assert live_sim.status_code == 201
                live_msg = json.loads(await asyncio.wait_for(ws.recv(), timeout=3.0))
                assert live_msg["type"] == "ball"
                assert type(live_msg["seq"]) is int
                assert live_msg["seq"] == 7

            # 7. Chat moderation (422) and rate limit (5 msgs / 10 sec -> 429)
            mod_blocked = await client.post(
                "/api/matches/demo/chat",
                headers=fan_headers,
                json={"text": "This contains abuse"},
            )
            assert mod_blocked.status_code == 422

            # Note: the blocked attempt above already consumed 1 of 5 window slots.
            for i in range(4):
                ok_chat = await client.post(
                    "/api/matches/demo/chat",
                    headers=fan_headers,
                    json={"text": f"Come on India #{i}!"},
                )
                assert ok_chat.status_code == 201, ok_chat.text

            rate_limited = await client.post(
                "/api/matches/demo/chat",
                headers=fan_headers,
                json={"text": "Too fast message"},
            )
            assert rate_limited.status_code == 429

            # 8. POST /api/matches/demo/ask -> {"answer": "..."}
            ask_resp = await client.post(
                "/api/matches/demo/ask",
                json={"question": "Who is the top scorer?"},
            )
            assert ask_resp.status_code == 200, ask_resp.text
            ask_body = ask_resp.json()
            assert isinstance(ask_body.get("answer"), str) and ask_body["answer"]
    finally:
        chat_rate_limiter.reset()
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
