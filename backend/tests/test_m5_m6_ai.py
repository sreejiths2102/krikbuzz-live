"""M5 & M6 verification tests for chat rate limiting, moderation, async commentary, and grounded Q&A."""

import asyncio
import time
from unittest.mock import AsyncMock

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import settings
from app.db import session as db_session
from app.models import Ball, ChatMessage
from app.services import ai_service, events
from app.services.rate_limiter import chat_rate_limiter
from app.services.ws_manager import ws_manager


async def _login_admin(client: httpx.AsyncClient) -> dict[str, str]:
    resp = await client.post(
        "/api/auth/login",
        json={"email": settings.admin_email, "password": settings.admin_password},
    )
    assert resp.status_code == 200, resp.text
    return {"Authorization": f"Bearer {resp.json()['token']}"}


async def _signup_fan(
    client: httpx.AsyncClient,
    email: str = "chatfan@example.com",
    name: str = "Chat Fan",
) -> dict[str, str]:
    resp = await client.post(
        "/api/auth/signup",
        json={"email": email, "password": "password123", "name": name},
    )
    assert resp.status_code == 201, resp.text
    return {"Authorization": f"Bearer {resp.json()['token']}"}


async def test_chat_rate_limit_allows_5_then_429(
    client: httpx.AsyncClient,
    monkeypatch,
) -> None:
    chat_rate_limiter.reset()
    monkeypatch.setattr(
        ai_service,
        "moderate_chat",
        AsyncMock(return_value=(True, "Allowed")),
    )
    fan_headers = await _signup_fan(client, email="ratelimit@example.com")

    try:
        for i in range(5):
            resp = await client.post(
                "/api/matches/demo/chat",
                headers=fan_headers,
                json={"text": f"Great shot #{i + 1}!"},
            )
            assert resp.status_code == 201, resp.text

        blocked = await client.post(
            "/api/matches/demo/chat",
            headers=fan_headers,
            json={"text": "One message too many"},
        )
        assert blocked.status_code == 429
        assert "retry-after" in {k.lower() for k in blocked.headers}
    finally:
        chat_rate_limiter.reset()


async def test_chat_moderation_blocks_422_without_persisting(
    client: httpx.AsyncClient,
    db_session: AsyncSession,
    monkeypatch,
) -> None:
    chat_rate_limiter.reset()
    mock_moderate = AsyncMock(return_value=(False, "abusive language"))
    monkeypatch.setattr(ai_service, "moderate_chat", mock_moderate)
    fan_headers = await _signup_fan(client, email="modfan@example.com")

    try:
        resp = await client.post(
            "/api/matches/demo/chat",
            headers=fan_headers,
            json={"text": "Some mean disguised insult"},
        )
        assert resp.status_code == 422, resp.text
        assert "abusive language" in resp.json()["detail"].lower()
        mock_moderate.assert_awaited_once_with("Some mean disguised insult")

        rows = (await db_session.execute(select(ChatMessage))).scalars().all()
        assert rows == []
    finally:
        chat_rate_limiter.reset()


async def test_ai_commentary_is_non_blocking_and_persists(
    client: httpx.AsyncClient,
    test_session_factory: async_sessionmaker[AsyncSession],
    monkeypatch,
) -> None:
    monkeypatch.setenv("DISABLE_AI_COMMENTARY", "0")
    monkeypatch.setattr(events.settings, "disable_ai_commentary", False)
    monkeypatch.setattr(db_session, "AsyncSessionLocal", test_session_factory)

    expected_line = "Boom! Driven cleanly through extra cover for four."

    async def _slow_commentary(_ball_data: dict) -> str:
        await asyncio.sleep(1.5)
        return expected_line

    monkeypatch.setattr(ai_service, "generate_ball_commentary", _slow_commentary)

    admin_headers = await _login_admin(client)
    ws_session = ws_manager.register("demo", object())

    try:
        t0 = time.perf_counter()
        sim_resp = await client.post(
            "/api/matches/demo/simulate",
            headers=admin_headers,
            json={"runs_bat": 4, "batter": "Virat Kohli", "bowler": "Mitchell Starc"},
        )
        assert sim_resp.status_code == 201, sim_resp.text
        ball_id = sim_resp.json()["id"]

        ball_event = ws_session.queue.get_nowait()
        elapsed = time.perf_counter() - t0

        assert elapsed < 0.3, f"Simulate + WS ball event blocked for {elapsed:.3f}s"
        assert ball_event["type"] == "ball"
        assert ball_event["seq"] == 1
        assert ws_session.queue.empty()  # commentary must still be running in background

        # Wait ~1.6s (and ensure the background task finishes cleanly).
        await asyncio.sleep(1.6)
        pending = [t for t in events._background_tasks if not t.done()]
        if pending:
            await asyncio.gather(*pending)

        async with test_session_factory() as verify_db:
            updated_ball = await verify_db.get(Ball, ball_id)
            assert updated_ball is not None
            assert updated_ball.commentary == expected_line

        commentary_event = ws_session.queue.get_nowait()
        assert commentary_event == {
            "type": "commentary",
            "match_id": "demo",
            "seq": 1,
            "commentary": expected_line,
        }
    finally:
        ws_manager.disconnect("demo", ws_session)


