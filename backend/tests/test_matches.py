"""Unit tests for match listing, ball replay, and admin simulation routes."""

import httpx

from app.core.config import settings
from app.db.seed import DEMO_MATCH_ID
from app.main import _is_simulator_disabled


async def _login_admin(client: httpx.AsyncClient) -> dict[str, str]:
    response = await client.post(
        "/api/auth/login",
        json={"email": settings.admin_email, "password": settings.admin_password},
    )
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['token']}"}


async def _signup_fan(client: httpx.AsyncClient, email: str = "viewer@example.com") -> dict[str, str]:
    response = await client.post(
        "/api/auth/signup",
        json={"email": email, "password": "password123", "name": "Viewer"},
    )
    assert response.status_code == 201, response.text
    return {"Authorization": f"Bearer {response.json()['token']}"}


async def test_list_matches_includes_live_scorecard(client: httpx.AsyncClient) -> None:
    admin_headers = await _login_admin(client)

    sim_1 = await client.post(
        f"/api/matches/{DEMO_MATCH_ID}/simulate",
        headers=admin_headers,
        json={"runs_bat": 4},
    )
    assert sim_1.status_code == 201, sim_1.text

    sim_2 = await client.post(
        f"/api/matches/{DEMO_MATCH_ID}/simulate",
        headers=admin_headers,
        json={"extra_type": "wide", "extras": 1},
    )
    assert sim_2.status_code == 201, sim_2.text

    response = await client.get("/api/matches")
    assert response.status_code == 200, response.text
    matches = response.json()
    assert [m["id"] for m in matches] == [
        "demo",
        "eng-aus-live",
        "ind-sl-2nd-t20i-2026",
        "aus-eng-5th-t20i-2026",
    ]
    demo = matches[0]
    assert demo["id"] == DEMO_MATCH_ID
    assert demo["team_a_code"] == "IND"
    assert demo["team_b_code"] == "AUS"
    assert demo["status"] == "live"
    assert demo["scorecard"]["runs"] == 5
    assert demo["scorecard"]["legal_balls"] == 1
    assert demo["scorecard"]["overs"] == "0.1"
    assert demo["scorecard"]["current_over"] == 1

    # Completed verified Dec 2026 matches return final_scorecard directly & reject predictions (400).
    ind_sl = matches[2]
    assert ind_sl["status"] == "completed"
    assert ind_sl["match_date"] == "24 Dec 2026"
    assert ind_sl["result_summary"] == "India won by 30 runs"
    assert ind_sl["scorecard"]["innings_1"]["runs"] == 191
    assert ind_sl["scorecard"]["innings_2"]["runs"] == 161
    assert ind_sl["final_scorecard"]["player_of_the_match"] == "Ishan Kishan"

    pred_closed = await client.post(
        "/api/matches/ind-sl-2nd-t20i-2026/predictions",
        headers=admin_headers,
        json={"innings": 2, "over": 4, "bucket": "6-10"},
    )
    assert pred_closed.status_code == 400

    # Ask endpoint on completed match passes final_scorecard instead of empty-balls error.
    from unittest.mock import AsyncMock
    from app.services import ai_service

    ask_mock = AsyncMock(return_value="Ishan Kishan scored 82 off 54 balls.")
    orig_ask = ai_service.answer_match_question
    ai_service.answer_match_question = ask_mock
    try:
        ask_resp = await client.post(
            "/api/matches/ind-sl-2nd-t20i-2026/ask",
            json={"question": "Who scored the most runs for India?"},
        )
        assert ask_resp.status_code == 200
        assert "Ishan Kishan" in ask_resp.json()["answer"]
        passed_snap = ask_mock.call_args.args[1]
        assert passed_snap["final_scorecard"]["innings_1"]["top_batters"][0]["runs"] == 82
    finally:
        ai_service.answer_match_question = orig_ask


async def test_get_balls_since_returns_strictly_after_seq_ordered(
    client: httpx.AsyncClient,
) -> None:
    admin_headers = await _login_admin(client)

    for runs in (1, 4, 6):
        res = await client.post(
            f"/api/matches/{DEMO_MATCH_ID}/simulate",
            headers=admin_headers,
            json={"runs_bat": runs},
        )
        assert res.status_code == 201

    all_res = await client.get(f"/api/matches/{DEMO_MATCH_ID}/balls?since=0")
    assert all_res.status_code == 200
    all_balls = all_res.json()["balls"]
    assert [b["seq"] for b in all_balls] == [1, 2, 3]

    since_res = await client.get(f"/api/matches/{DEMO_MATCH_ID}/balls?since=1")
    assert since_res.status_code == 200
    since_balls = since_res.json()["balls"]
    assert [b["seq"] for b in since_balls] == [2, 3]
    assert [b["runs_bat"] for b in since_balls] == [4, 6]

    latest_res = await client.get(f"/api/matches/{DEMO_MATCH_ID}/balls?since=3")
    assert latest_res.status_code == 200
    assert latest_res.json() == {"balls": []}

    missing = await client.get("/api/matches/missing/balls?since=0")
    assert missing.status_code == 404


async def test_simulate_requires_admin_and_supports_random_delivery(
    client: httpx.AsyncClient,
) -> None:
    fan_headers = await _signup_fan(client)
    admin_headers = await _login_admin(client)

    # Unauthenticated -> 401
    unauth = await client.post(f"/api/matches/{DEMO_MATCH_ID}/simulate")
    assert unauth.status_code == 401

    # Fan -> 403
    forbidden = await client.post(
        f"/api/matches/{DEMO_MATCH_ID}/simulate",
        headers=fan_headers,
    )
    assert forbidden.status_code == 403

    # Admin with no body -> 201 realistic random ball with seq=1
    created = await client.post(
        f"/api/matches/{DEMO_MATCH_ID}/simulate",
        headers=admin_headers,
    )
    assert created.status_code == 201
    ball = created.json()
    assert ball["match_id"] == DEMO_MATCH_ID
    assert ball["seq"] == 1
    assert ball["batter"]
    assert ball["bowler"]

    # Unknown match -> 404
    missing = await client.post("/api/matches/unknown/simulate", headers=admin_headers)
    assert missing.status_code == 404


def test_disable_simulator_env_flag(monkeypatch) -> None:
    monkeypatch.delenv("DISABLE_SIMULATOR", raising=False)
    assert _is_simulator_disabled() is False

    for value in ("1", "true", "TRUE", "yes", " 1 "):
        monkeypatch.setenv("DISABLE_SIMULATOR", value)
        assert _is_simulator_disabled() is True

    monkeypatch.setenv("DISABLE_SIMULATOR", "0")
    assert _is_simulator_disabled() is False
