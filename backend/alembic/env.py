import asyncio
from logging.config import fileConfig

import geoalchemy2  # noqa: F401  (registers PostGIS types for reflection and autogenerate)
from alembic import context
from alembic.runtime.environment import IncludeNameFn, NameFilterParentNames, NameFilterType
from sqlalchemy import pool, text
from sqlalchemy.engine import Connection
from sqlalchemy.ext.asyncio import async_engine_from_config

from app.core.config import get_settings
from app.db.models import Base

config = context.config
# configparser treats "%" as interpolation, e.g. in a URL-encoded password.
config.set_main_option("sqlalchemy.url", get_settings().database_url.replace("%", "%%"))

# A caller that runs migrations programmatically (the test suite) passes its own
# connection here and keeps its own logging setup.
external_connection: Connection | None = config.attributes.get("connection")

if config.config_file_name is not None and external_connection is None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata

# Tables created by extensions (PostGIS spatial_ref_sys, the tiger geocoder,
# topology). The postgis image puts the tiger and topology schemas on the
# database search_path, so they are reflected as if they lived in the default
# schema; autogenerate must never try to drop them.
EXTENSION_TABLES_SQL = text(
    """
    SELECT c.relname
    FROM pg_class c
    JOIN pg_depend d ON d.classid = 'pg_class'::regclass AND d.objid = c.oid
    WHERE d.deptype = 'e' AND c.relkind IN ('r', 'v', 'm', 'p', 'f')
    """
)


def make_include_name(extension_tables: set[str]) -> IncludeNameFn:
    def include_name(
        name: str | None, type_: NameFilterType, parent_names: NameFilterParentNames
    ) -> bool:
        return not (type_ == "table" and name in extension_tables)

    return include_name


def run_migrations_offline() -> None:
    context.configure(
        url=config.get_main_option("sqlalchemy.url"),
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
    )
    with context.begin_transaction():
        context.run_migrations()


def do_run_migrations(connection: Connection) -> None:
    extension_tables = set(connection.execute(EXTENSION_TABLES_SQL).scalars())
    context.configure(
        connection=connection,
        target_metadata=target_metadata,
        include_name=make_include_name(extension_tables),
        compare_type=True,
    )
    with context.begin_transaction():
        context.run_migrations()


async def run_migrations_online() -> None:
    connectable = async_engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )
    # begin(), not connect(): the extension-table query in do_run_migrations
    # autobegins a transaction, so Alembic leaves committing it to us. begin()
    # commits when the migrations succeed and rolls back if one fails.
    async with connectable.begin() as connection:
        await connection.run_sync(do_run_migrations)
    await connectable.dispose()


if context.is_offline_mode():
    run_migrations_offline()
elif external_connection is not None:
    do_run_migrations(external_connection)
else:
    asyncio.run(run_migrations_online())
