"""Application entrypoint for Krikbuzz Live backend."""

import logging
import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes.auth import router as auth_router
from app.api.routes.health import router as health_router
from app.core.config import DEFAULT_DEV_JWT_SECRET, settings
from app.db.session import AsyncSessionLocal, engine, init_db
from app.models.ball import Ball
from app.routers.ask import router as ask_router
from app.routers.chat import router as chat_router
from app.routers.matches import router as matches_router
from app.routers.predictions import router as predictions_router
from app.routers.ws import router as ws_router
from app.seed import DEMO_MATCH_ID, ENG_AUS_MATCH_ID, seed_db
from app.services.events import on_ball_persisted
from app.services.pubsub import MatchEventBus
from app.services.simulator import MatchSimulator
from app.services.ws_manager import ws_manager

logger = logging.getLogger(__name__)


def _is_simulator_disabled() -> bool:
    return os.getenv("DISABLE_SIMULATOR", "").strip().lower() in {"1", "true", "yes"}


def _get_redis_url() -> str | None:
    env_url = os.getenv("REDIS_URL")
    if env_url is not None:
        return env_url.strip() or None
    return (settings.redis_url or "").strip() or None


async def _handle_demo_ball(ball: Ball) -> None:
    """Run post-persistence hook with AI commentary enabled for `demo`."""
    async with AsyncSessionLocal() as session:
        await on_ball_persisted(session, ball, use_ai_commentary=True)


async def _handle_eng_aus_ball(ball: Ball) -> None:
    """Run post-persistence hook with fast deterministic commentary for `eng-aus-live`."""
    async with AsyncSessionLocal() as session:
        await on_ball_persisted(session, ball, use_ai_commentary=False)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    if settings.jwt_secret == DEFAULT_DEV_JWT_SECRET:
        logger.warning(
            "Using default development JWT_SECRET; set JWT_SECRET in the environment for production."
        )

    await init_db()
    async with AsyncSessionLocal() as session:
        await seed_db(session)

    event_bus = MatchEventBus(
        redis_url=_get_redis_url(),
        on_message=ws_manager.dispatch_local,
    )
    await event_bus.start()
    ws_manager.set_event_bus(event_bus)
    app.state.event_bus = event_bus

    demo_simulator = MatchSimulator(
        match_id=DEMO_MATCH_ID,
        interval_seconds=2.8,
        session_factory=AsyncSessionLocal,
        on_ball_saved=_handle_demo_ball,
    )
    eng_aus_simulator = MatchSimulator(
        match_id=ENG_AUS_MATCH_ID,
        variable_pacing=True,
        min_interval_seconds=12.0,
        max_interval_seconds=20.0,
        break_extra_min_seconds=8.0,
        break_extra_max_seconds=12.0,
        session_factory=AsyncSessionLocal,
        on_ball_saved=_handle_eng_aus_ball,
    )
    app.state.simulator = demo_simulator
    app.state.simulators = [demo_simulator, eng_aus_simulator]

    if _is_simulator_disabled():
        logger.info("MatchSimulator auto-loops disabled via DISABLE_SIMULATOR.")
    else:
        demo_simulator.start()
        eng_aus_simulator.start()

    try:
        yield
    finally:
        await demo_simulator.stop()
        await eng_aus_simulator.stop()
        ws_manager.set_event_bus(None)
        await event_bus.stop()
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
app.include_router(predictions_router, prefix="/api")
app.include_router(chat_router, prefix="/api")
app.include_router(ask_router, prefix="/api")
app.include_router(ws_router)
