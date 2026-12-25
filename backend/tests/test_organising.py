"""Challenges, files, people and settings."""
import pytest

from app.core.raw import Raw
from app.models import AuditLog, Challenge, ChallengeFile, ChallengeFlag, EventRegistration, User


async def test_only_organisers_change_things(player, live):
    ann = await player("ann")
    anyone = await player()
    for p, code in ((ann, 403), (anyone, 401)):
        for method, path, body in (
                ("POST", "/events", {"name": "Mine"}), ("PATCH", live.path, {"status": "ended"}), ("DELETE", live.path, None),
                ("GET", f"{live.path}/registrations", None), ("POST", f"{live.path}/announcements", {"title": "a", "content": "b"}),
                ("POST", f"{live.path}/challenges", {"name": "Mine"}), ("PATCH", f"/challenges/{live.one}", {"points": 1}),
                ("DELETE", f"/challenges/{live.one}", None), ("POST", f"/challenges/{live.one}/flags", {"flag_value": "x"}),
                ("POST", f"/challenges/{live.one}/hints", {"content": "x"}), ("GET", "/admin/stats", None),
                ("GET", "/admin/users", None), ("GET", "/admin/submissions", None), ("GET", "/admin/audit-logs", None),
                ("PATCH", "/admin/settings", {"registration_open": False}), ("PATCH", f"/admin/users/{ann.id}", {"roles": ["super_admin"]}),
                ("POST", f"/certificates/events/{live.id}/generate", {})):
            await p.call(method, path, body, expect=code)


async def test_authors_keep_to_their_own_challenges(player, live):
    author = await player("author", "challenge_author")
    mine = await author.post(f"{live.path}/challenges", {"name": "Mine", "flag": "flag{m}"}, 201)
    await author.patch(f"/challenges/{mine['id']}", {"points": 50})
    await author.patch(f"/challenges/{live.one}", {"points": 50}, 403)
    await author.delete(f"/challenges/{live.one}", 403)
    await author.get("/admin/users", 403)


async def test_categories(boss, live):
    web = await boss.post(f"{live.path}/categories", {"name": "Web", "color": "#1155FF"}, 201)
    await boss.post(f"{live.path}/categories", {"name": "web"}, 409)
    made = await boss.post(f"{live.path}/challenges", {"name": "In web", "category_id": web["id"], "flag": "f"}, 201)
    assert made["category"]["name"] == "Web"
    other = await boss.post("/events", {"name": "Other"}, 201)
    await boss.post(f"/events/{other['id']}/challenges", {"name": "Wrong", "category_id": web["id"]}, 400)
    await boss.delete(f"{live.path}/categories/{web['id']}")
    assert (await boss.get(f"/challenges/{made['id']}"))["category"] is None


async def test_a_challenge_needs_a_flag_to_be_published(boss, live):
    await boss.post(f"{live.path}/challenges", {"name": "No flag", "status": "published"}, 400)
    made = await boss.post(f"{live.path}/challenges", {"name": "No flag"}, 201)
    await boss.patch(f"/challenges/{made['id']}", {"status": "published"}, 400)
    await boss.post(f"/challenges/{made['id']}/flags", {"flag_value": "flag{x}"}, 201)
    shown = await boss.patch(f"/challenges/{made['id']}", {"status": "published"})
    await boss.delete(f"/challenges/{made['id']}/flags/{shown['flags'][0]['id']}", 400)


class TestFiles:
    async def add(self, boss, live, name="note.txt", data=b"hello"):
        await boss.post(f"/challenges/{live.one}/files", None, 201, files={"file": (name, data, "text/html")})
        return (await boss.get(f"/challenges/{live.one}"))["files"][0]

    async def test_round_trip(self, player, boss, live):
        file = await self.add(boss, live, "../../evil\".html", b"<script>1</script>")
        anyone = await player()
        reply = await anyone.http.get(file["url"].removeprefix("/api/v1"))
        assert reply.content == b"<script>1</script>" and reply.headers["content-type"] == "application/octet-stream"
        assert reply.headers["content-disposition"].startswith("attachment") and ".." not in file["name"]

    async def test_needs_the_right_key(self, player, boss, live):
        file = await self.add(boss, live)
        anyone = await player()
        for path in (f"/files/{file['id']}", f"/files/{file['id']}?key=x", f"/files/{live.one}?key={file['url'].split('key=')[1]}"):
            await anyone.get(path, 404)

    async def test_limits(self, boss, live, monkeypatch):
        from app.core.config import settings
        monkeypatch.setattr(settings, "MAX_UPLOAD_MB", 1)
        for data, code in ((b"", 400), (b"x" * (1024 * 1024 + 1), 413), (b"x" * (3 * 1024 * 1024), 413)):
            await boss.post(f"/challenges/{live.one}/files", None, code, files={"file": ("a", data)})
        assert await ChallengeFile.count() == 0


