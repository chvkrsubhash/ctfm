"""Challenges, their flags, hints and files, and submitting a flag."""
import uuid
from typing import Any, Optional
from uuid import UUID

from fastapi import APIRouter, File, HTTPException, Request, UploadFile
from fastapi.responses import StreamingResponse
from pymongo.errors import DuplicateKeyError
from slugify import slugify
from urllib.parse import quote

from app.api.v1.shared import find_challenge, find_event, is_approved, may_see_challenges, my_team, own_challenge
from app.core.raw import Raw
from app.core.config import settings
from app.core.deps import Author, CurrentUser, EventAdmin, Open, OptionalUser, is_organiser
from app.core.ratelimit import client_ip, hit
from app.core.security import file_token, hash_flag, read_token, utcnow, verify_flag
from app.models import (
    Category, Challenge, ChallengeFile, ChallengeFlag, ChallengeHint, ChallengeStatus, Event, EventStatus, HintUnlock,
    NotificationType, Solve, Submission, SubmissionResult, Team, TeamMember, User,
)
from app.schemas import schemas as s
from app.services import scoring
from app.services.audit import record
from app.services.notify import notify
from app.storage.storage_service import safe_filename, storage

event_router = APIRouter(prefix="/events/{event_id}", tags=["Challenges"], dependencies=[Open])
router = APIRouter(prefix="/challenges", tags=["Challenges"], dependencies=[Open])
files_router = APIRouter(prefix="/files", tags=["Challenges"])


# ── Categories ───────────────────────────────────────────────────────────────

@event_router.get("/categories")
async def list_categories(event_id: UUID, user: OptionalUser):
    await find_event(event_id, user)
    rows = await Category.find({"event_id": {"$in": [event_id, None]}}).sort("order_index", "name").to_list()
    return [{"id": c.id, "name": c.name, "color": c.color} for c in rows]


@event_router.post("/categories", status_code=201)
async def create_category(event_id: UUID, body: s.CategoryCreate, user: Author):
    await find_event(event_id, user)
    slug = slugify(body.name) or uuid.uuid4().hex[:8]
    if await Category.find_one({"event_id": event_id, "slug": slug}):
        raise HTTPException(409, "That category already exists")
    row = Category(event_id=event_id, slug=slug, **body.model_dump())
    await row.insert()
    return {"id": row.id, "name": row.name, "color": row.color}


@event_router.delete("/categories/{category_id}", status_code=204)
async def delete_category(event_id: UUID, category_id: UUID, user: EventAdmin):
    await Raw(Challenge).update_all(
        {"event_id": event_id, "category_id": category_id}, {"$set": {"category_id": None}})
    await Category.find({"_id": category_id, "event_id": event_id}).delete()


# ── Reading ──────────────────────────────────────────────────────────────────

async def _describe(challenges: list[Challenge], event: Event, user: Optional[User]) -> list[dict[str, Any]]:
    ids = [c.id for c in challenges]
    organiser = is_organiser(user)
    team = await my_team(event.id, user.id) if user else None
    solved = {x.challenge_id: x for x in await Solve.find({"team_id": team.id}).to_list()} if team else {}
    opened = {x.hint_id for x in await HintUnlock.find({"team_id": team.id}).to_list()} if team else set()
    categories = {c.id: c for c in await Category.find({"event_id": {"$in": [event.id, None]}}).to_list()}
    hints: dict[UUID, list] = {}
    for h in await ChallengeHint.find({"challenge_id": {"$in": ids}}).sort("order_index").to_list():
        seen = organiser or h.id in opened
        hints.setdefault(h.challenge_id, []).append(
            {"id": h.id, "cost": h.cost, "is_unlocked": seen, "content": h.content if seen else None})
    files: dict[UUID, list] = {}
    for f in await ChallengeFile.find({"challenge_id": {"$in": ids}}).to_list():
        files.setdefault(f.challenge_id, []).append(
            {"id": f.id, "name": f.original_filename, "size": f.file_size, "url": f"/api/v1/files/{f.id}?key={file_token(f.id)}"})
    flags: dict[UUID, list] = {}
    if organiser:
        for g in await ChallengeFlag.find({"challenge_id": {"$in": ids}}).to_list():
            flags.setdefault(g.challenge_id, []).append({"id": g.id, "is_case_sensitive": g.is_case_sensitive})
    out = []
    for c in challenges:
        category, solve = categories.get(c.category_id), solved.get(c.id)
        item = {"id": c.id, "name": c.name, "description": c.description, "points": c.points,
                "value": scoring.points_for(event, c, c.solve_count), "difficulty": c.difficulty, "solve_count": c.solve_count,
                "category": {"id": category.id, "name": category.name, "color": category.color} if category else None,
                "solved_for": solve.points_awarded if solve else None, "hints": hints.get(c.id, []), "files": files.get(c.id, [])}
        if organiser:
            item |= {"status": c.status, "flags": flags.get(c.id, []), "author_id": c.author_id}
        out.append(item)
    return out


