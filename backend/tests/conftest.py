"""pytest fixtures shared by all tests."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

# Ensure backend/ is on sys.path so `from app import …` works
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


@pytest.fixture(scope="session")
def engine_override():
    """In-memory SQLite engine for tests."""
    eng = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    return eng


@pytest.fixture(autouse=True, scope="session")
def patch_engine(engine_override):
    """Monkey-patch app.database.engine so all app code uses the test engine."""
    import app.database as db_module
    from app.database import Base

    db_module.engine = engine_override
    db_module.SessionLocal = sessionmaker(bind=engine_override, autocommit=False, autoflush=False)

    # Import models so metadata is populated
    import app.models  # noqa: F401

    Base.metadata.create_all(bind=engine_override)
    yield
    Base.metadata.drop_all(bind=engine_override)


@pytest.fixture()
def db_session(patch_engine, engine_override):
    """Return a fresh session that is rolled back after each test."""
    from app.database import SessionLocal
    session = SessionLocal()
    yield session
    session.rollback()
    session.close()
