"""Signing up and in, and everything that protects an account."""
import asyncio
from datetime import timedelta

import pyotp
import pytest

from app.api.v1 import auth
from app.core import security
from app.core.raw import Raw
from app.core.config import Settings, settings
from app.email import email_service
from app.models import EmailVerificationToken, PasswordResetToken, User, UserSession
from tests.conftest import PASSWORD

NEW = {"email": "Ann@Example.com", "username": "Ann_1", "password": "Str0ngEnough"}


async def test_sign_up_and_in(player):
    p = await player()
    await p.post("/auth/register", NEW, 201)
    p.name = "ann@example.com"
    await p.login("Str0ngEnough")
    me = await p.get("/users/me")
    assert me["username"] == "ann_1" and me["roles"] == ["participant"]


async def test_no_secret_is_ever_sent(player):
    p = await player("ann")
    text = str(await p.get("/users/me")) + str(await p.patch("/users/me", {"bio": "hi"})) + str(await p.get("/users/ann"))
    assert "hashed_password" not in text and "argon2" not in text and "totp_secret" not in text
    assert "@example.com" not in str(await p.get("/users/ann"))


async def test_nobody_can_give_themselves_a_role(player):
    p = await player()
    await p.post("/auth/register", {**NEW, "roles": ["super_admin"], "is_verified": True}, 201)
    user = await User.find_one({"username": "ann_1"})
    assert user.roles == ["participant"] and not user.is_verified
    p = await player("bob")
    await p.patch("/users/me", {"roles": ["super_admin"], "is_active": False, "display_name": "B"})
    assert (await p.get("/users/me"))["roles"] == ["participant"]


@pytest.mark.parametrize("change", [
    {"password": "short1A"}, {"password": "nocapitals1"}, {"password": "NoNumbersHere"}, {"email": "nope"},
    {"username": "a"}, {"username": "has space"}, {"username": "<script>"}, {"username": {"$ne": 1}}, {"password": None}])
async def test_sign_up_rules(player, change):
    p = await player()
    assert isinstance((await p.post("/auth/register", {**NEW, **change}, 422))["detail"], str)


async def test_duplicates_even_at_the_same_moment(player):
    p = await player()
    replies = await asyncio.gather(*[p.call("POST", "/auth/register", NEW) for _ in range(4)])
    assert sum("message" in r for r in replies) == 1
    assert await User.find({"email": "ann@example.com"}).count() == 1


async def test_guessing_is_limited(player):
    p = await player("ann")
    for _ in range(9):
        await p.login("wrong", 401)
    assert (await p.login("wrong", 429))["detail"].startswith("Too many attempts")
    p.http.headers["X-Forwarded-For"] = "9.9.9.9"
    await p.login(expect=429)


async def test_a_made_up_address_does_not_help(player):
    p = await player()
    for i in range(60):
        p.http.headers["X-Forwarded-For"] = f"1.2.3.{i}, 8.8.8.8"
        await p.post("/auth/login", {"identifier": f"user{i}", "password": "x"}, 401)
    await p.post("/auth/login", {"identifier": "another", "password": "x"}, 429)


@pytest.mark.parametrize("who", [{"$ne": None}, {"$gt": ""}, ["a"], None])
async def test_query_objects_are_refused(player, who):
    p = await player("ann")
    await p.post("/auth/login", {"identifier": who, "password": PASSWORD}, 422)
    await p.post("/auth/login", {"identifier": "ann", "password": who}, 422)


async def test_cookies(player):
    p = await player("ann")
    reply = await p.http.post("/auth/login", json={"identifier": "ann", "password": PASSWORD})
    refresh = next(c for c in reply.headers.get_list("set-cookie") if c.startswith("refresh_token"))
    assert "HttpOnly" in refresh and "samesite=lax" in refresh.lower() and "Path=/api/v1/auth" in refresh
    assert "refresh_token" not in reply.json()


