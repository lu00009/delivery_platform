import uuid
from datetime import datetime
from enum import StrEnum
from typing import Any

from sqlalchemy import CheckConstraint, ForeignKey, Index, Integer, String
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, IdTimestampMixin

OBJECT_KEY_MAX_LENGTH = 255
ERROR_MAX_LENGTH = 500


class ReportKind(StrEnum):
    SALES = "sales"
    MERCHANTS = "merchants"
    COURIERS = "couriers"
    CANCELLATIONS = "cancellations"
    COMMISSION = "commission"
    SETTLEMENT = "settlement"


class ExportStatus(StrEnum):
    PENDING = "pending"  # queued for the worker
    RUNNING = "running"
    READY = "ready"  # object_key holds the CSV
    FAILED = "failed"


class ReportExport(IdTimestampMixin, Base):
    """A CSV export of one report, generated in the request (short ranges) or by Celery.

    The file lives in the private bucket at ``object_key`` and is downloaded
    through a short-lived presigned URL. ``report`` and ``status`` are plain
    strings with CHECK constraints, so a new report kind needs no enum
    migration.
    """

    __tablename__ = "report_exports"
    __table_args__ = (
        CheckConstraint(
            "report IN ('sales', 'merchants', 'couriers', 'cancellations', 'commission', "
            "'settlement')",
            name="report_known",
        ),
        CheckConstraint("status IN ('pending', 'running', 'ready', 'failed')", name="status_known"),
        CheckConstraint(
            "(status = 'ready') = (object_key IS NOT NULL AND finished_at IS NOT NULL)",
            name="object_key_when_ready",
        ),
        Index("ix_report_exports_requested_by_created_at", "requested_by", "created_at"),
    )

    requested_by: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    report: Mapped[str] = mapped_column(String(32))
    # The request: from_date, to_date and the report's own options (granularity, party_type).
    params: Mapped[dict[str, Any]] = mapped_column(JSONB)
    status: Mapped[str] = mapped_column(String(16), default=ExportStatus.PENDING.value)
    object_key: Mapped[str | None] = mapped_column(String(OBJECT_KEY_MAX_LENGTH))
    row_count: Mapped[int | None] = mapped_column(Integer)
    error: Mapped[str | None] = mapped_column(String(ERROR_MAX_LENGTH))
    started_at: Mapped[datetime | None]
    finished_at: Mapped[datetime | None]
