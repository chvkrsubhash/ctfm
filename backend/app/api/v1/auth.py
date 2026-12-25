"""Accounts: sign up, sign in, passwords, email confirmation and two-factor codes."""
from datetime import timedelta
from typing import Optional
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Cookie, HTTPException, Request, Response
from pymongo.errors import DuplicateKeyError

from app.core import security
from app.core.raw import Raw, as_uuid
from app.core.config import settings
from app.core.deps import CurrentUser, platform_settings
from app.core.ratelimit import client_ip, limit
from app.email import email_service
from app.models import EmailVerificationToken, PasswordResetToken, User, UserSession
from app.schemas import schemas as s
from app.services.audit import record

router = APIRouter(prefix="/auth", tags=["Accounts"])

REFRESH = "refresh_token"
MARKER = "signed_in"             # holds no secret; tells the pages that someone is signed in
GRACE = timedelta(seconds=30)    # two open tabs may refresh at the same moment
DEMO_PASSWORDS = {"superadmin": "Admin@1234!", "eventadmin": "Event@1234!", "challengeauthor": "Author@1234!",
                  "moderator": "Mod@12345!", "alice": "Alice@1234!", "bob": "Bob@12345!"}


def _set_cookies(response: Response, token: str) -> None:
    age = settings.JWT_REFRESH_TOKEN_EXPIRE_DAYS * 86400
    secure = settings.COOKIE_SECURE or settings.is_production
    response.set_cookie(REFRESH, token, max_age=age, httponly=True, secure=secure, samesite="lax", path="/api/v1/auth")
    response.set_cookie(MARKER, "1", max_age=age, secure=secure, samesite="lax", path="/")


def _clear_cookies(response: Response) -> None:
    response.delete_cookie(REFRESH, path="/api/v1/auth")
    response.delete_cookie(REFRESH, path="/")          # where the first version put it
    response.delete_cookie(MARKER, path="/")


async def _start_session(user: User, request: Request, response: Response) -> dict:
    token, jti, ends = security.refresh_token(user.id)
    await UserSession(user_id=user.id, token_jti=jti, expires_at=ends, ip_address=client_ip(request),
                      user_agent=(request.headers.get("user-agent") or "")[:300]).insert()
    _set_cookies(response, token)
    return {"access_token": security.access_token(user.id, user.token_version), "token_type": "bearer"}


async def end_sessions(user_id: UUID) -> None:
    """Sign the account out everywhere, at once."""
    await Raw(UserSession).update_all({"user_id": user_id}, {"$set": {"is_revoked": True}})
    await Raw(User).update({"_id": user_id}, {"$inc": {"token_version": 1}})


async def _change_password(user: User, password: str) -> None:
    await Raw(User).update(
        {"_id": user.id}, {"$set": {"hashed_password": await security.hash_password(password)}})
    await end_sessions(user.id)


async def _new_mail_token(model, user: User, lifetime: timedelta) -> str:
    """Only the newest link works. The database holds a hash, not the link itself."""
    await model.find({"user_id": user.id}).delete()
    raw = security.new_token()
    await model(user_id=user.id, token_hash=security.token_hash(raw), expires_at=security.utcnow() + lifetime).insert()
    return raw


async def _use_mail_token(model, raw: str) -> UUID:
    row = await Raw(model).take({"token_hash": security.token_hash(raw)})
    if not row or row.get("used_at") or security.aware(row["expires_at"]) < security.utcnow():
        raise HTTPException(400, "This link has expired or was already used. Ask for a new one")
    return as_uuid(row["user_id"])


@router.post("/register", status_code=201)
async def register(body: s.Register, request: Request, tasks: BackgroundTasks):
    platform = await platform_settings()
    if not platform.registration_open or platform.maintenance_mode:
        raise HTTPException(403, "Sign-up is closed right now")
    await limit("register", client_ip(request), 10, 3600)
    email = body.email.lower()
    taken = HTTPException(409, "That email or username is already in use")
    if await User.find_one({"$or": [{"email": email}, {"username": body.username}]}):
        raise taken
    user = User(email=email, username=body.username, display_name=(body.display_name or "").strip() or None,
                hashed_password=await security.hash_password(body.password))
    try:
        await user.insert()
    except DuplicateKeyError:
        raise taken from None
    token = await _new_mail_token(EmailVerificationToken, user, timedelta(hours=24))
    tasks.add_task(email_service.verification, user.email, user.display_name or user.username, token)
    await record("user.register", request, user, "user", user.id)
    return {"message": "Account created", "email_sent": settings.email_enabled}


