from functools import lru_cache
from typing import List

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
    )

    # App
    app_name: str = "UniversalMigrate API"
    environment: str = "development"
    debug: bool = False

    # Database
    database_url: str = (
        "postgresql+asyncpg://postgres:postgres@localhost:5432/universalmigrate"
    )

    # JWT
    secret_key: str = "CHANGE-ME-IN-PRODUCTION-USE-A-LONG-RANDOM-STRING-32-CHARS+"
    algorithm: str = "HS256"
    access_token_expire_minutes: int = 60 * 24  # 24 hours

    # CORS
    cors_origins: List[str] = ["http://localhost:3000"]

    # Cookie
    cookie_secure: bool = False  # Set True in production (requires HTTPS)
    cookie_samesite: str = "lax"
    cookie_domain: str = ""  # Empty = browser default (localhost)


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
