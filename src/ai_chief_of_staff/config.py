
from functools import lru_cache

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application configuration loaded from environment variables."""

    APP_NAME: str = "AI Chief of Staff"
    ENVIRONMENT: str = "development"
    LOG_LEVEL: str = "INFO"

    OPENAI_API_KEY: SecretStr | None = None
    OPENAI_MODEL: str = "gpt-6-luna"

    GMAIL_API_KEY: SecretStr | None = None

    DATABASE_URL: str = (
        "postgresql+asyncpg://chief_staff:chief_staff_dev"
        "@localhost:5433/chief_of_staff"
    )

    GOOGLE_CREDENTIALS_FILE: str = "credentials/credentials.json"
    GOOGLE_TOKEN_FILE: str = "credentials/token.json"

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=True,
        extra="ignore",
    )

@lru_cache
def get_settings() -> Settings:
    """Return cached application settings."""
    return Settings()