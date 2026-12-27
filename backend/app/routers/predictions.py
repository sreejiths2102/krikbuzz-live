"""Prediction submission and leaderboard endpoints."""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.db.session import get_db
from app.models.match import Match
from app.models.prediction import Prediction
from app.models.user import User
from app.schemas.prediction import (
    LeaderboardEntry,
    PredictionCreateRequest,
    PredictionOut,
)
from app.services.scoring import get_leaderboard, get_user_predictions, is_over_started

router = APIRouter(prefix="/matches", tags=["predictions"])


@router.post(
    "/{match_id}/predictions",
    response_model=PredictionOut,
    status_code=status.HTTP_201_CREATED,
)
async def create_prediction(
    match_id: str,
    body: PredictionCreateRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> PredictionOut:
    """Submit a single runs-bucket prediction for an upcoming over."""
    match = await db.get(Match, match_id)
    if match is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Match '{match_id}' not found",
        )

    if match.status == "completed":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Match is completed; predictions are closed",
        )

    if body.over > match.overs_per_innings:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Over {body.over} exceeds match length ({match.overs_per_innings} overs)",
        )

    if await is_over_started(db, match_id, body.innings, body.over):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Over already started; predictions locked",
        )

    prediction = Prediction(
        match_id=match_id,
        user_id=current_user.id,
        innings=body.innings,
        over=body.over,
        bucket=body.bucket,
    )
    db.add(prediction)
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Already predicted this over",
        ) from None

    await db.refresh(prediction)
    return PredictionOut.model_validate(prediction)


@router.get(
    "/{match_id}/predictions/me",
    response_model=list[PredictionOut],
)
async def my_match_predictions(
    match_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[PredictionOut]:
    """Return the signed-in user's predictions and awarded points for a match."""
    match = await db.get(Match, match_id)
    if match is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Match '{match_id}' not found",
        )

    preds = await get_user_predictions(db, match_id, current_user.id)
    return [PredictionOut.model_validate(pred) for pred in preds]


@router.get("/{match_id}/leaderboard", response_model=list[LeaderboardEntry])
async def match_leaderboard(
    match_id: str,
    db: AsyncSession = Depends(get_db),
) -> list[LeaderboardEntry]:
    """Return the scored prediction leaderboard for a match."""
    match = await db.get(Match, match_id)
    if match is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Match '{match_id}' not found",
        )

    rows = await get_leaderboard(db, match_id)
    return [LeaderboardEntry(**row) for row in rows]
