"""M2 verification tests for cricket scoring engine, matches, replay, and simulation."""

import httpx

from app.core.config import settings
from app.services.cricket_engine import compute_scorecard


async def _login_admin(client: httpx.AsyncClient) -> dict[str, str]:
    response = await client.post(
        "/api/auth/login",
        json={"email": settings.admin_email, "password": settings.admin_password},
    )
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['token']}"}


async def _signup_fan(client: httpx.AsyncClient, email: str = "m2fan@example.com") -> dict[str, str]:
    response = await client.post(
        "/api/auth/signup",
        json={"email": email, "password": "password123", "name": "M2 Fan"},
    )
    assert response.status_code == 201, response.text
    return {"Authorization": f"Bearer {response.json()['token']}"}


def test_compute_scorecard_excludes_wides_and_noballs_from_overs() -> None:
    balls = [
        {"seq": 1, "innings": 1, "batter": "Rohit", "bowler": "Starc", "runs_bat": 1, "extras": 0, "extra_type": None, "is_legal": True},
        {"seq": 2, "innings": 1, "batter": "Gill", "bowler": "Starc", "runs_bat": 0, "extras": 1, "extra_type": "wide", "is_legal": False},
        {"seq": 3, "innings": 1, "batter": "Gill", "bowler": "Starc", "runs_bat": 4, "extras": 0, "extra_type": None, "is_legal": True},
        {"seq": 4, "innings": 1, "batter": "Gill", "bowler": "Starc", "runs_bat": 0, "extras": 1, "extra_type": "wide", "is_legal": True},
        {"seq": 5, "innings": 1, "batter": "Gill", "bowler": "Starc", "runs_bat": 2, "extras": 1, "extra_type": "noball", "is_legal": False},
        {"seq": 6, "innings": 1, "batter": "Gill", "bowler": "Starc", "runs_bat": 0, "extras": 0, "extra_type": None, "is_legal": True},
        {"seq": 7, "innings": 1, "batter": "Gill", "bowler": "Starc", "runs_bat": 1, "extras": 0, "extra_type": None, "is_legal": True},
        {"seq": 8, "innings": 1, "batter": "Rohit", "bowler": "Starc", "runs_bat": 0, "extras": 0, "extra_type": None, "is_legal": True},
        {"seq": 9, "innings": 1, "batter": "Rohit", "bowler": "Starc", "runs_bat": 2, "extras": 0, "extra_type": None, "is_legal": True},
    ]

    scorecard = compute_scorecard(balls)

    # Bat runs: 1 + 4 + 2 + 1 + 2 = 10; Extras: 1 (wide) + 1 (wide) + 1 (noball) = 3; Total = 13
    assert scorecard["legal_balls"] == 6
    assert scorecard["overs"] == "1.0"
    assert scorecard["overs"] != "1.3"
    assert scorecard["current_over"] == 2
    assert scorecard["runs"] == 13
    assert scorecard["run_rate"] == 13.0
    assert scorecard["batters"]["Gill"]["balls_faced"] == 3
    assert scorecard["batters"]["Rohit"]["balls_faced"] == 3
    assert scorecard["bowlers"]["Starc"]["legal_balls"] == 6
    assert scorecard["bowlers"]["Starc"]["runs_conceded"] == 13


async def test_get_matches_returns_seeded_demo_match(client: httpx.AsyncClient) -> None:
    response = await client.get("/api/matches")
    assert response.status_code == 200, response.text
    matches = response.json()
    demo_matches = [m for m in matches if m["id"] == "demo"]
    assert len(demo_matches) == 1
    assert demo_matches[0]["is_demo"] is True
    assert demo_matches[0]["scorecard"]["overs"] == "0.0"


async def test_simulate_enforces_roles_and_increments_seq_by_one(
    client: httpx.AsyncClient,
) -> None:
    fan_headers = await _signup_fan(client)
    admin_headers = await _login_admin(client)

    fan_resp = await client.post("/api/matches/demo/simulate", headers=fan_headers)
    assert fan_resp.status_code == 403

    seqs: list[int] = []
    for _ in range(3):
        admin_resp = await client.post("/api/matches/demo/simulate", headers=admin_headers)
        assert admin_resp.status_code in (200, 201), admin_resp.text
        seqs.append(admin_resp.json()["seq"])

    assert seqs == [1, 2, 3]


async def test_get_balls_since_two_returns_only_seq_gt_two_ascending(
    client: httpx.AsyncClient,
) -> None:
    admin_headers = await _login_admin(client)

    created_seqs: list[int] = []
    for runs in (0, 1, 2, 4, 6):
        resp = await client.post(
            "/api/matches/demo/simulate",
            headers=admin_headers,
            json={"runs_bat": runs},
        )
        assert resp.status_code in (200, 201), resp.text
        created_seqs.append(resp.json()["seq"])

    assert created_seqs == [1, 2, 3, 4, 5]

    replay_resp = await client.get("/api/matches/demo/balls?since=2")
    assert replay_resp.status_code == 200, replay_resp.text
    balls = replay_resp.json()["balls"]
    seqs = [b["seq"] for b in balls]

    assert seqs == [3, 4, 5]
    assert all(seq > 2 for seq in seqs)
    assert seqs == sorted(seqs)
