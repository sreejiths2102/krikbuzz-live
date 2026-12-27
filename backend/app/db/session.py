"""Async SQLAlchemy engine and session management."""

from collections.abc import AsyncGenerator
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from sqlalchemy import inspect, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.config import settings
from app.db.base import Base

_SSL_REQUIRED_VALUES = frozenset({"require", "verify-ca", "verify-full", "true", "1"})


def normalize_database_url(raw_url: str) -> tuple[str, dict[str, Any]]:
    """Normalize Postgres URLs for asyncpg and map Neon SSL query params cleanly."""
    url = (raw_url or "").strip()
    connect_args: dict[str, Any] = {}

    if url.startswith("postgres://"):
        url = f"postgresql+asyncpg://{url[len('postgres://'):]}"
    elif url.startswith("postgresql://"):
        url = f"postgresql+asyncpg://{url[len('postgresql://'):]}"

    if not url.startswith("postgresql+asyncpg://"):
        return url, connect_args

    parts = urlsplit(url)
    query_items = parse_qsl(parts.query, keep_blank_values=True)
    cleaned_items: list[tuple[str, str]] = []
    require_ssl = False

    for key, value in query_items:
        lower_key = key.lower()
        lower_val = value.strip().lower()
        if lower_key in {"sslmode", "ssl"}:
            if lower_val in _SSL_REQUIRED_VALUES:
                require_ssl = True
            elif lower_val in {"disable", "false", "0"}:
                connect_args["ssl"] = False
            continue
        if lower_key == "channel_binding":
            # asyncpg does not accept libpq's channel_binding kwarg in query strings.
            continue
        cleaned_items.append((key, value))

    if require_ssl:
        connect_args["ssl"] = True

    normalized = urlunsplit(
        (parts.scheme, parts.netloc, parts.path, urlencode(cleaned_items), parts.fragment)
    )
    return normalized, connect_args


_DATABASE_URL, _CONNECT_ARGS = normalize_database_url(settings.database_url)

engine = create_async_engine(
    _DATABASE_URL,
    connect_args=_CONNECT_ARGS,
    pool_pre_ping=True,
    pool_recycle=300,
)

AsyncSessionLocal = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    expire_on_commit=False,
)

_MATCH_COLUMN_MIGRATIONS: tuple[tuple[str, str], ...] = (
    ("team_a_code", "VARCHAR(8) NOT NULL DEFAULT ''"),
    ("team_b_code", "VARCHAR(8) NOT NULL DEFAULT ''"),
    ("series_name", "VARCHAR(200) NOT NULL DEFAULT ''"),
    ("venue", "VARCHAR(200) NOT NULL DEFAULT ''"),
    ("match_date", "VARCHAR(40)"),
    ("result_summary", "VARCHAR(200)"),
    ("final_scorecard", "JSON"),
    ("innings_summaries", "JSON"),
)


def _ensure_match_columns(sync_conn) -> None:  # type: ignore[no-untyped-def]
    """Safely add newly introduced Match metadata columns on existing databases."""
    inspector = inspect(sync_conn)
    if "matches" not in inspector.get_table_names():
        return
    existing = {col["name"] for col in inspector.get_columns("matches")}
    for col_name, col_def in _MATCH_COLUMN_MIGRATIONS:
        if col_name not in existing:
            sync_conn.execute(text(f"ALTER TABLE matches ADD COLUMN {col_name} {col_def}"))


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    """FastAPI dependency yielding an async database session."""
    async with AsyncSessionLocal() as session:
        yield session


async def init_db() -> None:
    """Create database tables if they do not exist and apply additive Match columns."""
    # Ensure all models are imported before metadata.create_all.
    import app.models  # noqa: F401

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
        await conn.run_sync(_ensure_match_columns)
