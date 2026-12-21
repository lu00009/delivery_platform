"""The pickup and delivery codes of a parcel (4 digits, like an order's delivery code).

- The **pickup code** is made when the parcel is paid. The sender sees it in
  the app and gives it to the courier, who enters it at pickup.
- The **delivery code** is made at pickup and sent to the recipient by SMS;
  the courier enters it at the drop-off. When an admin sends the parcel
  back, a new one is made and sent to the sender.

The parcel stores a random nonce and an HMAC of the code, both keyed with
``OTP_HASH_SECRET`` and bound to the parcel and the kind of code. The code
itself is never stored or logged: the server derives it again from the nonce
when it must show or send it. ``MAX_ATTEMPTS`` wrong codes lock that code
until an admin unlocks it.
"""

import hashlib
import hmac
import secrets
import uuid
from enum import StrEnum
from typing import Final

from app.core.config import get_settings
from app.modules.parcels.models import ParcelOrder

CODE_LENGTH: Final = 4
MAX_ATTEMPTS: Final = 5


class CodeKind(StrEnum):
    PICKUP = "pickup"
    DELIVERY = "delivery"


def _key() -> bytes:
    return get_settings().otp_hash_secret.get_secret_value().encode()


def _derive(parcel_id: uuid.UUID, kind: CodeKind, nonce: str) -> str:
    digest = hmac.new(_key(), f"parcel-code:{kind}:{parcel_id}:{nonce}".encode(), hashlib.sha256)
    return f"{int(digest.hexdigest(), 16) % 10**CODE_LENGTH:0{CODE_LENGTH}d}"


def _hash(parcel_id: uuid.UUID, kind: CodeKind, code: str) -> str:
    message = f"parcel-hash:{kind}:{parcel_id}:{code}".encode()
    return hmac.new(_key(), message, hashlib.sha256).hexdigest()


def issue(parcel: ParcelOrder, kind: CodeKind) -> None:
    """Give the parcel a new code of ``kind`` (any earlier one stops working)."""
    nonce = secrets.token_hex(16)
    code_hash = _hash(parcel.id, kind, _derive(parcel.id, kind, nonce))
    if kind == CodeKind.PICKUP:
        parcel.pickup_code_nonce, parcel.pickup_code_hash = nonce, code_hash
        parcel.pickup_code_attempts = 0
    else:
        parcel.delivery_code_nonce, parcel.delivery_code_hash = nonce, code_hash
        parcel.delivery_code_attempts = 0


def current(parcel: ParcelOrder, kind: CodeKind) -> str | None:
    """The code in force, for its owner's eyes (sender's app, recipient's SMS)."""
    nonce = parcel.pickup_code_nonce if kind == CodeKind.PICKUP else parcel.delivery_code_nonce
    return _derive(parcel.id, kind, nonce) if nonce is not None else None


def verify(parcel: ParcelOrder, kind: CodeKind, code: str) -> bool:
    code_hash = parcel.pickup_code_hash if kind == CodeKind.PICKUP else parcel.delivery_code_hash
    if code_hash is None:
        return False
    return hmac.compare_digest(_hash(parcel.id, kind, code), code_hash)


def attempts(parcel: ParcelOrder, kind: CodeKind) -> int:
    return parcel.pickup_code_attempts if kind == CodeKind.PICKUP else parcel.delivery_code_attempts


def is_locked(parcel: ParcelOrder, kind: CodeKind) -> bool:
    return attempts(parcel, kind) >= MAX_ATTEMPTS


def count_wrong(parcel: ParcelOrder, kind: CodeKind) -> int:
    """Count one wrong code; returns the attempts so far."""
    if kind == CodeKind.PICKUP:
        parcel.pickup_code_attempts += 1
        return parcel.pickup_code_attempts
    parcel.delivery_code_attempts += 1
    return parcel.delivery_code_attempts
