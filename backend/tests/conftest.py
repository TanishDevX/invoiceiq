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


@pytest.fixture(autouse=True)
def assert_sqlite_dialect():
    """Autouse fixture asserting that every test runs exclusively against SQLite."""
    import os
    env_url = os.environ.get("DATABASE_URL", "")
    if "sqlite" not in env_url.lower():
        pytest.exit(f"FATAL: DATABASE_URL must be sqlite in tests, got: '{env_url}'! Aborting test run immediately.", returncode=2)
    import app.database as db_module
    dialect_name = db_module.engine.dialect.name
    if dialect_name != "sqlite":
        pytest.exit(f"FATAL: Tests must run against sqlite, but engine dialect is '{dialect_name}'! Aborting test run immediately.", returncode=2)
    yield


@pytest.fixture()
def db_session(patch_engine, engine_override):
    """Return a fresh session that is rolled back after each test."""
    from app.database import SessionLocal
    session = SessionLocal()
    yield session
    session.rollback()
    session.close()
