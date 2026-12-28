from typing import Any

from fastapi import APIRouter, Request, status

from app.core.errors import ErrorResponse
from app.core.storage import StorageDep
from app.db.session import SessionDep
from app.modules.auth.dependencies import CurrentUser
from app.modules.uploads import service
from app.modules.uploads.schemas import ConfirmIn, PresignIn, PresignOut, RelayOut, UploadOut

router = APIRouter(prefix="/uploads", tags=["uploads"])


def _errors(*statuses: int) -> dict[int | str, dict[str, Any]]:
    return {code: {"model": ErrorResponse} for code in statuses}


@router.post(
    "/presign",
    response_model=PresignOut,
    status_code=status.HTTP_201_CREATED,
    responses=_errors(401, 403, 422),
)
async def presign_upload(
    body: PresignIn, user: CurrentUser, session: SessionDep, storage: StorageDep
) -> PresignOut:
    """Get a presigned PUT URL (valid 5 minutes) for one file.

    Who may upload what: ``merchant_doc`` and ``merchant_logo`` merchant owners,
    ``product_image`` merchant owners and staff, ``courier_doc`` couriers;
    anyone else gets 403. Types: image/jpeg, image/png, image/webp (max 5 MB),
    and application/pdf (max 10 MB) for documents only. With ``thumbnail_size``
    the answer also has a URL for a small copy, which lists then show. 422
    ``UNSUPPORTED_FILE_TYPE`` / ``FILE_TOO_LARGE`` otherwise.
    """
    return await service.presign(session, storage, user, body)


@router.post("/confirm", response_model=UploadOut, responses=_errors(401, 403, 404, 409, 422))
async def confirm_upload(
    body: ConfirmIn, user: CurrentUser, session: SessionDep, storage: StorageDep
) -> UploadOut:
    """Confirm an upload after the PUT, so it can be attached.

    409 ``UPLOAD_NOT_RECEIVED`` if the file is not in storage yet; 422
    ``UPLOAD_MISMATCH`` (and the file is deleted) if its size or type differs
    from what was declared; 404 ``UPLOAD_NOT_FOUND`` for another user's key.
    """
    return await service.confirm(session, storage, user, body)


@router.put("/relay/{token}", response_model=RelayOut, responses=_errors(403, 404, 413, 422))
async def relay_upload(token: str, request: Request, storage: StorageDep) -> RelayOut:
    """The upload URL from ``/presign`` when files are stored in Cloudinary.

    PUT the file body with the ``Content-Type`` from ``/presign``; no sign-in,
    the URL itself is the permission (signed, valid 5 minutes). 403
    ``UPLOAD_URL_INVALID`` for a changed or expired URL; 422 ``UPLOAD_MISMATCH``
    if the size or type differs from what was declared; 404 when files are not
    stored in Cloudinary (the URL from ``/presign`` then points at S3).
    """
    return await service.relay(storage, token, request)
