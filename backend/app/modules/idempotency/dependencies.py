from typing import Annotated

from fastapi import Header

from app.modules.idempotency.models import KEY_MAX_LENGTH

# Printable ASCII without spaces, e.g. a UUID the client generates per attempt.
IdempotencyKeyHeader = Annotated[
    str,
    Header(
        alias="Idempotency-Key",
        min_length=1,
        max_length=KEY_MAX_LENGTH,
        pattern=r"^[\x21-\x7E]+$",
        description="Unique per logical request; reuse it only to retry the same request.",
    ),
]