async def test_refresh_swaps_the_cookie_and_notices_theft(player):
    p = await player("ann")
    stolen = p.http.cookies.get("refresh_token")
    p.use((await p.post("/auth/refresh"))["access_token"])
    thief = await player()
    thief.http.cookies.set("refresh_token", stolen)
    row = await UserSession.find_one({"rotated_at": {"$ne": None}})
    await Raw(UserSession).update({"_id": row.id}, {"$set": {"rotated_at": security.utcnow() - timedelta(minutes=5)}})
    await thief.post("/auth/refresh", expect=401)
    await p.get("/users/me", 401)                       # everyone is signed out
    await p.post("/auth/refresh", expect=401)


async def test_two_tabs_may_refresh_together(player):
    p = await player("ann")
    cookie = p.http.cookies.get("refresh_token")
    other = await player()
    other.http.cookies.set("refresh_token", cookie)
    await p.post("/auth/refresh")
    await other.post("/auth/refresh")


async def test_sign_out(player):
    p = await player("ann")
    cookie = p.http.cookies.get("refresh_token")
    await p.post("/auth/logout", expect=204)
    p.http.cookies.set("refresh_token", cookie)
    await p.post("/auth/refresh", expect=401)


async def test_changing_the_password_ends_other_sign_ins(player):
    p, other = await player("ann"), await player()
    other.name = "ann"
    await other.login()
    await p.post("/auth/change-password", {"current_password": "wrong", "new_password": "An0therOne"}, 400)
    await p.post("/auth/change-password", {"current_password": PASSWORD, "new_password": "weak"}, 422)
    p.use((await p.post("/auth/change-password", {"current_password": PASSWORD, "new_password": "An0therOne"}))["access_token"])
    await p.get("/users/me")
    await other.get("/users/me", 401)
    await other.post("/auth/refresh", expect=401)
    await other.login("An0therOne")


@pytest.mark.parametrize("token", ["", "x", "a.b.c"])
async def test_forged_tokens(player, token):
    p = await player()
    p.use(token)
    await p.get("/users/me", 401)


async def test_other_kinds_of_token_do_not_sign_in(player):
    p = await player("ann")
    user = await User.find_one({"username": "ann"})
    for token in (security.refresh_token(user.id)[0], security.file_token(user.id)):
        p.use(token)
        await p.get("/users/me", 401)


@pytest.fixture
def mail(monkeypatch):
    sent = []

    async def fake(to, subject, title, lines, button=None):
        sent.append((to, button[1] if button else None))
        return True
    monkeypatch.setattr(settings, "RESEND_API_KEY", "re_test")
    monkeypatch.setattr(email_service, "send", fake)
    return sent


async def test_password_reset(player, mail):
    p = await player("ann")
    known, unknown = [await p.post("/auth/forgot-password", {"email": e}) for e in ("ann@example.com", "no@example.com")]
    assert known == unknown and len(mail) == 1
    token = mail[0][1].split("token=")[1]
    assert token not in str(await PasswordResetToken.find_all().to_list())
    await p.post("/auth/reset-password", {"token": token, "new_password": "weak"}, 422)
    replies = await asyncio.gather(*[p.call("POST", "/auth/reset-password", {"token": token, "new_password": "N3wPassword"}) for _ in range(3)])
    assert sum("changed" in r.get("message", "") for r in replies) == 1
    await p.get("/users/me", 401)
    await p.login("N3wPassword")


async def test_reset_links_end(player, mail):
    p = await player("ann")
    await p.post("/auth/forgot-password", {"email": "ann@example.com"})
    await Raw(PasswordResetToken).update_all({}, {"$set": {"expires_at": security.utcnow() - timedelta(minutes=1)}})
    await p.post("/auth/reset-password", {"token": mail[0][1].split("token=")[1], "new_password": "N3wPassword"}, 400)


