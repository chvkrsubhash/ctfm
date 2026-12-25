"""
Fills an empty development database with a sample event, so there is something to look at.

    python seed.py              an event that is open for registration
    python seed.py --running    the same event, live, with teams and solves

The accounts share one password, made up on each run and printed at the end
(or give your own with --password). It refuses to run in production.
"""
import argparse
import asyncio
import base64
import random
import secrets
import sys
from datetime import timedelta

from app.core.config import settings
from app.core.database import close_db, init_db
from app.core.security import hash_flag, hash_password, utcnow
from app.models import (
    Announcement, Category, Challenge, ChallengeFlag, ChallengeHint, Event, EventRegistration, Solve, Submission, Team,
    TeamMember, User,
)
from app.services import scoring

STAFF = [("superadmin", "super_admin"), ("eventadmin", "event_admin"), ("author", "challenge_author"), ("moderator", "moderator")]
CATEGORIES = {"Web": "#1F6FEB", "Crypto": "#7A5AF0", "Forensics": "#0A8F6A", "OSINT": "#C77700", "Pwn": "#D3363B", "Reversing": "#C2417F"}


def shift(text: str, by: int) -> str:
    return "".join(chr((ord(c) - 97 + by) % 26 + 97) if c.islower() else c for c in text)


# Every sample can be solved from its text alone.
CHALLENGES = [
    ("Not encryption", "Crypto", 50, "beginner", "flag{base64_is_not_encryption}",
     f"Someone was sure this was safe to post:\n\n{base64.b64encode(b'flag{base64_is_not_encryption}').decode()}", "It ends with letters and digits only. Which encoding looks like that?"),
    ("Thirteen", "Crypto", 100, "easy", "flag{the_same_step_twice}",
     f"Do it twice and you are back where you started.\n\n{shift('flag{the_same_step_twice}', 13)}", "Each letter moved the same distance"),
    ("One byte key", "Crypto", 250, "medium", "flag{only_256_keys_to_try}",
     "Every byte was combined with the same secret byte.\n\n" + bytes(b ^ 0x5A for b in b"flag{only_256_keys_to_try}").hex(), "You know the first four letters already"),
    ("View source", "Web", 100, "easy", "flag{comments_are_public}",
     "The developer left a note for a colleague in the page.\n\n<p>Coming soon</p>\n<!-- JTY2JTZDJTYxJTY3 then: {comments_are_public} -->", None),
    ("None of your business", "Web", 300, "hard", "flag{alg_none_strikes_again}",
     "This token was accepted without a signature. What does it say?\n\n"
     + ".".join(base64.urlsafe_b64encode(p).decode().rstrip("=") for p in (b'{"alg":"none"}', b'{"user":"admin","note":"flag{alg_none_strikes_again}"}')) + ".", None),
    ("Wrong extension", "Forensics", 75, "beginner", "flag{png}",
     "A file called notes.txt starts with these bytes:\n\n89 50 4E 47 0D 0A 1A 0A\n\nThe flag is the real file type in small letters, inside flag{}.", None),
    ("Quiet spaces", "Forensics", 200, "medium", "flag{hi}",
     "0 is a dot and 1 is a dash of light. Read it eight at a time and put the word inside flag{}.\n\n.--.-... .--.-..-", "a is .--....-"),
    ("Where is the lighthouse", "OSINT", 150, "easy", "flag{alexandria}",
     "One of the seven wonders guided ships into a harbour for well over a thousand years. Name the city, in small letters, inside flag{}.", None),
    ("Off by one", "Pwn", 350, "hard", "flag{16}",
     "char buf[16];\nfor (int i = 0; i <= 16; i++) buf[i] = getchar();\n\nWhich index should never have been written? Put the number inside flag{}.", "Arrays start at 0"),
    ("Tiny checker", "Reversing", 200, "medium", "flag{tiny}",
     "def check(s):\n    return [ord(c) ^ 7 for c in s] == [115, 110, 105, 126]\n\nPut the input that passes inside flag{}.", "What undoes ^ 7?"),
]
TEAMS = ["Null Pointers", "Segfault Society", "Kernel Panic", "Stack Smashers", "Byte Me", "Packet Loss", "Salted Hash", "Off By One"]


