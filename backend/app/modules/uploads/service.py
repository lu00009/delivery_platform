"""Direct-to-storage uploads.

1. ``presign``: the client declares purpose, content type and exact size; the
   server checks them, generates the object key and returns a presigned PUT
   URL valid for 5 minutes.
2. The client PUTs the file to storage.
3. ``confirm``: the server HEADs the object and checks that it exists and that
   its size and type are what was declared. A mismatching object is deleted.
   A small copy declared in step 1 (see ``thumbnails``) is checked as well.
4. Other modules attach a confirmed upload by its key with
   ``require_confirmed`` (e.g. a merchant's licence or logo).

With ``STORAGE_PROVIDER=cloudinary`` the presigned URL of step 1 points at
``relay`` on this API, which passes the file on to Cloudinary; steps 2-4 do
not change.
"""

from dataclasses import dataclass
from datetime import UTC, datetime

import structlog
from fastapi import Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.cloudinary import CloudinaryStorage, InvalidRelayToken
from app.core.errors import ExternalServiceError, Forbidden, ValidationFailed
from app.core.storage import Bucket, Storage
from app.db.ids import uuid7
from app.modules.uploads import repository
from app.modules.uploads.errors import (
    FileTooLarge,
    UnsupportedFileType,
    UploadMismatch,
    UploadNotConfirmed,
    UploadNotFound,
    UploadNotReceived,
    UploadPurposeMismatch,
    UploadRelayNotFound,
    UploadUrlInvalid,
)
from app.modules.uploads.models import Upload, UploadPurpose, UploadStatus
from app.modules.uploads.schemas import ConfirmIn, PresignIn, PresignOut, RelayOut, UploadOut
from app.modules.uploads.thumbnails import THUMBNAIL_MAX_BYTES, original_key, thumbnail_key
from app.modules.users.models import User, UserRole

PRESIGN_EXPIRES_SECONDS = 5 * 60
MB = 1024 * 1024
IMAGE_MAX_BYTES = 5 * MB
PDF_MAX_BYTES = 10 * MB

# content type -> (file extension, max size in bytes)
IMAGE_TYPES: dict[str, tuple[str, int]] = {
    "image/jpeg": (".jpg", IMAGE_MAX_BYTES),
    "image/png": (".png", IMAGE_MAX_BYTES),
    "image/webp": (".webp", IMAGE_MAX_BYTES),
}
DOCUMENT_TYPES: dict[str, tuple[str, int]] = {
    **IMAGE_TYPES,
    "application/pdf": (".pdf", PDF_MAX_BYTES),
}

logger = structlog.get_logger(__name__)


@dataclass(frozen=True)
class PurposeRule:
    bucket: Bucket
    key_prefix: str
    content_types: dict[str, tuple[str, int]]
    roles: frozenset[UserRole]


PURPOSE_RULES: dict[UploadPurpose, PurposeRule] = {
    UploadPurpose.MERCHANT_DOC: PurposeRule(
        "private", "merchant-docs", DOCUMENT_TYPES, frozenset({UserRole.MERCHANT_OWNER})
    ),
    UploadPurpose.COURIER_DOC: PurposeRule(
        "private", "courier-docs", DOCUMENT_TYPES, frozenset({UserRole.COURIER})
    ),
    UploadPurpose.PRODUCT_IMAGE: PurposeRule(
        "public",
        "product-images",
        IMAGE_TYPES,
        frozenset({UserRole.MERCHANT_OWNER, UserRole.MERCHANT_STAFF}),
    ),
    UploadPurpose.MERCHANT_LOGO: PurposeRule(
        "public", "merchant-logos", IMAGE_TYPES, frozenset({UserRole.MERCHANT_OWNER})
    ),
    # A courier's photo of a delivery problem (wrong address, closed shop).
    UploadPurpose.DELIVERY_ISSUE_PHOTO: PurposeRule(
        "private", "delivery-issues", IMAGE_TYPES, frozenset({UserRole.COURIER})
    ),
    # A sender's photo of a parcel they send (AdamaGo Send).
    UploadPurpose.PARCEL_PHOTO: PurposeRule(
        "private", "parcel-photos", IMAGE_TYPES, frozenset({UserRole.CUSTOMER})
    ),
    # The courier's photo of a parcel: at pickup, when refusing it, or of an issue.
    UploadPurpose.PARCEL_COURIER_PHOTO: PurposeRule(
        "private", "parcel-courier-photos", IMAGE_TYPES, frozenset({UserRole.COURIER})
    ),
}


