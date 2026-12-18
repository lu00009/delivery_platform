import uuid
from typing import Annotated, Any

from fastapi import APIRouter, Depends, status

from app.core.errors import ErrorResponse
from app.core.pagination import Page, PageParamsDep
from app.core.storage import StorageDep
from app.db.session import SessionDep
from app.modules.admins.dependencies import SettingsEdit
from app.modules.auth.dependencies import require_roles
from app.modules.browse.router import NowDep
from app.modules.catalog import service
from app.modules.catalog.schemas import (
    AvailabilityIn,
    BulkAvailabilityIn,
    BulkAvailabilityOut,
    CategoryAdminOut,
    CategoryCreateIn,
    CategoryReorderIn,
    CategoryTreeListOut,
    CategoryUpdateIn,
    OptionCreateIn,
    OptionGroupCreateIn,
    OptionGroupOut,
    OptionGroupUpdateIn,
    OptionOut,
    OptionUpdateIn,
    ProductCreateIn,
    ProductImportIn,
    ProductImportOut,
    ProductOut,
    ProductUpdateIn,
    SectionCreateIn,
    SectionListOut,
    SectionOut,
    SectionUpdateIn,
)
from app.modules.idempotency.dependencies import IdempotencyKeyHeader
from app.modules.merchants.models import MerchantCategory
from app.modules.users.models import User, UserRole

merchant_router = APIRouter(prefix="/merchants/{merchant_id}", tags=["merchant catalog"])
admin_router = APIRouter(prefix="/admin/categories", tags=["admin: categories"])
public_router = APIRouter(tags=["browse"])

# Merchant owners and staff; other roles get 403 FORBIDDEN. Membership of the
# merchant itself is checked in the service (404 MERCHANT_NOT_FOUND otherwise).
CatalogEditor = Annotated[
    User, Depends(require_roles(UserRole.MERCHANT_OWNER, UserRole.MERCHANT_STAFF))
]


def _errors(*statuses: int) -> dict[int | str, dict[str, Any]]:
    return {code: {"model": ErrorResponse} for code in statuses}


_WRITE_ERRORS = _errors(401, 403, 404, 409, 422)
_READ_ERRORS = _errors(401, 403, 404, 422)


# ---------------------------------------------------------------------------
# Public


@public_router.get("/categories", response_model=CategoryTreeListOut, responses=_errors(422))
async def list_categories(
    session: SessionDep, merchant_category: MerchantCategory | None = None
) -> CategoryTreeListOut:
    """Active platform categories as a tree. No authentication."""
    return await service.category_tree(session, merchant_category=merchant_category)


# ---------------------------------------------------------------------------
# Admin


@admin_router.get("", response_model=Page[CategoryAdminOut], responses=_errors(401, 403, 422))
async def admin_list_categories(
    _: SettingsEdit,
    session: SessionDep,
    page: PageParamsDep,
    merchant_category: MerchantCategory | None = None,
) -> Page[CategoryAdminOut]:
    """Every category, inactive ones included, flat, by sort_order."""
    return await service.list_categories_for_admin(
        session, page, merchant_category=merchant_category
    )


@admin_router.post(
    "/reorder", response_model=list[CategoryAdminOut], responses=_errors(401, 403, 422)
)
async def admin_reorder_categories(
    body: CategoryReorderIn, actor: SettingsEdit, session: SessionDep
) -> list[CategoryAdminOut]:
    """Order the categories under one parent (``sort_order`` 0, 1, 2...). Audited.

    422 ``CATEGORY_REORDER_MISMATCH`` unless every sibling is listed exactly once.
    """
    return await service.reorder_categories(session, actor, body)


@admin_router.get("/{category_id}", response_model=CategoryAdminOut, responses=_READ_ERRORS)
async def admin_get_category(
    category_id: uuid.UUID, _: SettingsEdit, session: SessionDep
) -> CategoryAdminOut:
    return await service.get_category_for_admin(session, category_id)


@admin_router.post(
    "",
    response_model=CategoryAdminOut,
    status_code=status.HTTP_201_CREATED,
    responses=_errors(401, 403, 409, 422),
)
async def admin_create_category(
    body: CategoryCreateIn, actor: SettingsEdit, session: SessionDep
) -> CategoryAdminOut:
    """409 ``CATEGORY_SLUG_TAKEN``; 422 ``INVALID_PARENT_CATEGORY``. Audited."""
    return await service.create_category(session, actor, body)


@admin_router.patch("/{category_id}", response_model=CategoryAdminOut, responses=_WRITE_ERRORS)
async def admin_update_category(
    category_id: uuid.UUID, body: CategoryUpdateIn, actor: SettingsEdit, session: SessionDep
) -> CategoryAdminOut:
    """Only the fields sent change. 422 ``INVALID_PARENT_CATEGORY`` for a cycle. Audited."""
    return await service.update_category(session, actor, category_id, body)


