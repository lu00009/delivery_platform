import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import ForeignKey, Index, SmallInteger, String, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, IdTimestampMixin

KEY_MAX_LENGTH = 255
SCOPE_MAX_LENGTH = 64


class IdempotencyKey(IdTimestampMixin, Base):
    """The stored outcome of a write sent with an ``Idempotency-Key`` header.

    The row is inserted in the same transaction as the write and holds its
    response, so a committed row always has one; a write that fails rolls the
    row back with it and the key can be retried. After ``expires_at`` the key
    may be used again for a new request.
    """

    __tablename__ = "idempotency_keys"
    __table_args__ = (
        UniqueConstraint("user_id", "scope", "key"),
        Index("ix_idempotency_keys_expires_at", "expires_at"),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    # The operation, e.g. "checkout.place": one key may be used once per operation.
    scope: Mapped[str] = mapped_column(String(SCOPE_MAX_LENGTH))
    key: Mapped[str] = mapped_column(String(KEY_MAX_LENGTH))
    # SHA-256 (hex) of the canonical request body: the same key with another body is refused.
    request_hash: Mapped[str] = mapped_column(String(64))
    response_status: Mapped[int | None] = mapped_column(SmallInteger)
    response_body: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    expires_at: Mapped[datetime]
