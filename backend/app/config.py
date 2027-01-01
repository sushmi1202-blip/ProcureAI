from pathlib import Path
from typing import Literal

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


BACKEND_DIR = Path(__file__).resolve().parent.parent
DEFAULT_DATABASE = BACKEND_DIR / "data" / "procureai.db"


class Settings(BaseSettings):
    app_name: str = "ProcureAI Backend"
    environment: Literal["development", "production"] = "development"
    database_url: str = f"sqlite:///{DEFAULT_DATABASE.as_posix()}"
    frontend_origins: list[str] = [
        "http://127.0.0.1:5173",
        "http://localhost:5173",
    ]
    auth_trusted_origins: list[str] = [
        "http://127.0.0.1:5173", "http://localhost:5173",
        "http://127.0.0.1:8000", "http://localhost:8000",
    ]
    session_minutes: int = Field(default=60, ge=1, le=1440)
    login_email_limit: int = Field(default=5, ge=1)
    login_email_window_seconds: int = Field(default=300, ge=1)
    login_ip_limit: int = Field(default=30, ge=1)
    login_ip_window_seconds: int = Field(default=60, ge=1)

    @model_validator(mode="after")
    def validate_production_origins(self):
        if self.environment == "production":
            origins = self.auth_trusted_origins + self.frontend_origins
            if not origins or any(not origin.startswith("https://") or "*" in origin for origin in origins):
                raise ValueError("Production origins must be explicitly configured HTTPS origins")
        return self

    @property
    def cookie_secure(self) -> bool:
        return self.environment == "production"

    @property
    def cookie_name(self) -> str:
        return "__Host-procureai_session" if self.cookie_secure else "procureai_session"

    model_config = SettingsConfigDict(
        env_file=BACKEND_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


settings = Settings()
