"""pytest fixtures shared by all tests."""
from __future__ import annotations

import os
import sys
from pathlib import Path

# Force SQLite in-memory for all offline test runs before any app module imports
os.environ["DATABASE_URL"] = "sqlite:///:memory:"

import pytest
from sqlalchemy import create_engine
from sqlalchemy.pool import StaticPool
from sqlalchemy.orm import sessionmaker

# Ensure backend/ is on sys.path so `from app import …` works
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


def pytest_configure(config):
    config.addinivalue_line("markers", "llm: live LLM tests (skipped unless RUN_LLM_TESTS=1)")


def pytest_collection_modifyitems(config, items):
    """Skip llm-marked tests unless RUN_LLM_TESTS=1."""
    if os.environ.get("RUN_LLM_TESTS") == "1":
        return
    skip_llm = pytest.mark.skip(reason="Set RUN_LLM_TESTS=1 to run live LLM tests")
    for item in items:
        if "llm" in item.keywords:
            item.add_marker(skip_llm)


@pytest.fixture(scope="session")
def engine_override():
    """In-memory SQLite engine for tests."""
    eng = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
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
