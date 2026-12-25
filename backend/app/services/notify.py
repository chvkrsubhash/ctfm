"""Messages inside the site."""
from typing import Iterable
from uuid import UUID

from app.models import Notification, NotificationType


async def notify(users: Iterable[UUID], kind: NotificationType, title: str, message: str, link: str | None = None) -> None:
    rows = [Notification(user_id=u, type=kind, title=title, message=message, extra_data={"link": link} if link else None)
            for u in set(users)]
    if rows:
        await Notification.insert_many(rows)
