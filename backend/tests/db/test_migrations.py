"""Data migrations, run for real: downgrade, insert old rows, upgrade, look.

Postgres runs DDL in transactions, so each test works in one transaction on
its own connection and rolls it back: the shared test database stays at head.
"""

import uuid
from collections.abc import AsyncIterator

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection, create_async_engine
from sqlalchemy.pool import NullPool

from app.db.ids import uuid7
from app.db.session import get_engine
from tests.database import revert_migrations, run_migrations

BEFORE_ON_FOOT_REMOVAL = "d0f2a4c6e8b9"
ON_FOOT_REMOVAL = "e1a3c5d7f9b0"


@pytest.fixture
async def migration_connection(test_database: None) -> AsyncIterator[AsyncConnection]:
    """A connection of its own (no cached statements shared with other tests), rolled back."""
    engine = create_async_engine(get_engine().url, poolclass=NullPool)
    async with engine.connect() as connection:
        transaction = await connection.begin()
        try:
            yield connection
        finally:
            await transaction.rollback()
    await engine.dispose()


async def enum_values(connection: AsyncConnection, name: str) -> list[str]:
    rows = await connection.scalars(
        text(
            "SELECT e.enumlabel FROM pg_enum e JOIN pg_type t ON t.oid = e.enumtypid "
            "WHERE t.typname = :name ORDER BY e.enumsortorder"
        ),
        {"name": name},
    )
    return list(rows)


async def insert_old_courier(
    connection: AsyncConnection, number: int, vehicle: str, status: str, *, online: bool = False
) -> uuid.UUID:
    user_id, courier_id = uuid7(), uuid7()
    await connection.execute(
        text("INSERT INTO users (id, phone, role) VALUES (:id, :phone, 'courier')"),
        {"id": user_id, "phone": f"+2519770000{number:02d}"},
    )
    await connection.execute(
        text(
            "INSERT INTO couriers (id, user_id, full_name, vehicle_type, status, is_online) "
            "VALUES (:id, :user_id, 'Abebe', CAST(CAST(:vehicle AS text) AS vehicle_type), "
            "CAST(CAST(:status AS text) AS courier_status), :online)"
        ),
        {
            "id": courier_id,
            "user_id": user_id,
            "vehicle": vehicle,
            "status": status,
            "online": online,
        },
    )
    return courier_id


async def test_on_foot_couriers_go_back_to_draft(migration_connection: AsyncConnection) -> None:
    connection = migration_connection
    await connection.run_sync(revert_migrations, BEFORE_ON_FOOT_REMOVAL)
    assert "on_foot" in await enum_values(connection, "vehicle_type")
    walkers = [
        await insert_old_courier(connection, 1, "on_foot", "approved", online=True),
        await insert_old_courier(connection, 2, "on_foot", "submitted"),
    ]
    cyclist = await insert_old_courier(connection, 3, "bicycle", "approved", online=True)

    await connection.run_sync(run_migrations, ON_FOOT_REMOVAL)

    assert await enum_values(connection, "vehicle_type") == ["bicycle", "motorbike", "car", "bajaj"]
    rows = {
        row.id: (row.vehicle_type, row.status, row.is_online, row.rejection_reason)
        for row in await connection.execute(
            text(
                "SELECT id, vehicle_type::text, status::text, is_online, rejection_reason "
                "FROM couriers"
            )
        )
    }
    reason = "Please choose a vehicle type and resubmit"
    for walker in walkers:
        assert rows[walker] == ("bicycle", "draft", False, reason)
    assert rows[cyclist] == ("bicycle", "approved", True, None)


async def test_the_on_foot_downgrade_restores_the_value_and_the_setting(
    migration_connection: AsyncConnection,
) -> None:
    connection = migration_connection
    await connection.run_sync(revert_migrations, BEFORE_ON_FOOT_REMOVAL)

    assert await enum_values(connection, "vehicle_type") == [
        "bicycle",
        "motorbike",
        "car",
        "on_foot",
        "bajaj",
    ]
    limit = await connection.scalar(text("SELECT parcel_on_foot_max_km FROM platform_settings"))
    assert limit == 3
