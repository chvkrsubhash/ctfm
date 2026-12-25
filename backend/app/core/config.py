"""Settings, read from environment variables or a .env file."""
from functools import lru_cache
from typing import Literal, Optional

from pydantic_settings import BaseSettings, SettingsConfigDict

PLACEHOLDERS = {"", "CHANGE_ME", "CHANGE_ME_IN_PRODUCTION", "CHANGE_ME_STRONG_PASSWORD", "re_CHANGE_ME"}


def is_set(value: Optional[str]) -> bool:
    return bool(value) and value not in PLACEHOLDERS and not value.startswith("CHANGE_ME")


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=(".env", "../.env"), env_file_encoding="utf-8", extra="ignore")

    APP_ENV: Literal["development", "production", "testing"] = "development"
    APP_NAME: str = "CTF Platform"
    APP_VERSION: str = "2.0.0"
    DEBUG: bool = False

    # Where players open the site. Used for links in emails.
    FRONTEND_URL: str = "http://localhost:3000"
    # Only needed if a page on another address calls the API from the browser.
    ALLOWED_ORIGINS: str = ""

    MONGODB_URL: str = "mongodb://localhost:27017"
    MONGODB_DB_NAME: str = "ctf_platform"
    DATABASE_URL: Optional[str] = None

    JWT_SECRET: str = "CHANGE_ME_IN_PRODUCTION"
    JWT_ACCESS_TOKEN_EXPIRE_MINUTES: int = 15
    JWT_REFRESH_TOKEN_EXPIRE_DAYS: int = 7

    RESEND_API_KEY: Optional[str] = None
    RESEND_FROM_EMAIL: str = "onboarding@resend.dev"

    # database: files live in MongoDB, so nothing else has to be set up.
    STORAGE_PROVIDER: Literal["database", "local", "s3"] = "database"
    LOCAL_STORAGE_PATH: str = "./storage_files"
    MAX_UPLOAD_MB: int = 25
    AWS_ACCESS_KEY_ID: Optional[str] = None
    AWS_SECRET_ACCESS_KEY: Optional[str] = None
    AWS_REGION: str = "us-east-1"
    AWS_S3_BUCKET: Optional[str] = None
    AWS_S3_ENDPOINT_URL: Optional[str] = None

    RATE_LIMIT_ENABLED: bool = True
    # How many proxies stand between a player and this server. Vercel + Render is 2,
    # Render alone is 1, none is 0. Used to find the player's real address.
    TRUSTED_PROXIES: int = 0
    COOKIE_SECURE: bool = False

    # The first administrator. Created at start-up if the account does not exist.
    SUPERADMIN_EMAIL: Optional[str] = None
    SUPERADMIN_USERNAME: str = "superadmin"
    SUPERADMIN_PASSWORD: Optional[str] = None

    @property
    def cors_origins(self) -> list[str]:
        return [o.strip() for o in self.ALLOWED_ORIGINS.split(",") if o.strip() and o.strip() != "*"]

    @property
    def mongo_uri(self) -> str:
        if self.DATABASE_URL and self.DATABASE_URL.startswith(("mongodb://", "mongodb+srv://")):
            return self.DATABASE_URL
        return self.MONGODB_URL

    @property
    def is_production(self) -> bool:
        return self.APP_ENV == "production"

    @property
    def email_enabled(self) -> bool:
        return is_set(self.RESEND_API_KEY)

    @property
    def storage(self) -> str:
        """S3 needs a bucket. Without one, use the database instead of failing on every upload."""
        return "database" if self.STORAGE_PROVIDER == "s3" and not is_set(self.AWS_S3_BUCKET) else self.STORAGE_PROVIDER

    def check(self) -> None:
        """Refuse to run on the internet with a secret that is printed in the public code."""
        if self.is_production and (not is_set(self.JWT_SECRET) or len(self.JWT_SECRET) < 32):
            raise RuntimeError(
                "JWT_SECRET must be a private random value of 32 characters or more. Without it, anyone could "
                "sign in as an administrator. Make one with: python -c \"import secrets; print(secrets.token_hex(32))\"")


@lru_cache()
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
