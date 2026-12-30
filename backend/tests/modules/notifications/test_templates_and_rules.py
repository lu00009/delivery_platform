"""Texts in every language, and which events notify whom."""

import re
from typing import Any

import pytest

from app.modules.notifications import rules, templates
from app.modules.notifications.models import NotificationKind
from app.modules.notifications.rules import Audience, Planned
from app.modules.orders import event_types
from app.modules.users.models import Language

K = NotificationKind


@pytest.mark.parametrize("kind", list(NotificationKind))
@pytest.mark.parametrize("language", list(Language))
def test_every_kind_has_every_language(kind: NotificationKind, language: Language) -> None:
    text = templates.TEMPLATES[kind][language]
    rendered = templates.render(kind, language, code="AD-1234", amount_santim=30_500)

    assert text.title.strip() and text.body.strip()
    if kind not in (K.PAYOUT_FAILED, K.PAYOUT_ACCOUNT_NEEDED):  # they have nothing to name
        assert "AD-1234" in rendered.body
    assert not re.search(r"[{}]", rendered.title + rendered.body)


@pytest.mark.parametrize("kind", [K.REFUND, K.PAYOUT_PAID, K.PAYOUT_FAILED])
@pytest.mark.parametrize("language", list(Language))
def test_the_amount_is_named_in_birr(kind: NotificationKind, language: Language) -> None:
    rendered = templates.render(kind, language, code="AD-1", amount_santim=1_234_505)

    assert "12,345.05" in rendered.body


@pytest.mark.parametrize(
    ("santim", "text"),
    [(0, "0.00"), (5, "0.05"), (30_500, "305.00"), (100_000_001, "1,000,000.01")],
)
def test_format_etb(santim: int, text: str) -> None:
    assert templates.format_etb(santim) == text


def test_the_three_languages_differ() -> None:
    rendered = {
        language: templates.render(K.ORDER_DELIVERED, language, code="X") for language in Language
    }
    assert len({text.body for text in rendered.values()}) == len(Language)


def status(to_status: str) -> dict[str, Any]:
    return {"event_type": event_types.STATUS_CHANGED, "to_status": to_status}


@pytest.mark.parametrize(
    ("payload", "expected"),
    [
        (
            status("payment_confirmed"),
            [
                Planned(K.PAYMENT_CONFIRMED, Audience.CUSTOMER),
                Planned(
                    K.NEW_ORDER, Audience.MERCHANT_STAFF, high_priority=True, android_alarm=True
                ),
            ],
        ),
        (status("accepted"), [Planned(K.ORDER_ACCEPTED, Audience.CUSTOMER)]),
        (status("rejected"), [Planned(K.ORDER_REJECTED, Audience.CUSTOMER)]),
        (status("picked_up"), [Planned(K.ORDER_PICKED_UP, Audience.CUSTOMER)]),
        (status("delivered"), [Planned(K.ORDER_DELIVERED, Audience.CUSTOMER)]),
        (
            {"event_type": event_types.COURIER_ASSIGNED},
            [Planned(K.COURIER_ASSIGNED, Audience.CUSTOMER)],
        ),
        ({"event_type": event_types.REFUND_REQUESTED}, [Planned(K.REFUND, Audience.CUSTOMER)]),
        (
            {"event_type": event_types.COURIER_OFFERED},
            [Planned(K.NEW_OFFER, Audience.OFFERED_COURIER, high_priority=True, data_only=True)],
        ),
    ],
    ids=lambda value: (
        value.get("to_status") or value.get("event_type") if isinstance(value, dict) else ""
    ),
)
def test_plan(payload: dict[str, Any], expected: list[Planned]) -> None:
    assert rules.plan(payload) == expected


@pytest.mark.parametrize(
    "payload",
    [
        {"event_type": event_types.ORDER_CREATED, "to_status": "pending_payment"},
        status("preparing"),
        status("ready_for_pickup"),
        # The assignment event notifies; the status it may cause must not notify again.
        status("courier_assigned"),
        status("on_the_way"),
        status("cancelled"),
        {"event_type": event_types.OFFER_REVOKED},
        {"event_type": event_types.NEEDS_ATTENTION},
        {"event_type": event_types.COURIER_ARRIVED},
    ],
)
def test_other_events_notify_nobody(payload: dict[str, Any]) -> None:
    assert rules.plan(payload) == []
