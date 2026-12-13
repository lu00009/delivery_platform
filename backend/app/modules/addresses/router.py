import uuid
from typing import Annotated, Any

from fastapi import APIRouter, Depends, status

from app.core.errors import ErrorResponse
from app.db.session import SessionDep
from app.modules.addresses import service
from app.modules.addresses.schemas import (
    AddressCreateIn,
    AddressListOut,
    AddressOut,
    AddressUpdateIn,
)
from app.modules.auth.dependencies import require_roles
from app.modules.users.models import User, UserRole

router = APIRouter(prefix="/me/addresses", tags=["addresses"])

# Saved delivery addresses are for customers; other roles get 403 FORBIDDEN.
Customer = Annotated[User, Depends(require_roles(UserRole.CUSTOMER))]


def _errors(*statuses: int) -> dict[int | str, dict[str, Any]]:
    return {code: {"model": ErrorResponse} for code in statuses}


@router.get("", response_model=AddressListOut, responses=_errors(401, 403))
async def list_addresses(user: Customer, session: SessionDep) -> AddressListOut:
    """The signed-in customer's saved addresses."""
    return await service.list_addresses(session, user)


@router.post(
    "",
    response_model=AddressOut,
    status_code=status.HTTP_201_CREATED,
    responses=_errors(401, 403, 409, 422),
)
async def create_address(body: AddressCreateIn, user: Customer, session: SessionDep) -> AddressOut:
    """Save an address. At most 10 per customer (409 ``ADDRESS_LIMIT_REACHED``).

    The point must be in Ethiopia: latitude 3..15, longitude 33..48, else 422
    ``OUT_OF_RANGE`` with ``details.field``.
    """
    return await service.create_address(session, user, body)


@router.get("/{address_id}", response_model=AddressOut, responses=_errors(401, 403, 404, 422))
async def get_address(address_id: uuid.UUID, user: Customer, session: SessionDep) -> AddressOut:
    """One of the customer's addresses; 404 ``ADDRESS_NOT_FOUND`` for anyone else's."""
    return await service.get_address(session, user, address_id)


@router.patch("/{address_id}", response_model=AddressOut, responses=_errors(401, 403, 404, 422))
async def update_address(
    address_id: uuid.UUID, body: AddressUpdateIn, user: Customer, session: SessionDep
) -> AddressOut:
    """Change an address; only the fields sent change. ``is_default: true`` moves the default."""
    return await service.update_address(session, user, address_id, body)


@router.delete(
    "/{address_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    responses=_errors(401, 403, 404, 422),
)
async def delete_address(address_id: uuid.UUID, user: Customer, session: SessionDep) -> None:
    """Delete an address. Deleting the default leaves no default."""
    await service.delete_address(session, user, address_id)
