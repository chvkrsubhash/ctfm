"""
Tests use an in-memory database. To use a real one:
    TEST_MONGODB_URL=mongodb://localhost:27017 python -m pytest
"""
import os
import uuid

os.environ.update(APP_ENV="testing", JWT_SECRET="test-secret-that-is-long-enough-for-tests", DEBUG="false",
                  STORAGE_PROVIDER="local", LOCAL_STORAGE_PATH=f"/tmp/ctf-test-files-{uuid.uuid4().hex}", TRUSTED_PROXIES="1")

import httpx
import pytest_asyncio

from app.core import deps, ratelimit
from app.core.database import init_db
from app.core.security import hash_password
from app.main import app
from app.models import ALL_DOCUMENT_MODELS, User

PASSWORD = "Passw0rd-1"


@pytest_asyncio.fixture(scope="session", loop_scope="session", autouse=True)
async def database():
    url = os.environ.get("TEST_MONGODB_URL")
    if url:
        from motor.motor_asyncio import AsyncIOMotorClient
        client = AsyncIOMotorClient(url, tz_aware=True, uuidRepresentation="standard")
    else:
        from mongomock_motor import AsyncMongoMockClient
        client = AsyncMongoMockClient(tz_aware=True)
    name = f"ctf_test_{uuid.uuid4().hex[:8]}"
    await init_db(client, name)
    yield
    if url:
        await client.drop_database(name)


@pytest_asyncio.fixture(autouse=True)
async def clean():
    for model in ALL_DOCUMENT_MODELS:
        await model.get_motor_collection().delete_many({})
    deps._cached = None


@pytest_asyncio.fixture(autouse=True)
async def same_minute(monkeypatch):
    """Attempts are counted per minute, so a test must not run across the edge of one."""
    now = ratelimit.utcnow()
    monkeypatch.setattr(ratelimit, "utcnow", lambda: now)


class Player:
    """One browser: its own cookies, address and access token."""
    count = 0

    def __init__(self, name=None):
        Player.count += 1
        self.name, self.ip = name, f"10.0.{Player.count // 250}.{Player.count % 250 + 1}"
        self.http = httpx.AsyncClient(transport=httpx.ASGITransport(app=app, raise_app_exceptions=False),
                                      base_url="http://test/api/v1", headers={"X-Forwarded-For": self.ip})

    async def call(self, method, path, body=None, expect=None, **kwargs):
        reply = await self.http.request(method, path, json=body, **kwargs) if body is not None else \
            await self.http.request(method, path, **kwargs)
        if expect is not None:
            assert reply.status_code == expect, f"{method} {path}: {reply.status_code} {reply.text[:300]}"
        return reply.json() if reply.content and "json" in reply.headers.get("content-type", "") else reply

    async def get(self, path, expect=200, **k): return await self.call("GET", path, expect=expect, **k)
    async def post(self, path, body=None, expect=200, **k): return await self.call("POST", path, {} if body is None and not k else body, expect, **k)
    async def patch(self, path, body, expect=200): return await self.call("PATCH", path, body, expect)
    async def delete(self, path, expect=204): return await self.call("DELETE", path, expect=expect)

    async def login(self, password=PASSWORD, expect=200, **extra):
        reply = await self.post("/auth/login", {"identifier": self.name, "password": password, **extra}, expect)
        if expect == 200:
            self.use(reply["access_token"])
        return reply

    def use(self, token):
        self.http.headers["Authorization"] = f"Bearer {token}"


@pytest_asyncio.fixture
async def player():
    made, hashed = [], await hash_password(PASSWORD)

    async def make(name=None, *roles):
        p = Player(name)
        made.append(p)
        if name:
            user = User(email=f"{name}@example.com", username=name, hashed_password=hashed, is_verified=True,
                        roles=["participant", *roles])
            await user.insert()
            p.id = str(user.id)
            await p.login()
        return p
    yield make
    for p in made:
        await p.http.aclose()


@pytest_asyncio.fixture
async def boss(player):
    return await player("boss", "super_admin")


@pytest_asyncio.fixture
async def live(boss):
    """A running event with one 100-point challenge that has a flag."""
    event = await boss.post("/events", {"name": "Test CTF", "status": "registration_open", "team_size": 2}, 201)
    challenge = await boss.post(f"/events/{event['id']}/challenges",
                                {"name": "One", "points": 100, "flag": "flag{one}", "status": "published"}, 201)

    class Live:
        def __init__(self):
            self.id, self.slug, self.one = event["id"], event["slug"], challenge["id"]
            self.path = f"/events/{self.id}"

        async def start(self, **more):
            await boss.patch(self.path, {"status": "live", "registration_end": "2999-01-01T00:00:00Z", **more})

        async def challenge(self, name, flag, points=100, **more):
            return (await boss.post(f"{self.path}/challenges",
                                    {"name": name, "flag": flag, "points": points, "status": "published", **more}, 201))["id"]

        async def team(self, name, *players):
            for p in players:
                await p.post(f"{self.path}/register", expect=201)
            made = await players[0].post(f"{self.path}/teams", {"name": name}, 201)
            for p in players[1:]:
                await p.post(f"{self.path}/teams/join", {"code": made["join_code"]})
            return made
    return Live()