@event_router.get("/challenges")
async def list_challenges(event_id: UUID, user: OptionalUser):
    event = await find_event(event_id, user)
    reason = await may_see_challenges(event, user)
    if reason:
        return {"closed": reason, "items": []}
    query: dict[str, Any] = {"event_id": event_id}
    if not is_organiser(user):
        query["status"] = ChallengeStatus.PUBLISHED.value
    rows = await Challenge.find(query).sort("points", "name").to_list()
    return {"closed": None, "items": await _describe(rows, event, user)}


@router.get("/{challenge_id}")
async def get_challenge(challenge_id: UUID, user: OptionalUser):
    challenge, event = await find_challenge(challenge_id, user)
    return (await _describe([challenge], event, user))[0]


@router.get("/{challenge_id}/solves")
async def solves(challenge_id: UUID, user: OptionalUser):
    """The first teams to solve it."""
    challenge, event = await find_challenge(challenge_id, user)
    if event.frozen_at and not is_organiser(user):
        return []
    rows = await Solve.find({"challenge_id": challenge.id}).sort("solved_at").limit(20).to_list()
    names = {t.id: t.name for t in await Team.find({"_id": {"$in": [r.team_id for r in rows]}, "is_disqualified": {"$ne": True}}).to_list()}
    return [{"team": names[r.team_id], "solved_at": r.solved_at, "points": r.points_awarded} for r in rows if r.team_id in names]


# ── Writing ──────────────────────────────────────────────────────────────────

async def _check_category(event_id: UUID, category_id: Optional[UUID]) -> None:
    if category_id and not await Category.find_one({"_id": category_id, "event_id": {"$in": [event_id, None]}}):
        raise HTTPException(400, "That category does not belong to this event")


@event_router.post("/challenges", status_code=201)
async def create_challenge(event_id: UUID, body: s.ChallengeCreate, user: Author, request: Request):
    event = await find_event(event_id, user)
    await _check_category(event_id, body.category_id)
    if body.status == ChallengeStatus.PUBLISHED and not body.flag:
        raise HTTPException(400, "Add a flag before you publish the challenge")
    data = body.model_dump(exclude={"flag", "is_case_sensitive"})
    challenge = Challenge(event_id=event_id, slug=slugify(body.name) or "challenge", author_id=user.id, **data)
    challenge.current_points = scoring.points_for(event, challenge, 0)
    await challenge.insert()
    if body.flag:
        await _add_flag(challenge, body.flag, body.is_case_sensitive)
    await record("challenge.create", request, user, "challenge", challenge.id, name=challenge.name)
    return (await _describe([challenge], event, user))[0]


async def _add_flag(challenge: Challenge, value: str, case_sensitive: bool) -> None:
    await ChallengeFlag(challenge_id=challenge.id, flag_value=await hash_flag(value, case_sensitive),
                        is_case_sensitive=case_sensitive).insert()


@router.patch("/{challenge_id}")
async def update_challenge(challenge_id: UUID, body: s.ChallengeUpdate, user: Author, request: Request):
    challenge = await own_challenge(challenge_id, user)
    changes = body.model_dump(exclude_unset=True)
    changes = {k: v for k, v in changes.items() if v is not None or k in ("description", "category_id")}
    await _check_category(challenge.event_id, changes.get("category_id"))
    if changes.get("status") == ChallengeStatus.PUBLISHED and not await ChallengeFlag.find_one({"challenge_id": challenge_id}):
        raise HTTPException(400, "Add a flag before you publish the challenge")
    await Raw(Challenge).update(
        {"_id": challenge_id}, {"$set": {**{k: getattr(v, "value", v) for k, v in changes.items()}, "updated_at": utcnow()}})
    event, challenge = await Event.get(challenge.event_id), await Challenge.get(challenge_id)
    await scoring.refresh_challenge(event, challenge)
    await record("challenge.update", request, user, "challenge", challenge_id, changed=sorted(changes))
    return (await _describe([await Challenge.get(challenge_id)], event, user))[0]


