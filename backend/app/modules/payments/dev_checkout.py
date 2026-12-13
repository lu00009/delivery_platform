"""The fake provider's checkout page (``PAYMENT_PROVIDER=fake``, which needs ``ENV=dev``).

``GET /payments/fake/{tx_ref}`` shows the amount with Success and Fail
buttons. A click stores the outcome where ``FakeProvider.verify`` reads it,
then runs the same verification a webhook would, so the dev stack works even
without a Celery worker. With any other provider these routes are 404.
"""

from datetime import datetime
from html import escape

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.errors import NotFound
from app.modules.payments import repository, service
from app.modules.payments.errors import PaymentNotFound
from app.modules.payments.models import Payment
from app.modules.payments.providers import (
    FAKE_CHECKOUT_PATH,
    FakeOutcome,
    FakeProvider,
    PaymentProvider,
    santim_to_etb,
)

_PAGE = """<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Fake checkout</title>
<style>body{{font-family:system-ui,sans-serif;max-width:28rem;margin:3rem auto;padding:0 1rem}}
button{{font-size:1.1rem;padding:.6rem 1.4rem;margin-right:.5rem}}</style></head>
<body><h1>Fake checkout (dev)</h1>{content}</body></html>"""


async def find_payment(session: AsyncSession, settings: Settings, tx_ref: str) -> Payment:
    if settings.payment_provider != "fake":
        raise NotFound()
    payment = await repository.get_payment_by_tx_ref(session, tx_ref)
    if payment is None:
        raise PaymentNotFound(details={"tx_ref": tx_ref})
    return payment


def checkout_page(payment: Payment) -> str:
    action = escape(f"{FAKE_CHECKOUT_PATH}{payment.tx_ref}")
    content = (
        f"<p>Reference <code>{escape(payment.tx_ref)}</code></p>"
        f"<p>Amount <strong>{santim_to_etb(payment.amount_santim)} {escape(payment.currency)}"
        f"</strong></p><p>Status: {escape(payment.status.value)}</p>"
        f'<form method="post" action="{action}/success" style="display:inline">'
        "<button>Success</button></form>"
        f'<form method="post" action="{action}/failed" style="display:inline">'
        "<button>Fail</button></form>"
    )
    return _PAGE.format(content=content)


async def complete(
    session: AsyncSession,
    settings: Settings,
    provider: PaymentProvider,
    tx_ref: str,
    outcome: FakeOutcome,
    now: datetime,
) -> Payment:
    payment = await find_payment(session, settings, tx_ref)
    if not isinstance(provider, FakeProvider):
        raise NotFound()
    await provider.complete(tx_ref, outcome)
    return await service.verify_and_apply(session, provider, payment, now)


def result_page(payment: Payment, settings: Settings) -> str:
    content = f"<p>Payment status: <strong>{escape(payment.status.value)}</strong></p>"
    if settings.payment_return_url:
        content += f'<p><a href="{escape(settings.payment_return_url)}">Back to the app</a></p>'
    else:
        content += "<p>Go back to the app; it polls the payment status.</p>"
    return _PAGE.format(content=content)
