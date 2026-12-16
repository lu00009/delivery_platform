"""Saved delivery addresses of the signed-in customer.

Every write locks the user's row first, so one user's address writes run one
at a time: the 10-address limit and the single default cannot be raced. The
partial unique index ``uq_addresses_user_id_default`` backs the single default
in the database.

A user only ever sees their own addresses: another user's address id gets
the same 404 ``ADDRESS_NOT_FOUND`` as an id that does not exist.
"""

import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.addresses import repository
from app.modules.addresses.errors import AddressLimitReached, AddressNotFound, OutOfRange
from app.modules.addresses.models import Address
from app.modules.addresses.schemas import (
    AddressCreateIn,
    AddressListOut,
    AddressOut,
    AddressUpdateIn,
)
from app.modules.users import repository as users_repository
from app.modules.users.models import User

MAX_ADDRESSES_PER_USER = 10
# Ethiopia, roughly; inclusive.
LATITUDE_RANGE = (3.0, 15.0)
LONGITUDE_RANGE = (33.0, 48.0)


def _address_out(address: Address) -> AddressOut:
    return AddressOut(
        id=address.id,
        label=address.label,
        latitude=address.latitude,
        longitude=address.longitude,
        address_text=address.address_text,
        landmark=address.landmark,
        instructions=address.instructions,
        is_default=address.is_default,
        created_at=address.created_at,
        updated_at=address.updated_at,
    )


def _check_in_range(latitude: float, longitude: float) -> None:
    for field, value, (low, high) in (
        ("latitude", latitude, LATITUDE_RANGE),
        ("longitude", longitude, LONGITUDE_RANGE),
    ):
        if not low <= value <= high:
            raise OutOfRange(details={"field": field, "min": low, "max": high})


async def _lock_user(session: AsyncSession, user: User) -> None:
    if await users_repository.get_by_id_for_update(session, user.id) is None:
        raise RuntimeError("authenticated user vanished")  # impossible in one transaction


async def _get_owned(session: AsyncSession, user: User, address_id: uuid.UUID) -> Address:
    address = await repository.get_for_user(session, user.id, address_id)
    if address is None:
        raise AddressNotFound()
    return address


async def list_addresses(session: AsyncSession, user: User) -> AddressListOut:
    addresses = await repository.list_for_user(session, user.id)
    return AddressListOut(items=[_address_out(a) for a in addresses])


async def get_address(session: AsyncSession, user: User, address_id: uuid.UUID) -> AddressOut:
    return _address_out(await _get_owned(session, user, address_id))


async def create_address(session: AsyncSession, user: User, data: AddressCreateIn) -> AddressOut:
    _check_in_range(data.latitude, data.longitude)
    await _lock_user(session, user)
    if await repository.count_for_user(session, user.id) >= MAX_ADDRESSES_PER_USER:
        raise AddressLimitReached(details={"max": MAX_ADDRESSES_PER_USER})
    if data.is_default:
        await repository.clear_default(session, user.id)
    address = Address(
        user_id=user.id,
        label=data.label,
        location=repository.point(data.latitude, data.longitude),
        address_text=data.address_text,
        landmark=data.landmark,
        instructions=data.instructions,
        is_default=data.is_default,
    )
    return _address_out(await repository.add(session, address))


async def update_address(
    session: AsyncSession, user: User, address_id: uuid.UUID, data: AddressUpdateIn
) -> AddressOut:
    fields = data.model_dump(exclude_unset=True)
    latitude, longitude = fields.pop("latitude", None), fields.pop("longitude", None)
    if latitude is not None and longitude is not None:
        _check_in_range(latitude, longitude)
    await _lock_user(session, user)
    address = await _get_owned(session, user, address_id)
    if fields.get("is_default"):
        await repository.clear_default(session, user.id, except_id=address.id)
    if latitude is not None and longitude is not None:
        address.location = repository.point(latitude, longitude)
    for name, value in fields.items():
        setattr(address, name, value)
    return _address_out(await repository.save(session, address))


async def delete_address(session: AsyncSession, user: User, address_id: uuid.UUID) -> None:
    """Deleting the default address makes the most recently added remaining one the default."""
    await _lock_user(session, user)
    address = await _get_owned(session, user, address_id)
    was_default = address.is_default
    await repository.delete(session, address)
    if was_default:
        await repository.promote_latest_to_default(session, user.id)
