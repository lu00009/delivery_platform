"""Ethiopian mobile numbers: normalisation to E.164 and masking for logs.

Accepted input (surrounding whitespace is ignored, nothing else is):

    09xxxxxxxx      07xxxxxxxx         (national format)
    +2519xxxxxxxx   +2517xxxxxxxx      (E.164)
    2519xxxxxxxx    2517xxxxxxxx       (E.164 without the "+")

Everything is stored as ``+2519xxxxxxxx`` or ``+2517xxxxxxxx``. Anything else
raises ``InvalidPhone`` (``INVALID_PHONE``).
"""

import re

from app.core.errors import ValidationFailed

_ETHIOPIAN_MOBILE = re.compile(r"^(?:\+?251|0)([79][0-9]{8})$")


class InvalidPhone(ValidationFailed):
    default_code = "INVALID_PHONE"
    default_message = "Enter an Ethiopian mobile number, e.g. 0911234567."


def normalize_phone(raw: str) -> str:
    """Return ``raw`` as ``+2519xxxxxxxx`` / ``+2517xxxxxxxx`` or raise ``InvalidPhone``."""
    match = _ETHIOPIAN_MOBILE.fullmatch(raw.strip())
    if match is None:
        raise InvalidPhone()
    return f"+251{match.group(1)}"


def mask_phone(phone: str) -> str:
    """``+251911223312`` -> ``+2519******12``, safe to log."""
    if len(phone) <= 7:
        return "*" * len(phone)
    return phone[:5] + "*" * (len(phone) - 7) + phone[-2:]
