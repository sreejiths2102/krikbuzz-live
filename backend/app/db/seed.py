"""Idempotent database seeding executed on application startup."""

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.security import hash_password
from app.models.match import Match
from app.models.user import User

DEMO_MATCH_ID = "demo"


async def seed_db(session: AsyncSession) -> None:
    """Seed the always-available demo match and default admin account."""
    existing_match = await session.get(Match, DEMO_MATCH_ID)
    if existing_match is None:
        session.add(
            Match(
                id=DEMO_MATCH_ID,
                title="India vs Australia",
                team_a="India",
                team_b="Australia",
                overs_per_innings=20,
                status="live",
                current_innings=1,
                is_demo=True,
            )
        )

    admin_email = settings.admin_email.strip().lower()
    result = await session.execute(select(User).where(User.email == admin_email))
    existing_admin = result.scalar_one_or_none()
    if existing_admin is None:
        session.add(
            User(
                email=admin_email,
                password_hash=hash_password(settings.admin_password),
                name=settings.admin_name.strip() or "Krikbuzz Admin",
                role="admin",
            )
        )

    await session.commit()
