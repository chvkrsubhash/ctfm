"""Events, teams, flags, hints and the scoreboard."""
import asyncio
from datetime import timedelta

import pytest

from app.core.security import utcnow
from app.models import Event, EventRegistration, HintUnlock, Solve, Submission, Team, TeamMember
from app.services import scoring


async def test_a_whole_event(player, boss, live):
    ann, bob, cat = await player("ann"), await player("bob"), await player("cat")
    await live.team("Reds", ann, bob)
    await live.team("Blues", cat)
    assert (await ann.get(f"{live.path}/challenges"))["closed"]
    await live.start()
    two = await live.challenge("Two", "flag{two}", 300)
    assert (await ann.post(f"/challenges/{live.one}/submit", {"flag": "flag{no}"}))["result"] == "incorrect"
    right = await ann.post(f"/challenges/{live.one}/submit", {"flag": "  flag{one} "})
    assert (right["result"], right["points"], right["first"]) == ("correct", 100, True)
    assert (await bob.post(f"/challenges/{live.one}/submit", {"flag": "flag{one}"}))["result"] == "already_solved"
    assert (await cat.post(f"/challenges/{two}/submit", {"flag": "flag{two}"}))["points"] == 300
    board = await ann.get(f"{live.path}/leaderboard")
    assert [(r["rank"], r["team_name"], r["points"], r["solves"]) for r in board["items"]] == [(1, "Blues", 300, 1), (2, "Reds", 100, 1)]
    assert board["mine"]["team_name"] == "Reds" and board["chart"][0]["steps"][0][1] == 300
    items = {c["name"]: c for c in (await bob.get(f"{live.path}/challenges"))["items"]}
    assert items["One"]["solved_for"] == 100 and items["One"]["solve_count"] == 1 and items["Two"]["solved_for"] is None
    assert (await bob.get("/notifications"))["notifications"][0]["title"].endswith("solved One")
    await boss.patch(live.path, {"status": "ended"})
    assert (await boss.post(f"/certificates/events/{live.id}/generate", expect=201))["made"] == 3
    assert (await boss.post(f"/certificates/events/{live.id}/generate", expect=201))["made"] == 0
    cert = (await cat.get("/users/me/certificates"))[0]
    shown = await (await player()).get(f"/certificates/{cert['uid']}")
    assert shown["rank"] == 1 and shown["team"] == "Blues" and "@" not in str(shown)


class TestWhoSeesWhat:
    async def test_drafts_and_private_events(self, player, boss):
        anyone = await player()
        for more in ({"status": "draft"}, {"status": "registration_open", "visibility": "private"}):
            event = await boss.post("/events", {"name": "Hidden one", **more}, 201)
            assert (await anyone.get("/events"))["total"] == 0
            assert (await anyone.get("/events?everything=true"))["total"] == 0
            for path in (f"/events/{event['slug']}", f"/events/{event['id']}/leaderboard", f"/events/{event['id']}/challenges",
                         f"/events/{event['id']}/teams", f"/events/{event['id']}/announcements", f"/events/{event['id']}/categories"):
                await anyone.get(path, 404)
        assert (await boss.get("/events?everything=true"))["total"] == 2

    async def test_challenges_stay_shut_until_the_start(self, player, live):
        ann, anyone = await player("ann"), await player()
        for p in (ann, anyone):
            reply = await p.get(f"{live.path}/challenges")
            assert reply["items"] == [] and "open when the event starts" in reply["closed"]
            await p.get(f"/challenges/{live.one}", 403)
            await p.get(f"/challenges/{live.one}/solves", 403)
        await live.start()
        assert "Register" in (await ann.get(f"{live.path}/challenges"))["closed"]
        await ann.post(f"{live.path}/register", expect=201)
        assert len((await ann.get(f"{live.path}/challenges"))["items"]) == 1

    async def test_players_never_see_drafts_or_flags(self, player, live):
        ann = await player("ann")
        await live.team("Reds", ann)
        await live.start()
        hidden = await live.challenge("Draft", "flag{d}", status="draft")
        reply = await ann.get(f"{live.path}/challenges")
        assert len(reply["items"]) == 1 and "flags" not in str(reply) and "argon2" not in str(reply)
        await ann.get(f"/challenges/{hidden}", 404)
        await ann.post(f"/challenges/{hidden}/submit", {"flag": "flag{d}"}, 404)

    async def test_private_teams_and_codes(self, player, boss, live):
        ann, bob = await player("ann"), await player("bob")
        await ann.post(f"{live.path}/register", expect=201)
        await ann.post(f"{live.path}/teams", {"name": "Secret", "is_private": True}, 201)
        assert await bob.get(f"{live.path}/teams") == []
        listed = await boss.get(f"{live.path}/teams")
        assert len(listed) == 1 and "join_code" not in str(listed)

    async def test_team_announcements(self, player, boss, live):
        ann = await player("ann")
        await boss.post(f"{live.path}/announcements", {"title": "All", "content": "x"}, 201)
        await boss.post(f"{live.path}/announcements", {"title": "Players", "content": "x", "visibility": "event_only"}, 201)
        assert [a["title"] for a in await ann.get(f"{live.path}/announcements")] == ["All"]
        await ann.post(f"{live.path}/register", expect=201)
        assert len(await ann.get(f"{live.path}/announcements")) == 2


