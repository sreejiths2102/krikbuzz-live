"""Async SQLAlchemy engine and session management."""

from collections.abc import AsyncGenerator

from sqlalchemy import inspect, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.config import settings
from app.db.base import Base

engine = create_async_engine(
    settings.database_url,
    pool_pre_ping=True,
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
