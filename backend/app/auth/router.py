from fastapi import APIRouter, HTTPException, Request, Response, status

from app.auth.deps import CurrentUser
from app.auth.otp import OtpError, check_code, issue_code
from app.auth.schemas import RequestCodeIn, UserOut, UserUpdateIn, VerifyCodeIn
from app.auth.service import create_session, delete_session, get_or_create_user
from app.core.config import get_settings
from app.core.deps import DbSession, RedisDep
from app.notifications.mailer import get_mailer

router = APIRouter(tags=["auth"])


def _otp_http_error(e: OtpError) -> HTTPException:
    code = status.HTTP_429_TOO_MANY_REQUESTS if e.code in ("too_soon", "too_many") else 400
    return HTTPException(code, {"code": e.code, "message": e.message})


@router.post("/auth/request-code", status_code=204)
async def request_code(body: RequestCodeIn, redis: RedisDep) -> None:
    """Отправить одноразовый код на почту."""
    try:
        code = await issue_code(redis, body.email)
    except OtpError as e:
        raise _otp_http_error(e) from e
    await get_mailer().send(
        body.email,
        f"Код входа в Sourex: {code}",
        f"Ваш код для входа: {code}\nОн действует 10 минут. Если вы не запрашивали код, "
        "просто проигнорируйте это письмо.",
    )


@router.post("/auth/verify-code")
async def verify_code(
    body: VerifyCodeIn, response: Response, db: DbSession, redis: RedisDep
) -> UserOut:
    """Проверить код, создать пользователя при первом входе и выдать сессию в cookie."""
    try:
        await check_code(redis, body.email, body.code)
    except OtpError as e:
        raise _otp_http_error(e) from e
    user = await get_or_create_user(db, body.email)
    if user.is_blocked:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Аккаунт заблокирован")
    token = await create_session(db, user)
    s = get_settings()
    response.set_cookie(
        s.session_cookie,
        token,
        max_age=s.session_days * 86400,
        httponly=True,
        secure=s.cookie_secure,
        samesite="lax",
    )
    return UserOut.model_validate(user)


@router.post("/auth/logout", status_code=204)
async def logout(request: Request, response: Response, db: DbSession) -> None:
    s = get_settings()
    token = request.cookies.get(s.session_cookie)
    if token:
        await delete_session(db, token)
    response.delete_cookie(s.session_cookie)


@router.get("/me")
async def me(user: CurrentUser) -> UserOut:
    return UserOut.model_validate(user)


@router.patch("/me")
async def update_me(body: UserUpdateIn, user: CurrentUser, db: DbSession) -> UserOut:
    for field, value in body.model_dump(exclude_unset=True).items():
        setattr(user, field, value)
    await db.commit()
    return UserOut.model_validate(user)
