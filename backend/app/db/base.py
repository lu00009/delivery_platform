import uuid
from datetime import datetime
from typing import Any, ClassVar

from sqlalchemy import DateTime, MetaData, func
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from app.db.ids import uuid7

# Deterministic constraint names so Alembic autogenerate produces stable migrations.
NAMING_CONVENTION = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=NAMING_CONVENTION)
    # Every `Mapped[datetime]` is timestamptz; naive timestamps are never stored.
    type_annotation_map: ClassVar[dict[Any, Any]] = {datetime: DateTime(timezone=True)}


class IdTimestampMixin:
    """UUIDv7 primary key plus ``created_at`` / ``updated_at`` (timestamptz, UTC).

    The id is generated in Python, so it is known before the INSERT is flushed.
    Both timestamps default to the database's ``now()``; ``updated_at`` is set
    to ``now()`` again on every ORM or Core ``UPDATE`` that does not set it
    explicitly. ``now()`` is the transaction start time.
    """

    # Fetch server-generated values (created_at, updated_at) with RETURNING on
    # INSERT and UPDATE, so reading them after a flush never needs a lazy load,
    # which async sessions cannot do.
    __mapper_args__: ClassVar[dict[str, Any]] = {"eager_defaults": True}

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid7)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now(), onupdate=func.now())
