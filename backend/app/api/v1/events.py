"""Events, registration, the scoreboard and announcements."""
import uuid
from typing import Any, Optional
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, HTTPException, Query, Request
from pymongo.errors import DuplicateKeyError
from slugify import slugify

from app.api.v1 import shared
from app.api.v1.shared import find_event, my_team, paged, people
from app.core.config import settings
from app.core.deps import CurrentUser, EventAdmin, Open, OptionalUser, SuperAdmin, is_event_admin, is_organiser, platform_settings
from app.core.security import aware, utcnow
from app.email import email_service
from app.models import (
    Announcement, AnnouncementVisibility, Category, Certificate, Challenge, ChallengeFile, ChallengeFlag,
    ChallengeHint, Event, EventRegistration, EventStatus, EventVisibility, HintUnlock, InvitationStatus,
    LeaderboardStatus, NotificationType, RegistrationStatus, Solve, Submission, Team, TeamInvitation, TeamMember,
    TeamMemberRole, User,
)
from app.schemas import schemas as s
from app.services import scoring
from app.services.audit import record
from app.services.notify import notify
from app.storage.storage_service import storage

router = APIRouter(prefix="/events", tags=["Events"], dependencies=[Open])


def event_out(e: Event, full: bool = False) -> dict[str, Any]:
    out = {"id": e.id, "name": e.name, "slug": e.slug, "description": e.description, "phase": e.phase,
           "start_date": aware(e.start_date), "end_date": aware(e.end_date), "team_size": e.team_size,
           "registration_is_open": e.registration_is_open, "registration_start": aware(e.registration_start),
           "registration_end": aware(e.registration_end), "scoring_type": e.scoring_type,
           "max_teams": e.max_teams, "require_approval": e.require_approval or e.visibility == EventVisibility.INVITE_ONLY,
           "leaderboard_status": e.leaderboard_status, "visibility": e.visibility}
    if full:
        out |= {"rules": e.rules, "status": e.status, "max_participants": e.max_participants,
                "submission_rate_limit": e.submission_rate_limit, "dynamic_score_initial": e.dynamic_score_initial,
                "dynamic_score_minimum": e.dynamic_score_minimum, "dynamic_score_decay": e.dynamic_score_decay,
                "needs_approval_setting": e.require_approval}
    return out


@router.get("")
async def list_events(user: OptionalUser, page: int = Query(1, ge=1), per_page: int = Query(50, ge=1, le=100),
                      everything: bool = False):
    query: dict[str, Any] = {"visibility": EventVisibility.PUBLIC.value, "status": {"$ne": EventStatus.DRAFT.value}}
    if everything and is_organiser(user):
        query = {}
    events = await Event.find(query).sort("-start_date", "-created_at").skip((page - 1) * per_page).limit(per_page).to_list()
    return paged([event_out(e) for e in events], await Event.find(query).count(), page, per_page)


@router.post("", status_code=201)
async def create_event(body: s.EventCreate, user: EventAdmin, request: Request):
    base = slugify(body.name, max_length=80) or "event"
    event = Event(**body.model_dump(), slug=base, created_by=user.id)
    try:
        await event.insert()
    except DuplicateKeyError:
        event.slug = f"{base}-{uuid.uuid4().hex[:6]}"
        await event.insert()
    await record("event.create", request, user, "event", event.id, name=event.name)
    return event_out(event, True)


@router.get("/{slug}")
async def get_event(slug: str, user: OptionalUser):
    event = await shared.visible(await Event.find_one({"slug": slug}), user)
    counts = {"participants": await EventRegistration.find({"event_id": event.id, "status": "approved"}).count(),
              "teams": await Team.find({"event_id": event.id}).count(),
              "challenges": await Challenge.find({"event_id": event.id, "status": "published"}).count()}
    return {**event_out(event, True), "counts": counts}


@router.patch("/{event_id}")
async def update_event(event_id: UUID, body: s.EventUpdate, user: EventAdmin, request: Request):
    event = await find_event(event_id, user)
    changes = body.model_dump(exclude_unset=True)
    # Dates, limits and texts may be cleared. The rest keep their value when sent empty.
    may_be_empty = {"description", "rules", "start_date", "end_date", "registration_start", "registration_end",
                    "max_participants", "max_teams"}
    changes = {k: v for k, v in changes.items() if v is not None or k in may_be_empty}
    start, end = changes.get("start_date", aware(event.start_date)), changes.get("end_date", aware(event.end_date))
    if start and end and end <= start:
        raise HTTPException(400, "The event has to end after it starts")
    board = changes.get("leaderboard_status")
    if board and board != event.leaderboard_status:
        changes["frozen_at"] = utcnow() if board == LeaderboardStatus.FROZEN else None
    for name, value in changes.items():
        setattr(event, name, value)
    event.updated_at = utcnow()
    await event.save()
    scoring.forget(event.id)
    if {"scoring_type", "dynamic_score_initial", "dynamic_score_minimum", "dynamic_score_decay"} & set(changes):
        for challenge in await Challenge.find({"event_id": event.id}).to_list():
            await scoring.refresh_challenge(event, challenge)
    await record("event.update", request, user, "event", event.id, changed=sorted(changes))
    return event_out(event, True)