async def seed(running: bool, password: str) -> None:
    await init_db()
    if await Event.find_one({"slug": "example-ctf"}):
        sys.exit("The sample event is already there. Delete it, or use another MONGODB_DB_NAME.")
    now, hashed = utcnow(), await hash_password(password)

    async def account(name: str, *roles: str) -> User:
        found = await User.find_one({"username": name})
        if found:
            await found.set({"hashed_password": hashed, "is_active": True})
            return found
        user = User(username=name, email=f"{name}@example.com", hashed_password=hashed, is_verified=True, roles=["participant", *roles])
        await user.insert()
        return user

    staff = {name: await account(name, role) for name, role in STAFF}
    begin = now - timedelta(hours=5) if running else now + timedelta(days=7)
    event = Event(name="Example CTF", slug="example-ctf", created_by=staff["eventadmin"].id, team_size=4, status="registration_open",
                  description="A practice event with ten challenges that can all be solved from their text. A good place to try your first flag.",
                  rules="Do not share flags with other teams.\nDo not attack the platform itself.\nAsk an organiser when something looks broken.",
                  start_date=begin, end_date=begin + timedelta(hours=24), registration_start=now - timedelta(days=7),
                  registration_end=begin + timedelta(hours=24))
    await event.insert()
    categories = {}
    for order, (name, color) in enumerate(CATEGORIES.items()):
        categories[name] = Category(event_id=event.id, name=name, slug=name.lower(), color=color, order_index=order)
        await categories[name].insert()
    challenges = []
    for name, category, points, difficulty, flag, text, hint in CHALLENGES:
        c = Challenge(event_id=event.id, category_id=categories[category].id, author_id=staff["author"].id, name=name, slug=name.lower().replace(" ", "-"),
                      description=text, points=points, current_points=points, difficulty=difficulty, status="published")
        await c.insert()
        await ChallengeFlag(challenge_id=c.id, flag_value=await hash_flag(flag, True), is_case_sensitive=True).insert()
        if hint:
            await ChallengeHint(challenge_id=c.id, content=hint, cost=points // 10).insert()
        challenges.append(c)
    await Announcement(event_id=event.id, created_by=staff["eventadmin"].id, title="Welcome", is_pinned=True,
                       content="Flags look like flag{something}. Your team may have up to four players.").insert()

    if running:
        rng = random.Random(4)
        for number, team_name in enumerate(TEAMS):
            players = [await account(f"player{number * 2 + i + 1}") for i in range(2)]
            team = Team(event_id=event.id, name=team_name, slug=team_name.lower().replace(" ", "-"), owner_id=players[0].id)
            await team.insert()
            for i, p in enumerate(players):
                await EventRegistration(event_id=event.id, user_id=p.id, status="approved").insert()
                await TeamMember(event_id=event.id, team_id=team.id, user_id=p.id, role="member" if i else "owner").insert()
            at = begin
            for c in rng.sample(challenges, max(0, 8 - number)):
                at += timedelta(minutes=rng.randint(8, 48))
                if at > now:
                    break
                entry = Submission(challenge_id=c.id, event_id=event.id, user_id=players[0].id, team_id=team.id, result="correct", submitted_flag_preview="", created_at=at)
                await entry.insert()
                await Solve(challenge_id=c.id, event_id=event.id, team_id=team.id, user_id=players[0].id, submission_id=entry.id,
                            points_awarded=c.points, solved_at=at).insert()
        for c in challenges:
            await scoring.refresh_challenge(event, c)
    await close_db()
    names = ", ".join(name for name, _ in STAFF) + (", player1 to player16" if running else "")
    print(f"Ready. Accounts: {names}\nPassword for all of them: {password}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--running", action="store_true")
    parser.add_argument("--password", default="Demo-1" + secrets.token_urlsafe(6))
    options = parser.parse_args()
    if settings.is_production:
        sys.exit("This would add sample accounts to the real site, so it does not run when APP_ENV=production.")
    asyncio.run(seed(options.running, options.password))
