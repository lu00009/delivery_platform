"""``python -m app.cli seed-dev``."""

from datetime import UTC, datetime

import pytest
from fastapi import FastAPI
from httpx import AsyncClient
from sqlalchemy import Select, delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app import cli
from app.core.config import Settings
from app.db.seed import SeedError
from app.modules.addresses.models import Address
from app.modules.auth.service import DEV_TEST_PHONE
from app.modules.browse.router import utc_now
from app.modules.catalog.models import Product, ProductOptionGroup
from app.modules.couriers.models import Courier, CourierStatus
from app.modules.geo.models import Landmark
from app.modules.merchants.models import Merchant, MerchantHours, MerchantStatus
from app.modules.users.models import User, UserRole
from tests.factories import UserFactory

# Wednesday 9 December 2026, 12:00 in Adama.
WEDNESDAY_NOON = datetime(2026, 12, 9, 9, 0, tzinfo=UTC)


async def _count(session: AsyncSession, statement: Select[int]) -> int:
    return int(await session.scalar(statement) or 0)


async def test_seed_dev_creates_the_dev_data(
    db_sessionmaker: async_sessionmaker[AsyncSession], db_session: AsyncSession
) -> None:
    result = await cli.run_seed_dev(db_sessionmaker)

    assert result.created is True
    assert (result.merchants, result.products, result.couriers, result.customers) == (3, 30, 2, 1)
    assert result.zones == 1
    landmarks = list(await db_session.scalars(select(Landmark)))
    assert len(landmarks) == result.landmarks >= 30
    # Nobody has checked their names and positions yet.
    assert all(landmark.needs_verification for landmark in landmarks)
    merchants = list(await db_session.scalars(select(Merchant).order_by(Merchant.slug)))
    assert [(m.slug, m.category.value, m.status) for m in merchants] == [
        ("adama-burger-house", "food", MerchantStatus.APPROVED),
        ("medhin-pharmacy", "pharmacy", MerchantStatus.APPROVED),
        ("nafyad-grocery", "grocery_shop", MerchantStatus.APPROVED),
    ]
    for merchant in merchants:
        assert merchant.latitude is not None and merchant.longitude is not None
        assert abs(merchant.latitude - 8.54) < 0.02 and abs(merchant.longitude - 39.27) < 0.02
        assert (
            await _count(
                db_session,
                select(func.count()).where(Product.merchant_id == merchant.id),
            )
            == 10
        )
        assert (
            await _count(
                db_session,
                select(func.count()).where(MerchantHours.merchant_id == merchant.id),
            )
            == 7
        )
    assert await _count(db_session, select(func.count()).select_from(ProductOptionGroup)) > 0
    couriers = list(await db_session.scalars(select(Courier)))
    assert len(couriers) == 2
    assert all(c.status is CourierStatus.APPROVED for c in couriers)
    customer = await db_session.scalar(select(User).where(User.phone == DEV_TEST_PHONE))
    assert customer is not None and customer.role is UserRole.CUSTOMER
    address = await db_session.scalar(select(Address).where(Address.user_id == customer.id))
    assert address is not None and address.is_default


async def test_seed_dev_twice_changes_nothing(
    db_sessionmaker: async_sessionmaker[AsyncSession], db_session: AsyncSession
) -> None:
    await cli.run_seed_dev(db_sessionmaker)

    again = await cli.run_seed_dev(db_sessionmaker)

    assert again.created is False
    assert again.landmarks == 0
    assert await _count(db_session, select(func.count()).select_from(Merchant)) == 3


async def test_seed_dev_adds_landmarks_to_an_older_dev_database(
    db_sessionmaker: async_sessionmaker[AsyncSession], db_session: AsyncSession
) -> None:
    await cli.run_seed_dev(db_sessionmaker)
    await db_session.execute(delete(Landmark))
    await db_session.commit()

    again = await cli.run_seed_dev(db_sessionmaker)

    assert (again.created, again.landmarks >= 30) == (False, True)


async def test_seed_dev_refuses_to_change_an_existing_users_role(
    db_sessionmaker: async_sessionmaker[AsyncSession], user_factory: UserFactory
) -> None:
    await user_factory(phone=DEV_TEST_PHONE, role=UserRole.COURIER)

    with pytest.raises(SeedError, match="courier"):
        await cli.run_seed_dev(db_sessionmaker)


async def test_seeded_merchants_are_browsable(
    db_sessionmaker: async_sessionmaker[AsyncSession], client: AsyncClient, app: FastAPI
) -> None:
    await cli.run_seed_dev(db_sessionmaker)
    app.dependency_overrides[utc_now] = lambda: WEDNESDAY_NOON

    listing = await client.get("/api/v1/merchants", params={"lat": 8.54, "lng": 39.27})
    pharmacy = await client.get("/api/v1/merchants/medhin-pharmacy")

    assert {m["slug"] for m in listing.json()["items"]} == {
        "adama-burger-house",
        "nafyad-grocery",
        "medhin-pharmacy",
    }
    assert all(m["is_open_now"] for m in listing.json()["items"])
    # The two prescription medicines stay hidden (the detail counts every section's products).
    assert sum(s["product_count"] for s in pharmacy.json()["sections"]) == 8


async def test_seeded_zone_covers_the_seed_merchants_and_customer(
    db_sessionmaker: async_sessionmaker[AsyncSession], client: AsyncClient, db_session: AsyncSession
) -> None:
    await cli.run_seed_dev(db_sessionmaker)

    points = [(m.latitude, m.longitude) for m in await db_session.scalars(select(Merchant))]
    points += [(a.latitude, a.longitude) for a in await db_session.scalars(select(Address))]
    points += [(m.latitude, m.longitude) for m in await db_session.scalars(select(Landmark))]
    for lat, lng in points:
        response = await client.get("/api/v1/zones/check", params={"lat": lat, "lng": lng})
        assert response.json() == {"inside": True}, (lat, lng)


def test_seed_dev_command_refuses_outside_dev(
    monkeypatch: pytest.MonkeyPatch,
    settings: Settings,
    capsys: pytest.CaptureFixture[str],
) -> None:
    staging = settings.model_copy(update={"env": "staging"})
    monkeypatch.setattr(cli, "get_settings", lambda: staging)

    assert cli.main(["seed-dev"]) == 1
    assert "ENV=dev" in capsys.readouterr().err


def test_seed_dev_is_a_cli_command() -> None:
    assert cli.build_parser().parse_args(["seed-dev"]).command == "seed-dev"
