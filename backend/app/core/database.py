"""Connecting to MongoDB, its indexes, and small repairs to data from the first version."""
import logging
import secrets
from typing import Any, Optional

from beanie import init_beanie
from motor.motor_asyncio import AsyncIOMotorClient
from pymongo import ASCENDING, DESCENDING
from pymongo.errors import OperationFailure, PyMongoError

from app.core.config import settings
from app.models import (
    ALL_DOCUMENT_MODELS, AuditLog, Category, Certificate, Challenge, ChallengeFile, ChallengeFlag, ChallengeHint,
    Announcement, EventRegistration, HintUnlock, Notification, RateLimit, Solve, Submission, Team, TeamInvitation,
    TeamMember, UserSession,
)

logger = logging.getLogger(__name__)
_client: Optional[Any] = None
_database: Optional[Any] = None

# (collection, fields, unique). The unique ones are what stops two requests at the
# same moment from both counting.
INDEXES = [
    (Solve, ["challenge_id", "team_id"], True),
    (Solve, ["event_id"], False),
    (HintUnlock, ["hint_id", "team_id"], True),
    (HintUnlock, ["event_id"], False),
    (EventRegistration, ["event_id", "user_id"], True),
    (EventRegistration, ["user_id"], False),
    (TeamMember, ["event_id", "user_id"], True),
    (TeamMember, ["team_id"], False),
    (TeamMember, ["user_id"], False),
    (Team, ["event_id", "slug"], True),
    (Team, ["join_code"], False),
    (TeamInvitation, ["invitee_id"], False),
    (Certificate, ["event_id", "user_id"], True),
    (Challenge, ["event_id"], False),
    (Category, ["event_id"], False),
    (ChallengeFlag, ["challenge_id"], False),
    (ChallengeHint, ["challenge_id"], False),
    (ChallengeFile, ["challenge_id"], False),
    (Announcement, ["event_id"], False),
    (Submission, ["event_id", "-created_at"], False),
    (Submission, ["-created_at"], False),
    (Notification, ["user_id", "-created_at"], False),
    (AuditLog, ["-created_at"], False),
    (UserSession, ["user_id"], False),
]


def database() -> Any:
    return _database


async def init_db(client: Optional[Any] = None, db_name: Optional[str] = None) -> None:
    global _client, _database
    _client = client or AsyncIOMotorClient(settings.mongo_uri, tz_aware=True, uuidRepresentation="standard",
                                           serverSelectionTimeoutMS=15000)
    _database = _client[db_name or settings.MONGODB_DB_NAME]
    await init_beanie(database=_database, document_models=ALL_DOCUMENT_MODELS)
    await _repair()
    await _create_indexes()


async def _repair() -> None:
    """The first version did not store the event on a team member."""
    members = TeamMember.get_motor_collection()
    async for row in members.find({"event_id": None}):
        team = await Team.get_motor_collection().find_one({"_id": row["team_id"]})
        if team:
            await members.update_one({"_id": row["_id"]}, {"$set": {"event_id": team["event_id"]}})
        else:
            await members.delete_one({"_id": row["_id"]})
    teams = Team.get_motor_collection()                  # nor did teams have a code to join with
    async for row in teams.find({"join_code": None}):
        await teams.update_one({"_id": row["_id"]}, {"$set": {"join_code": secrets.token_urlsafe(9)}})


async def _create_indexes() -> None:
    for model, fields, unique in INDEXES:
        keys = [(f.lstrip("-"), DESCENDING if f.startswith("-") else ASCENDING) for f in fields]
        try:
            await model.get_motor_collection().create_index(keys, unique=unique)
        except PyMongoError as e:
            # Old duplicates must not stop the site from starting, but someone has to know.
            logger.error("Could not make the index %s on %s: %s", fields, model.__name__, e)
    try:
        await RateLimit.get_motor_collection().create_index("expires_at", expireAfterSeconds=0)
        await UserSession.get_motor_collection().create_index("expires_at", expireAfterSeconds=0)
    except (OperationFailure, NotImplementedError) as e:
        logger.warning("Old rows will not be removed automatically: %s", e)


async def close_db() -> None:
    if _client is not None:
        _client.close()
