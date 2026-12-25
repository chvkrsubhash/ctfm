"""Teams: make one, join with a code, invite by name, leave."""
import secrets
from datetime import timedelta
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, HTTPException, Request
from pymongo.errors import DuplicateKeyError
from slugify import slugify

from app.api.v1.events import team_out
from app.api.v1.shared import find_event, is_approved, my_team
from app.core.raw import Raw
from app.core.deps import CurrentUser, EventAdmin, Open, OptionalUser, is_event_admin
from app.core.ratelimit import limit
from app.core.security import aware, new_token, utcnow
from app.email import email_service
from app.models import (
    Event, EventStatus, HintUnlock, InvitationStatus, NotificationType, Solve, Team, TeamInvitation, TeamMember,
    TeamMemberRole, User,
)
from app.schemas import schemas as s
from app.services import scoring
from app.services.audit import record
from app.services.notify import notify

router = APIRouter(prefix="/events/{event_id}/teams", tags=["Teams"], dependencies=[Open])
invitations = APIRouter(prefix="/invitations", tags=["Teams"], dependencies=[Open])


async def _may_change_teams(event: Event, user: User) -> None:
    if event.phase in (EventStatus.ENDED, EventStatus.ARCHIVED):
        raise HTTPException(400, "The event is over")
    if event.team_size == 1:
        raise HTTPException(400, "This event is for single players")
    if not await is_approved(event.id, user):
        raise HTTPException(403, "Register for the event first")


async def _add_member(event: Event, team: Team, user: User, role: TeamMemberRole) -> None:
    """
    The unique index allows one team per event. Counting after adding keeps the size: whoever is
    saved last always sees everyone. Two people after one last place may both have to try again.
    """
    if team.is_disqualified:
        raise HTTPException(400, "This team cannot take new members")
    member = TeamMember(event_id=event.id, team_id=team.id, user_id=user.id, role=role)
    try:
        await member.insert()
    except DuplicateKeyError:
        raise HTTPException(409, "You are already on a team for this event") from None
    if await TeamMember.find({"team_id": team.id}).count() > event.team_size:
        await member.delete()
        raise HTTPException(409, f"This team is full. Teams have up to {event.team_size} players")
    scoring.forget(event.id)


@router.get("")
async def list_teams(event_id: UUID, user: OptionalUser):
    event = await find_event(event_id, user)
    query = {"event_id": event_id} if is_event_admin(user) else {"event_id": event_id, "is_private": {"$ne": True}}
    teams = await Team.find(query).sort("name").limit(1000).to_list()
    places = {r["team_id"]: r for r in await scoring.board(event)}
    sizes: dict[UUID, int] = {}
    for m in await TeamMember.find({"event_id": event_id}).to_list():
        sizes[m.team_id] = sizes.get(m.team_id, 0) + 1
    return [{"id": t.id, "name": t.name, "description": t.description, "country": t.country, "members": sizes.get(t.id, 0),
             "is_private": t.is_private, "is_disqualified": t.is_disqualified,
             "disqualification_reason": t.disqualification_reason if is_event_admin(user) else None,
             "rank": places[t.id]["rank"] if t.id in places else None,
             "points": places[t.id]["points"] if t.id in places else 0} for t in teams]


@router.post("", status_code=201)
async def create_team(event_id: UUID, body: s.TeamCreate, user: CurrentUser, request: Request):
    event = await find_event(event_id, user)
    await _may_change_teams(event, user)
    if await my_team(event_id, user.id):
        raise HTTPException(409, "You are already on a team for this event")
    team = Team(event_id=event_id, slug=slugify(body.name, max_length=80) or f"team-{secrets.token_hex(4)}",
                owner_id=user.id, **body.model_dump())
    try:
        await team.insert()
    except DuplicateKeyError:
        raise HTTPException(409, "Another team already has that name") from None
    try:
        if event.max_teams and await Team.find({"event_id": event_id}).count() > event.max_teams:
            raise HTTPException(409, "There is no room for more teams")
        await _add_member(event, team, user, TeamMemberRole.OWNER)
    except HTTPException:
        await team.delete()
        raise
    await record("team.create", request, user, "team", team.id, name=team.name)
    return await team_out(event, team, user)


