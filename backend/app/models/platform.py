"""Settings an administrator can change, and the counters behind the limits."""
from datetime import datetime

from beanie import Document


class PlatformSettings(Document):
    id: str = "platform"
    platform_name: str = "CTF Platform"
    registration_open: bool = True
    email_verification_required: bool = False
    maintenance_mode: bool = False

    class Settings:
        name = "platform_settings"


class RateLimit(Document):
    id: str
    hits: int = 0
    expires_at: datetime

    class Settings:
        name = "rate_limits"
