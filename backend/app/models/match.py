"""Match ORM model."""

from datetime import datetime, timezone
from typing import Any

from sqlalchemy import JSON, Boolean, CheckConstraint, DateTime, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


class Match(Base):
    __tablename__ = "matches"
    __table_args__ = (
        CheckConstraint(
            "status IN ('upcoming', 'live', 'completed')",
            name="ck_matches_status",
        ),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    team_a: Mapped[str] = mapped_column(String(100), nullable=False)
    team_b: Mapped[str] = mapped_column(String(100), nullable=False)
    team_a_code: Mapped[str] = mapped_column(
        String(8), nullable=False, default="", server_default=""
    )
    team_b_code: Mapped[str] = mapped_column(
        String(8), nullable=False, default="", server_default=""
    )
    series_name: Mapped[str] = mapped_column(
        String(200), nullable=False, default="", server_default=""
    )
    venue: Mapped[str] = mapped_column(
        String(200), nullable=False, default="", server_default=""
    )
    match_date: Mapped[str | None] = mapped_column(String(40), nullable=True)
    result_summary: Mapped[str | None] = mapped_column(String(200), nullable=True)
    final_scorecard: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    innings_summaries: Mapped[dict[str, list[str]] | None] = mapped_column(JSON, nullable=True)
    overs_per_innings: Mapped[int] = mapped_column(Integer, nullable=False, default=20)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="live")
    current_innings: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    is_demo: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )

    balls = relationship("Ball", back_populates="match", cascade="all, delete-orphan")
    predictions = relationship("Prediction", back_populates="match", cascade="all, delete-orphan")
    chat_messages = relationship("ChatMessage", back_populates="match", cascade="all, delete-orphan")
