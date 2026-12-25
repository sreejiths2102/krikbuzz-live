"""Pydantic schemas for over predictions and leaderboard."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

PredictionBucket = Literal["0-5", "6-10", "11+"]


class PredictionCreateRequest(BaseModel):
    innings: int = Field(ge=1, le=2)
    over: int = Field(ge=1)
    bucket: PredictionBucket


class PredictionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    match_id: str
    user_id: str
    innings: int
    over: int
    bucket: PredictionBucket
    points: int | None = None
    created_at: datetime


class LeaderboardEntry(BaseModel):
    user_id: str
    name: str
    points: int
