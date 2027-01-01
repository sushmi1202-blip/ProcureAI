from pathlib import Path
from typing import Literal
from urllib.parse import parse_qs, urlsplit

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


BACKEND_DIR = Path(__file__).resolve().parent.parent
DEFAULT_DATABASE = BACKEND_DIR / "data" / "procureai.db"


class Settings(BaseSettings):
    app_name: str = "ProcureAI Backend"
    environment: Literal["development", "production"] = "development"
    database_url: str = Field(default=f"sqlite:///{DEFAULT_DATABASE.as_posix()}", repr=False)
    frontend_origins: list[str] = [
        "http://127.0.0.1:5173",
        "http://localhost:5173",
    ]
    auth_trusted_origins: list[str] = [
        "http://127.0.0.1:5173", "http://localhost:5173",
        "http://127.0.0.1:8000", "http://localhost:8000",
    ]
    session_minutes: int = Field(default=60, ge=1, le=1440)
    cookie_samesite: Literal["lax", "strict", "none"] | None = None
    login_email_limit: int = Field(default=5, ge=1)
    login_email_window_seconds: int = Field(default=300, ge=1)
    login_ip_limit: int = Field(default=30, ge=1)
    login_ip_window_seconds: int = Field(default=60, ge=1)

    @model_validator(mode="after")
    def validate_production_origins(self):
        if self.cookie_samesite == "none" and self.environment != "production":
            raise ValueError("SameSite=None requires Secure cookies in production")
        if self.environment == "production":
            def valid_origin(origin: str) -> bool:
                try:
                    parsed = urlsplit(origin)
                    return bool(parsed.scheme == "https" and parsed.hostname and
                                not parsed.username and not parsed.password and
                                not parsed.path and not parsed.query and not parsed.fragment and
                                "*" not in origin and parsed.port != 0)
                except ValueError:
                    return False

            if (not self.frontend_origins or not self.auth_trusted_origins or
                    not all(valid_origin(origin) for origin in self.auth_trusted_origins + self.frontend_origins) or
                    not set(self.frontend_origins).issubset(self.auth_trusted_origins)):
                raise ValueError("Production origins must be explicitly configured HTTPS origins")
            if not self.database_url.startswith(("postgresql://", "postgres://", "postgresql+psycopg://")):
                raise ValueError("Production requires a PostgreSQL DATABASE_URL")
            try:
                database = urlsplit(self.database_url)
                sslmode = parse_qs(database.query).get("sslmode", ["require"])
                if not database.hostname or sslmode not in (["require"], ["verify-ca"], ["verify-full"]):
                    raise ValueError
            except ValueError:
                raise ValueError("Production requires a PostgreSQL host and secure SSL mode") from None
        return self

    @property
    def cookie_secure(self) -> bool:
        return self.environment == "production"

    @property
    def effective_cookie_samesite(self) -> Literal["lax", "strict", "none"]:
        return self.cookie_samesite or ("none" if self.cookie_secure else "lax")

    @property
    def cookie_name(self) -> str:
        return "__Host-procureai_session" if self.cookie_secure else "procureai_session"

    model_config = SettingsConfigDict(
        env_file=BACKEND_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
        hide_input_in_errors=True,
    )


settings = Settings()
