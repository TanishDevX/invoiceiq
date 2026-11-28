"""Database engine, session factory, and helpers."""
from __future__ import annotations

from collections.abc import Generator

from sqlalchemy import create_engine, text
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.config import settings


def _normalise_url(url: str) -> str:
    """Convert postgres:// or postgresql:// to postgresql+psycopg://."""
    if url.startswith("postgres://"):
        return "postgresql+psycopg://" + url[len("postgres://"):]
    if url.startswith("postgresql://"):
        return "postgresql+psycopg://" + url[len("postgresql://"):]
    return url


_url = _normalise_url(settings.DATABASE_URL)
_is_postgres = _url.startswith("postgresql")

if _is_postgres:
    engine = create_engine(
        _url,
        pool_size=10,
        max_overflow=20,
        pool_pre_ping=True,
        pool_recycle=300,
    )
else:
    engine = create_engine(
        _url,
        connect_args={"check_same_thread": False},
    )

SessionLocal = sessionmaker(bind=engine, autocommit=False, autoflush=False)


class Base(DeclarativeBase):
    pass


def init_db() -> None:
    """Create all tables (idempotent) and apply minor ALTER migrations."""
    from app import models  # noqa: F401 – registers mapped classes
    Base.metadata.create_all(bind=engine)

    # Idempotent migration guard for Phase 6 review columns
    with engine.connect() as conn:
        for col, col_type in [
            ("reviewed_by", "VARCHAR(128)"),
            ("reviewed_at", "DATETIME" if engine.dialect.name == "sqlite" else "TIMESTAMP WITH TIME ZONE"),
            ("review_action", "VARCHAR(16)"),
            ("review_note", "TEXT"),
        ]:
            try:
                conn.execute(text(f"ALTER TABLE invoices ADD COLUMN {col} {col_type}"))
                conn.commit()
            except Exception:
                # Column already exists or table freshly created
                pass


def drop_all() -> None:
    """Drop all tables (used in tests and --reset)."""
    from app import models  # noqa: F401
    Base.metadata.drop_all(bind=engine)


def get_db() -> Generator[Session, None, None]:
    """FastAPI dependency: yields a session and always closes it."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def check_db() -> bool:
    """Return True if the DB is reachable, False otherwise."""
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        return True
    except Exception:
        return False