class TestTiming:
    async def test_dates_start_and_end_the_event(self, player, boss, live):
        now = utcnow()
        await boss.patch(live.path, {"start_date": (now + timedelta(hours=1)).isoformat(), "end_date": (now + timedelta(hours=2)).isoformat()})
        async def phase(): return (await boss.get(f"/events/{live.slug}"))["phase"]
        assert await phase() == "registration_open"
        await boss.patch(live.path, {"start_date": (now - timedelta(hours=1)).isoformat()})
        assert await phase() == "live"
        await boss.patch(live.path, {"end_date": (now - timedelta(minutes=1)).isoformat()})
        assert await phase() == "ended"

    async def test_flags_count_only_while_it_runs(self, player, boss, live):
        ann = await player("ann")
        await live.team("Reds", ann)
        await ann.post(f"/challenges/{live.one}/submit", {"flag": "flag{one}"}, 403)
        await boss.patch(live.path, {"status": "ended"})
        await ann.post(f"/challenges/{live.one}/submit", {"flag": "flag{one}"}, 400)
        assert await Solve.count() == 0

    async def test_registration_window(self, player, boss, live):
        ann = await player("ann")
        soon = (utcnow() + timedelta(hours=1)).isoformat()
        await boss.patch(live.path, {"registration_start": soon})
        await ann.post(f"{live.path}/register", expect=400)
        await boss.patch(live.path, {"registration_start": None, "registration_end": (utcnow() - timedelta(hours=1)).isoformat()})
        await ann.post(f"{live.path}/register", expect=400)
        await boss.patch(live.path, {"registration_end": soon})
        await ann.post(f"{live.path}/register", expect=201)
        await ann.post(f"{live.path}/register", expect=409)

    async def test_dates_must_make_sense(self, boss, live):
        await boss.patch(live.path, {"start_date": "2030-01-02T00:00:00Z", "end_date": "2030-01-01T00:00:00Z"}, 422)
        await boss.patch(live.path, {"start_date": "2030-01-02T00:00:00Z"})
        await boss.patch(live.path, {"end_date": "2030-01-01T00:00:00Z"}, 400)

    async def test_dates_come_back_with_a_zone(self, boss, live):
        await boss.patch(live.path, {"start_date": "2030-01-02T10:00:00+05:30"})
        assert (await boss.get(f"/events/{live.slug}"))["start_date"] in ("2030-01-02T04:30:00Z", "2030-01-02T04:30:00+00:00")


