"""Tests always use their own throw-away database, never peejay.db."""
import os
os.environ["DATABASE_URL"] = "sqlite:///./test_run.db"
os.environ["PEEJAY_NO_DOTENV"] = "1"   # a password saved in backend/.env must never change the tests
import pytest


@pytest.fixture(autouse=True)
def empty_database():
    from db import Base, engine
    assert "test" in str(engine.url), f"refusing to wipe a real database: {engine.url}"
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)


@pytest.fixture(autouse=True)
def fresh_login_limit():
    import sys
    if "main" in sys.modules:
        sys.modules["main"].LIMITER.reset_all()
