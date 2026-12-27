"""M4 verification tests for predictions, over locking, scoring, and leaderboard."""

import httpx
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.models.match import Match
from app.services.scoring import calculate_points, runs_to_bucket, score_completed_over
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
    email: str,
    name: str,
) -> tuple[dict[str, str], dict]:
    resp = await client.post(
        "/api/auth/signup",
        json={"email": email, "password": "password123", "name": name},
    )
    assert resp.status_code == 201, resp.text
    data = resp.json()
    return {"Authorization": f"Bearer {data['token']}"}, data["user"]


def test_runs_to_bucket_and_calculate_points() -> None:
    assert runs_to_bucket(0) == "0-5"
    assert runs_to_bucket(5) == "0-5"
    assert runs_to_bucket(6) == "6-10"
    assert runs_to_bucket(10) == "6-10"
    assert runs_to_bucket(11) == "11+"
    assert runs_to_bucket(36) == "11+"

    # Exact matches -> 10
    assert calculate_points("0-5", "0-5") == 10
    assert calculate_points("6-10", "6-10") == 10
    assert calculate_points("11+", "11+") == 10

    # Adjacent buckets -> 3
    assert calculate_points("0-5", "6-10") == 3
    assert calculate_points("6-10", "0-5") == 3
    assert calculate_points("6-10", "11+") == 3
    assert calculate_points("11+", "6-10") == 3

    # Far buckets -> 0
    assert calculate_points("0-5", "11+") == 0
    assert calculate_points("11+", "0-5") == 0


async def test_invalid_bucket_returns_422(client: httpx.AsyncClient) -> None:
    fan_headers, _ = await _signup_fan(client, "badbucket@example.com", "Bad Bucket")
    resp = await client.post(
        "/api/matches/demo/predictions",
        headers=fan_headers,
        json={"innings": 1, "over": 1, "bucket": "0-3"},
    )
    assert resp.status_code == 422


async def test_duplicate_prediction_for_same_over_returns_409(
    client: httpx.AsyncClient,
) -> None:
    fan_headers, _ = await _signup_fan(client, "dup_pred@example.com", "Dup Fan")

    first = await client.post(
        "/api/matches/demo/predictions",
        headers=fan_headers,
        json={"innings": 1, "over": 1, "bucket": "6-10"},
    )
    assert first.status_code == 201, first.text

    second = await client.post(
        "/api/matches/demo/predictions",
        headers=fan_headers,
        json={"innings": 1, "over": 1, "bucket": "11+"},
    )
    assert second.status_code == 409
    assert "already predicted" in second.json()["detail"].lower()


async def test_over_locks_after_first_ball_including_wide(
    client: httpx.AsyncClient,
) -> None:
    admin_headers = await _login_admin(client)
    fan_headers, _ = await _signup_fan(client, "late@example.com", "Late Fan")

    # First delivery of over 1 is a wide (illegal delivery, still starts the over).
    sim = await client.post(
        "/api/matches/demo/simulate",
        headers=admin_headers,
        json={"extra_type": "wide", "extras": 1},
    )
    assert sim.status_code == 201, sim.text
    assert sim.json()["over"] == 1
    assert sim.json()["is_legal"] is False

    locked = await client.post(
        "/api/matches/demo/predictions",
        headers=fan_headers,
        json={"innings": 1, "over": 1, "bucket": "6-10"},
    )
    assert locked.status_code in (400, 409), locked.text
    assert "locked" in locked.json()["detail"].lower()

    # Over 2 has not started yet, so predicting over 2 must still be allowed.
    over_2 = await client.post(
        "/api/matches/demo/predictions",
        headers=fan_headers,
        json={"innings": 1, "over": 2, "bucket": "11+"},
    )
    assert over_2.status_code == 201, over_2.text


