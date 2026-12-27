"""Deployment hardening tests for DB URL normalization and SPA static hosting."""

from pathlib import Path

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.db.session import normalize_database_url
from app.main import _mount_spa


def test_normalize_database_url_postgres_and_neon_ssl() -> None:
    url, args = normalize_database_url(
        "postgres://user:pass@ep-cool.neon.tech/neondb?sslmode=require&channel_binding=require"
    )
    assert url == "postgresql+asyncpg://user:pass@ep-cool.neon.tech/neondb"
    assert args == {"ssl": True}

    url2, args2 = normalize_database_url(
        "postgresql://user:pass@db.example.com:5432/krikbuzz?ssl=require"
    )
    assert url2 == "postgresql+asyncpg://user:pass@db.example.com:5432/krikbuzz"
    assert args2 == {"ssl": True}

    url3, args3 = normalize_database_url("sqlite+aiosqlite:///:memory:")
    assert url3 == "sqlite+aiosqlite:///:memory:"
    assert args3 == {}


def test_spa_static_mounting_serves_pwa_and_fallbacks(tmp_path: Path, monkeypatch) -> None:
    static_dir = tmp_path / "static"
    assets_dir = static_dir / "assets"
    assets_dir.mkdir(parents=True)
    (static_dir / "index.html").write_text("<html><body>Krikbuzz SPA</body></html>", encoding="utf-8")
    (static_dir / "manifest.webmanifest").write_text('{"name":"Krikbuzz Live"}', encoding="utf-8")
    (static_dir / "sw.js").write_text("self.addEventListener('fetch', () => {});", encoding="utf-8")
    (assets_dir / "app.js").write_text("console.log('ok');", encoding="utf-8")

    monkeypatch.setattr("app.main._find_static_dir", lambda: static_dir.resolve())

    test_app = FastAPI()

    @test_app.get("/api/health")
    async def health() -> dict[str, str]:
        return {"status": "ok"}

    _mount_spa(test_app)

    client = TestClient(test_app)
    assert client.get("/api/health").json() == {"status": "ok"}
    assert client.get("/api/does-not-exist").status_code == 404
    assert "Krikbuzz SPA" in client.get("/").text
    assert "Krikbuzz SPA" in client.get("/match/demo").text
    assert client.get("/assets/app.js").status_code == 200
    assert client.get("/manifest.webmanifest").headers["content-type"].startswith(
        "application/manifest+json"
    )
    sw_resp = client.get("/sw.js")
    assert sw_resp.status_code == 200
    assert sw_resp.headers.get("service-worker-allowed") == "/"
