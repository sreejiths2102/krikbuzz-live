"""Match listing, ball feed replay, and admin simulation endpoints."""

from datetime import datetime
from typing import Any

from fastapi import APIRouter, Body, Depends, HTTPException, Query, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import require_admin
from app.db.session import get_db
from app.models.ball import Ball
from app.models.match import Match
from app.models.user import User
from app.routers.ws import serialize_ball
from app.services.cricket_engine import compute_scorecard
from app.services.events import get_cached_innings_summaries, on_ball_persisted
from app.services.simulator import create_next_ball

router = APIRouter(prefix="/matches", tags=["matches"])


class BallOut(BaseModel):
    type: str = "ball"
    id: int
    match_id: str
    seq: int
    innings: int
    over: int
    ball_in_over: int
    batter: str
    bowler: str
    runs_bat: int
    extras: int
    extra_type: str | None = None
    is_legal: bool
    is_wicket: bool
    wicket_kind: str | None = None
    commentary: str | None = None
    created_at: str | None = None


class BallsResponse(BaseModel):
    balls: list[BallOut]


class MatchOut(BaseModel):
    id: str
    title: str
    team_a: str
    team_b: str
    team_a_code: str = ""
    team_b_code: str = ""
    series_name: str = ""
    venue: str = ""
    match_date: str | None = None
    result_summary: str | None = None
    final_scorecard: dict[str, Any] | None = None
    overs_per_innings: int
    status: str
    current_innings: int
    is_demo: bool
    created_at: datetime
    scorecard: dict[str, Any]
    innings_summaries: dict[str, list[str]] = Field(default_factory=dict)


class SimulateBallRequest(BaseModel):
    model_config = ConfigDict(extra="ignore")

    innings: int | None = None
    over: int | None = None
    ball_in_over: int | None = None
    batter: str | None = None
    bowler: str | None = None
    runs_bat: int | None = None
    extras: int | None = None
    extra_type: str | None = None
    is_legal: bool | None = None
    is_wicket: bool | None = None
    wicket_kind: str | None = None
    commentary: str | None = None


def _match_sort_key(match: Match) -> tuple[int, datetime, str]:
    """Order matches: demo live #1, other live #2, upcoming #3, completed last."""
    if match.id == "demo":
        priority = 0
    elif match.status == "live":
        priority = 1
    elif match.status == "upcoming":
        priority = 2
    else:
        priority = 3
    return (priority, match.created_at, match.id)


@router.get("", response_model=list[MatchOut])
async def list_matches(db: AsyncSession = Depends(get_db)) -> list[MatchOut]:
    """Return all matches sorted live-first ('demo' always #1) with computed scorecards."""
    matches_result = await db.execute(select(Match))
    matches = sorted(matches_result.scalars().all(), key=_match_sort_key)
    if not matches:
        return []

    match_ids = [match.id for match in matches]
    balls_result = await db.execute(
        select(Ball)
        .where(Ball.match_id.in_(match_ids))
        .order_by(Ball.match_id.asc(), Ball.seq.asc())
    )

    balls_by_match: dict[str, list[Ball]] = {match_id: [] for match_id in match_ids}
    for ball in balls_result.scalars().all():
        balls_by_match[ball.match_id].append(ball)

    return [
        MatchOut(
            id=match.id,
            title=match.title,
            team_a=match.team_a,
            team_b=match.team_b,
            team_a_code=match.team_a_code or "",
            team_b_code=match.team_b_code or "",
            series_name=match.series_name or "",
            venue=match.venue or "",
            match_date=match.match_date,
            result_summary=match.result_summary,
            final_scorecard=match.final_scorecard,
            overs_per_innings=match.overs_per_innings,
            status=match.status,
            current_innings=match.current_innings,
            is_demo=match.is_demo,
            created_at=match.created_at,
            scorecard=(
                match.final_scorecard
                if match.status == "completed" and match.final_scorecard
                else compute_scorecard(balls_by_match[match.id])
            ),
            innings_summaries=(
                dict(match.innings_summaries)
                if match.innings_summaries
                else get_cached_innings_summaries(match.id)
            ),
        )
        for match in matches
    ]


@router.get("/{match_id}/balls", response_model=BallsResponse)
async def get_match_balls(
    match_id: str,
    since: int = Query(default=0, ge=0, description="Return balls with seq strictly greater than since"),
    db: AsyncSession = Depends(get_db),
) -> BallsResponse:
    """Return all deliveries for a match strictly after sequence number `since`."""
    match = await db.get(Match, match_id)
    if match is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Match '{match_id}' not found",
        )

    result = await db.execute(
        select(Ball)
        .where(Ball.match_id == match_id, Ball.seq > since)
        .order_by(Ball.seq.asc())
    )
    balls = [BallOut.model_validate(serialize_ball(ball)) for ball in result.scalars().all()]
    return BallsResponse(balls=balls)


@router.post(
    "/{match_id}/simulate",
    response_model=BallOut,
    status_code=status.HTTP_201_CREATED,
)
async def simulate_ball(
    match_id: str,
    payload: SimulateBallRequest | None = Body(default=None),
    _admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> BallOut:
    """Admin-only endpoint to generate or inject the next delivery for a match."""
    custom_data = payload.model_dump(exclude_unset=True) if payload is not None else None
    custom_ball = custom_data if custom_data else None

    try:
        ball = await create_next_ball(db, match_id, custom_ball=custom_ball)
    except LookupError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from None
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from None

    ball_payload = await on_ball_persisted(db, ball)
    return BallOut.model_validate(ball_payload)
