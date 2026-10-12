"""Application configuration loaded from environment variables and .env file."""

from functools import lru_cache
from typing import Literal

from pydantic import SecretStr, computed_field
from pydantic_settings import BaseSettings, SettingsConfigDict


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

    # PostgreSQL Connection Parameters
    POSTGRES_USER: str = "kevin"
    POSTGRES_PASSWORD: str = "kevin_dev_password"
    POSTGRES_DB: str = "kevin_db"
    POSTGRES_HOST: str = "localhost"
    POSTGRES_PORT: int = 5432

    # Foundry VTT
    FOUNDRY_URL: str = "http://localhost:30000"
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
        return (
            f"postgresql+asyncpg://{self.POSTGRES_USER}:{self.POSTGRES_PASSWORD.get_secret_value()}"
            f"@{self.POSTGRES_HOST}:{self.POSTGRES_PORT}/{self.POSTGRES_DB}"
            if isinstance(self.POSTGRES_PASSWORD, SecretStr)
            else f"postgresql+asyncpg://{self.POSTGRES_USER}:{self.POSTGRES_PASSWORD}"
            f"@{self.POSTGRES_HOST}:{self.POSTGRES_PORT}/{self.POSTGRES_DB}"
        )


@lru_cache
def get_settings() -> Settings:
    """Singleton getter for application settings."""
    return Settings()  # type: ignore[call-arg]


# Global instance for easy imports across the app
settings = get_settings()
