"""Одноразовые коды входа. Хранятся в Redis в виде хеша, с TTL и счётчиком попыток."""

import hashlib
import hmac
import secrets

from redis.asyncio import Redis

from app.core.config import get_settings


class OtpError(Exception):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


def _hash(email: str, code: str) -> str:
    key = get_settings().secret_key.encode()
    return hmac.new(key, f"{email}:{code}".encode(), hashlib.sha256).hexdigest()


async def issue_code(redis: Redis, email: str) -> str:
    s = get_settings()
    lock_key = f"otp:lock:{email}"
    if not await redis.set(lock_key, "1", ex=s.otp_resend_seconds, nx=True):
        raise OtpError("too_soon", "Код уже отправлен, повторно можно через минуту")
    code = f"{secrets.randbelow(1_000_000):06d}"
    await redis.delete(f"otp:tries:{email}")
    await redis.set(f"otp:code:{email}", _hash(email, code), ex=s.otp_ttl_seconds)
    return code


async def check_code(redis: Redis, email: str, code: str) -> None:
    s = get_settings()
    stored = await redis.get(f"otp:code:{email}")
    if stored is None:
        raise OtpError("expired", "Код устарел, запросите новый")
    tries = await redis.incr(f"otp:tries:{email}")
    await redis.expire(f"otp:tries:{email}", s.otp_ttl_seconds)
    if tries > s.otp_max_attempts:
        await redis.delete(f"otp:code:{email}")
        raise OtpError("too_many", "Слишком много попыток, запросите новый код")
    if not hmac.compare_digest(stored, _hash(email, code)):
        raise OtpError("invalid", "Неверный код")
    await redis.delete(f"otp:code:{email}", f"otp:tries:{email}")