@admin_router.delete(
    "/{category_id}", status_code=status.HTTP_204_NO_CONTENT, responses=_WRITE_ERRORS
)
async def admin_delete_category(
    category_id: uuid.UUID, actor: SettingsEdit, session: SessionDep
) -> None:
    """409 ``CATEGORY_IN_USE`` with subcategories or products (deactivate it instead). Audited."""
    await service.delete_category(session, actor, category_id)


# ---------------------------------------------------------------------------
# Merchant: sections


@merchant_router.get("/sections", response_model=SectionListOut, responses=_READ_ERRORS)
async def list_sections(
    merchant_id: uuid.UUID, user: CatalogEditor, session: SessionDep
) -> SectionListOut:
    return await service.list_sections(session, user, merchant_id)


@merchant_router.post(
    "/sections",
    response_model=SectionOut,
    status_code=status.HTTP_201_CREATED,
    responses=_WRITE_ERRORS,
)
async def create_section(
    merchant_id: uuid.UUID, body: SectionCreateIn, user: CatalogEditor, session: SessionDep
) -> SectionOut:
    return await service.create_section(session, user, merchant_id, body)


@merchant_router.patch("/sections/{section_id}", response_model=SectionOut, responses=_WRITE_ERRORS)
async def update_section(
    merchant_id: uuid.UUID,
    section_id: uuid.UUID,
    body: SectionUpdateIn,
    user: CatalogEditor,
    session: SessionDep,
) -> SectionOut:
    return await service.update_section(session, user, merchant_id, section_id, body)


@merchant_router.delete(
    "/sections/{section_id}", status_code=status.HTTP_204_NO_CONTENT, responses=_WRITE_ERRORS
)
async def delete_section(
    merchant_id: uuid.UUID, section_id: uuid.UUID, user: CatalogEditor, session: SessionDep
) -> None:
    """409 ``SECTION_NOT_EMPTY`` while products are in it."""
    await service.delete_section(session, user, merchant_id, section_id)


# ---------------------------------------------------------------------------
# Merchant: products


# Under /catalog: GET /merchants/{id_or_slug}/products is the public paginated menu.
@merchant_router.get("/catalog/products", response_model=Page[ProductOut], responses=_READ_ERRORS)
async def list_products(
    merchant_id: uuid.UUID,
    user: CatalogEditor,
    session: SessionDep,
    storage: StorageDep,
    page: PageParamsDep,
    section_id: uuid.UUID | None = None,
) -> Page[ProductOut]:
    """Every product, inactive and unavailable ones included, by section then sort_order."""
    return await service.list_products(
        session, storage, user, merchant_id, page, section_id=section_id
    )


@merchant_router.post(
    "/products",
    response_model=ProductOut,
    status_code=status.HTTP_201_CREATED,
    responses=_WRITE_ERRORS,
)
async def create_product(
    merchant_id: uuid.UUID,
    body: ProductCreateIn,
    user: CatalogEditor,
    session: SessionDep,
    storage: StorageDep,
) -> ProductOut:
    """422 ``INVALID_PLATFORM_CATEGORY``; 404 ``SECTION_NOT_FOUND``; image keys must be
    the caller's confirmed ``product_image`` uploads."""
    return await service.create_product(session, storage, user, merchant_id, body)


# Declared before /products/{product_id} so "availability" is never read as an id.
@merchant_router.post(
    "/products/availability", response_model=BulkAvailabilityOut, responses=_WRITE_ERRORS
)
async def bulk_set_availability(
    merchant_id: uuid.UUID, body: BulkAvailabilityIn, user: CatalogEditor, session: SessionDep
) -> BulkAvailabilityOut:
    """Turn many products on or off at once. All or nothing: 404 ``PRODUCT_NOT_FOUND``
    with ``details.missing`` if any id is not this merchant's."""
    return await service.bulk_set_availability(session, user, merchant_id, body)


@merchant_router.post(
    "/products/import",
    response_model=ProductImportOut,
    status_code=status.HTTP_201_CREATED,
    responses=_WRITE_ERRORS,
)
async def import_products(
    merchant_id: uuid.UUID,
    body: ProductImportIn,
    idempotency_key: IdempotencyKeyHeader,
    user: CatalogEditor,
    session: SessionDep,
    now: NowDep,
) -> ProductImportOut:
    """Create up to 500 products at once (a CSV file the client parsed). All or nothing.

    Sections are named per row and created when missing. 422
    ``PRODUCT_IMPORT_INVALID`` lists every bad row in ``details.rows`` (``row``
    is the 0-based index in ``rows``; ``code`` is ``invalid_platform_category``,
    ``duplicate_in_file`` or ``product_exists``) and imports nothing.
    ``Idempotency-Key`` is required: a retry with the same key and body
    returns the first response.
    """
    return await service.import_products(session, user, merchant_id, body, idempotency_key, now)


