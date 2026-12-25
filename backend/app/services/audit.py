"""A record of who did what."""
from typing import Any, Optional

from fastapi import Request

from app.core.ratelimit import client_ip
from app.models import AuditLog, User


async def record(action: str, request: Request, actor: Optional[User] = None, kind: Optional[str] = None,
                 target: Any = None, **details: Any) -> None:
    await AuditLog(
        action=action, actor_id=actor.id if actor else None, resource_type=kind,
        resource_id=str(target)[:200] if target is not None else None, ip_address=client_ip(request),
        user_agent=(request.headers.get("user-agent") or "")[:300], extra_data=details or None).insert()
