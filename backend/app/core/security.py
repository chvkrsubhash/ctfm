"""Passwords, flags, sign-in tokens and two-factor codes."""
import asyncio
import base64
import hashlib
import secrets
from datetime import datetime, timedelta, timezone
from io import BytesIO
from typing import Any, Optional

import jwt
import pyotp
import qrcode
from qrcode.image.svg import SvgPathFillImage
from argon2 import PasswordHasher
from argon2.exceptions import Argon2Error, InvalidHashError

from app.core.config import settings

_hasher = PasswordHasher(time_cost=3, memory_cost=65536, parallelism=4)
_hashing = asyncio.Semaphore(4)       # each one needs 64 MB for a moment
_ALGORITHM = "HS256"


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def aware(value: Optional[datetime]) -> Optional[datetime]:
    """Dates from the database are UTC, even when they come back without a zone."""
    if value is None or value.tzinfo is not None:
        return value
    return value.replace(tzinfo=timezone.utc)


# Hashing is slow on purpose, so it runs in a thread and does not hold up other players.

async def hash_password(password: str) -> str:
    async with _hashing:
        return await asyncio.to_thread(_hasher.hash, password)


def _verify(stored: str, value: str) -> bool:
    try:
        return _hasher.verify(stored, value)
    except (Argon2Error, InvalidHashError):
        return False


async def verify_password(password: str, stored: str) -> bool:
    async with _hashing:
        return await asyncio.to_thread(_verify, stored, password)


_DECOY = _hasher.hash(secrets.token_hex(16))


async def waste_time_on(password: str) -> None:
    """Take as long as a real check, so timing does not reveal which accounts exist."""
    await verify_password(password, _DECOY)


def needs_rehash(stored: str) -> bool:
    return _hasher.check_needs_rehash(stored)


async def hash_flag(flag: str, case_sensitive: bool = True) -> str:
    return await hash_password(flag if case_sensitive else flag.lower())


async def verify_flag(submitted: str, stored: str, case_sensitive: bool = True) -> bool:
    return await verify_password(submitted if case_sensitive else submitted.lower(), stored)


def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def new_token() -> str:
    return secrets.token_urlsafe(32)


# ── Signed tokens ────────────────────────────────────────────────────────────

def _sign(kind: str, subject: Any, lifetime: timedelta, **claims: Any) -> str:
    now = utcnow()
    return jwt.encode({"sub": str(subject), "type": kind, "iat": now, "exp": now + lifetime, **claims},
                      settings.JWT_SECRET, algorithm=_ALGORITHM)


def read_token(token: str, kind: str) -> Optional[dict[str, Any]]:
    try:
        claims = jwt.decode(token, settings.JWT_SECRET, algorithms=[_ALGORITHM], options={"require": ["exp", "sub"]})
    except jwt.InvalidTokenError:
        return None
    return claims if claims.get("type") == kind else None


def access_token(user_id: Any, version: int) -> str:
    return _sign("access", user_id, timedelta(minutes=settings.JWT_ACCESS_TOKEN_EXPIRE_MINUTES), ver=version)


def refresh_token(user_id: Any) -> tuple[str, str, datetime]:
    """Returns the token, its id, and when it ends."""
    jti, lifetime = secrets.token_hex(16), timedelta(days=settings.JWT_REFRESH_TOKEN_EXPIRE_DAYS)
    return _sign("refresh", user_id, lifetime, jti=jti), jti, utcnow() + lifetime


def file_token(file_id: Any) -> str:
    """Lets a browser download one file. Given only to people who may see the challenge."""
    return _sign("file", file_id, timedelta(hours=2))


# ── Two-factor codes ─────────────────────────────────────────────────────────

def new_totp_secret() -> str:
    return pyotp.random_base32()


def totp_qr(secret: str, username: str) -> str:
    """A data: address, ready for an <img>."""
    uri = pyotp.TOTP(secret).provisioning_uri(name=username, issuer_name=settings.APP_NAME)
    buffer = BytesIO()
    qrcode.make(uri, box_size=10, border=3, image_factory=SvgPathFillImage).save(buffer)
    return "data:image/svg+xml;base64," + base64.b64encode(buffer.getvalue()).decode()


def totp_step(secret: str, code: str) -> Optional[int]:
    """Which 30-second step a code belongs to, or None. Stored so a code works only once."""
    totp, now = pyotp.TOTP(secret), utcnow()
    for offset in (0, -1, 1):
        moment = now + timedelta(seconds=30 * offset)
        if secrets.compare_digest(totp.at(moment), code):
            return int(moment.timestamp()) // 30
    return None


def new_backup_codes() -> list[str]:
    return [secrets.token_hex(5).upper() for _ in range(10)]
