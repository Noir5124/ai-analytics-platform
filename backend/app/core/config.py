from functools import lru_cache

from cryptography.fernet import Fernet
from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(extra="ignore")

    DATABASE_URL: str
    TEST_DATABASE_URL: str = ""
    JWT_SECRET: str
    FILE_ENCRYPTION_KEY: str
    FRONTEND_ORIGIN: str = "http://localhost:5173"
    DATA_DIR: str = "/data"
    MAX_UPLOAD_MB: int = 50
    ACCESS_TOKEN_MINUTES: int = 15
    REFRESH_TOKEN_DAYS: int = 7
    COOKIE_SECURE: bool = True
    # Only enable behind a trusted reverse proxy (dev: the Vite proxy); otherwise clients can spoof their IP.
    TRUST_PROXY_HEADERS: bool = False
    RUN_WORKERS: int = Field(default=2, ge=1)

    @field_validator("JWT_SECRET")
    @classmethod
    def _check_jwt_secret(cls, value: str) -> str:
        if len(value) < 32 or "change-me" in value:
            raise ValueError("JWT_SECRET must be at least 32 characters and not a placeholder")
        return value

    @field_validator("FILE_ENCRYPTION_KEY")
    @classmethod
    def _check_encryption_key(cls, value: str) -> str:
        try:
            Fernet(value)
        except Exception:
            raise ValueError("FILE_ENCRYPTION_KEY must be a valid Fernet key") from None
        return value


@lru_cache
def get_settings() -> Settings:
    return Settings()
