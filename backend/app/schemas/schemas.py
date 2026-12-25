"""What requests may contain."""
import re
from datetime import datetime, timezone
from typing import Annotated, Optional
from uuid import UUID

from pydantic import AfterValidator, BaseModel, BeforeValidator, ConfigDict, EmailStr, Field, model_validator

from app.models import (
    AnnouncementVisibility, ChallengeStatus, Difficulty, EventStatus, EventVisibility, LeaderboardStatus, ScoringType,
)


class Body(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)


def _password(value: str) -> str:
    if not (re.search(r"[a-z]", value) and re.search(r"[A-Z]", value) and re.search(r"\d", value)):
        raise ValueError("Use at least one small letter, one capital letter and one number")
    return value


def _username(value: str) -> str:
    if not re.fullmatch(r"[A-Za-z0-9_-]{3,30}", value):
        raise ValueError("Use 3 to 30 letters, numbers, - or _")
    return value.lower()


def _utc(value: Optional[datetime]) -> Optional[datetime]:
    if value is None:
        return None
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)


def _website(value: Optional[str]) -> Optional[str]:
    if value and not re.match(r"https?://[^\s]+$", value):
        raise ValueError("Start the address with https://")
    return value or None


def _blank_is_none(value: object) -> object:
    return None if isinstance(value, str) and not value.strip() else value


Password = Annotated[str, Field(min_length=8, max_length=128), AfterValidator(_password)]
When = Annotated[Optional[datetime], BeforeValidator(_blank_is_none), AfterValidator(_utc)]
Country = Annotated[Optional[str], BeforeValidator(_blank_is_none), Field(pattern=r"^[A-Z]{2}$")]


# ── Accounts ─────────────────────────────────────────────────────────────────

class Register(Body):
    model_config = ConfigDict(str_strip_whitespace=False)
    email: EmailStr
    username: Annotated[str, AfterValidator(_username)]
    password: Password
    display_name: Optional[str] = Field(None, max_length=60)


class Login(BaseModel):
    identifier: str = Field(min_length=1, max_length=254)
    password: str = Field(min_length=1, max_length=128)
    totp_code: Optional[str] = Field(None, max_length=20)


class Token(Body):
    token: str = Field(min_length=10, max_length=200)


class Email(Body):
    email: EmailStr


class ResetPassword(BaseModel):
    token: str = Field(min_length=10, max_length=200)
    new_password: Password


class ChangePassword(BaseModel):
    current_password: str = Field(max_length=128)
    new_password: Password


class Code(Body):
    code: str = Field(pattern=r"^\d{6}$")


class ConfirmPassword(BaseModel):
    password: str = Field(max_length=128)


class ProfileUpdate(Body):
    display_name: Optional[str] = Field(None, max_length=60)
    bio: Optional[str] = Field(None, max_length=500)
    website: Annotated[Optional[str], Field(max_length=255), AfterValidator(_website)] = None
    country: Country = None


# ── Events ───────────────────────────────────────────────────────────────────

class EventFields(Body):
    description: Optional[str] = Field(None, max_length=10_000)
    rules: Optional[str] = Field(None, max_length=20_000)
    start_date: When = None
    end_date: When = None
    registration_start: When = None
    registration_end: When = None
    max_participants: Optional[int] = Field(None, ge=1, le=100_000)
    max_teams: Optional[int] = Field(None, ge=1, le=100_000)

    @model_validator(mode="after")
    def dates_in_order(self):
        if self.start_date and self.end_date and self.end_date <= self.start_date:
            raise ValueError("The event has to end after it starts")
        if self.registration_start and self.registration_end and self.registration_end <= self.registration_start:
            raise ValueError("Registration has to close after it opens")
        return self


class EventCreate(EventFields):
    name: str = Field(min_length=3, max_length=120)
    status: EventStatus = EventStatus.DRAFT
    visibility: EventVisibility = EventVisibility.PUBLIC
    scoring_type: ScoringType = ScoringType.STATIC
    team_size: int = Field(4, ge=1, le=20)
    require_approval: bool = False
    submission_rate_limit: int = Field(10, ge=1, le=100)
    dynamic_score_initial: int = Field(500, ge=1, le=100_000)
    dynamic_score_minimum: int = Field(100, ge=0, le=100_000)
    dynamic_score_decay: float = Field(0.1, ge=0, le=5)


