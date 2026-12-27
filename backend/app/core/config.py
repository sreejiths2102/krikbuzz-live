"""Application configuration loaded from environment variables."""

from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

_ROOT_ENV = Path(__file__).resolve().parents[3] / ".env"

DEFAULT_DEV_JWT_SECRET = "dev-only-insecure-secret-change-me"


class Settings(BaseSettings):
    database_url: str = "postgresql+asyncpg://postgres:postgres@localhost:5432/krikbuzz"
    jwt_secret: str = DEFAULT_DEV_JWT_SECRET
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 60 * 24
    llm_api_key: str = ""
    llm_provider: str = ""
    llm_model: str = ""
    llm_base_url: str = ""
    disable_ai_commentary: bool = False
    redis_url: str | None = None
    cors_origins: str = "http://localhost:5173"

    # Seeded admin account (override via env in production)
    admin_email: str = "admin@krikbuzz.live"
    admin_password: str = "admin12345"
    admin_name: str = "Krikbuzz Admin"

    model_config = SettingsConfigDict(
        env_file=str(_ROOT_ENV),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @property
    def cors_origins_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


settings = Settings()
