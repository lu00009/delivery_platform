"""The admins' needs-attention queue for parcels.

A parcel needs attention when it is flagged (``needs_attention``: dispatch
gave up, a code is locked, the courier refused it or reported an issue, a
payment mismatch) or when it is still ``searching_courier``
``NO_COURIER_ATTENTION_MIN`` minutes after the search started. The flag is
cleared by any admin action on the parcel (``flow``); the time-based case
ends with the search.
"""

from datetime import datetime, timedelta
from typing import Final

from sqlalchemy import ColumnElement, and_, false, not_, or_

from app.modules.parcels.models import (
    ParcelAttention,
    ParcelAttentionReason,
    ParcelIssueType,
    ParcelOrder,
    ParcelStatus,
)

NO_COURIER_ATTENTION_MIN: Final = 15

R = ParcelAttentionReason
_KIND_OF_REASON: Final[dict[str, ParcelAttention]] = {
    R.NO_COURIER_FOUND: ParcelAttention.NO_COURIER,
    R.REFUSED_AT_PICKUP: ParcelAttention.REFUSED,
    R.PICKUP_CODE_LOCKED: ParcelAttention.CODE_LOCKED,
    R.DELIVERY_CODE_LOCKED: ParcelAttention.CODE_LOCKED,
    ParcelIssueType.RECIPIENT_UNREACHABLE: ParcelAttention.RECIPIENT_UNREACHABLE,
}


def no_courier_cutoff(now: datetime) -> datetime:
    return now - timedelta(minutes=NO_COURIER_ATTENTION_MIN)


def kind_of(reason: str | None) -> ParcelAttention:
    return _KIND_OF_REASON.get(reason or "", ParcelAttention.OTHER)


def attention_of(
    parcel: ParcelOrder, searching_since: datetime | None, now: datetime
) -> tuple[ParcelAttention | None, str | None, datetime | None]:
    """(kind, reason, since) of the parcel's attention, or all None."""
    if parcel.needs_attention:
        return (
            kind_of(parcel.needs_attention_reason),
            parcel.needs_attention_reason,
            (parcel.needs_attention_at),
        )
    if (
        parcel.status == ParcelStatus.SEARCHING_COURIER
        and searching_since is not None
        and searching_since <= no_courier_cutoff(now)
    ):
        return ParcelAttention.NO_COURIER, R.NO_COURIER_FOUND.value, searching_since
    return None, None, None


def _late_search(searching_since: ColumnElement[datetime], now: datetime) -> ColumnElement[bool]:
    return and_(
        not_(ParcelOrder.needs_attention),
        ParcelOrder.status == ParcelStatus.SEARCHING_COURIER,
        searching_since <= no_courier_cutoff(now),
    )


def needs_attention_filter(
    searching_since: ColumnElement[datetime], now: datetime
) -> ColumnElement[bool]:
    return or_(ParcelOrder.needs_attention, _late_search(searching_since, now))


def kind_filter(
    kind: ParcelAttention, searching_since: ColumnElement[datetime], now: datetime
) -> ColumnElement[bool]:
    """Parcels whose attention is of ``kind`` (``attention_of`` as SQL)."""
    reasons = [reason for reason, k in _KIND_OF_REASON.items() if k == kind]
    flagged = and_(
        ParcelOrder.needs_attention,
        (
            ParcelOrder.needs_attention_reason.in_(reasons)
            if reasons
            else or_(
                ParcelOrder.needs_attention_reason.is_(None),
                ParcelOrder.needs_attention_reason.not_in(list(_KIND_OF_REASON)),
            )
        ),
    )
    late = _late_search(searching_since, now) if kind == ParcelAttention.NO_COURIER else false()
    return or_(flagged, late)
