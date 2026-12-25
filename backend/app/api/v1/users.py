"""Your own account, your events, and public profiles."""
from fastapi import APIRouter, HTTPException
from uuid import UUID

from app.api.v1.shared import public_user
from app.core.raw import Raw
from app.core.deps import CurrentUser, Open
from app.models import (
    Certificate, Event, EventRegistration, EventStatus, Notification, Team, TeamMember, User,
)
from app.schemas.schemas import ProfileUpdate
from app.services import scoring
from app.api.v1.events import event_out

router = APIRouter(prefix="/users", tags=["Users"])
notifications = APIRouter(prefix="/notifications", tags=["Notifications"], dependencies=[Open])


def me_out(u: User) -> dict:
    """Named one by one, so a new secret field on an account is never sent by accident."""
    return {**public_user(u), "display_name": u.display_name, "email": u.email, "bio": u.bio, "website": u.website,
            "is_verified": u.is_verified, "totp_enabled": u.totp_enabled, "roles": u.roles, "created_at": u.created_at,
            "backup_codes_left": len(u.backup_codes or [])}


@router.get("/me")
async def me(user: CurrentUser):
    return me_out(user)


@router.patch("/me")
async def update_me(body: ProfileUpdate, user: CurrentUser):
    changes = body.model_dump(exclude_unset=True)
    if changes:
        await Raw(User).update({"_id": user.id}, {"$set": changes})
    return me_out(await User.get(user.id))


@router.get("/me/events", dependencies=[Open])
async def my_events(user: CurrentUser):
    """Every event you registered for, with your team and its place."""
    rows = await EventRegistration.find({"user_id": user.id}).sort("-registered_at").limit(100).to_list()
    events = {e.id: e for e in await Event.find({"_id": {"$in": [r.event_id for r in rows]}}).to_list()}
    members = {m.event_id: m.team_id for m in await TeamMember.find({"user_id": user.id}).to_list()}
    teams = {t.id: t for t in await Team.find({"_id": {"$in": list(members.values())}}).to_list()}
    out = []
    for row in rows:
        event = events.get(row.event_id)
        if not event or event.status == EventStatus.DRAFT:
            continue
        team, place = teams.get(members.get(event.id)), None
        if team:
            place = scoring.place_of(await scoring.board(event), team.id)
        out.append({"event": event_out(event), "registration": row.status,
                    "team": {"id": team.id, "name": team.name, "rank": place["rank"] if place else None,
                             "points": place["points"] if place else 0, "solves": place["solves"] if place else 0} if team else None})
    return out


@router.get("/me/certificates", dependencies=[Open])
async def my_certificates(user: CurrentUser):
    rows = await Certificate.find({"user_id": user.id}).sort("-generated_at").to_list()
    names = {e.id: e.name for e in await Event.find({"_id": {"$in": [c.event_id for c in rows]}}).to_list()}
    return [{"uid": c.certificate_uid, "event": names.get(c.event_id, "Event"), "rank": c.rank, "score": c.score,
             "generated_at": c.generated_at} for c in rows]


@router.get("/{username}", dependencies=[Open])
async def profile(username: str):
    user = await User.find_one({"username": username.lower()})
    if not user or not user.is_active:
        raise HTTPException(404, "This player was not found")
    return {**public_user(user), "bio": user.bio, "website": user.website, "created_at": user.created_at}


@notifications.get("")
async def list_notifications(user: CurrentUser):
    rows = await Notification.find({"user_id": user.id}).sort("-created_at").limit(30).to_list()
    unread = await Notification.find({"user_id": user.id, "is_read": False}).count()
    return {"unread_count": unread, "notifications": [
        {"id": n.id, "type": n.type, "title": n.title, "message": n.message, "is_read": n.is_read,
         "link": (n.extra_data or {}).get("link"), "created_at": n.created_at} for n in rows]}


@notifications.post("/read-all", status_code=204)
async def read_all(user: CurrentUser):
    await Raw(Notification).update_all(
        {"user_id": user.id, "is_read": False}, {"$set": {"is_read": True}})


@notifications.post("/{notification_id}/read", status_code=204)
async def read_one(notification_id: UUID, user: CurrentUser):
    await Raw(Notification).update(
        {"_id": notification_id, "user_id": user.id}, {"$set": {"is_read": True}})
