"""Tests run against a real PostgreSQL (the compose `db` service), in a database of their own."""
import os

import psycopg
import pytest

ADMIN_URL = os.environ.get("TEST_ADMIN_URL", "postgresql://ankiminer:ankiminer@localhost:5433/ankiminer")
TEST_DB = "ankiminer_test"
os.environ.setdefault("SECRET_KEY", "test-key-0123456789-0123456789-0123456789")
# set before the app is imported, so its engine points at the test database
os.environ["DATABASE_URL"] = ADMIN_URL.rsplit("/", 1)[0].replace("postgresql://", "postgresql+psycopg://") + "/" + TEST_DB


@pytest.fixture(scope="session", autouse=True)
def database():
    with psycopg.connect(ADMIN_URL, autocommit=True) as con:
        con.execute(f"DROP DATABASE IF EXISTS {TEST_DB} WITH (FORCE)")
        con.execute(f"CREATE DATABASE {TEST_DB}")
    from alembic import command
    from alembic.config import Config

    command.upgrade(Config(os.path.join(os.path.dirname(__file__), "..", "alembic.ini")), "head")
    yield


@pytest.fixture
def client():
    from fastapi.testclient import TestClient

    from ankiminer_server.app import app

    from ankiminer_server import auth
    from ankiminer_server.db import engine

    with engine.begin() as con:  # every test starts with empty tables
        con.exec_driver_sql("TRUNCATE users, invites, refresh_tokens, records CASCADE")
    auth.limiter.clear()
    with TestClient(app) as c:
        yield c


@pytest.fixture
def invite():
    """Returns a function that creates an invite through the admin command and returns its code."""
    import contextlib
    import io

    from ankiminer_server import admin

    def make() -> str:
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            admin.main(["invite"])
        return out.getvalue().strip()

    return make
