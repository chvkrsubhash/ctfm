"""
Counts attempts in the database, so a limit holds across several server processes
and survives a restart.
"""
from datetime import timedelta

from fastapi import HTTPException, Request
from pymongo import ReturnDocument
from pymongo.errors import DuplicateKeyError

from app.core.config import settings
from app.core.security import token_hash, utcnow
from app.models import RateLimit


def client_ip(request: Request) -> str:
    """
    The player's address. Each trusted proxy adds one entry to the end of
    X-Forwarded-For, so count back that many. Anything before is whatever the
    caller chose to write.
    """
    hops = settings.TRUSTED_PROXIES
    if hops:
        chain = [p.strip() for p in request.headers.get("x-forwarded-for", "").split(",") if p.strip()]
        if chain:
            return chain[-min(hops, len(chain))][:64]
    return request.client.host if request.client else "unknown"


async def hit(name: str, who: str, limit: int, seconds: int) -> bool:
    """Count one attempt. False when there have been too many in this window."""
    if not settings.RATE_LIMIT_ENABLED:
        return True
    now = utcnow()
    window = int(now.timestamp()) // seconds
    key = f"{name}:{token_hash(who)[:32]}:{window}"
    update = {"$inc": {"hits": 1}, "$setOnInsert": {"expires_at": now + timedelta(seconds=seconds * 2)}}
    for _ in range(2):
        try:
            row = await RateLimit.get_motor_collection().find_one_and_update(
                {"_id": key}, update, upsert=True, return_document=ReturnDocument.AFTER)
            return row["hits"] <= limit
        except DuplicateKeyError:      # two first attempts at the same moment
            continue
    return True


async def limit(name: str, who: str, count: int, seconds: int) -> None:
    if not await hit(name, who, count, seconds):
        minutes = max(1, seconds // 60)
        raise HTTPException(429, f"Too many attempts. Try again in {minutes} minute{'s' if minutes > 1 else ''}.")
