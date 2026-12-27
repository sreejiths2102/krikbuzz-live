"""Grounded AI Q&A endpoint ("Ask the match")."""

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, field_validator
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_db
from app.models.ball import Ball
from app.models.match import Match
from app.services import ai_service

router = APIRouter(prefix="/matches", tags=["ask"])

_NO_BALLS_ANSWER = (
    "No balls have been bowled in this match yet, so there are no stats to answer that question."
)


class AskRequest(BaseModel):
    question: str

    @field_validator("question")
    @classmethod
    def validate_question(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Question must not be empty")
        return cleaned


class AskResponse(BaseModel):
    answer: str


@router.post("/{match_id}/ask", response_model=AskResponse)
async def ask_the_match(
    match_id: str,
    body: AskRequest,
    db: AsyncSession = Depends(get_db),
) -> AskResponse:
    """Answer a question strictly from stored match statistics or verified final scorecard."""
    match = await db.get(Match, match_id)
    if match is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Match '{match_id}' not found",
        )

    if match.status == "completed" and match.final_scorecard:
        snapshot = {
            "match": {
                "id": match.id,
                "title": match.title,
                "team_a": match.team_a,
                "team_b": match.team_b,
                "team_a_code": match.team_a_code,
                "team_b_code": match.team_b_code,
                "series_name": match.series_name,
                "venue": match.venue,
                "match_date": match.match_date,
                "status": match.status,
                "result_summary": match.result_summary,
            },
            "final_scorecard": match.final_scorecard,
        }
        answer = await ai_service.answer_match_question(body.question, snapshot)
        return AskResponse(answer=answer)

    result = await db.execute(
        select(Ball).where(Ball.match_id == match_id).order_by(Ball.seq.asc())
    )
    balls = list(result.scalars().all())
    if not balls:
        return AskResponse(answer=_NO_BALLS_ANSWER)

    snapshot = ai_service.build_match_stats_snapshot(match, balls)
    answer = await ai_service.answer_match_question(body.question, snapshot)
    return AskResponse(answer=answer)
