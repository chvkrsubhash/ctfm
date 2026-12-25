"""Everything stored in MongoDB."""
from app.models.audit import AuditLog
from app.models.certificate import Certificate
from app.models.challenge import (
    Category, Challenge, ChallengeFile, ChallengeFlag, ChallengeHint, ChallengeStatus, Difficulty,
    FlagType, HintUnlock,
)
from app.models.event import (
    Event, EventRegistration, EventStatus, EventVisibility, LeaderboardStatus, RegistrationStatus, ScoringType,
)
from app.models.notification import Announcement, AnnouncementVisibility, Notification, NotificationType
from app.models.platform import PlatformSettings, RateLimit
from app.models.submission import Solve, Submission, SubmissionResult
from app.models.team import InvitationStatus, Team, TeamInvitation, TeamMember, TeamMemberRole
from app.models.user import ROLES, EmailVerificationToken, PasswordResetToken, User, UserSession

ALL_DOCUMENT_MODELS = [
    User, UserSession, PasswordResetToken, EmailVerificationToken, Event, EventRegistration, Team, TeamMember,
    TeamInvitation, Category, Challenge, ChallengeFlag, ChallengeHint, HintUnlock, ChallengeFile, Submission,
    Solve, Certificate, Announcement, Notification, AuditLog, PlatformSettings, RateLimit,
]
