"""Running the site: numbers, submissions, people, settings, history and certificates."""
import secrets
from typing import Any, Optional
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, HTTPException, Query, Request
from pymongo.errors import DuplicateKeyError

from app.api.v1.auth import end_sessions
from app.api.v1.shared import contains, find_event, paged, people
from app.core.raw import Raw
from app.core.config import settings
from app.core.deps import EventAdmin, Moderator, Open, SuperAdmin, platform_settings
from app.email import email_service
from app.models import (
    ROLES, AuditLog, Certificate, Challenge, Event, EventStatus, NotificationType, PlatformSettings, Solve, Submission,
    SubmissionResult, Team, TeamMember, User,
)
from app.schemas import schemas as s
from app.services import scoring
from app.services.audit import record
from app.services.notify import notify

router = APIRouter(prefix="/admin", tags=["Administration"])
certificates = APIRouter(prefix="/certificates", tags=["Certificates"], dependencies=[Open])
public = APIRouter(prefix="/settings", tags=["Settings"])


@public.get("/public")
async def public_settings():
    p = await platform_settings()
    return {"platform_name": p.platform_name, "registration_open": p.registration_open and not p.maintenance_mode,
            "maintenance_mode": p.maintenance_mode, "email_enabled": settings.email_enabled}


@router.get("/stats")
async def stats(user: Moderator):
    events = await Event.find({"status": {"$ne": "draft"}}).to_list()
    return {"events": len(events), "live_events": sum(e.phase == EventStatus.LIVE for e in events),
            "users": await User.count(), "teams": await Team.count(), "challenges": await Challenge.count(),
            "submissions": await Submission.count(), "solves": await Solve.count()}


@router.get("/submissions")
async def submissions(user: Moderator, page: int = Query(1, ge=1), per_page: int = Query(50, ge=1, le=200),
                      result: Optional[SubmissionResult] = None, event_id: Optional[UUID] = None):
    query: dict[str, Any] = {}
    if result:
        query["result"] = result.value
    if event_id:
        query["event_id"] = event_id
    rows = await Submission.find(query).sort("-created_at").skip((page - 1) * per_page).limit(per_page).to_list()
    names = {c.id: c.name for c in await Challenge.find({"_id": {"$in": list({r.challenge_id for r in rows})}}).to_list()}
    teams = {t.id: t.name for t in await Team.find({"_id": {"$in": list({r.team_id for r in rows if r.team_id})}}).to_list()}
    who = await people(r.user_id for r in rows)
    items = [{"id": r.id, "challenge": names.get(r.challenge_id), "team": teams.get(r.team_id),
              "user": who.get(r.user_id, {}).get("username"), "text": r.submitted_flag_preview if r.result == "incorrect" else None,
              "result": r.result, "ip_address": r.ip_address, "created_at": r.created_at} for r in rows]
    return paged(items, await Submission.find(query).count(), page, per_page)


@router.get("/audit-logs")
async def audit_logs(user: SuperAdmin, page: int = Query(1, ge=1), per_page: int = Query(50, ge=1, le=200), search: str = ""):
    query = {"action": contains(search)} if search.strip() else {}
    rows = await AuditLog.find(query).sort("-created_at").skip((page - 1) * per_page).limit(per_page).to_list()
    who = await people(r.actor_id for r in rows if r.actor_id)
    items = [{"id": r.id, "actor": who.get(r.actor_id, {}).get("username"), "action": r.action, "kind": r.resource_type,
              "target": r.resource_id, "details": r.extra_data, "ip_address": r.ip_address, "created_at": r.created_at} for r in rows]
    return paged(items, await AuditLog.find(query).count(), page, per_page)


@router.get("/users")
async def users(user: SuperAdmin, page: int = Query(1, ge=1), per_page: int = Query(50, ge=1, le=100), search: str = ""):
    query = {"$or": [{"username": contains(search)}, {"email": contains(search)}]} if search.strip() else {}
    rows = await User.find(query).sort("-created_at").skip((page - 1) * per_page).limit(per_page).to_list()
    items = [{"id": u.id, "username": u.username, "email": u.email, "display_name": u.display_name, "is_active": u.is_active,
              "is_verified": u.is_verified, "totp_enabled": u.totp_enabled, "roles": u.roles, "created_at": u.created_at,
              "last_login_at": u.last_login_at} for u in rows]
    return paged(items, await User.find(query).count(), page, per_page)