class TestTeams:
    async def test_size_and_one_team_each(self, player, live):
        ann, bob, cat = await player("ann"), await player("bob"), await player("cat")
        team = await live.team("Reds", ann, bob)
        await cat.post(f"{live.path}/register", expect=201)
        assert "full" in (await cat.post(f"{live.path}/teams/join", {"code": team["join_code"]}, 409))["detail"]
        await bob.post(f"{live.path}/teams", {"name": "Mine"}, 409)
        await cat.post(f"{live.path}/teams", {"name": "reds"}, 409)          # same name, different case

    async def test_many_joining_at_once(self, player, live):
        ann = await player("ann")
        team = await live.team("Reds", ann)
        others = [await player(f"p{i}00") for i in range(5)]
        for p in others:
            await p.post(f"{live.path}/register", expect=201)
        await asyncio.gather(*[p.call("POST", f"{live.path}/teams/join", {"code": team["join_code"]}) for p in others])
        assert await TeamMember.find({"event_id": (await Event.find_one({})).id}).count() <= 2

    async def test_many_registering_at_once(self, player, boss, live):
        await boss.patch(live.path, {"max_participants": 2, "max_teams": 1})
        people = [await player(f"p{i}00") for i in range(6)]
        await asyncio.gather(*[p.call("POST", f"{live.path}/register") for p in people])
        assert await EventRegistration.count() <= 2
        await asyncio.gather(*[p.call("POST", f"{live.path}/teams", {"name": f"Team {i}"}) for i, p in enumerate(people)])
        assert await Team.count() <= 1

    async def test_must_register_first(self, player, live):
        ann = await player("ann")
        await ann.post(f"{live.path}/teams", {"name": "Reds"}, 403)

    async def test_approval(self, player, boss, live):
        await boss.patch(live.path, {"require_approval": True})
        ann = await player("ann")
        assert (await ann.post(f"{live.path}/register", expect=201))["status"] == "pending"
        await ann.post(f"{live.path}/teams", {"name": "Reds"}, 403)
        row = (await boss.get(f"{live.path}/registrations"))[0]
        await ann.patch(f"{live.path}/registrations/{row['id']}", {"approve": True}, 403)
        await boss.patch(f"{live.path}/registrations/{row['id']}", {"approve": False})
        await ann.delete(f"{live.path}/register")
        await ann.post(f"{live.path}/register", expect=409)                  # a refusal cannot be undone by trying again
        await boss.patch(f"{live.path}/registrations/{row['id']}", {"approve": True})
        await ann.post(f"{live.path}/teams", {"name": "Reds"}, 201)

    async def test_invitations(self, player, live):
        ann, bob, eve = await player("ann"), await player("bob"), await player("eve")
        await live.team("Reds", ann)
        await bob.post(f"{live.path}/register", expect=201)
        await eve.post(f"{live.path}/register", expect=201)
        await ann.post(f"{live.path}/teams/mine/invite", {"username": "@Bob"})
        invite = (await bob.get(f"{live.path}/me"))["invitations"][0]
        await eve.get(f"/invitations/{invite['token']}", 404)
        await eve.post(f"/invitations/{invite['token']}/accept", expect=404)
        assert (await bob.get(f"/invitations/{invite['token']}"))["team"] == "Reds"
        await bob.post(f"/invitations/{invite['token']}/accept")
        await bob.post(f"/invitations/{invite['token']}/accept", expect=404)
        assert len((await ann.get(f"{live.path}/me"))["team"]["members"]) == 2
        await bob.post(f"{live.path}/teams/mine/invite", {"username": "eve"}, 403)

    async def test_leaving_and_captains(self, player, live):
        ann, bob = await player("ann"), await player("bob")
        await live.team("Reds", ann, bob)
        await ann.delete(f"{live.path}/teams/mine/members/{ann.id}", 400)
        await bob.delete(f"{live.path}/teams/mine/members/{ann.id}", 403)
        await ann.post(f"{live.path}/teams/mine/transfer", {"user_id": bob.id})
        await ann.delete(f"{live.path}/teams/mine/members/{ann.id}")
        await bob.delete(f"{live.path}/teams/mine/members/{bob.id}")
        assert await Team.count() == 0

    async def test_nobody_leaves_with_the_answers(self, player, live):
        ann, bob = await player("ann"), await player("bob")
        await live.team("Reds", ann, bob)
        await live.start()
        await ann.post(f"/challenges/{live.one}/submit", {"flag": "flag{one}"})
        await bob.delete(f"{live.path}/teams/mine/members/{bob.id}", 400)

    async def test_single_player_events(self, player, boss, live):
        await boss.patch(live.path, {"team_size": 1})
        ann = await player("ann")
        await ann.post(f"{live.path}/register", expect=201)
        await live.start()
        assert (await ann.post(f"/challenges/{live.one}/submit", {"flag": "flag{one}"}))["result"] == "correct"

    async def test_limits_on_the_event(self, player, boss, live):
        await boss.patch(live.path, {"max_teams": 1, "max_participants": 2})
        ann, bob, cat = await player("ann"), await player("bob"), await player("cat")
        await live.team("Reds", ann)
        await bob.post(f"{live.path}/register", expect=201)
        await bob.post(f"{live.path}/teams", {"name": "Blues"}, 409)
        assert await Team.count() == 1
        await cat.post(f"{live.path}/register", expect=409)