@router.post("/join")
async def join_with_code(event_id: UUID, body: s.TeamJoin, user: CurrentUser, request: Request):
    event = await find_event(event_id, user)
    await limit("join", str(user.id), 15, 900)
    await _may_change_teams(event, user)
    team = await Team.find_one({"event_id": event_id, "join_code": body.code})
    if not team:
        raise HTTPException(404, "No team has that code. Check it with your captain")
    await _add_member(event, team, user, TeamMemberRole.MEMBER)
    await _tell_team(event, team, user)
    await record("team.join", request, user, "team", team.id)
    return await team_out(event, team, user)


async def _tell_team(event: Event, team: Team, who: User) -> None:
    others = [m.user_id for m in await TeamMember.find({"team_id": team.id}).to_list() if m.user_id != who.id]
    await notify(others, NotificationType.TEAM_JOINED, f"{who.display_name or who.username} joined {team.name}",
                 event.name, f"/events/{event.slug}?tab=team")


async def _owned(event_id: UUID, user: User) -> tuple[Event, Team]:
    event = await find_event(event_id, user)
    team = await my_team(event_id, user.id)
    if not team:
        raise HTTPException(404, "You are not on a team for this event")
    if team.owner_id != user.id:
        raise HTTPException(403, "Only the team captain can do this")
    return event, team


@router.patch("/mine")
async def update_team(event_id: UUID, body: s.TeamUpdate, user: CurrentUser):
    event, team = await _owned(event_id, user)
    for name, value in body.model_dump(exclude_unset=True).items():
        setattr(team, name, value)
    await team.save()
    scoring.forget(event_id)
    return await team_out(event, team, user)


@router.post("/mine/code")
async def new_code(event_id: UUID, user: CurrentUser):
    """Makes the old code useless, for when it got out."""
    event, team = await _owned(event_id, user)
    team.join_code = secrets.token_urlsafe(9)
    await team.save()
    return await team_out(event, team, user)


@router.post("/mine/transfer")
async def transfer(event_id: UUID, body: s.TeamTransfer, user: CurrentUser, request: Request):
    event, team = await _owned(event_id, user)
    member = await TeamMember.find_one({"team_id": team.id, "user_id": body.user_id})
    if not member or body.user_id == user.id:
        raise HTTPException(400, "Choose another player on your team")
    team.owner_id = body.user_id
    await team.save()
    members = Raw(TeamMember)
    await members.update({"_id": member.id}, {"$set": {"role": "owner"}})
    await members.update({"team_id": team.id, "user_id": user.id}, {"$set": {"role": "member"}})
    await record("team.transfer", request, user, "team", team.id, to=str(body.user_id))
    return await team_out(event, team, user)


@router.post("/mine/invite")
async def invite(event_id: UUID, body: s.TeamInvite, user: CurrentUser, tasks: BackgroundTasks):
    event, team = await _owned(event_id, user)
    await _may_change_teams(event, user)
    await limit("invite", str(user.id), 30, 3600)
    player = await User.find_one({"username": body.username.lstrip("@").lower()})
    if not player or not player.is_active:
        raise HTTPException(404, "No player has that username")
    if await my_team(event_id, player.id):
        raise HTTPException(409, "That player is already on a team")
    if await TeamMember.find({"team_id": team.id}).count() >= event.team_size:
        raise HTTPException(409, "Your team is full")
    await TeamInvitation.find({"team_id": team.id, "invitee_id": player.id, "status": "pending"}).delete()
    token = new_token()
    await TeamInvitation(team_id=team.id, invitee_id=player.id, inviter_id=user.id, token=token,
                         expires_at=utcnow() + timedelta(days=2)).insert()
    name = user.display_name or user.username
    await notify([player.id], NotificationType.TEAM_INVITATION, f"{name} invited you to {team.name}", event.name,
                 f"/teams/invite/{token}")
    tasks.add_task(email_service.team_invitation, player.email, player.display_name or player.username, name, team.name,
                   event.name, token)
    return {"message": f"Invited {player.username}"}