@router.patch("/users/{user_id}")
async def update_user(user_id: UUID, body: s.UserAdminUpdate, user: SuperAdmin, request: Request):
    target = await User.get(user_id)
    if not target:
        raise HTTPException(404, "This account was not found")
    changes: dict[str, Any] = {}
    if body.roles is not None:
        if not set(body.roles) <= set(ROLES):
            raise HTTPException(400, "Unknown role")
        changes["roles"] = sorted(set(body.roles) | {"participant"})
    if body.is_active is not None:
        changes["is_active"] = body.is_active
    if target.id == user.id and (changes.get("is_active") is False or "super_admin" not in changes.get("roles", ["super_admin"])):
        raise HTTPException(400, "You cannot suspend yourself or take away your own administrator role")
    if changes:
        await Raw(User).update({"_id": user_id}, {"$set": changes})
        if changes.get("is_active") is False:
            await end_sessions(user_id)
        await record("user.update", request, user, "user", user_id, **changes)
    return {"id": user_id, "is_active": changes.get("is_active", target.is_active), "roles": changes.get("roles", target.roles)}


@router.get("/settings")
async def get_settings(user: SuperAdmin):
    p = await platform_settings(fresh=True)
    return {**p.model_dump(exclude={"id", "revision_id"}), "email_enabled": settings.email_enabled, "storage": settings.storage}


@router.patch("/settings")
async def update_settings(body: s.SettingsUpdate, user: SuperAdmin, request: Request):
    changes = body.model_dump(exclude_none=True)
    if changes.get("email_verification_required") and not settings.email_enabled:
        raise HTTPException(400, "Set RESEND_API_KEY on the server first. Without email, nobody could confirm an address")
    if changes:
        defaults = PlatformSettings().model_dump(exclude={"id", "revision_id", *changes})
        await Raw(PlatformSettings).upsert({"_id": "platform"}, {"$set": changes, "$setOnInsert": defaults})
        await record("settings.update", request, user, "platform", "platform", **changes)
    return await get_settings(user)


# ── Certificates ─────────────────────────────────────────────────────────────

@certificates.get("/{uid}")
async def verify_certificate(uid: str):
    cert = await Certificate.find_one({"certificate_uid": uid})
    if not cert:
        raise HTTPException(404, "There is no certificate with this number")
    user, event = await User.get(cert.user_id), await Event.get(cert.event_id)
    team = await Team.get(cert.team_id) if cert.team_id else None
    return {"uid": uid, "participant": (user.display_name or user.username) if user else "A former player",
            "team": team.name if team else None, "event": event.name if event else "A past event",
            "ended": event.end_date if event else None, "rank": cert.rank, "score": cert.score,
            "solve_count": cert.solve_count, "generated_at": cert.generated_at}


@certificates.post("/events/{event_id}/generate", status_code=201)
async def generate_certificates(event_id: UUID, user: EventAdmin, request: Request, tasks: BackgroundTasks):
    """For everyone on a team that scored. Safe to run again: nobody gets two."""
    event = await find_event(event_id, user)
    if event.phase not in (EventStatus.ENDED, EventStatus.ARCHIVED):
        raise HTTPException(400, "Wait until the event has ended")
    made = 0
    for row in await scoring.board(event, show_live=True):
        if not row["solves"]:
            continue
        for member in await TeamMember.find({"team_id": row["team_id"]}).to_list():
            uid = secrets.token_urlsafe(16)
            try:
                await Certificate(event_id=event_id, user_id=member.user_id, team_id=row["team_id"], rank=row["rank"],
                                  score=row["points"], solve_count=row["solves"], certificate_uid=uid).insert()
            except DuplicateKeyError:
                continue
            made += 1
            await notify([member.user_id], NotificationType.CERTIFICATE_READY, f"Your certificate for {event.name}",
                         f"Place {row['rank']} with {row['points']} points", f"/certificates/{uid}")
            player = await User.get(member.user_id)
            if player:
                tasks.add_task(email_service.certificate, player.email, player.display_name or player.username,
                               event.name, row["rank"], uid)
    await record("certificate.generate", request, user, "event", event_id, made=made)
    return {"made": made}