class TestFlags:
    async def test_the_same_flag_at_the_same_moment_counts_once(self, player, live):
        ann, bob = await player("ann"), await player("bob")
        await live.team("Reds", ann, bob)
        await live.start()
        replies = await asyncio.gather(*[p.post(f"/challenges/{live.one}/submit", {"flag": "flag{one}"}) for p in (ann, bob) * 4])
        assert [r["result"] for r in replies].count("correct") == 1
        assert await Solve.count() == 1 and (await ann.get(f"{live.path}/leaderboard"))["items"][0]["points"] == 100

    async def test_guessing_is_limited(self, player, boss, live):
        ann = await player("ann")
        await live.team("Reds", ann)
        await live.start(submission_rate_limit=3)
        for _ in range(3):
            await ann.post(f"/challenges/{live.one}/submit", {"flag": "no"})
        assert (await ann.post(f"/challenges/{live.one}/submit", {"flag": "flag{one}"}))["result"] == "rate_limited"

    async def test_capital_letters(self, player, live):
        ann = await player("ann")
        await live.team("Reds", ann)
        await live.start()
        loose = await live.challenge("Loose", "Flag{Any}", is_case_sensitive=False)
        assert (await ann.post(f"/challenges/{loose}/submit", {"flag": "fLAG{aNY}"}))["result"] == "correct"
        assert (await ann.post(f"/challenges/{live.one}/submit", {"flag": "FLAG{ONE}"}))["result"] == "incorrect"

    async def test_correct_flags_are_not_kept(self, player, boss, live):
        ann = await player("ann")
        await live.team("Reds", ann)
        await live.start()
        await ann.post(f"/challenges/{live.one}/submit", {"flag": "flag{one}"})
        assert "flag{one}" not in str(await Submission.find_all().to_list())
        assert "flag{one}" not in str(await boss.get("/admin/submissions"))

    async def test_organisers_and_outsiders_cannot_play(self, player, live):
        await live.start()
        author, ann = await player("author", "challenge_author"), await player("ann")
        await author.post(f"{live.path}/register", expect=400)
        await author.post(f"/challenges/{live.one}/submit", {"flag": "flag{one}"}, 403)
        await ann.post(f"/challenges/{live.one}/submit", {"flag": "flag{one}"}, 403)
        await ann.post(f"{live.path}/register", expect=201)
        await ann.post(f"/challenges/{live.one}/submit", {"flag": "flag{one}"}, 403)      # no team yet
        assert await Solve.count() == 0

    async def test_dynamic_points(self, player, boss, live):
        await live.start(scoring_type="dynamic", dynamic_score_initial=500, dynamic_score_minimum=100, dynamic_score_decay=1)
        got = []
        for n in ("ann", "bob", "cat"):
            p = await player(n)
            await live.team(f"Team {n}", p)
            got.append((await p.post(f"/challenges/{live.one}/submit", {"flag": "flag{one}"}))["points"])
        assert got == [500, 184, 100]


class TestHints:
    async def hint(self, boss, live, cost):
        return (await boss.post(f"/challenges/{live.one}/hints", {"content": "look left", "cost": cost}, 201))["id"]

    async def test_cost(self, player, boss, live):
        ann, bob = await player("ann"), await player("bob")
        hint = await self.hint(boss, live, 30)
        await live.team("Reds", ann, bob)
        await live.start()
        assert "look left" not in str(await ann.get(f"/challenges/{live.one}"))
        await ann.post(f"/challenges/{live.one}/hints/{hint}/unlock", expect=400)      # no points yet
        two = await live.challenge("Two", "flag{two}", 50)
        await ann.post(f"/challenges/{two}/submit", {"flag": "flag{two}"})
        replies = await asyncio.gather(*[p.post(f"/challenges/{live.one}/hints/{hint}/unlock") for p in (ann, bob, ann)])
        assert all(r["content"] == "look left" for r in replies) and await HintUnlock.count() == 1
        assert (await ann.get(f"{live.path}/leaderboard"))["mine"]["points"] == 20
        assert (await bob.get(f"/challenges/{live.one}"))["hints"][0]["content"] == "look left"

    async def test_two_hints_at_once_cannot_overspend(self, player, boss, live):
        ann, bob = await player("ann"), await player("bob")
        hints = [await self.hint(boss, live, 40), await self.hint(boss, live, 40)]
        await live.team("Reds", ann, bob)
        await live.start()
        two = await live.challenge("Two", "flag{two}", 50)
        await ann.post(f"/challenges/{two}/submit", {"flag": "flag{two}"})
        await asyncio.gather(*[p.call("POST", f"/challenges/{live.one}/hints/{h}/unlock") for p, h in zip((ann, bob), hints)])
        assert (await ann.get(f"{live.path}/leaderboard"))["mine"]["points"] >= 0

    async def test_a_hint_of_another_challenge(self, player, boss, live):
        ann = await player("ann")
        hint = await self.hint(boss, live, 0)
        two = await live.challenge("Two", "flag{two}")
        await live.team("Reds", ann)
        await live.start()
        await ann.post(f"/challenges/{two}/hints/{hint}/unlock", expect=404)


