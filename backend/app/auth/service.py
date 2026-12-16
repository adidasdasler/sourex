import hashlib
import secrets
from datetime import UTC, datetime, timedelta

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.models import Session, User
from app.core.config import get_settings


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


async def get_or_create_user(db: AsyncSession, email: str) -> User:
    user = await db.scalar(select(User).where(User.email == email))
    if user is None:
        admins = {e.lower() for e in get_settings().admin_emails}
        user = User(email=email, is_admin=email in admins)
        db.add(user)
        await db.flush()
    return user


async def create_session(db: AsyncSession, user: User) -> str:
    token = secrets.token_urlsafe(32)
    expires = datetime.now(UTC) + timedelta(days=get_settings().session_days)
    db.add(Session(token_hash=hash_token(token), user_id=user.id, expires_at=expires))
    await db.commit()
    return token


async def user_by_token(db: AsyncSession, token: str) -> User | None:
    row = await db.execute(
        select(User)
        .join(Session, Session.user_id == User.id)
        .where(Session.token_hash == hash_token(token), Session.expires_at > datetime.now(UTC))
    )
    return row.scalar_one_or_none()


async def delete_session(db: AsyncSession, token: str) -> None:
    await db.execute(delete(Session).where(Session.token_hash == hash_token(token)))
    await db.commit()