async def test_email_confirmation(player, mail):
    p = await player()
    await p.post("/auth/register", NEW, 201)
    token = mail[0][1].split("token=")[1]
    assert "/verify-email?token=" in mail[0][1]
    await p.post("/auth/verify-email", {"token": token})
    assert (await User.find_one({"username": "ann_1"})).is_verified
    await p.post("/auth/verify-email", {"token": token}, 400)
    assert await EmailVerificationToken.count() == 0


async def test_without_email_the_site_says_so(player):
    p = await player("ann")
    assert "cannot send email" in (await p.post("/auth/forgot-password", {"email": "ann@example.com"}, 503))["detail"]


async def test_two_factor(player, monkeypatch):
    now = security.utcnow()                             # codes change every 30 seconds, so hold the clock
    monkeypatch.setattr(security, "utcnow", lambda: now)
    p = await player("ann")
    setup = await p.post("/auth/2fa/setup")
    assert setup["qr_code"].startswith("data:image/svg+xml;base64,")
    totp = pyotp.TOTP(setup["secret"])
    assert not (await p.get("/users/me"))["totp_enabled"]
    await p.post("/auth/2fa/confirm", {"code": "000000" if totp.at(now) != "000000" else "111111"}, 400)
    codes = (await p.post("/auth/2fa/confirm", {"code": totp.at(now)}))["backup_codes"]
    await p.post("/auth/2fa/setup", expect=400)         # cannot be replaced without turning it off
    other = await player()
    other.name = "ann"
    reply = await other.http.post("/auth/login", json={"identifier": "ann", "password": PASSWORD})
    assert reply.status_code == 401 and reply.headers["X-2FA-Required"] == "true"
    await other.login(totp_code=totp.at(now), expect=401)          # that one was used to confirm
    later = now + timedelta(seconds=30)
    await other.login(totp_code=totp.at(later))
    await other.login(totp_code=totp.at(later), expect=401)
    await other.login(totp_code=codes[0].lower())
    await other.login(totp_code=codes[0], expect=401)
    assert (await p.get("/users/me"))["backup_codes_left"] == 9
    await p.post("/auth/2fa/disable", {"password": "no"}, 400)
    await p.post("/auth/2fa/disable", {"password": PASSWORD})
    await other.login()


async def test_demo_passwords_are_refused_in_production(player, monkeypatch):
    p = await player("superadmin", "super_admin")
    await Raw(User).update({}, {"$set": {"hashed_password": await security.hash_password(auth.DEMO_PASSWORDS["superadmin"])}})
    monkeypatch.setattr(settings, "APP_ENV", "production")
    await p.login(auth.DEMO_PASSWORDS["superadmin"], 403)
    monkeypatch.setattr(settings, "SUPERADMIN_EMAIL", "me@site.com")
    monkeypatch.setattr(settings, "SUPERADMIN_PASSWORD", "MyOwnPassw0rd")
    from app.main import make_first_admin
    await make_first_admin()
    await p.login("MyOwnPassw0rd")


def test_production_needs_a_private_secret():
    for secret in ("CHANGE_ME_IN_PRODUCTION", "short", ""):
        with pytest.raises(RuntimeError):
            Settings(APP_ENV="production", JWT_SECRET=secret, _env_file=None).check()
    Settings(APP_ENV="production", JWT_SECRET="x" * 40, _env_file=None).check()


async def test_emails_escape_names(monkeypatch):
    seen = {}

    class Fake:
        def __init__(self, **k): pass
        async def __aenter__(self): return self
        async def __aexit__(self, *a): pass
        async def post(self, url, headers, json):
            seen.update(json)
            return type("R", (), {"status_code": 200, "text": ""})()
    monkeypatch.setattr(settings, "RESEND_API_KEY", "re_test")
    monkeypatch.setattr(email_service.httpx, "AsyncClient", Fake)
    await email_service.team_invitation("a@b.c", "x", '<img src=x>', 'T"\r\nBcc: all@b.c', "E", "tok")
    assert "<img" not in seen["html"] and "\n" not in seen["subject"]
