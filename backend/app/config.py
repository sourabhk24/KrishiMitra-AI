"""Settings, read from environment variables or backend/.env."""

from pathlib import Path

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=Path(__file__).resolve().parents[1] / ".env", extra="ignore")

    # SQLAlchemy URL. Default matches backend/docker-compose.yml (dev only).
    database_url: str = "postgresql+psycopg://krishimitra:krishimitra@127.0.0.1:5433/krishimitra"
    db_dir: Path = REPO_ROOT / "db"

    @field_validator("database_url")
    @classmethod
    def _sqlalchemy_driver(cls, url: str) -> str:
        """Accept the plain URLs hosts give out (Neon: postgresql://...?sslmode=require)."""
        for prefix in ("postgres://", "postgresql://"):
            if url.startswith(prefix):
                return "postgresql+psycopg://" + url[len(prefix):]
        return url

    # Signs login tokens. Must be set (backend/.env). Generate one with:
    #   python3 -c "import secrets; print(secrets.token_urlsafe(48))"
    jwt_secret: str | None = None
    access_token_minutes: int = 8 * 60   # one working day

    # How the daily job delivers alerts: "log" (write to the log, mark sent)
    # or "manual" (leave pending; send by hand from `python -m app.outbox`).
    alert_sender: str = "log"

    @property
    def psycopg_url(self) -> str:
        """Plain libpq URL for the migration runner (no SQLAlchemy driver suffix)."""
        return self.database_url.replace("postgresql+psycopg://", "postgresql://", 1)


settings = Settings()
