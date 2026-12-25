"""Lookups and checks that several routes need."""
import re
from typing import Any, Iterable, Optional
from uuid import UUID

from fastapi import HTTPException

from app.core.deps import is_event_admin, is_organiser
from app.models import (
    Challenge, ChallengeStatus, Event, EventRegistration, EventStatus, EventVisibility, RegistrationStatus, Team,
    TeamMember, User,
)


async def find_event(event_id: UUID, user: Optional[User]) -> Event:
    return await visible(await Event.get(event_id), user)


async def visible(event: Optional[Event], user: Optional[User]) -> Event:
    """Drafts are for organisers. Private events are for organisers and people already in them."""
    if event is not None:
        if is_organiser(user):
            return event
        if event.status != EventStatus.DRAFT and (
                event.visibility != EventVisibility.PRIVATE or (user and await registration(event.id, user.id))):
            return event
    raise HTTPException(404, "This event was not found")


async def registration(event_id: UUID, user_id: UUID) -> Optional[EventRegistration]:
    return await EventRegistration.find_one({"event_id": event_id, "user_id": user_id})


async def is_approved(event_id: UUID, user: Optional[User]) -> bool:
    row = await registration(event_id, user.id) if user else None
    return row is not None and row.status == RegistrationStatus.APPROVED


async def my_team(event_id: UUID, user_id: UUID) -> Optional[Team]:
    member = await TeamMember.find_one({"event_id": event_id, "user_id": user_id})
    return await Team.get(member.team_id) if member else None


async def may_see_challenges(event: Event, user: Optional[User]) -> Optional[str]:
    """None when they may, otherwise the reason why not."""
    if is_organiser(user):
        return None
    if event.phase in (EventStatus.ENDED, EventStatus.ARCHIVED):
        return None                                      # open for practice reading
    if event.phase != EventStatus.LIVE:
        return "The challenges open when the event starts"
    if not await is_approved(event.id, user):
        return "Register for the event to see its challenges"
    return None


async def find_challenge(challenge_id: UUID, user: Optional[User]) -> tuple[Challenge, Event]:
    challenge = await Challenge.get(challenge_id)
    if challenge is None or (challenge.status != ChallengeStatus.PUBLISHED and not is_organiser(user)):
        raise HTTPException(404, "This challenge was not found")
    event = await find_event(challenge.event_id, user)
    reason = await may_see_challenges(event, user)
    if reason:
        raise HTTPException(403, reason)
    return challenge, event


async def own_challenge(challenge_id: UUID, user: User) -> Challenge:
    """Authors may change their own challenges. Event organisers may change all of them."""
    challenge = await Challenge.get(challenge_id)
    if challenge is None:
        raise HTTPException(404, "This challenge was not found")
    if not is_event_admin(user) and challenge.author_id != user.id:
        raise HTTPException(403, "Only its author or an event organiser can change this challenge")
    return challenge


async def people(ids: Iterable[UUID]) -> dict[UUID, dict[str, Any]]:
    users = await User.find({"_id": {"$in": list(set(ids))}}).to_list()
    return {u.id: public_user(u) for u in users}


def public_user(user: User) -> dict[str, Any]:
    return {"id": user.id, "username": user.username, "display_name": user.display_name or user.username,
            "country": user.country}


def contains(text: str) -> dict[str, str]:
    """Search for the text itself. Escaped, so it cannot be a slow or clever pattern."""
    return {"$regex": re.escape(text.strip()[:100]), "$options": "i"}


def paged(items: list, total: int, page: int, per_page: int) -> dict[str, Any]:
    return {"items": items, "total": total, "page": page, "per_page": per_page, "pages": max(1, -(-total // per_page))}
