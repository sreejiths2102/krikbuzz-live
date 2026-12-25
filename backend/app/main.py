"""Application entrypoint for Krikbuzz Live backend."""

import logging
import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import select

from app.api.routes.auth import router as auth_router
from app.api.routes.health import router as health_router
from app.core.config import DEFAULT_DEV_JWT_SECRET, settings
from app.db.seed import DEMO_MATCH_ID, seed_db
from app.db.session import AsyncSessionLocal, engine, init_db
from app.models.ball import Ball
from app.routers.matches import router as matches_router
from app.routers.ws import router as ws_router, serialize_ball
from app.services.cricket_engine import compute_scorecard
from app.services.simulator import MatchSimulator
from app.services.ws_manager import ws_manager

logger = logging.getLogger(__name__)


def _is_simulator_disabled() -> bool:
    return os.getenv("DISABLE_SIMULATOR", "").strip().lower() in {"1", "true", "yes"}


async def _broadcast_saved_ball(ball: Ball) -> None:
    """Serialize a newly persisted ball with its live scorecard and broadcast it."""
    payload = serialize_ball(ball)
    async with AsyncSessionLocal() as session:
        result = await session.execute(
            select(Ball)
            .where(Ball.match_id == ball.match_id)
            .order_by(Ball.seq.asc())
        )
        payload["scorecard"] = compute_scorecard(list(result.scalars().all()))
    await ws_manager.broadcast_ball(ball.match_id, payload)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    if settings.jwt_secret == DEFAULT_DEV_JWT_SECRET:
        logger.warning(
            "Using default development JWT_SECRET; set JWT_SECRET in the environment for production."
        )

    await init_db()
    async with AsyncSessionLocal() as session:
        await seed_db(session)

    simulator = MatchSimulator(
        match_id=DEMO_MATCH_ID,
        interval_seconds=2.5,
        session_factory=AsyncSessionLocal,
        on_ball_saved=_broadcast_saved_ball,
    )
    app.state.simulator = simulator

    if _is_simulator_disabled():
        logger.info("MatchSimulator auto-loop disabled via DISABLE_SIMULATOR.")
    else:
        simulator.start()

    try:
        yield
    finally:
        await simulator.stop()
        await engine.dispose()


app = FastAPI(title="Krikbuzz Live API", version="0.1.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(health_router, prefix="/api")
app.include_router(auth_router, prefix="/api")
app.include_router(matches_router, prefix="/api")
app.include_router(ws_router)
