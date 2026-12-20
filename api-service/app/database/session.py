"""SQLAlchemy engine, session factory, and FastAPI DB dependency."""

from collections.abc import Generator

from sqlalchemy import Engine, create_engine, text
from sqlalchemy.orm import Session, sessionmaker

from app.config import Settings, get_settings

_engine: Engine | None = None
_session_factory: sessionmaker[Session] | None = None


def init_database(settings: Settings | None = None) -> tuple[Engine, sessionmaker[Session]]:
    """Initialize SQLAlchemy engine and session factory once."""
    global _engine, _session_factory
    cfg = settings or get_settings()

    engine_kwargs: dict[str, object] = {
        "pool_pre_ping": True,
        "future": True,
    }
    if not cfg.database_url.startswith("sqlite"):
        engine_kwargs["pool_size"] = cfg.db_pool_size
        engine_kwargs["max_overflow"] = cfg.db_max_overflow

    _engine = create_engine(cfg.database_url, **engine_kwargs)
    _session_factory = sessionmaker(
        bind=_engine,
        autoflush=False,
        autocommit=False,
        expire_on_commit=False,
    )
    return _engine, _session_factory


def get_engine() -> Engine:
    """Return the active SQLAlchemy engine, initializing lazily if needed."""
    global _engine
    if _engine is None:
        init_database()
    assert _engine is not None
    return _engine


def get_session_factory() -> sessionmaker[Session]:
    """Return the active SQLAlchemy sessionmaker, initializing lazily if needed."""
    global _session_factory
    if _session_factory is None:
        init_database()
    assert _session_factory is not None
    return _session_factory


def dispose_database() -> None:
    """Dispose the active SQLAlchemy connection pool during shutdown."""
    global _engine, _session_factory
    if _engine is not None:
        _engine.dispose()
    _engine = None
    _session_factory = None


def check_database_health() -> bool:
    """Execute a lightweight SQL probe to verify active database connectivity."""
    try:
        engine = get_engine()
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        return True
    except Exception:
        return False


def get_db() -> Generator[Session, None, None]:
    """FastAPI dependency yielding a scoped SQLAlchemy session."""
    session = get_session_factory()()
    try:
        yield session
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()