@router.post("/login")
async def login(body: s.Login, request: Request, response: Response):
    who = body.identifier.strip().lower()
    await limit("login-address", client_ip(request), 60, 900)
    await limit("login-account", who, 10, 900)
    wrong = HTTPException(401, "The username or password is not right")
    user = await User.find_one({"$or": [{"email": who}, {"username": who}]})
    if user is None:
        await security.waste_time_on(body.password)
    if user is None or not await security.verify_password(body.password, user.hashed_password):
        await record("user.login.failed", request, None, "user", who)
        raise wrong
    if not user.is_active:
        raise HTTPException(403, "This account is suspended")
    if settings.is_production and DEMO_PASSWORDS.get(user.username) == body.password:
        raise HTTPException(403, "This is a demo password that anyone can read in the public code. "
                                 "Set SUPERADMIN_PASSWORD on the server, or reset the password by email")
    if user.totp_enabled:
        if not body.totp_code:
            raise HTTPException(401, "Enter the code from your authenticator app", headers={"X-2FA-Required": "true"})
        await _check_second_factor(user, body.totp_code)

    changes = {"last_login_at": security.utcnow()}
    if security.needs_rehash(user.hashed_password):
        changes["hashed_password"] = await security.hash_password(body.password)
    await Raw(User).update({"_id": user.id}, {"$set": changes})
    await record("user.login", request, user, "user", user.id)
    return await _start_session(user, request, response)


async def _check_second_factor(user: User, code: str) -> None:
    code = code.replace(" ", "").replace("-", "").upper()
    users = Raw(User)
    step = security.totp_step(user.totp_secret, code) if len(code) == 6 else None
    if step is not None:
        # Moves forward only, so the same code cannot be used twice.
        done = await users.update({"_id": user.id, "last_totp_step": {"$not": {"$gte": step}}},
                                      {"$set": {"last_totp_step": step}})
        if done:
            return
        raise HTTPException(401, "That code was just used. Wait for the next one")
    for stored in user.backup_codes or []:
        if len(code) == 10 and await security.verify_password(code, stored):
            done = await users.update({"_id": user.id, "backup_codes": stored}, {"$pull": {"backup_codes": stored}})
            if done:
                return
    raise HTTPException(401, "That code is not right", headers={"X-2FA-Required": "true"})


@router.post("/refresh")
async def refresh(request: Request, response: Response, refresh_token: Optional[str] = Cookie(default=None)):
    """Swap the cookie for a new one. A stolen, already swapped cookie signs everyone out."""
    ended = HTTPException(401, "Please sign in again")
    claims = security.read_token(refresh_token, "refresh") if refresh_token else None
    if not claims:
        raise ended
    sessions, now = Raw(UserSession), security.utcnow()
    row = await sessions.change_and_get_old(
        {"token_jti": claims.get("jti"), "is_revoked": False, "rotated_at": None}, {"$set": {"rotated_at": now}})
    if row is None:
        row = await sessions.find({"token_jti": claims.get("jti")})
        if row is None or row["is_revoked"]:
            raise ended
        if now - security.aware(row["rotated_at"]) > GRACE:
            await end_sessions(UUID(claims["sub"]))
            await record("user.session.reused", request, None, "user", claims["sub"])
            raise ended
    user = await User.get(UUID(claims["sub"]))
    if not user or not user.is_active:
        raise ended
    return await _start_session(user, request, response)


@router.post("/logout", status_code=204)
async def logout(response: Response, refresh_token: Optional[str] = Cookie(default=None)):
    claims = security.read_token(refresh_token, "refresh") if refresh_token else None
    if claims:
        await Raw(UserSession).update(
            {"token_jti": claims.get("jti")}, {"$set": {"is_revoked": True}})
    _clear_cookies(response)


# ── Email ────────────────────────────────────────────────────────────────────

@router.post("/verify-email")
async def verify_email(body: s.Token, request: Request):
    await limit("mail-token", client_ip(request), 30, 3600)
    user_id = await _use_mail_token(EmailVerificationToken, body.token)
    await Raw(User).update({"_id": user_id}, {"$set": {"is_verified": True}})
    return {"message": "Your email is confirmed"}