async def test_ask_the_match_passes_exact_snapshot_and_refuses_out_of_scope(
    client: httpx.AsyncClient,
    monkeypatch,
) -> None:
    monkeypatch.setenv("DISABLE_AI_COMMENTARY", "1")
    admin_headers = await _login_admin(client)

    deliveries = [
        {"batter": "Batter A", "bowler": "Bowler X", "runs_bat": 6},
        {"batter": "Batter A", "bowler": "Bowler X", "runs_bat": 4},
        {"batter": "Batter A", "bowler": "Bowler X", "runs_bat": 4},
        {"batter": "Batter B", "bowler": "Bowler X", "runs_bat": 4},
    ]
    for payload in deliveries:
        resp = await client.post(
            "/api/matches/demo/simulate",
            headers=admin_headers,
            json=payload,
        )
        assert resp.status_code == 201, resp.text

    captured_calls: list[tuple[str, dict]] = []

    async def _mock_answer(question: str, stats_snapshot: dict) -> str:
        captured_calls.append((question, stats_snapshot))
        top = stats_snapshot["top_batters"][0]
        return f"{top['name']} is the top scorer with {top['runs']} runs."

    monkeypatch.setattr(ai_service, "answer_match_question", _mock_answer)

    top_resp = await client.post(
        "/api/matches/demo/ask",
        json={"question": "Who is the top scorer?"},
    )
    assert top_resp.status_code == 200, top_resp.text
    assert "Batter A" in top_resp.json()["answer"]
    assert "14" in top_resp.json()["answer"]

    assert len(captured_calls) == 1
    _q, snap = captured_calls[0]
    assert snap["runs"] == 18
    assert snap["top_batters"][0]["name"] == "Batter A"
    assert snap["top_batters"][0]["runs"] == 14
    assert snap["top_batters"][1]["name"] == "Batter B"
    assert snap["top_batters"][1]["runs"] == 4

    # Restore real answer_match_question and mock only _call_llm to verify temperature=0.0 & refusal.
    monkeypatch.undo()
    monkeypatch.setenv("DISABLE_AI_COMMENTARY", "1")
    llm_mock = AsyncMock(return_value="I don't have enough data from this match to answer that.")
    monkeypatch.setattr(ai_service, "_call_llm", llm_mock)

    weather_resp = await client.post(
        "/api/matches/demo/ask",
        json={"question": "What is the weather in Mumbai?"},
    )
    assert weather_resp.status_code == 200, weather_resp.text
    answer_text = weather_resp.json()["answer"].lower()
    assert "don't have enough data" in answer_text
    llm_mock.assert_awaited_once()
    assert llm_mock.call_args.kwargs["temperature"] == 0.0


async def test_ask_fallback_answers_grounded_when_llm_unavailable(
    client: httpx.AsyncClient,
    monkeypatch,
) -> None:
    monkeypatch.setattr(ai_service, "_call_llm", AsyncMock(return_value=None))

    top_resp = await client.post(
        "/api/matches/aus-eng-5th-t20i-2026/ask",
        json={"question": "Who is the top scorer?"},
    )
    assert top_resp.status_code == 200, top_resp.text
    assert "Mitchell Marsh" in top_resp.json()["answer"]
    assert "105" in top_resp.json()["answer"]

    bowl_resp = await client.post(
        "/api/matches/aus-eng-5th-t20i-2026/ask",
        json={"question": "Who has the best bowling figures?"},
    )
    assert bowl_resp.status_code == 200, bowl_resp.text
    assert "Joel Davies" in bowl_resp.json()["answer"]
    assert "3/12" in bowl_resp.json()["answer"]

    weather_resp = await client.post(
        "/api/matches/aus-eng-5th-t20i-2026/ask",
        json={"question": "What was the weather in Canberra?"},
    )
    assert weather_resp.status_code == 200, weather_resp.text
    assert "don't have enough data" in weather_resp.json()["answer"].lower()
