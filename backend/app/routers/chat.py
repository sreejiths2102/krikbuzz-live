"""Live fan chat endpoints with rate limiting, AI moderation, and WS fan-out."""

import math
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, field_validator
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.db.session import get_db
from app.models.chat_message import ChatMessage
from app.models.match import Match
from app.models.user import User
from app.services import ai_service
from app.services.rate_limiter import chat_rate_limiter
from app.services.ws_manager import ws_manager

router = APIRouter(prefix="/matches", tags=["chat"])


class ChatCreateRequest(BaseModel):
    text: str

    @field_validator("text")
    @classmethod
    def validate_text(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Message text must not be empty")
        if len(cleaned) > 500:
            raise ValueError("Message text must be at most 500 characters")
        return cleaned


class ChatMessageOut(BaseModel):
    id: str
    match_id: str
    user_id: str
    user_name: str
    text: str
    created_at: str | None = None


def _serialize_chat_message(msg: ChatMessage, user_name: str) -> dict[str, Any]:
    return {
        "id": msg.id,
        "match_id": msg.match_id,
        "user_id": msg.user_id,
        "user_name": user_name,
        "text": msg.text,
        "created_at": msg.created_at.isoformat() if msg.created_at is not None else None,
    }


@router.post(
    "/{match_id}/chat",
    response_model=ChatMessageOut,
    status_code=status.HTTP_201_CREATED,
)
async def post_chat_message(
    match_id: str,
    body: ChatCreateRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ChatMessageOut:
    """Post a moderated, rate-limited fan chat message and broadcast it live."""
    match = await db.get(Match, match_id)
    if match is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Match '{match_id}' not found",
        )

    allowed_rate, retry_after = chat_rate_limiter.check_and_record(current_user.id)
    if not allowed_rate:
        retry_header = str(max(1, math.ceil(retry_after)))
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Rate limit exceeded. Please wait before sending another message.",
            headers={"Retry-After": retry_header},
        )

    mod_allowed, reason = await ai_service.moderate_chat(body.text)
    if not mod_allowed:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=f"Message blocked by moderation: {reason}",
        )

    msg = ChatMessage(
        match_id=match_id,
        user_id=current_user.id,
        text=body.text,
    )
    db.add(msg)
    await db.commit()
    await db.refresh(msg)

    payload = _serialize_chat_message(msg, current_user.name)
    await ws_manager.broadcast_event(
        match_id,
        {
            "type": "chat",
            "match_id": match_id,
            "message": payload,
        },
    )
    return ChatMessageOut(**payload)


@router.get("/{match_id}/chat", response_model=list[ChatMessageOut])
async def get_chat_history(
    match_id: str,
    limit: int = Query(default=50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
) -> list[ChatMessageOut]:
    """Return the latest chat messages ordered oldest-to-newest for hydration."""
    match = await db.get(Match, match_id)
    if match is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Match '{match_id}' not found",
        )

    result = await db.execute(
        select(ChatMessage, User.name)
        .join(User, ChatMessage.user_id == User.id)
        .where(ChatMessage.match_id == match_id)
        .order_by(ChatMessage.created_at.desc(), ChatMessage.id.desc())
        .limit(limit)
    )
    rows = list(result.all())
    rows.reverse()

    return [
        ChatMessageOut(**_serialize_chat_message(msg, str(user_name)))
        for msg, user_name in rows
    ]
