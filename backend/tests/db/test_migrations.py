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
BEFORE_INSURANCE_REMOVAL = "f2b4d6e8a0c1"
INSURANCE_REMOVAL = "a3c5e7f9b1d2"
WITHDRAWALS = "b4d6f8a0c2e3"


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


async def courier_columns(connection: AsyncConnection) -> set[str]:
    return set(
        await connection.scalars(
            text("SELECT column_name FROM information_schema.columns WHERE table_name = 'couriers'")
        )
    )


async def insert_old_document(connection: AsyncConnection, courier_id: uuid.UUID, kind: str) -> str:
    key = f"courier_doc/{courier_id}/{kind}.pdf"
    await connection.execute(
        text(
            "INSERT INTO courier_documents (id, courier_id, type, object_key) "
            "VALUES (:id, :courier_id, CAST(CAST(:kind AS text) AS courier_document_type), :key)"
        ),
        {"id": uuid7(), "courier_id": courier_id, "kind": kind, "key": key},
    )
    return key


async def test_insurance_is_removed_and_the_other_documents_stay(
    migration_connection: AsyncConnection,
) -> None:
    connection = migration_connection
    await connection.run_sync(revert_migrations, BEFORE_INSURANCE_REMOVAL)
    courier_id = await insert_old_courier(connection, 4, "motorbike", "approved")
    await connection.execute(
        text(
            "UPDATE couriers SET plate_number = 'OR 1-1', insurance_policy_number = 'P-1', "
            "insurance_expires_on = '2027-01-01'"
        )
    )
    await insert_old_document(connection, courier_id, "insurance")
    licence = await insert_old_document(connection, courier_id, "driving_license")

    await connection.run_sync(run_migrations, INSURANCE_REMOVAL)

    assert not {c for c in await courier_columns(connection) if "insurance" in c}
    assert await enum_values(connection, "courier_document_type") == [
        "id_card",
        "driving_license",
        "vehicle_registration",
        "photo",
        "vehicle_photo",
    ]
    keys = list(await connection.scalars(text("SELECT object_key FROM courier_documents")))
    assert keys == [licence]
    status = await connection.scalar(text("SELECT status::text FROM couriers"))
    assert status == "approved"


async def test_the_insurance_downgrade_restores_the_columns_and_the_document_type(
    migration_connection: AsyncConnection,
) -> None:
    connection = migration_connection
    await connection.run_sync(revert_migrations, BEFORE_INSURANCE_REMOVAL)

    columns = await courier_columns(connection)
    assert {"insurance_policy_number", "insurance_expires_on"} <= columns
    assert "insurance" in await enum_values(connection, "courier_document_type")


async def test_the_withdrawals_migration_keeps_old_payouts_and_can_be_undone(
    migration_connection: AsyncConnection,
) -> None:
    connection = migration_connection
    await connection.run_sync(revert_migrations, INSURANCE_REMOVAL)
    courier_id = await insert_old_courier(connection, 9, "bicycle", "approved")
    admin_id, payout_id = uuid7(), uuid7()
    await connection.execute(
        text("INSERT INTO users (id, email, role) VALUES (:id, 'finance@example.com', 'admin')"),
        {"id": admin_id},
    )
    await connection.execute(
        text(
            "INSERT INTO payouts (id, party_type, party_id, amount_santim, period_start, "
            "period_end, status, created_by_admin_id) VALUES (:id, 'courier', :party, 5000, "
            "'2026-12-01', '2026-12-07', 'requested', :admin)"
        ),
        {"id": payout_id, "party": courier_id, "admin": admin_id},
    )

    await connection.run_sync(run_migrations, WITHDRAWALS)

    row = (
        await connection.execute(
            text(
                "SELECT kind::text, fee_santim, provider, status::text FROM payouts WHERE id = :id"
            ),
            {"id": payout_id},
        )
    ).one()
    assert tuple(row) == ("admin", 0, "manual", "requested")
    weekly = await connection.scalar(
        text("SELECT auto_weekly_payout FROM couriers WHERE id = :id"), {"id": courier_id}
    )
    assert weekly is True

    await connection.run_sync(revert_migrations, INSURANCE_REMOVAL)

    assert await enum_values(connection, "payout_status") == ["requested", "paid", "cancelled"]
    status = await connection.scalar(
        text("SELECT status::text FROM payouts WHERE id = :id"), {"id": payout_id}
    )
    assert status == "requested"
