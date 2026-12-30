"""Our references for payments, refunds and payouts at a provider."""

import uuid
from typing import Final

_BASE36: Final = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"
_DIGITS: Final = 17


def short_reference(prefix: str, row_id: uuid.UUID) -> str:
    """``DP-0A1B2C...``: 20 characters, Chapa's limit, from a UUIDv7's 74 random bits and more."""
    value = row_id.int % 36**_DIGITS
    digits = ""
    for _ in range(_DIGITS):
        value, digit = divmod(value, 36)
        digits = _BASE36[digit] + digits
    return f"{prefix}-{digits}"
