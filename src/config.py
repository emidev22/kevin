"""Application configuration loaded from environment variables and .env file."""

from functools import lru_cache
from typing import Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import SecretStr, computed_field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import URL


class Settings(BaseSettings):
    """Configuration settings for the Kevin operations bot."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Discord Credentials
    DISCORD_TOKEN: SecretStr
    DISCORD_GUILD_ID: int | None = None
    DISCORD_GM_ROLE_IDS: list[int] = []
    DISCORD_APPROVAL_CHANNEL_ID: int | None = None
    DISCORD_LEDGER_FORUM_ID: int | None = None
    DISCORD_CYCLE_CHANNEL_ID: int | None = None
    DISCORD_CYCLE_NOTIFY_ROLE_ID: int | None = None
    CYCLE_TIMEZONE: str = "UTC"

    @field_validator("CYCLE_TIMEZONE")
    @classmethod
    def validate_cycle_timezone(cls, value: str) -> str:
        """Require an available IANA timezone for cycle dates."""
        try:
            ZoneInfo(value)
        except (ZoneInfoNotFoundError, ValueError) as exc:
            raise ValueError("CYCLE_TIMEZONE must be an available IANA timezone") from exc
        return value

    # PostgreSQL Connection Parameters
    POSTGRES_USER: str = "kevin"
    POSTGRES_PASSWORD: str = "kevin_dev_password"
    POSTGRES_DB: str = "kevin_db"
    POSTGRES_HOST: str = "localhost"
    POSTGRES_PORT: int = 5432

    # Foundry VTT
    FOUNDRY_URL: str = "http://localhost:30000"
    FOUNDRY_MIDDLEWARE_URL: str | None = None
    FOUNDRY_ACCESS_URL: str | None = None
    FOUNDRY_API_KEY: SecretStr = SecretStr("mock_foundry_key")

    # Web View (Availability Grid)
    WEB_HOST: str = "0.0.0.0"
    WEB_PORT: int = 8000
    WEB_SECRET_KEY: SecretStr = SecretStr("dev_insecure_secret_key")

    # Runtime Environment
    ENVIRONMENT: Literal["development", "production", "test"] = "development"

    @computed_field  # type: ignore[prop-decorator]
    @property
    def database_url(self) -> str:
        """Constructs the async PostgreSQL connection URI."""
        return URL.create(
            drivername="postgresql+asyncpg",
            username=self.POSTGRES_USER,
            password=self.POSTGRES_PASSWORD,
            host=self.POSTGRES_HOST,
            port=self.POSTGRES_PORT,
            database=self.POSTGRES_DB,
        ).render_as_string(hide_password=False)


@lru_cache
def get_settings() -> Settings:
    """Singleton getter for application settings."""
    return Settings()  # type: ignore[call-arg]  # pyright: ignore[reportCallIssue]


# Global instance for easy imports across the app
settings = get_settings()
