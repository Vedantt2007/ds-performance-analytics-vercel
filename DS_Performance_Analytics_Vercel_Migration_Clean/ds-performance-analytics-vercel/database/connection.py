"""SQLAlchemy engine, session lifecycle management, and database health checks."""

from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

from sqlalchemy import Engine, create_engine, event, text
from sqlalchemy.orm import Session, sessionmaker

from config.settings import Settings, get_settings
from models import Base

_ENGINE_CACHE: dict[str, Engine] = {}


def _attach_sqlite_fk_pragma(engine: Engine) -> None:
    """Enable foreign-key enforcement when running on SQLite."""

    @event.listens_for(engine, "connect")
    def _set_sqlite_pragma(dbapi_connection: Any, _connection_record: Any) -> None:
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()


def build_engine(settings: Settings | None = None, url_override: str | None = None) -> Engine:
    """Create a configured SQLAlchemy Engine for MySQL (or an explicit URL override)."""
    cfg = settings or get_settings()
    db_url = url_override or cfg.get_database_url()
    url_str = str(db_url)

    if url_str.startswith("sqlite"):
        engine = create_engine(
            db_url,
            connect_args={"check_same_thread": False},
            future=True,
        )
        _attach_sqlite_fk_pragma(engine)
        return engine

    return create_engine(
        db_url,
        pool_pre_ping=True,
        pool_size=cfg.db_pool_size,
        max_overflow=cfg.db_max_overflow,
        pool_recycle=1800,
        future=True,
    )


def get_engine(url_override: str | None = None) -> Engine:
    """Return a cached SQLAlchemy Engine for the configured database URL."""
    cfg = get_settings()
    key = url_override or str(cfg.get_database_url())
    if key not in _ENGINE_CACHE:
        _ENGINE_CACHE[key] = build_engine(cfg, url_override=url_override)
    return _ENGINE_CACHE[key]


def dispose_engines() -> None:
    """Dispose all cached engines (useful in tests or shutdown hooks)."""
    for engine in _ENGINE_CACHE.values():
        engine.dispose()
    _ENGINE_CACHE.clear()


def get_session_factory(url_override: str | None = None) -> sessionmaker[Session]:
    """Build a SQLAlchemy sessionmaker bound to the active engine."""
    return sessionmaker(
        bind=get_engine(url_override=url_override),
        autoflush=False,
        autocommit=False,
        expire_on_commit=False,
    )


@contextmanager
def get_session(url_override: str | None = None) -> Iterator[Session]:
    """Provide a transactional database session scope with automatic rollback on error."""
    factory = get_session_factory(url_override=url_override)
    session = factory()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def init_db(url_override: str | None = None) -> None:
    """Create all ORM tables if they do not already exist."""
    engine = get_engine(url_override=url_override)
    Base.metadata.create_all(bind=engine)


def health_check(url_override: str | None = None) -> tuple[bool, str]:
    """Execute a lightweight connectivity probe against the configured database."""
    try:
        engine = get_engine(url_override=url_override)
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        return True, f"Connected successfully ({engine.dialect.name})."
    except Exception as exc:
        return False, f"Database connection failed: {exc}"
