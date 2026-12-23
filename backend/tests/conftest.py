"""Shared pytest fixtures using an isolated async in-memory database."""

from collections.abc import AsyncIterator

import httpx
import pytest_asyncio
from fastapi import Depends, FastAPI
from sqlalchemy import event
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

from app.api.deps import require_admin, require_fan
from app.db.base import Base
from app.db.seed import seed_db
from app.db.session import get_db
from app.main import app as main_app
from app.models.user import User


@pytest_asyncio.fixture
async def test_session_factory() -> AsyncIterator[async_sessionmaker[AsyncSession]]:
    import app.models  # noqa: F401

    engine = create_async_engine(
        "sqlite+aiosqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    @event.listens_for(engine.sync_engine, "connect")
    def _enable_sqlite_fks(dbapi_connection, _connection_record) -> None:  # type: ignore[no-untyped-def]
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    session_factory = async_sessionmaker(
        bind=engine,
        class_=AsyncSession,
        expire_on_commit=False,
    )

    async with session_factory() as session:
        await seed_db(session)

    try:
        yield session_factory
    finally:
        await engine.dispose()


@pytest_asyncio.fixture
async def db_session(
    test_session_factory: async_sessionmaker[AsyncSession],
) -> AsyncIterator[AsyncSession]:
    async with test_session_factory() as session:
        yield session


@pytest_asyncio.fixture
async def test_app(
    test_session_factory: async_sessionmaker[AsyncSession],
) -> AsyncIterator[FastAPI]:
    async def _override_get_db() -> AsyncIterator[AsyncSession]:
        async with test_session_factory() as session:
            yield session

    # Mount minimal role-gated routes on the app for testing reusable dependencies.
    test_only_routes_tag = "__m1_test_role_routes__"
    existing_paths = {getattr(route, "path", None) for route in main_app.routes}

    if "/api/_test/admin-only" not in existing_paths:

        @main_app.get("/api/_test/admin-only", tags=[test_only_routes_tag])
        async def _admin_only(admin: User = Depends(require_admin)) -> dict[str, str]:
            return {"role": admin.role, "email": admin.email}

    if "/api/_test/fan-or-admin" not in existing_paths:

        @main_app.get("/api/_test/fan-or-admin", tags=[test_only_routes_tag])
        async def _fan_or_admin(user: User = Depends(require_fan)) -> dict[str, str]:
            return {"role": user.role, "email": user.email}

    main_app.dependency_overrides[get_db] = _override_get_db
    try:
        yield main_app
    finally:
        main_app.dependency_overrides.clear()


@pytest_asyncio.fixture
async def client(test_app: FastAPI) -> AsyncIterator[httpx.AsyncClient]:
    transport = httpx.ASGITransport(app=test_app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as async_client:
        yield async_client