@router.delete("/{challenge_id}", status_code=204)
async def delete_challenge(challenge_id: UUID, user: Author, request: Request):
    """Also takes back the points that teams earned with it."""
    challenge = await own_challenge(challenge_id, user)
    for file in await ChallengeFile.find({"challenge_id": challenge_id}).to_list():
        await storage.delete(file.storage_key)
    for model in (ChallengeFlag, ChallengeHint, ChallengeFile, Solve, HintUnlock, Submission):
        await model.find({"challenge_id": challenge_id}).delete()
    await challenge.delete()
    scoring.forget(challenge.event_id)
    await record("challenge.delete", request, user, "challenge", challenge_id, name=challenge.name)


@router.post("/{challenge_id}/flags", status_code=201)
async def add_flag(challenge_id: UUID, body: s.FlagCreate, user: Author, request: Request):
    challenge = await own_challenge(challenge_id, user)
    if await ChallengeFlag.find({"challenge_id": challenge_id}).count() >= 10:
        raise HTTPException(400, "A challenge can have up to 10 flags")
    await _add_flag(challenge, body.flag_value, body.is_case_sensitive)
    await record("flag.create", request, user, "challenge", challenge_id)
    return {"message": "Flag added"}


@router.delete("/{challenge_id}/flags/{flag_id}", status_code=204)
async def delete_flag(challenge_id: UUID, flag_id: UUID, user: Author, request: Request):
    challenge = await own_challenge(challenge_id, user)
    if challenge.status == ChallengeStatus.PUBLISHED and await ChallengeFlag.find({"challenge_id": challenge_id}).count() <= 1:
        raise HTTPException(400, "A published challenge needs a flag. Add the new one first")
    await ChallengeFlag.find({"_id": flag_id, "challenge_id": challenge_id}).delete()
    await record("flag.delete", request, user, "challenge", challenge_id)


@router.post("/{challenge_id}/hints", status_code=201)
async def add_hint(challenge_id: UUID, body: s.HintCreate, user: Author):
    await own_challenge(challenge_id, user)
    order = await ChallengeHint.find({"challenge_id": challenge_id}).count()
    row = ChallengeHint(challenge_id=challenge_id, order_index=order, **body.model_dump())
    await row.insert()
    return {"id": row.id}


@router.delete("/{challenge_id}/hints/{hint_id}", status_code=204)
async def delete_hint(challenge_id: UUID, hint_id: UUID, user: Author):
    """Teams that paid for the hint get their points back."""
    challenge = await own_challenge(challenge_id, user)
    await ChallengeHint.find({"_id": hint_id, "challenge_id": challenge_id}).delete()
    await HintUnlock.find({"hint_id": hint_id}).delete()
    scoring.forget(challenge.event_id)


@router.post("/{challenge_id}/files", status_code=201)
async def upload_file(challenge_id: UUID, user: Author, request: Request, file: UploadFile = File(...)):
    await own_challenge(challenge_id, user)
    most = settings.MAX_UPLOAD_MB * 1024 * 1024
    data = await file.read(most + 1)
    if len(data) > most:
        raise HTTPException(413, f"Files can be up to {settings.MAX_UPLOAD_MB} MB")
    if not data:
        raise HTTPException(400, "The file is empty")
    name = safe_filename(file.filename)
    row = ChallengeFile(challenge_id=challenge_id, original_filename=name, storage_key=await storage.save(data, name),
                        file_size=len(data), mime_type="application/octet-stream", uploaded_by=user.id)
    await row.insert()
    await record("file.upload", request, user, "challenge", challenge_id, name=name)
    return {"id": row.id, "name": name, "size": len(data)}


@router.delete("/{challenge_id}/files/{file_id}", status_code=204)
async def delete_file(challenge_id: UUID, file_id: UUID, user: Author):
    await own_challenge(challenge_id, user)
    row = await ChallengeFile.find_one({"_id": file_id, "challenge_id": challenge_id})
    if row:
        await storage.delete(row.storage_key)
        await row.delete()


@files_router.get("/{file_id}")
async def download(file_id: UUID, key: str = ""):
    """The key comes with the challenge, so only people who may see it can download."""
    claims = read_token(key, "file")
    row = await ChallengeFile.get(file_id) if claims and claims["sub"] == str(file_id) else None
    if not row:
        raise HTTPException(404, "This link has ended. Reload the challenge and try again")
    try:
        body = await storage.read(row.storage_key)
    except FileNotFoundError:
        raise HTTPException(404, "The file is missing. Tell an organiser") from None
    # Always a download, never shown as a page: challenge files are often hostile on purpose.
    return StreamingResponse(body, media_type="application/octet-stream", headers={
        "Content-Disposition": f"attachment; filename*=UTF-8''{quote(row.original_filename)}",
        "Content-Length": str(row.file_size), "Cache-Control": "private, no-store",
        "Content-Security-Policy": "sandbox; default-src 'none'"})


