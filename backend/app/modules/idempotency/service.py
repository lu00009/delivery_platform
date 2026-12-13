"""Idempotent writes: the ``Idempotency-Key`` header.

    claim = await idempotency.begin(session, user_id=..., scope="checkout.place",
                                    key=key, payload=body.model_dump(mode="json"), now=now)
    if claim.replay is not None:
        return Out.model_validate(claim.replay)
    out = ...  # do the write
    await idempotency.finish(session, claim, status=201, body=out.model_dump(mode="json"))

``begin`` and ``finish`` run in the request's transaction, so the key, the
write and the stored response are committed together, or not at all: a write
that fails leaves no key behind and the client may retry with the same key.

For ``KEY_TTL`` after a success the same key returns the stored response,
and the same key with a different body gets 409 ``IDEMPOTENCY_KEY_REUSED``.
Keys are per user and per scope.
"""

import hashlib
import json
import uuid
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.idempotency import repository
from app.modules.idempotency.errors import IdempotencyKeyInProgress, IdempotencyKeyReused

KEY_TTL = timedelta(hours=24)


@dataclass(frozen=True)
class Claim:
    key_id: uuid.UUID | None  # set when this request does the write
    replay: dict[str, Any] | None  # set when an earlier request already did it


def request_hash(payload: Mapping[str, Any]) -> str:
    """SHA-256 of the canonical JSON of ``payload`` (sorted keys, no whitespace)."""
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(canonical.encode()).hexdigest()


async def begin(
    session: AsyncSession,
    *,
    user_id: uuid.UUID,
    scope: str,
    key: str,
    payload: Mapping[str, Any],
    now: datetime,
) -> Claim:
    digest = request_hash(payload)
    key_id = await repository.claim(
        session,
        user_id=user_id,
        scope=scope,
        key=key,
        request_hash=digest,
        now=now,
        expires_at=now + KEY_TTL,
    )
    if key_id is not None:
        return Claim(key_id=key_id, replay=None)
    row = await repository.get(session, user_id=user_id, scope=scope, key=key)
    if row is None:
        # Deleted between the two statements (only by a cleanup); the client can retry.
        raise IdempotencyKeyInProgress()
    if row.request_hash != digest:
        raise IdempotencyKeyReused()
    if row.response_body is None:
        # A committed row always holds its response; this is only defensive.
        raise IdempotencyKeyInProgress()
    return Claim(key_id=None, replay=row.response_body)


async def finish(session: AsyncSession, claim: Claim, *, status: int, body: dict[str, Any]) -> None:
    if claim.key_id is None:
        raise RuntimeError("finish() called for a replayed request")
    await repository.store_response(session, claim.key_id, status=status, body=body)
