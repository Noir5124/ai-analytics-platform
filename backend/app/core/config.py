from functools import lru_cache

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


@lru_cache
def get_settings() -> Settings:
    return Settings()