@router.post("/resend-verification")
async def resend_verification(user: CurrentUser, tasks: BackgroundTasks):
    if user.is_verified:
        return {"message": "Your email is already confirmed"}
    if not settings.email_enabled:
        raise HTTPException(503, "This site cannot send email yet. Ask an organiser")
    await limit("verify", str(user.id), 5, 3600)
    token = await _new_mail_token(EmailVerificationToken, user, timedelta(hours=24))
    tasks.add_task(email_service.verification, user.email, user.display_name or user.username, token)
    return {"message": f"Sent to {user.email}"}


@router.post("/forgot-password")
async def forgot_password(body: s.Email, request: Request, tasks: BackgroundTasks):
    if not settings.email_enabled:
        raise HTTPException(503, "This site cannot send email yet. Ask an organiser to reset your password")
    await limit("forgot-address", client_ip(request), 20, 3600)
    await limit("forgot-account", body.email.lower(), 5, 3600)
    tasks.add_task(_send_reset, body.email.lower())        # later, so timing reveals nothing
    return {"message": "If that address has an account, a link is on its way"}


async def _send_reset(email: str) -> None:
    user = await User.find_one({"email": email})
    if user and user.is_active:
        token = await _new_mail_token(PasswordResetToken, user, timedelta(hours=1))
        await email_service.password_reset(user.email, user.display_name or user.username, token)


@router.post("/reset-password")
async def reset_password(body: s.ResetPassword, request: Request):
    await limit("mail-token", client_ip(request), 30, 3600)
    user = await User.get(await _use_mail_token(PasswordResetToken, body.token))
    if not user:
        raise HTTPException(400, "This account no longer exists")
    await _change_password(user, body.new_password)
    await record("user.password_reset", request, user, "user", user.id)
    return {"message": "Your password is changed. Sign in with the new one"}


@router.post("/change-password")
async def change_password(body: s.ChangePassword, user: CurrentUser, request: Request, response: Response):
    await limit("password", str(user.id), 10, 900)
    if not await security.verify_password(body.current_password, user.hashed_password):
        raise HTTPException(400, "Your current password is not right")
    await _change_password(user, body.new_password)
    await record("user.password_change", request, user, "user", user.id)
    return await _start_session(await User.get(user.id), request, response)     # stay signed in here


# ── Two-factor codes ─────────────────────────────────────────────────────────

@router.post("/2fa/setup")
async def totp_setup(user: CurrentUser):
    if user.totp_enabled:
        raise HTTPException(400, "Two-factor sign-in is already on")
    secret = security.new_totp_secret()
    await Raw(User).update({"_id": user.id}, {"$set": {"pending_totp_secret": secret}})
    return {"secret": secret, "qr_code": security.totp_qr(secret, user.username)}


@router.post("/2fa/confirm")
async def totp_confirm(body: s.Code, user: CurrentUser, request: Request):
    await limit("2fa", str(user.id), 10, 900)
    if user.totp_enabled or not user.pending_totp_secret:
        raise HTTPException(400, "Start the set-up again")
    step = security.totp_step(user.pending_totp_secret, body.code)
    if step is None:
        raise HTTPException(400, "That code is not right. Check that the clock on your phone is correct")
    codes = security.new_backup_codes()
    await Raw(User).update({"_id": user.id}, {"$set": {
        "totp_secret": user.pending_totp_secret, "totp_enabled": True, "pending_totp_secret": None,
        "last_totp_step": step, "backup_codes": [await security.hash_password(c) for c in codes]}})
    await record("user.2fa.on", request, user, "user", user.id)
    return {"backup_codes": codes}


@router.post("/2fa/disable")
async def totp_disable(body: s.ConfirmPassword, user: CurrentUser, request: Request):
    await limit("password", str(user.id), 10, 900)
    if not await security.verify_password(body.password, user.hashed_password):
        raise HTTPException(400, "Your password is not right")
    await Raw(User).update({"_id": user.id}, {"$set": {
        "totp_enabled": False, "totp_secret": None, "pending_totp_secret": None, "backup_codes": None}})
    await record("user.2fa.off", request, user, "user", user.id)
    return {"message": "Two-factor sign-in is off"}
