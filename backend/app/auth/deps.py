from typing import Annotated

from fastapi import Depends, HTTPException, Request, status

from app.auth.models import User
from app.auth.service import user_by_token
from app.core.config import get_settings
from app.core.deps import DbSession


async def get_optional_user(request: Request, db: DbSession) -> User | None:
    token = request.cookies.get(get_settings().session_cookie)
    if not token:
        return None
    user = await user_by_token(db, token)
    if user is None or user.is_blocked:
        return None
    return user


OptionalUser = Annotated[User | None, Depends(get_optional_user)]


async def get_current_user(user: OptionalUser) -> User:
    if user is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Нужно войти")
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]


async def get_admin(user: CurrentUser) -> User:
    if not user.is_admin:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Только для администратора")
    return user


AdminUser = Annotated[User, Depends(get_admin)]
