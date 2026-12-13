from datetime import UTC, datetime
from typing import Any

from httpx import AsyncClient, Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.ids import uuid7
from app.modules.addresses.repository import point
from app.modules.merchants.models import (
    Merchant,
    MerchantCategory,
    MerchantDocument,
    MerchantDocumentType,
    MerchantStatus,
)
from app.modules.uploads.models import Upload, UploadPurpose, UploadStatus
from app.modules.users.models import User

MERCHANTS_URL = "/api/v1/merchants"
ADMIN_MERCHANTS_URL = "/api/v1/admin/merchants"


def merchant_url(merchant_id: object, action: str = "") -> str:
    return f"{MERCHANTS_URL}/{merchant_id}{'/' + action if action else ''}"


def admin_url(merchant_id: object, action: str = "") -> str:
    return f"{ADMIN_MERCHANTS_URL}/{merchant_id}{'/' + action if action else ''}"


def error_code(response: Response) -> str:
    code: str = response.json()["error"]["code"]
    return code


def merchant_body(**overrides: Any) -> dict[str, Any]:
    body: dict[str, Any] = {
        "name": "Adama Burger House",
        "category": "food",
        "description": "Burgers and juice",
        "phone": "0911223344",
        "latitude": 8.5414,
        "longitude": 39.2689,
        "address_text": "Kebele 04, near Adama Stadium",
    }
    body.update(overrides)
    return body


async def confirmed_upload(
    session: AsyncSession,
    owner: User,
    *,
    purpose: UploadPurpose = UploadPurpose.MERCHANT_DOC,
    status: UploadStatus = UploadStatus.CONFIRMED,
) -> str:
    """Insert an upload as if presigned, PUT and confirmed; returns its object key."""
    content_type = "application/pdf" if purpose is UploadPurpose.MERCHANT_DOC else "image/png"
    key = f"test/{uuid7()}"
    session.add(
        Upload(
            owner_user_id=owner.id,
            purpose=purpose,
            object_key=key,
            content_type=content_type,
            size_bytes=1000,
            status=status,
            confirmed_at=datetime.now(UTC) if status is UploadStatus.CONFIRMED else None,
        )
    )
    await session.flush()
    return key


async def create_merchant(
    client: AsyncClient, headers: dict[str, str], **overrides: Any
) -> dict[str, Any]:
    response = await client.post(MERCHANTS_URL, json=merchant_body(**overrides), headers=headers)
    assert response.status_code == 201, response.text
    body: dict[str, Any] = response.json()
    return body


async def attach_document(
    client: AsyncClient,
    headers: dict[str, str],
    session: AsyncSession,
    owner: User,
    merchant_id: object,
    doc_type: str = "business_license",
) -> dict[str, Any]:
    key = await confirmed_upload(session, owner)
    response = await client.post(
        merchant_url(merchant_id, "documents"),
        json={"type": doc_type, "object_key": key},
        headers=headers,
    )
    assert response.status_code == 201, response.text
    body: dict[str, Any] = response.json()
    return body


async def insert_merchant(
    session: AsyncSession,
    owner: User,
    *,
    status: MerchantStatus,
    category: MerchantCategory = MerchantCategory.FOOD,
    with_document: bool = True,
) -> Merchant:
    """A complete merchant straight in the database, in any status."""
    merchant = Merchant(
        owner_user_id=owner.id,
        name="Nafyad Grocery",
        category=category,
        phone="+251911223344",
        location=point(8.54, 39.27),
        address_text="Bole road, Adama",
        status=status,
    )
    session.add(merchant)
    await session.flush()
    if with_document:
        session.add(
            MerchantDocument(
                merchant_id=merchant.id,
                type=MerchantDocumentType.BUSINESS_LICENSE,
                object_key=await confirmed_upload(session, owner),
            )
        )
        await session.flush()
    return merchant