class EventUpdate(EventFields):
    name: Optional[str] = Field(None, min_length=3, max_length=120)
    status: Optional[EventStatus] = None
    visibility: Optional[EventVisibility] = None
    scoring_type: Optional[ScoringType] = None
    leaderboard_status: Optional[LeaderboardStatus] = None
    team_size: Optional[int] = Field(None, ge=1, le=20)
    require_approval: Optional[bool] = None
    submission_rate_limit: Optional[int] = Field(None, ge=1, le=100)
    dynamic_score_initial: Optional[int] = Field(None, ge=1, le=100_000)
    dynamic_score_minimum: Optional[int] = Field(None, ge=0, le=100_000)
    dynamic_score_decay: Optional[float] = Field(None, ge=0, le=5)


class RegistrationDecision(Body):
    approve: bool


class AnnouncementCreate(Body):
    title: str = Field(min_length=1, max_length=160)
    content: str = Field(min_length=1, max_length=5000)
    visibility: AnnouncementVisibility = AnnouncementVisibility.PUBLIC
    is_pinned: bool = False


# ── Teams ────────────────────────────────────────────────────────────────────

class TeamCreate(Body):
    name: str = Field(min_length=2, max_length=60)
    description: Optional[str] = Field(None, max_length=500)
    country: Country = None
    is_private: bool = False


class TeamUpdate(Body):
    description: Optional[str] = Field(None, max_length=500)
    country: Country = None
    is_private: bool = False


class TeamJoin(Body):
    code: str = Field(min_length=6, max_length=40)


class TeamInvite(Body):
    username: str = Field(min_length=1, max_length=60)


class TeamTransfer(Body):
    user_id: UUID


class Disqualify(Body):
    disqualified: bool
    reason: Optional[str] = Field(None, max_length=300)


# ── Challenges ───────────────────────────────────────────────────────────────

class CategoryCreate(Body):
    name: str = Field(min_length=2, max_length=60)
    color: Optional[str] = Field(None, pattern=r"^#[0-9a-fA-F]{6}$")


class ChallengeCreate(Body):
    name: str = Field(min_length=2, max_length=120)
    description: Optional[str] = Field(None, max_length=20_000)
    points: int = Field(100, ge=0, le=100_000)
    difficulty: Difficulty = Difficulty.MEDIUM
    status: ChallengeStatus = ChallengeStatus.DRAFT
    category_id: Annotated[Optional[UUID], BeforeValidator(_blank_is_none)] = None
    flag: Optional[str] = Field(None, max_length=500)
    is_case_sensitive: bool = True


class ChallengeUpdate(Body):
    name: Optional[str] = Field(None, min_length=2, max_length=120)
    description: Optional[str] = Field(None, max_length=20_000)
    points: Optional[int] = Field(None, ge=0, le=100_000)
    difficulty: Optional[Difficulty] = None
    status: Optional[ChallengeStatus] = None
    category_id: Annotated[Optional[UUID], BeforeValidator(_blank_is_none)] = None


class FlagCreate(Body):
    flag_value: str = Field(min_length=1, max_length=500)
    is_case_sensitive: bool = True


class HintCreate(Body):
    content: str = Field(min_length=1, max_length=5000)
    cost: int = Field(0, ge=0, le=100_000)


class FlagSubmit(Body):
    flag: str = Field(min_length=1, max_length=500)


# ── Administration ───────────────────────────────────────────────────────────

class UserAdminUpdate(Body):
    is_active: Optional[bool] = None
    roles: Optional[list[str]] = Field(None, max_length=5)


class SettingsUpdate(Body):
    platform_name: Optional[str] = Field(None, min_length=1, max_length=60)
    registration_open: Optional[bool] = None
    email_verification_required: Optional[bool] = None
    maintenance_mode: Optional[bool] = None