@router.delete("/{event_id}", status_code=204)
async def delete_event(event_id: UUID, user: SuperAdmin, request: Request):
    """Removes the event and everything that belongs to it."""
    event = await find_event(event_id, user)
    challenges = [c.id for c in await Challenge.find({"event_id": event_id}).to_list()]
    for file in await ChallengeFile.find({"challenge_id": {"$in": challenges}}).to_list():
        await storage.delete(file.storage_key)
    for model in (ChallengeFile, ChallengeFlag, ChallengeHint):
        await model.find({"challenge_id": {"$in": challenges}}).delete()
    teams = [t.id for t in await Team.find({"event_id": event_id}).to_list()]
    await TeamInvitation.find({"team_id": {"$in": teams}}).delete()
    for model in (Challenge, Category, Solve, Submission, HintUnlock, TeamMember, Team, EventRegistration,
                  Announcement, Certificate):
        await model.find({"event_id": event_id}).delete()
    await event.delete()
    scoring.forget(event_id)
    await record("event.delete", request, user, "event", event_id, name=event.name)


# ── Registration ─────────────────────────────────────────────────────────────

@router.get("/{event_id}/me")
async def my_place(event_id: UUID, user: CurrentUser):
    """Your registration, your team, and invitations waiting for you."""
    event = await find_event(event_id, user)
    row = await shared.registration(event_id, user.id)
    invites = await TeamInvitation.find({"invitee_id": user.id, "status": InvitationStatus.PENDING.value,
                                         "expires_at": {"$gt": utcnow()}}).to_list()
    teams = {t.id: t for t in await Team.find({"_id": {"$in": [i.team_id for i in invites]}, "event_id": event_id}).to_list()}
    return {"registration": row.status if row else None, "team": await team_out(event, await my_team(event_id, user.id), user),
            "is_organiser": is_organiser(user), "is_admin": is_event_admin(user),
            "invitations": [{"token": i.token, "team": teams[i.team_id].name} for i in invites if i.team_id in teams]}


async def team_out(event: Event, team: Optional[Team], user: Optional[User]) -> Optional[dict[str, Any]]:
    if team is None:
        return None
    rows = await TeamMember.find({"team_id": team.id}).sort("joined_at").to_list()
    who = await people(m.user_id for m in rows)
    inside = user is not None and any(m.user_id == user.id for m in rows)
    place = scoring.place_of(await scoring.board(event), team.id)
    out = {"id": team.id, "name": team.name, "description": team.description, "country": team.country,
           "is_private": team.is_private, "is_disqualified": team.is_disqualified, "owner_id": team.owner_id,
           "members": [{**who[m.user_id], "role": m.role} for m in rows if m.user_id in who],
           "rank": place["rank"] if place else None, "points": place["points"] if place else 0,
           "solves": place["solves"] if place else 0}
    if inside:
        out |= {"join_code": team.join_code, "is_owner": team.owner_id == user.id,
                "disqualification_reason": team.disqualification_reason}
    return out


@router.post("/{event_id}/register", status_code=201)
async def register(event_id: UUID, user: CurrentUser, request: Request, tasks: BackgroundTasks):
    event = await find_event(event_id, user)
    if is_organiser(user):
        raise HTTPException(400, "Organisers can see the challenges, so they cannot compete")
    if not event.registration_is_open:
        raise HTTPException(400, "Registration is closed")
    if (await platform_settings()).email_verification_required and not user.is_verified:
        raise HTTPException(403, "Confirm your email address first. You can send the link again from your profile")
    pending = event.require_approval or event.visibility == EventVisibility.INVITE_ONLY
    status = RegistrationStatus.PENDING if pending else RegistrationStatus.APPROVED
    row = EventRegistration(event_id=event_id, user_id=user.id, status=status)
    try:
        await row.insert()
    except DuplicateKeyError:
        raise HTTPException(409, "You are already registered") from None
    # Counted after saving, so people who register at the same moment cannot overfill it
    if event.max_participants and await EventRegistration.find(
            {"event_id": event_id, "status": {"$in": ["approved", "pending"]}}).count() > event.max_participants:
        await row.delete()
        raise HTTPException(409, "This event is full")
    if not pending and event.team_size == 1:
        await solo_team(event, user)
    tasks.add_task(email_service.registered, user.email, user.display_name or user.username, event.name, event.slug, pending)
    await record("event.register", request, user, "event", event.id)
    return {"status": status}


async def solo_team(event: Event, user: User) -> None:
    """In a one-person event, everyone is their own team."""
    team = Team(event_id=event.id, name=user.display_name or user.username, slug=f"solo-{user.username}",
                owner_id=user.id, country=user.country)
    try:
        await team.insert()
        await TeamMember(event_id=event.id, team_id=team.id, user_id=user.id, role=TeamMemberRole.OWNER).insert()
    except DuplicateKeyError:
        pass
    scoring.forget(event.id)