async def test_deleting_an_event_leaves_nothing_behind(player, boss, live):
    ann = await player("ann")
    await live.team("Reds", ann)
    await boss.delete(live.path)
    assert await Challenge.count() == await ChallengeFlag.count() == await EventRegistration.count() == 0
    assert await ann.get("/users/me/events") == []


class TestPeople:
    async def test_roles(self, player, boss):
        ann = await player("ann")
        await boss.patch(f"/admin/users/{ann.id}", {"roles": ["owner_of_everything"]}, 400)
        assert (await boss.patch(f"/admin/users/{ann.id}", {"roles": ["event_admin"]}))["roles"] == ["event_admin", "participant"]
        await ann.post("/events", {"name": "Mine"}, 201)

    async def test_suspending_works_at_once(self, player, boss):
        ann = await player("ann")
        await boss.patch(f"/admin/users/{ann.id}", {"is_active": False})
        await ann.get("/users/me", 401)
        await ann.post("/auth/refresh", expect=401)
        await ann.login(expect=403)

    async def test_the_last_administrator_stays(self, boss):
        await boss.patch(f"/admin/users/{boss.id}", {"is_active": False}, 400)
        await boss.patch(f"/admin/users/{boss.id}", {"roles": []}, 400)

    @pytest.mark.parametrize("search", ["(a+)+$", ".*", "[", "\\"])
    async def test_search_is_plain_text(self, boss, search):
        assert (await boss.get("/admin/users", params={"search": search}))["total"] == 0
        await boss.get("/admin/audit-logs", params={"search": search})

    async def test_history(self, boss, live):
        rows = await boss.get("/admin/audit-logs")
        assert {"event.create", "challenge.create"} <= {r["action"] for r in rows["items"]}
        assert "flag{one}" not in str(await AuditLog.find_all().to_list())


class TestSettings:
    async def test_closing_sign_up(self, player, boss):
        await boss.patch("/admin/settings", {"registration_open": False, "platform_name": "My CTF"})
        anyone = await player()
        from app.core import deps
        deps._cached = None
        assert (await anyone.get("/settings/public"))["platform_name"] == "My CTF"
        await anyone.post("/auth/register", {"email": "a@example.com", "username": "abc", "password": "Str0ngOne1"}, 403)

    async def test_maintenance(self, player, boss, live):
        ann = await player("ann")
        await boss.patch("/admin/settings", {"maintenance_mode": True})
        await ann.get("/events", 503)
        await boss.get("/events")
        await ann.get("/users/me")                    # so the page still knows who they are
        await boss.patch("/admin/settings", {"maintenance_mode": False})
        await ann.get("/events")

    async def test_confirmed_email(self, player, boss, live, monkeypatch):
        await boss.patch("/admin/settings", {"email_verification_required": True}, 400)
        from app.core.config import settings
        monkeypatch.setattr(settings, "RESEND_API_KEY", "re_test")
        await boss.patch("/admin/settings", {"email_verification_required": True})
        ann = await player("ann")
        await Raw(User).update({"username": "ann"}, {"$set": {"is_verified": False}})
        await ann.post(f"{live.path}/register", expect=403)


async def test_old_team_members_get_their_event(boss, live):
    from app.core.database import _repair
    from app.models import Event, Team, TeamMember
    event = await Event.find_one({})
    team = Team(event_id=event.id, name="Old", slug="old")
    await team.insert()
    user = await User.find_one({})
    await TeamMember(team_id=team.id, user_id=user.id).insert()
    await Raw(Team).update({"_id": team.id}, {"$unset": {"join_code": ""}})
    await _repair()
    assert (await Raw(Team).find({"_id": team.id}))["join_code"]
    assert (await TeamMember.find_one({})).event_id == event.id


async def test_too_large_a_request(boss):
    await boss.post("/events", {"name": "Big", "rules": "x" * 300_000}, 413)
