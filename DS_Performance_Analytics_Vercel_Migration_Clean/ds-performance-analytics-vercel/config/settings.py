"""Environment-backed application and database settings."""

from dataclasses import dataclass
from functools import lru_cache
import os
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy.engine import URL

PROJECT_ROOT = Path(__file__).resolve().parent.parent
load_dotenv(PROJECT_ROOT / ".env")


@dataclass(frozen=True)
class Settings:
    """Immutable runtime settings loaded from environment variables."""

    app_env: str
    app_secret_key: str
    default_theme: str
    db_dialect: str
    db_host: str
    db_port: int
    db_name: str
    db_user: str
    db_password: str
    db_pool_size: int
    db_max_overflow: int
    database_url_override: str | None

    def get_database_url(self) -> str | URL:
        """Return explicit DATABASE_URL override or build a safe SQLAlchemy URL."""
        if self.database_url_override:
            return self.database_url_override

        if self.db_dialect.startswith("sqlite"):
            return f"{self.db_dialect}:///{self.db_name}"

        return URL.create(
            drivername=self.db_dialect,
            username=self.db_user,
            password=self.db_password,
            host=self.db_host,
            port=self.db_port,
            database=self.db_name,
            query={"charset": "utf8mb4"},
        )


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Load and cache runtime settings from environment."""
    return Settings(
        app_env=os.getenv("APP_ENV", "development"),
        app_secret_key=os.getenv("APP_SECRET_KEY", "dev-only-change-in-production"),
        default_theme=os.getenv("DEFAULT_THEME", "light"),
        db_dialect=os.getenv("DB_DIALECT", "mysql+pymysql"),
        db_host=os.getenv("DB_HOST", "127.0.0.1"),
        db_port=int(os.getenv("DB_PORT", "3306")),
        db_name=os.getenv("DB_NAME", "ds_performance_analytics"),
        db_user=os.getenv("DB_USER", "root"),
        db_password=os.getenv("DB_PASSWORD", ""),
        db_pool_size=int(os.getenv("DB_POOL_SIZE", "10")),
        db_max_overflow=int(os.getenv("DB_MAX_OVERFLOW", "20")),
        database_url_override=os.getenv("DATABASE_URL") or None,
    )
