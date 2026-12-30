"""The test database: a separate database next to the one in DATABASE_URL.

Tests never touch the dev database. ``use_test_database`` points DATABASE_URL
(and so the app, its engine and Alembic) at ``<name>_test`` on the same server.
``create_test_database`` recreates it once per test session and migrates it with
Alembic, so tests run against the schema the migrations produce, not
``create_all``.
"""

import os
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

from alembic import command
from alembic.config import Config
from sqlalchemy import Connection, make_url, text
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine
from sqlalchemy.pool import NullPool

BACKEND_DIR = Path(__file__).resolve().parent.parent
TEST_DATABASE_SUFFIX = "_test"
# Tests flush this Redis database; the app uses 0 and Celery 1 and 2.
TEST_REDIS_DB = 15
# Connect here to create or drop the test database; it always exists.
MAINTENANCE_DATABASE = "postgres"


def use_test_database() -> str:
    """Point DATABASE_URL at the test database and return the new URL."""
    url = make_url(os.environ["DATABASE_URL"])
    if not url.database:
        raise RuntimeError("DATABASE_URL has no database name")
    if not url.database.endswith(TEST_DATABASE_SUFFIX):
        url = url.set(database=url.database + TEST_DATABASE_SUFFIX)
    test_url = url.render_as_string(hide_password=False)
    os.environ["DATABASE_URL"] = test_url
    return test_url


def use_test_redis() -> str:
    """Point REDIS_URL at the Redis database reserved for tests and return the new URL."""
    parts = urlsplit(os.environ["REDIS_URL"])
    test_url = urlunsplit(parts._replace(path=f"/{TEST_REDIS_DB}"))
    os.environ["REDIS_URL"] = test_url
    return test_url


def _quote_identifier(name: str) -> str:
    return '"' + name.replace('"', '""') + '"'


async def create_test_database(test_url: str) -> None:
    """Drop and recreate the test database (empty, from template1)."""
    url = make_url(test_url)
    assert url.database is not None
    database = _quote_identifier(url.database)
    maintenance: AsyncEngine = create_async_engine(
        url.set(database=MAINTENANCE_DATABASE),
        isolation_level="AUTOCOMMIT",  # CREATE/DROP DATABASE cannot run in a transaction
        poolclass=NullPool,
    )
    try:
        async with maintenance.connect() as connection:
            # FORCE ends connections a previous, interrupted run left open.
            await connection.execute(text(f"DROP DATABASE IF EXISTS {database} WITH (FORCE)"))
            await connection.execute(text(f"CREATE DATABASE {database}"))
    finally:
        await maintenance.dispose()


def _alembic_config(connection: Connection) -> Config:
    config = Config(BACKEND_DIR / "alembic.ini")
    config.attributes["connection"] = connection
    return config


def run_migrations(connection: Connection, revision: str = "head") -> None:
    """``alembic upgrade`` on ``connection`` (call via ``AsyncConnection.run_sync``)."""
    command.upgrade(_alembic_config(connection), revision)


def revert_migrations(connection: Connection, revision: str) -> None:
    """``alembic downgrade`` on ``connection`` (call via ``AsyncConnection.run_sync``)."""
    command.downgrade(_alembic_config(connection), revision)