@router.delete("/{event_id}/register", status_code=204)
async def unregister(event_id: UUID, user: CurrentUser):
    event = await find_event(event_id, user)
    if event.phase not in (EventStatus.REGISTRATION_OPEN, EventStatus.UPCOMING):
        raise HTTPException(400, "The event has started, so you cannot withdraw")
    team = await my_team(event_id, user.id)
    if team and event.team_size > 1:
        raise HTTPException(400, "Leave your team first")
    if team:
        await TeamMember.find({"team_id": team.id}).delete()
        await team.delete()
    await EventRegistration.find({"event_id": event_id, "user_id": user.id, "status": {"$ne": "rejected"}}).delete()


@router.get("/{event_id}/registrations")
async def registrations(event_id: UUID, user: EventAdmin):
    rows = await EventRegistration.find({"event_id": event_id}).sort("-registered_at").limit(2000).to_list()
    who = await people(r.user_id for r in rows)
    return [{"id": r.id, "user": who[r.user_id], "status": r.status, "registered_at": r.registered_at}
            for r in rows if r.user_id in who]


@router.patch("/{event_id}/registrations/{registration_id}")
async def decide(event_id: UUID, registration_id: UUID, body: s.RegistrationDecision, user: EventAdmin, request: Request):
    event = await find_event(event_id, user)
    row = await EventRegistration.get(registration_id)
    if not row or row.event_id != event_id:
        raise HTTPException(404, "This registration was not found")
    if not body.approve and await my_team(event_id, row.user_id):
        raise HTTPException(400, "This player is on a team. Disqualify the team instead")
    row.status = RegistrationStatus.APPROVED if body.approve else RegistrationStatus.REJECTED
    row.approved_at = utcnow() if body.approve else None
    await row.save()
    player = await User.get(row.user_id)
    if body.approve and event.team_size == 1 and player:
        await solo_team(event, player)
    await notify([row.user_id], NotificationType.ADMIN_MESSAGE, event.name,
                 "You are in. See you there" if body.approve else "Your registration was not accepted", f"/events/{event.slug}")
    await record("event.registration", request, user, "event", event_id, player=str(row.user_id), approved=body.approve)
    return {"status": row.status}


# ── Scoreboard ───────────────────────────────────────────────────────────────

@router.get("/{event_id}/leaderboard")
async def leaderboard(event_id: UUID, user: OptionalUser, page: int = Query(1, ge=1),
                      per_page: int = Query(50, ge=1, le=200), live: bool = False):
    event = await find_event(event_id, user)
    show_live = live and is_event_admin(user)
    ranked = await scoring.board(event, show_live)
    mine = await my_team(event_id, user.id) if user else None
    start = (page - 1) * per_page

    def row(r: dict[str, Any]) -> dict[str, Any]:
        return {k: v for k, v in r.items() if k != "steps"}
    chart = [{"team_id": r["team_id"], "team_name": r["team_name"], "steps": r["steps"][-300:]}
             for r in ranked[:5] if r["points"] > 0]
    me = scoring.place_of(ranked, mine.id) if mine else None
    return {**paged([row(r) for r in ranked[start:start + per_page]], len(ranked), page, per_page),
            "mine": row(me) if me else None, "chart": chart, "starts": aware(event.start_date),
            "is_frozen": event.leaderboard_status == LeaderboardStatus.FROZEN, "frozen_at": aware(event.frozen_at),
            "showing_live": show_live}


# ── Announcements ────────────────────────────────────────────────────────────

@router.get("/{event_id}/announcements")
async def announcements(event_id: UUID, user: OptionalUser):
    event = await find_event(event_id, user)
    query: dict[str, Any] = {"event_id": event_id}
    if not is_organiser(user) and not await shared.is_approved(event.id, user):
        query["visibility"] = AnnouncementVisibility.PUBLIC.value
    rows = await Announcement.find(query).sort("-is_pinned", "-created_at").limit(100).to_list()
    return [{"id": a.id, "title": a.title, "content": a.content, "visibility": a.visibility, "is_pinned": a.is_pinned,
             "created_at": a.created_at} for a in rows]


@router.post("/{event_id}/announcements", status_code=201)
async def announce(event_id: UUID, body: s.AnnouncementCreate, user: EventAdmin, request: Request):
    event = await find_event(event_id, user)
    row = Announcement(event_id=event_id, created_by=user.id, **body.model_dump())
    await row.insert()
    if event.status != EventStatus.DRAFT:
        players = await EventRegistration.find({"event_id": event_id, "status": "approved"}).to_list()
        await notify([p.user_id for p in players], NotificationType.ANNOUNCEMENT, f"{event.name}: {body.title}",
                     body.content[:200], f"/events/{event.slug}?tab=announcements")
    await record("announcement.create", request, user, "event", event_id, title=body.title)
    return {"id": row.id}


@router.delete("/{event_id}/announcements/{announcement_id}", status_code=204)
async def remove_announcement(event_id: UUID, announcement_id: UUID, user: EventAdmin):
    await Announcement.find({"_id": announcement_id, "event_id": event_id}).delete()
