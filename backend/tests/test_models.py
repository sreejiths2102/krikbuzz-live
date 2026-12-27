"""Unit tests for M1 ORM models, constraints, and startup seeding."""

import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.security import verify_password
from app.db.seed import DEMO_MATCH_ID, seed_db
from app.models import Ball, ChatMessage, Match, Prediction, User


async def test_seed_creates_demo_match_and_admin_idempotently(db_session: AsyncSession) -> None:
    # Call seed_db a second time to verify idempotency.
    await seed_db(db_session)

    matches = (await db_session.execute(select(Match))).scalars().all()
    assert {m.id for m in matches} == {
        "demo",
        "eng-aus-live",
        "ind-sl-2nd-t20i-2026",
        "aus-eng-5th-t20i-2026",
    }
    demo = next(m for m in matches if m.id == DEMO_MATCH_ID)
    assert demo.is_demo is True

    # Completed verified matches MUST have zero synthetic ball rows.
    for completed_id in ("ind-sl-2nd-t20i-2026", "aus-eng-5th-t20i-2026"):
        ball_rows = (
            await db_session.execute(select(Ball).where(Ball.match_id == completed_id))
        ).scalars().all()
        assert len(ball_rows) == 0
        m = next(x for x in matches if x.id == completed_id)
        assert m.final_scorecard is not None

    admins = (
        await db_session.execute(
            select(User).where(User.email == settings.admin_email.strip().lower())
        )
    ).scalars().all()
    assert len(admins) == 1
    assert admins[0].role == "admin"
    assert verify_password(settings.admin_password, admins[0].password_hash)


async def test_user_role_check_constraint(db_session: AsyncSession) -> None:
    db_session.add(
        User(
            email="badrole@example.com",
            password_hash="hashed",
            name="Bad Role",
            role="superadmin",
        )
    )
    with pytest.raises(IntegrityError):
        await db_session.commit()
    await db_session.rollback()


async def test_ball_unique_match_and_seq_constraint(db_session: AsyncSession) -> None:
    db_session.add(
        Match(
            id="other",
            title="England vs South Africa",
            team_a="England",
            team_b="South Africa",
        )
    )
    await db_session.commit()

    db_session.add(
        Ball(
            match_id=DEMO_MATCH_ID,
            seq=1,
            innings=1,
            over=0,
            ball_in_over=1,
            batter="Kohli",
            bowler="Starc",
            runs_bat=4,
        )
    )
    # Same seq in a different match is allowed.
    db_session.add(
        Ball(
            match_id="other",
            seq=1,
            innings=1,
            over=0,
            ball_in_over=1,
            batter="Root",
            bowler="Rabada",
            runs_bat=1,
        )
    )
    await db_session.commit()

    # Duplicate (match_id, seq) must fail.
    db_session.add(
        Ball(
            match_id=DEMO_MATCH_ID,
            seq=1,
            innings=1,
            over=0,
            ball_in_over=2,
            batter="Kohli",
            bowler="Starc",
            runs_bat=0,
        )
    )
    with pytest.raises(IntegrityError):
        await db_session.commit()
    await db_session.rollback()


async def test_prediction_uniqueness_and_chat_persistence(db_session: AsyncSession) -> None:
    fan = User(
        email="predictor@example.com",
        password_hash="hashed",
        name="Predictor",
        role="fan",
    )
    db_session.add(fan)
    await db_session.commit()
    await db_session.refresh(fan)
    fan_id = fan.id

    db_session.add(
        Prediction(
            match_id=DEMO_MATCH_ID,
            user_id=fan_id,
            innings=1,
            over=2,
            bucket="6-10",
        )
    )
    await db_session.commit()

    # Second prediction for the same (match, user, innings, over) must fail.
    db_session.add(
        Prediction(
            match_id=DEMO_MATCH_ID,
            user_id=fan_id,
            innings=1,
            over=2,
            bucket="11+",
        )
    )
    with pytest.raises(IntegrityError):
        await db_session.commit()
    await db_session.rollback()

    msg = ChatMessage(match_id=DEMO_MATCH_ID, user_id=fan_id, text="What a shot!")
    db_session.add(msg)
    await db_session.commit()
    await db_session.refresh(msg)
    assert msg.id is not None
    assert msg.text == "What a shot!"