async def _team_has_scored(team: Team) -> bool:
    return bool(await Solve.find_one({"team_id": team.id}) or await HintUnlock.find_one({"team_id": team.id}))


@router.delete("/mine/members/{user_id}", status_code=204)
async def remove_member(event_id: UUID, user_id: UUID, user: CurrentUser, request: Request):
    """Leave (your own id), or remove someone from a team you captain."""
    event = await find_event(event_id, user)
    team = await my_team(event_id, user.id)
    if not team or event.team_size == 1:
        raise HTTPException(404, "You are not on a team for this event")
    if user_id != user.id and team.owner_id != user.id:
        raise HTTPException(403, "Only the team captain can remove players")
    if await _team_has_scored(team):
        raise HTTPException(400, "The team has already played, so its players are fixed for this event")
    rows = await TeamMember.find({"team_id": team.id}).to_list()
    if user_id not in [m.user_id for m in rows]:
        raise HTTPException(404, "That player is not on your team")
    if user_id == team.owner_id and len(rows) > 1:
        raise HTTPException(400, "Make someone else captain before you leave")
    await TeamMember.find({"team_id": team.id, "user_id": user_id}).delete()
    if len(rows) == 1:
        await TeamInvitation.find({"team_id": team.id}).delete()
        await team.delete()
    scoring.forget(event_id)
    await record("team.leave", request, user, "team", team.id, player=str(user_id))


@router.patch("/{team_id}/disqualify")
async def disqualify(event_id: UUID, team_id: UUID, body: s.Disqualify, user: EventAdmin, request: Request):
    team = await Team.get(team_id)
    if not team or team.event_id != event_id:
        raise HTTPException(404, "This team was not found")
    team.is_disqualified = body.disqualified
    team.disqualification_reason = body.reason if body.disqualified else None
    await team.save()
    scoring.forget(event_id)
    await record("team.disqualify" if body.disqualified else "team.reinstate", request, user, "team", team_id, reason=body.reason)
    return {"is_disqualified": team.is_disqualified}


# ── Invitations ──────────────────────────────────────────────────────────────

async def _invitation(token: str, user: User) -> tuple[TeamInvitation, Team, Event]:
    row = await TeamInvitation.find_one({"token": token, "invitee_id": user.id, "status": "pending"})
    team = await Team.get(row.team_id) if row and aware(row.expires_at) > utcnow() else None
    event = await Event.get(team.event_id) if team else None
    if not row or not team or not event:
        raise HTTPException(404, "This invitation has ended, or it was sent to a different account")
    return row, team, event


@invitations.get("/{token}")
async def see_invitation(token: str, user: CurrentUser):
    _, team, event = await _invitation(token, user)
    size = await TeamMember.find({"team_id": team.id}).count()
    return {"team": team.name, "members": size, "team_size": event.team_size, "event": event.name, "slug": event.slug,
            "registered": await is_approved(event.id, user)}


@invitations.post("/{token}/accept")
async def accept_invitation(token: str, user: CurrentUser, request: Request):
    row, team, event = await _invitation(token, user)
    await _may_change_teams(event, user)
    await _add_member(event, team, user, TeamMemberRole.MEMBER)
    row.status, row.responded_at = InvitationStatus.ACCEPTED, utcnow()
    await row.save()
    await _tell_team(event, team, user)
    await record("team.join", request, user, "team", team.id)
    return {"slug": event.slug}


@invitations.post("/{token}/decline", status_code=204)
async def decline_invitation(token: str, user: CurrentUser):
    row, _, _ = await _invitation(token, user)
    row.status, row.responded_at = InvitationStatus.REJECTED, utcnow()
    await row.save()