# ── Playing ──────────────────────────────────────────────────────────────────

async def _playing_team(challenge_id: UUID, user: User) -> tuple[Challenge, Event, Team]:
    challenge, event = await find_challenge(challenge_id, user)
    if is_organiser(user):
        raise HTTPException(403, "Organisers can see the flags, so they cannot compete")
    if event.phase != EventStatus.LIVE:
        raise HTTPException(400, "The event is not running right now")
    if not await is_approved(event.id, user):
        raise HTTPException(403, "Register for the event first")
    team = await my_team(event.id, user.id)
    if not team:
        raise HTTPException(403, "Make a team or join one first")
    if team.is_disqualified:
        raise HTTPException(403, "Your team was disqualified")
    return challenge, event, team


@router.post("/{challenge_id}/submit")
async def submit(challenge_id: UUID, body: s.FlagSubmit, user: CurrentUser, request: Request):
    challenge, event, team = await _playing_team(challenge_id, user)

    async def log(result: SubmissionResult, preview: str) -> Submission:
        row = Submission(challenge_id=challenge_id, event_id=event.id, user_id=user.id, team_id=team.id, result=result,
                         submitted_flag_preview=preview, ip_address=client_ip(request),
                         user_agent=(request.headers.get("user-agent") or "")[:300])
        await row.insert()
        return row

    if await Solve.find_one({"challenge_id": challenge_id, "team_id": team.id}):
        return {"result": SubmissionResult.ALREADY_SOLVED, "message": "Your team already solved this"}
    if not await hit("flag", f"{team.id}:{challenge_id}", event.submission_rate_limit, 60):
        await log(SubmissionResult.RATE_LIMITED, "")
        return {"result": SubmissionResult.RATE_LIMITED,
                "message": f"Too many tries. You get {event.submission_rate_limit} a minute, so wait a moment"}

    flags = await ChallengeFlag.find({"challenge_id": challenge_id}).to_list()
    correct = False
    for flag in flags:
        if await verify_flag(body.flag, flag.flag_value, flag.is_case_sensitive):
            correct = True
            break
    if not correct:
        await log(SubmissionResult.INCORRECT, body.flag[:100])
        return {"result": SubmissionResult.INCORRECT, "message": "Not the flag. Keep looking"}

    before = await Solve.find({"challenge_id": challenge_id}).count()
    points = scoring.points_for(event, challenge, before)
    # The flag itself is not stored: people who review submissions should not collect answers.
    entry = await log(SubmissionResult.CORRECT, "")
    try:
        await Solve(challenge_id=challenge_id, event_id=event.id, team_id=team.id, user_id=user.id,
                    submission_id=entry.id, points_awarded=points).insert()
    except DuplicateKeyError:                          # a teammate was a moment faster
        await entry.delete()
        return {"result": SubmissionResult.ALREADY_SOLVED, "message": "Your team already solved this"}
    await scoring.refresh_challenge(event, challenge)
    scoring.forget(event.id)
    mates = [m.user_id for m in await TeamMember.find({"team_id": team.id}).to_list() if m.user_id != user.id]
    await notify(mates, NotificationType.CHALLENGE_SOLVED, f"{user.display_name or user.username} solved {challenge.name}",
                 f"{points} points for {team.name}", f"/events/{event.slug}?tab=challenges")
    return {"result": SubmissionResult.CORRECT, "message": "Correct", "points": points, "first": before == 0}


@router.post("/{challenge_id}/hints/{hint_id}/unlock")
async def unlock_hint(challenge_id: UUID, hint_id: UUID, user: CurrentUser):
    challenge, event, team = await _playing_team(challenge_id, user)
    hint = await ChallengeHint.find_one({"_id": hint_id, "challenge_id": challenge_id})
    if not hint:
        raise HTTPException(404, "This hint was not found")
    ours = {"hint_id": hint_id, "team_id": team.id}
    if not await HintUnlock.find_one(ours):
        row = HintUnlock(event_id=event.id, challenge_id=challenge_id, hint_id=hint_id, team_id=team.id,
                         user_id=user.id, points_deducted=hint.cost)
        try:
            # Pay first and look at what is left, so two hints bought at once cannot cost more than the team has
            await row.insert()
        except DuplicateKeyError:
            pass                                       # a teammate opened it a moment earlier
        else:
            left = await scoring.team_points(event, team.id) if hint.cost else 0
            if left < 0:
                await row.delete()
                raise HTTPException(400, f"This hint costs {hint.cost} points and your team has {max(left + hint.cost, 0)}")
        scoring.forget(event.id)
    return {"content": hint.content}