@merchant_router.get("/products/{product_id}", response_model=ProductOut, responses=_READ_ERRORS)
async def get_product(
    merchant_id: uuid.UUID,
    product_id: uuid.UUID,
    user: CatalogEditor,
    session: SessionDep,
    storage: StorageDep,
) -> ProductOut:
    return await service.get_product(session, storage, user, merchant_id, product_id)


@merchant_router.patch("/products/{product_id}", response_model=ProductOut, responses=_WRITE_ERRORS)
async def update_product(
    merchant_id: uuid.UUID,
    product_id: uuid.UUID,
    body: ProductUpdateIn,
    user: CatalogEditor,
    session: SessionDep,
    storage: StorageDep,
) -> ProductOut:
    """Only the fields sent change; ``image_keys`` replaces the list."""
    return await service.update_product(session, storage, user, merchant_id, product_id, body)


@merchant_router.delete(
    "/products/{product_id}", status_code=status.HTTP_204_NO_CONTENT, responses=_WRITE_ERRORS
)
async def delete_product(
    merchant_id: uuid.UUID, product_id: uuid.UUID, user: CatalogEditor, session: SessionDep
) -> None:
    """Deletes the product with its option groups. To hide it, set ``is_active`` false."""
    await service.delete_product(session, user, merchant_id, product_id)


@merchant_router.patch(
    "/products/{product_id}/availability", response_model=ProductOut, responses=_WRITE_ERRORS
)
async def set_availability(
    merchant_id: uuid.UUID,
    product_id: uuid.UUID,
    body: AvailabilityIn,
    user: CatalogEditor,
    session: SessionDep,
    storage: StorageDep,
) -> ProductOut:
    """Set ``is_available`` and/or ``stock_qty`` (null stops stock tracking)."""
    return await service.set_availability(session, storage, user, merchant_id, product_id, body)


# ---------------------------------------------------------------------------
# Merchant: option groups and options


@merchant_router.post(
    "/products/{product_id}/option-groups",
    response_model=OptionGroupOut,
    status_code=status.HTTP_201_CREATED,
    responses=_WRITE_ERRORS,
)
async def create_option_group(
    merchant_id: uuid.UUID,
    product_id: uuid.UUID,
    body: OptionGroupCreateIn,
    user: CatalogEditor,
    session: SessionDep,
) -> OptionGroupOut:
    """422 ``INVALID_SELECTION_RANGE`` unless ``min_select <= max_select`` and
    ``required`` is true exactly when ``min_select >= 1``."""
    return await service.create_option_group(session, user, merchant_id, product_id, body)


@merchant_router.patch(
    "/option-groups/{group_id}", response_model=OptionGroupOut, responses=_WRITE_ERRORS
)
async def update_option_group(
    merchant_id: uuid.UUID,
    group_id: uuid.UUID,
    body: OptionGroupUpdateIn,
    user: CatalogEditor,
    session: SessionDep,
) -> OptionGroupOut:
    return await service.update_option_group(session, user, merchant_id, group_id, body)


@merchant_router.delete(
    "/option-groups/{group_id}", status_code=status.HTTP_204_NO_CONTENT, responses=_WRITE_ERRORS
)
async def delete_option_group(
    merchant_id: uuid.UUID, group_id: uuid.UUID, user: CatalogEditor, session: SessionDep
) -> None:
    await service.delete_option_group(session, user, merchant_id, group_id)


@merchant_router.post(
    "/option-groups/{group_id}/options",
    response_model=OptionOut,
    status_code=status.HTTP_201_CREATED,
    responses=_WRITE_ERRORS,
)
async def create_option(
    merchant_id: uuid.UUID,
    group_id: uuid.UUID,
    body: OptionCreateIn,
    user: CatalogEditor,
    session: SessionDep,
) -> OptionOut:
    return await service.create_option(session, user, merchant_id, group_id, body)


@merchant_router.patch("/options/{option_id}", response_model=OptionOut, responses=_WRITE_ERRORS)
async def update_option(
    merchant_id: uuid.UUID,
    option_id: uuid.UUID,
    body: OptionUpdateIn,
    user: CatalogEditor,
    session: SessionDep,
) -> OptionOut:
    return await service.update_option(session, user, merchant_id, option_id, body)


@merchant_router.delete(
    "/options/{option_id}", status_code=status.HTTP_204_NO_CONTENT, responses=_WRITE_ERRORS
)
async def delete_option(
    merchant_id: uuid.UUID, option_id: uuid.UUID, user: CatalogEditor, session: SessionDep
) -> None:
    await service.delete_option(session, user, merchant_id, option_id)