def bucket_for(purpose: UploadPurpose) -> Bucket:
    return PURPOSE_RULES[purpose].bucket


_CONTENT_TYPE_BY_EXTENSION = {ext: ct for ct, (ext, _) in DOCUMENT_TYPES.items()}
UNKNOWN_CONTENT_TYPE = "application/octet-stream"


async def content_types(session: AsyncSession, object_keys: list[str]) -> dict[str, str]:
    """The content type of each key, so viewers can pick an image or PDF preview.

    From the upload row; for a key without one, from the extension the server
    gave the key; else ``application/octet-stream``.
    """
    known = await repository.content_types(session, object_keys)
    result = {}
    for key in object_keys:
        dot = key.rfind(".")
        by_extension = _CONTENT_TYPE_BY_EXTENSION.get(key[dot:].lower()) if dot != -1 else None
        result[key] = known.get(key) or by_extension or UNKNOWN_CONTENT_TYPE
    return result


def _normalize_content_type(raw: str) -> str:
    return raw.strip().lower()


def _upload_out(storage: Storage, upload: Upload) -> UploadOut:
    public = bucket_for(upload.purpose) == "public"
    return UploadOut(
        object_key=upload.object_key,
        purpose=upload.purpose,
        content_type=upload.content_type,
        size=upload.size_bytes,
        status=upload.status,
        public_url=storage.public_url(upload.object_key) if public else None,
    )


async def presign(
    session: AsyncSession, storage: Storage, user: User, data: PresignIn
) -> PresignOut:
    rule = PURPOSE_RULES[data.purpose]
    if user.role not in rule.roles:
        raise Forbidden()
    content_type = _normalize_content_type(data.content_type)
    if content_type not in rule.content_types:
        raise UnsupportedFileType(details={"allowed": sorted(rule.content_types)})
    extension, max_bytes = rule.content_types[content_type]
    if data.size > max_bytes:
        raise FileTooLarge(details={"max_size": max_bytes})
    if data.thumbnail_size is not None:
        if rule.bucket != "public":
            raise ValidationFailed("This kind of upload has no thumbnail.")
        if data.thumbnail_size > THUMBNAIL_MAX_BYTES:
            raise FileTooLarge(details={"max_thumbnail_size": THUMBNAIL_MAX_BYTES})

    object_key = original_key(
        rule.key_prefix, str(uuid7()), extension, with_thumbnail=data.thumbnail_size is not None
    )
    await repository.add(
        session,
        Upload(
            owner_user_id=user.id,
            purpose=data.purpose,
            object_key=object_key,
            content_type=content_type,
            size_bytes=data.size,
        ),
    )

    def put_url(key: str, size: int) -> str:
        return storage.presign_put(
            rule.bucket,
            key,
            content_type=content_type,
            size=size,
            expires_in=PRESIGN_EXPIRES_SECONDS,
        )

    small_key = thumbnail_key(object_key)
    return PresignOut(
        upload_url=put_url(object_key, data.size),
        thumbnail_upload_url=(
            put_url(small_key, data.thumbnail_size) if small_key and data.thumbnail_size else None
        ),
        object_key=object_key,
        headers={"Content-Type": content_type},
        expires_in=PRESIGN_EXPIRES_SECONDS,
    )


