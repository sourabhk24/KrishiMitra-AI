"""Settings, read from environment variables or backend/.env."""

from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=Path(__file__).resolve().parents[1] / ".env", extra="ignore")

    # SQLAlchemy URL. Default matches backend/docker-compose.yml (dev only).
    database_url: str = "postgresql+psycopg://krishimitra:krishimitra@127.0.0.1:5433/krishimitra"
    db_dir: Path = REPO_ROOT / "db"

    @property
    def psycopg_url(self) -> str:
        """Plain libpq URL for the migration runner (no SQLAlchemy driver suffix)."""
        return self.database_url.replace("postgresql+psycopg://", "postgresql://", 1)


settings = Settings()
