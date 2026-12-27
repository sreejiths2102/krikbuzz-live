"""G2 tests for non-blocking AI innings summary with 3 grounded highlights."""

import asyncio
import json
import time
from unittest.mock import AsyncMock

import httpx
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import settings
from app.db import session as db_session
from app.models import Match
from app.services import ai_service, events
from app.services.ws_manager import ws_manager


async def _login_admin(client: httpx.AsyncClient) -> dict[str, str]:
    resp = await client.post(
        "/api/auth/login",
        json={"email": settings.admin_email, "password": settings.admin_password},
    )
    assert resp.status_code == 200, resp.text
    return {"Authorization": f"Bearer {resp.json()['token']}"}


async def test_generate_innings_summary_parses_llm_and_falls_back(monkeypatch) -> None:
    snapshot = {
        "team_score": "168/4",
        "runs": 168,
        "wickets": 4,
        "overs": "20.0",
        "run_rate": 8.4,
        "top_batters": [
            {"name": "Virat Kohli", "runs": 64, "balls_faced": 42, "fours": 6, "sixes": 2},
        ],
        "top_bowlers": [
            {"name": "Mitchell Starc", "wickets": 2, "runs_conceded": 28, "overs": "4.0", "economy": 7.0},
        ],
    }

    monkeypatch.setattr(ai_service, "_commentary_backoff_until", 0.0)
    monkeypatch.setattr(
        ai_service,
        "_call_llm",
        AsyncMock(
            return_value=json.dumps(
                {
                    "highlights": [
                        "Posted 168/4 in 20.0 overs at 8.40 RPO.",
                        "Virat Kohli led with 64 off 42 balls.",
                        "Mitchell Starc returned 2/28 in 4.0 overs.",
                    ]
                }
            )
        ),
    )
    llm_highlights = await ai_service.generate_innings_summary(snapshot)
    assert len(llm_highlights) == 3
    assert "Virat Kohli" in llm_highlights[1]

    # Failure fallback must still return exactly 3 grounded highlights.
    monkeypatch.setattr(ai_service, "_call_llm", AsyncMock(return_value=None))
    fallback_highlights = await ai_service.generate_innings_summary(snapshot)
    assert len(fallback_highlights) == 3
    assert "168/4" in fallback_highlights[0]
    assert "Virat Kohli" in fallback_highlights[1]
    assert "Mitchell Starc" in fallback_highlights[2]


async def test_innings_summary_broadcasts_non_blocking_on_final_legal_ball(
    client: httpx.AsyncClient,
    test_session_factory: async_sessionmaker[AsyncSession],
    monkeypatch,
) -> None:
    monkeypatch.setenv("DISABLE_AI_COMMENTARY", "1")
    monkeypatch.setattr(db_session, "AsyncSessionLocal", test_session_factory)
    events.clear_cached_innings_summaries("demo")

    # Configure demo match to 1 over per innings so 6 legal balls finish innings 1.
    async with test_session_factory() as db:
        demo = await db.get(Match, "demo")
        assert demo is not None
        demo.overs_per_innings = 1
        await db.commit()

    expected_highlights = [
        "India posted 14/0 in 1.0 over (14.00 RPO).",
        "Rohit Sharma struck 14 off 6 balls.",
        "Mitchell Starc conceded 14 runs with no wickets.",
    ]

    async def _slow_summary(_snapshot: dict) -> list[str]:
        await asyncio.sleep(0.8)
        return expected_highlights

    monkeypatch.setattr(ai_service, "generate_innings_summary", _slow_summary)

    admin_headers = await _login_admin(client)
    ws_session = ws_manager.register("demo", object())

    try:
        # First 5 legal balls must NOT emit innings_summary.
        for runs in (4, 2, 1, 0, 1):
            resp = await client.post(
                "/api/matches/demo/simulate",
                headers=admin_headers,
                json={"batter": "Rohit Sharma", "bowler": "Mitchell Starc", "runs_bat": runs},
            )
            assert resp.status_code == 201, resp.text

        early_events = []
        while not ws_session.queue.empty():
            early_events.append(ws_session.queue.get_nowait())
        assert all(e.get("type") != "innings_summary" for e in early_events)

        # 6th legal ball completes innings 1: HTTP + WS ball event must NOT wait on 0.8s summary.
        t0 = time.perf_counter()
        final_ball = await client.post(
            "/api/matches/demo/simulate",
            headers=admin_headers,
            json={"batter": "Rohit Sharma", "bowler": "Mitchell Starc", "runs_bat": 6},
        )
        assert final_ball.status_code == 201, final_ball.text

        ball_event = ws_session.queue.get_nowait()
        elapsed = time.perf_counter() - t0
        assert elapsed < 0.3, f"Innings-ending ball blocked for {elapsed:.3f}s"
        assert ball_event["type"] == "ball" and ball_event["seq"] == 6

        # Await the background summary task and verify WS broadcast + REST cache.
        pending = [t for t in events._background_tasks if not t.done()]
        assert pending, "Expected non-blocking innings summary task to be scheduled"
        await asyncio.gather(*pending)

        remaining_events = []
        while not ws_session.queue.empty():
            remaining_events.append(ws_session.queue.get_nowait())

        summary_events = [e for e in remaining_events if e.get("type") == "innings_summary"]
        assert summary_events == [
            {
                "type": "innings_summary",
                "match_id": "demo",
                "innings": 1,
                "highlights": expected_highlights,
            }
        ]

        matches_resp = await client.get("/api/matches")
        demo_json = next(m for m in matches_resp.json() if m["id"] == "demo")
        assert demo_json["innings_summaries"]["1"] == expected_highlights

        # Even after clearing in-memory cache, DB persistence keeps summary on GET /api/matches.
        events.clear_cached_innings_summaries("demo")
        refreshed_resp = await client.get("/api/matches")
        refreshed_demo = next(m for m in refreshed_resp.json() if m["id"] == "demo")
        assert refreshed_demo["innings_summaries"]["1"] == expected_highlights
    finally:
        ws_manager.disconnect("demo", ws_session)
        events.clear_cached_innings_summaries("demo")


async def test_innings_summary_triggers_on_tenth_wicket(
    client: httpx.AsyncClient,
    test_session_factory: async_sessionmaker[AsyncSession],
    monkeypatch,
) -> None:
    monkeypatch.setenv("DISABLE_AI_COMMENTARY", "1")
    monkeypatch.setattr(db_session, "AsyncSessionLocal", test_session_factory)
    events.clear_cached_innings_summaries("demo")

    monkeypatch.setattr(
        ai_service,
        "generate_innings_summary",
        AsyncMock(return_value=["Highlight 1", "Highlight 2", "Highlight 3"]),
    )

    admin_headers = await _login_admin(client)
    ws_session = ws_manager.register("demo", object())

    try:
        for _ in range(10):
            resp = await client.post(
                "/api/matches/demo/simulate",
                headers=admin_headers,
                json={"is_wicket": True, "wicket_kind": "bowled"},
            )
            assert resp.status_code == 201, resp.text

        pending = [t for t in events._background_tasks if not t.done()]
        if pending:
            await asyncio.gather(*pending)

        all_events = []
        while not ws_session.queue.empty():
            all_events.append(ws_session.queue.get_nowait())

        summaries = [e for e in all_events if e.get("type") == "innings_summary"]
        assert len(summaries) == 1
        assert summaries[0]["innings"] == 1
        assert len(summaries[0]["highlights"]) == 3
    finally:
        ws_manager.disconnect("demo", ws_session)
        events.clear_cached_innings_summaries("demo")