async def confirm(
    session: AsyncSession, storage: Storage, user: User, data: ConfirmIn
) -> UploadOut:
    """Idempotent: confirming a confirmed upload returns it unchanged."""
    upload = await repository.get_for_owner(session, user.id, data.object_key, for_update=True)
    if upload is None:
        raise UploadNotFound()
    if upload.status is UploadStatus.CONFIRMED:
        return _upload_out(storage, upload)

    bucket = bucket_for(upload.purpose)
    small_key = thumbnail_key(upload.object_key)
    stored = await storage.head(bucket, upload.object_key)
    small = await storage.head(bucket, small_key) if small_key else None
    if stored is None or (small_key and small is None):
        raise UploadNotReceived()
    stored_type = _normalize_content_type(stored.content_type or "")
    if stored.size != upload.size_bytes or stored_type != upload.content_type:
        await _delete_quietly(storage, bucket, upload.object_key)
        if small_key:
            await _delete_quietly(storage, bucket, small_key)
        raise UploadMismatch(
            details={
                "expected": {"size": upload.size_bytes, "content_type": upload.content_type},
                "received": {"size": stored.size, "content_type": stored_type or None},
            }
        )
    if small_key and small is not None:
        small_type = _normalize_content_type(small.content_type or "")
        if small.size > THUMBNAIL_MAX_BYTES or small_type != upload.content_type:
            await _delete_quietly(storage, bucket, upload.object_key)
            await _delete_quietly(storage, bucket, small_key)
            raise UploadMismatch(
                details={
                    "expected": {
                        "max_thumbnail_size": THUMBNAIL_MAX_BYTES,
                        "content_type": upload.content_type,
                    },
                    "received": {"size": small.size, "content_type": small_type or None},
                }
            )

    upload.status = UploadStatus.CONFIRMED
    upload.confirmed_at = datetime.now(UTC)
    return _upload_out(storage, await repository.save(session, upload))


async def _delete_quietly(storage: Storage, bucket: Bucket, key: str) -> None:
    # The client gets UPLOAD_MISMATCH either way; a failed delete only leaves
    # an orphan object behind.
    try:
        await storage.delete(bucket, key)
    except ExternalServiceError:
        logger.warning("upload_mismatch_delete_failed", object_key=key)


async def require_confirmed(
    session: AsyncSession, user: User, object_key: str, purpose: UploadPurpose
) -> Upload:
    """The caller's confirmed upload with this key and purpose, else an error."""
    upload = await repository.get_for_owner(session, user.id, object_key)
    if upload is None:
        raise UploadNotFound(details={"object_key": object_key})
    if upload.purpose is not purpose:
        raise UploadPurposeMismatch(details={"expected": purpose.value})
    if upload.status is not UploadStatus.CONFIRMED:
        raise UploadNotConfirmed(details={"object_key": object_key})
    return upload


async def relay(storage: Storage, token: str, request: Request) -> RelayOut:
    """Receive a client's PUT to a relay URL and store the file (Cloudinary only).

    The token is checked before the body is read. The body must have exactly
    the declared size and content type, as a presigned S3 PUT would require.
    """
    if not isinstance(storage, CloudinaryStorage):
        raise UploadRelayNotFound()
    try:
        ticket = storage.read_relay_token(token)
    except InvalidRelayToken:
        raise UploadUrlInvalid() from None
    content_type = _normalize_content_type(request.headers.get("content-type", ""))
    body = await request.body()
    if len(body) != ticket.size or content_type != ticket.content_type:
        raise UploadMismatch(
            details={
                "expected": {"size": ticket.size, "content_type": ticket.content_type},
                "received": {"size": len(body), "content_type": content_type or None},
            }
        )
    await storage.put_object(ticket.bucket, ticket.key, body, content_type=ticket.content_type)
    logger.info("upload_relayed", object_key=ticket.key, size=ticket.size)
    return RelayOut(object_key=ticket.key)
