"""Who is asking, and what they may do."""
import time
from typing import Annotated, Optional
from uuid import UUID

from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.core.security import read_token
from app.models import PlatformSettings, User

_bearer = HTTPBearer(auto_error=False)
_cached: Optional[PlatformSettings] = None
_cached_at = 0.0


async def platform_settings(fresh: bool = False) -> PlatformSettings:
    """Kept for a few seconds, so that every request does not ask the database."""
    global _cached, _cached_at
    if fresh or _cached is None or time.monotonic() - _cached_at > 5:
        _cached = await PlatformSettings.get("platform") or PlatformSettings()
        _cached_at = time.monotonic()
    return _cached


async def optional_user(
    credentials: Annotated[Optional[HTTPAuthorizationCredentials], Depends(_bearer)] = None,
) -> Optional[User]:
    claims = read_token(credentials.credentials, "access") if credentials else None
    if not claims:
        return None
    try:
        user = await User.get(UUID(claims["sub"]))
    except ValueError:
        return None
    if not user or not user.is_active or claims.get("ver") != user.token_version:
        return None
    return user


OptionalUser = Annotated[Optional[User], Depends(optional_user)]


async def current_user(user: OptionalUser) -> User:
    if user is None:
        raise HTTPException(401, "Sign in to continue", headers={"WWW-Authenticate": "Bearer"})
    return user


CurrentUser = Annotated[User, Depends(current_user)]


def roles(*wanted: str):
    async def check(user: CurrentUser) -> User:
        if not user.has_role(*wanted):
            raise HTTPException(403, "Your account is not allowed to do this")
        return user
    return Depends(check)


SuperAdmin = Annotated[User, roles("super_admin")]
EventAdmin = Annotated[User, roles("super_admin", "event_admin")]
Author = Annotated[User, roles("super_admin", "event_admin", "challenge_author")]
Moderator = Annotated[User, roles("super_admin", "event_admin", "moderator")]


def is_organiser(user: Optional[User]) -> bool:
    """Can see unpublished challenges and flags, so may not compete."""
    return user is not None and user.has_role("super_admin", "event_admin", "challenge_author")


def is_event_admin(user: Optional[User]) -> bool:
    return user is not None and user.has_role("super_admin", "event_admin")


async def not_in_maintenance(user: OptionalUser, request: Request) -> None:
    if (await platform_settings()).maintenance_mode and not (user and user.has_role("super_admin")):
        raise HTTPException(503, "The site is closed for maintenance. Please come back soon")


Open = Depends(not_in_maintenance)