class TestScoreboard:
    async def test_ties_go_to_the_faster_team(self, player, live):
        ann, bob = await player("ann"), await player("bob")
        await live.team("Zed", ann)
        await live.team("Abe", bob)
        await live.start()
        await ann.post(f"/challenges/{live.one}/submit", {"flag": "flag{one}"})
        await bob.post(f"/challenges/{live.one}/submit", {"flag": "flag{one}"})
        assert [r["team_name"] for r in (await ann.get(f"{live.path}/leaderboard"))["items"]] == ["Zed", "Abe"]

    async def test_freezing(self, player, boss, live):
        ann, bob = await player("ann"), await player("bob")
        await live.team("Reds", ann)
        await live.team("Blues", bob)
        await live.start()
        await ann.post(f"/challenges/{live.one}/submit", {"flag": "flag{one}"})
        await boss.patch(live.path, {"leaderboard_status": "frozen"})
        two = await live.challenge("Two", "flag{two}", 500)
        await bob.post(f"/challenges/{two}/submit", {"flag": "flag{two}"})
        shown = await bob.get(f"{live.path}/leaderboard?live=true")
        assert shown["is_frozen"] and shown["items"][0]["team_name"] == "Reds" and shown["items"][1]["points"] == 0
        assert await bob.get(f"/challenges/{two}/solves") == []
        assert (await boss.get(f"{live.path}/leaderboard?live=true"))["items"][0]["points"] == 500
        await boss.patch(live.path, {"leaderboard_status": "live"})
        assert (await bob.get(f"{live.path}/leaderboard"))["items"][0]["team_name"] == "Blues"

    async def test_disqualified_teams_leave_no_gap(self, player, boss, live):
        ann, bob = await player("ann"), await player("bob")
        team = await live.team("Reds", ann)
        await live.team("Blues", bob)
        await live.start()
        await ann.post(f"/challenges/{live.one}/submit", {"flag": "flag{one}"})
        await ann.patch(f"{live.path}/teams/{team['id']}/disqualify", {"disqualified": False}, 403)
        await boss.patch(f"{live.path}/teams/{team['id']}/disqualify", {"disqualified": True, "reason": "shared flags"})
        board = await bob.get(f"{live.path}/leaderboard")
        assert [(r["rank"], r["team_name"]) for r in board["items"]] == [(1, "Blues")]
        two = await live.challenge("Two", "flag{two}")
        await ann.post(f"/challenges/{two}/submit", {"flag": "flag{two}"}, 403)

    async def test_removing_a_challenge_takes_its_points(self, player, boss, live):
        ann = await player("ann")
        await live.team("Reds", ann)
        await live.start()
        await ann.post(f"/challenges/{live.one}/submit", {"flag": "flag{one}"})
        await boss.delete(f"/challenges/{live.one}")
        assert (await ann.get(f"{live.path}/leaderboard"))["items"][0]["points"] == 0


def test_dynamic_curve():
    event = Event.model_construct(scoring_type="dynamic", dynamic_score_initial=500, dynamic_score_minimum=100, dynamic_score_decay=0.1)
    values = [scoring.points_for(event, None, n) for n in range(60)]
    assert values[0] == 500 and values[-1] == 100 and values == sorted(values, reverse=True)


@pytest.mark.parametrize("name", ["", "x", "y" * 61])
async def test_team_names(player, live, name):
    ann = await player("ann")
    await ann.post(f"{live.path}/register", expect=201)
    await ann.post(f"{live.path}/teams", {"name": name}, 422)
