"""SMS adapter interface and implementations, selected by ``SMS_PROVIDER``.

- ``ConsoleSmsAdapter`` (``SMS_PROVIDER=console``): logs the message instead of
  sending it. For dev only; settings refuse it when ``ENV=prod`` because the
  message text holds OTP codes.
- ``GatewaySmsAdapter`` (``SMS_PROVIDER=gateway``): placeholder for the real
  Ethiopian SMS provider, not integrated yet.
- ``InMemorySmsAdapter``: the fake for tests; keeps sent messages in a list.

Sending an SMS is not idempotent (a retry can deliver a second message), so
adapters never retry. Calls to a real provider time out after 10 s.
"""

from dataclasses import dataclass, field
from functools import lru_cache
from typing import Annotated, Protocol

import structlog
from fastapi import Depends

from app.core.config import Settings, SmsProvider, get_settings
from app.core.phone import mask_phone

SMS_TIMEOUT_SECONDS = 10.0

logger = structlog.get_logger(__name__)


class SmsAdapter(Protocol):
    async def send_sms(self, phone: str, text: str) -> None:
        """Send ``text`` to ``phone`` (E.164). Raise on failure."""
        ...


class ConsoleSmsAdapter:
    async def send_sms(self, phone: str, text: str) -> None:
        # The phone is masked; the text is logged in full so developers can
        # read OTP codes. Never selectable in prod (see Settings).
        logger.info("sms_console", phone=mask_phone(phone), text=text)


class GatewaySmsAdapter:
    """Placeholder for the production Ethiopian SMS provider.

    When a provider is chosen: add its credentials to Settings and
    ``.env.example``, call its API with an ``httpx.AsyncClient`` using
    ``SMS_TIMEOUT_SECONDS``, do not retry, and raise ``ExternalServiceError``
    on failure.
    """

    async def send_sms(self, phone: str, text: str) -> None:
        raise NotImplementedError("The SMS gateway adapter is not integrated yet.")


@dataclass
class SentSms:
    phone: str
    text: str


@dataclass
class InMemorySmsAdapter:
    outbox: list[SentSms] = field(default_factory=list)

    async def send_sms(self, phone: str, text: str) -> None:
        self.outbox.append(SentSms(phone=phone, text=text))


@lru_cache
def _adapter_for(provider: SmsProvider) -> SmsAdapter:
    if provider == "console":
        return ConsoleSmsAdapter()
    return GatewaySmsAdapter()


def get_sms_adapter(settings: Annotated[Settings, Depends(get_settings)]) -> SmsAdapter:
    return _adapter_for(settings.sms_provider)


SmsAdapterDep = Annotated[SmsAdapter, Depends(get_sms_adapter)]
