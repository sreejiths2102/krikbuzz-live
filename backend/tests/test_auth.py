"""Unit tests for M1 authentication, JWT validation, and role enforcement."""

from datetime import timedelta

import httpx
import jwt

from app.core.config import settings
from app.core.security import create_access_token


async def _signup_fan(
    client: httpx.AsyncClient,
    email: str = "fan@example.com",
    password: str = "secret123",
    name: str = "Cricket Fan",
) -> dict:
    response = await client.post(
        "/api/auth/signup",
        json={"email": email, "password": password, "name": name},
    )
    assert response.status_code == 201, response.text
    return response.json()


async def test_signup_creates_fan_and_ignores_supplied_role(client: httpx.AsyncClient) -> None:
    response = await client.post(
        "/api/auth/signup",
        json={
            "email": "  NewFan@Example.COM ",
            "password": "password123",
            "name": "  Asha  ",
            "role": "admin",
        },
    )
    assert response.status_code == 201
    data = response.json()
    assert isinstance(data["token"], str) and data["token"]
    assert data["user"]["email"] == "newfan@example.com"
    assert data["user"]["name"] == "Asha"
    assert data["user"]["role"] == "fan"
    assert "password_hash" not in data["user"]
    assert "password" not in data["user"]


async def test_signup_duplicate_email_returns_409(client: httpx.AsyncClient) -> None:
    await _signup_fan(client, email="dup@example.com")
    duplicate = await client.post(
        "/api/auth/signup",
        json={"email": "DUP@example.com", "password": "password123", "name": "Other"},
    )
    assert duplicate.status_code == 409


async def test_signup_short_password_returns_422(client: httpx.AsyncClient) -> None:
    response = await client.post(
        "/api/auth/signup",
        json={"email": "short@example.com", "password": "123", "name": "Short"},
    )
    assert response.status_code == 422


async def test_login_succeeds_for_fan_and_seeded_admin(client: httpx.AsyncClient) -> None:
    await _signup_fan(client, email="ravi@example.com", password="mypassword")

    fan_login = await client.post(
        "/api/auth/login",
        json={"email": "RAVI@example.com", "password": "mypassword"},
    )
    assert fan_login.status_code == 200
    fan_data = fan_login.json()
    assert fan_data["user"]["role"] == "fan"
    assert fan_data["token"]

    admin_login = await client.post(
        "/api/auth/login",
        json={"email": settings.admin_email, "password": settings.admin_password},
    )
    assert admin_login.status_code == 200
    admin_data = admin_login.json()
    assert admin_data["user"]["role"] == "admin"
    assert admin_data["token"]


async def test_login_invalid_credentials_returns_401(client: httpx.AsyncClient) -> None:
    await _signup_fan(client, email="real@example.com", password="correctpassword")

    wrong_pw = await client.post(
        "/api/auth/login",
        json={"email": "real@example.com", "password": "wrongpassword"},
    )
    assert wrong_pw.status_code == 401

    unknown_user = await client.post(
        "/api/auth/login",
        json={"email": "ghost@example.com", "password": "correctpassword"},
    )
    assert unknown_user.status_code == 401


async def test_me_and_invalid_tokens_return_401(client: httpx.AsyncClient) -> None:
    data = await _signup_fan(client)
    valid_token = data["token"]
    user_id = data["user"]["id"]

    # Valid token succeeds.
    ok = await client.get("/api/auth/me", headers={"Authorization": f"Bearer {valid_token}"})
    assert ok.status_code == 200
    assert ok.json()["id"] == user_id

    # Missing header.
    assert (await client.get("/api/auth/me")).status_code == 401

    # Wrong auth scheme.
    assert (
        await client.get("/api/auth/me", headers={"Authorization": f"Basic {valid_token}"})
    ).status_code == 401

    # Malformed token.
    assert (
        await client.get("/api/auth/me", headers={"Authorization": "Bearer not-a-jwt"})
    ).status_code == 401

    # Signed with a different secret.
    wrong_secret_token = jwt.encode(
        {"sub": user_id, "role": "fan"},
        "completely-different-secret",
        algorithm=settings.jwt_algorithm,
    )
    assert (
        await client.get("/api/auth/me", headers={"Authorization": f"Bearer {wrong_secret_token}"})
    ).status_code == 401

    # Expired token.
    expired_token = create_access_token(
        subject=user_id,
        role="fan",
        expires_delta=timedelta(seconds=-10),
    )
    assert (
        await client.get("/api/auth/me", headers={"Authorization": f"Bearer {expired_token}"})
    ).status_code == 401

    # Valid signature for a non-existent user.
    ghost_token = create_access_token(subject="does-not-exist", role="fan")
    assert (
        await client.get("/api/auth/me", headers={"Authorization": f"Bearer {ghost_token}"})
    ).status_code == 401


async def test_role_enforcement_fan_gets_403_on_admin_route(client: httpx.AsyncClient) -> None:
    fan_data = await _signup_fan(client, email="regular@example.com")
    fan_headers = {"Authorization": f"Bearer {fan_data['token']}"}

    admin_login = await client.post(
        "/api/auth/login",
        json={"email": settings.admin_email, "password": settings.admin_password},
    )
    assert admin_login.status_code == 200
    admin_headers = {"Authorization": f"Bearer {admin_login.json()['token']}"}

    # Unauthenticated request gets 401.
    assert (await client.get("/api/_test/admin-only")).status_code == 401

    # Fan gets 403 on admin route, 200 on fan-or-admin route.
    assert (await client.get("/api/_test/admin-only", headers=fan_headers)).status_code == 403
    assert (await client.get("/api/_test/fan-or-admin", headers=fan_headers)).status_code == 200

    # Admin gets 200 on both.
    admin_resp = await client.get("/api/_test/admin-only", headers=admin_headers)
    assert admin_resp.status_code == 200
    assert admin_resp.json()["role"] == "admin"
    assert (await client.get("/api/_test/fan-or-admin", headers=admin_headers)).status_code == 200