async def test_three_fans_scored_after_over_with_wide_and_idempotent_rescore(
    client: httpx.AsyncClient,
    db_session: AsyncSession,
) -> None:
    admin_headers = await _login_admin(client)

    h_low, u_low = await _signup_fan(client, "low@example.com", "Fan Low")
    h_mid, u_mid = await _signup_fan(client, "mid@example.com", "Fan Mid")
    h_high, u_high = await _signup_fan(client, "high@example.com", "Fan High")

    for headers, bucket in ((h_low, "0-5"), (h_mid, "6-10"), (h_high, "11+")):
        resp = await client.post(
            "/api/matches/demo/predictions",
            headers=headers,
            json={"innings": 1, "over": 1, "bucket": bucket},
        )
        assert resp.status_code == 201, resp.text

    # Simulate 6 legal balls + 1 wide totaling 8 runs (bucket "6-10"):
    # wide(1) + 1 + 2 + 0 + 1 + 2 + 1 = 8 runs
    deliveries = [
        {"extra_type": "wide", "extras": 1},
        {"runs_bat": 1},
        {"runs_bat": 2},
        {"runs_bat": 0},
        {"runs_bat": 1},
        {"runs_bat": 2},
        {"runs_bat": 1},
    ]
    for payload in deliveries:
        sim = await client.post(
            "/api/matches/demo/simulate",
            headers=admin_headers,
            json=payload,
        )
        assert sim.status_code == 201, sim.text

    lb_resp = await client.get("/api/matches/demo/leaderboard")
    assert lb_resp.status_code == 200, lb_resp.text
    lb = lb_resp.json()

    assert len(lb) == 3
    assert lb[0] == {"user_id": u_mid["id"], "name": "Fan Mid", "points": 10}
    points_by_user = {row["user_id"]: row["points"] for row in lb}
    assert points_by_user == {
        u_mid["id"]: 10,
        u_low["id"]: 3,
        u_high["id"]: 3,
    }
    assert [row["points"] for row in lb] == [10, 3, 3]

    # Re-running scoring on the same completed over must NOT double-award points.
    lb_after_rescore = await score_completed_over(db_session, "demo", 1, 1)
    assert lb_after_rescore == lb

    lb_resp_2 = await client.get("/api/matches/demo/leaderboard")
    assert lb_resp_2.status_code == 200
    assert lb_resp_2.json() == lb


async def test_my_predictions_ws_leaderboard_and_mid_over_chase_scoring(
    client: httpx.AsyncClient,
    db_session: AsyncSession,
) -> None:
    admin_headers = await _login_admin(client)
    fan_headers, fan_user = await _signup_fan(client, "chase@example.com", "Chase Fan")

    # Configure demo as a 1-over match so innings 1 finishes quickly and innings 2 can chase mid-over.
    demo = await db_session.get(Match, "demo")
    assert demo is not None
    demo.overs_per_innings = 1
    await db_session.commit()

    # Predict innings 1 over 1 -> "0-5" (actual will be 4 runs -> 10 pts)
    p1 = await client.post(
        "/api/matches/demo/predictions",
        headers=fan_headers,
        json={"innings": 1, "over": 1, "bucket": "0-5"},
    )
    assert p1.status_code == 201, p1.text

    # Before over 1 finishes, /predictions/me shows pending (points=None).
    me_before = await client.get("/api/matches/demo/predictions/me", headers=fan_headers)
    assert me_before.status_code == 200
    assert len(me_before.json()) == 1
    assert me_before.json()[0]["points"] is None

    ws_session = ws_manager.register("demo", object())
    try:
        # Complete innings 1 over 1 with 4 runs (bucket "0-5").
        for runs in (1, 1, 1, 1, 0, 0):
            resp = await client.post(
                "/api/matches/demo/simulate",
                headers=admin_headers,
                json={"runs_bat": runs},
            )
            assert resp.status_code == 201, resp.text

        events_inn1 = []
        while not ws_session.queue.empty():
            events_inn1.append(ws_session.queue.get_nowait())
        lb_events_1 = [e for e in events_inn1 if e.get("type") == "leaderboard"]
        assert lb_events_1, "Expected leaderboard WebSocket broadcast after innings 1 over 1"
        assert lb_events_1[-1]["leaderboard"] == [
            {"user_id": fan_user["id"], "name": "Chase Fan", "points": 10}
        ]

        # Predict innings 2 over 1 -> "6-10" (chase ends on ball 1 with a SIX -> 6 runs -> 10 pts)
        p2 = await client.post(
            "/api/matches/demo/predictions",
            headers=fan_headers,
            json={"innings": 2, "over": 1, "bucket": "6-10"},
        )
        assert p2.status_code == 201, p2.text

        # Chase finishes mid-over on ball 1 with 6 runs (target was 5).
        chase_ball = await client.post(
            "/api/matches/demo/simulate",
            headers=admin_headers,
            json={"innings": 2, "over": 1, "ball_in_over": 1, "runs_bat": 6},
        )
        assert chase_ball.status_code == 201, chase_ball.text

        events_inn2 = []
        while not ws_session.queue.empty():
            events_inn2.append(ws_session.queue.get_nowait())
        lb_events_2 = [e for e in events_inn2 if e.get("type") == "leaderboard"]
        assert lb_events_2, "Expected leaderboard broadcast when mid-over chase completes"
        assert lb_events_2[-1]["leaderboard"] == [
            {"user_id": fan_user["id"], "name": "Chase Fan", "points": 20}
        ]

        me_after = await client.get("/api/matches/demo/predictions/me", headers=fan_headers)
        assert me_after.status_code == 200
        assert [(p["innings"], p["over"], p["points"]) for p in me_after.json()] == [
            (2, 1, 10),
            (1, 1, 10),
        ]

        lb_final = await client.get("/api/matches/demo/leaderboard")
        assert lb_final.status_code == 200
        assert lb_final.json() == [
            {"user_id": fan_user["id"], "name": "Chase Fan", "points": 20}
        ]
    finally:
        ws_manager.disconnect("demo", ws_session)
