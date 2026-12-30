"""Where an automatic provider can send money: its bank list, kept for a day.

With the ``manual`` provider any bank may be typed. With an automatic one the
payout account must be one of the listed banks, or Telebirr if it is listed.
"""

import json
from dataclasses import asdict
from datetime import datetime, timedelta
from typing import Final

import structlog
from redis.asyncio import Redis

from app.core.errors import ExternalServiceError
from app.modules.payouts.errors import PayoutDestinationUnsupported
from app.modules.payouts.models import PayoutMethod
from app.modules.payouts.providers import PayoutBank, PayoutProvider
from app.modules.payouts.schemas import PayoutOptionsOut

logger = structlog.get_logger(__name__)

FRESH_FOR: Final = timedelta(days=1)
# An older list still serves while the provider does not answer.
KEEP_SECONDS: Final = 30 * 24 * 60 * 60


def _key(provider: PayoutProvider) -> str:
    return f"payouts:banks:{provider.name.value}"


async def load(redis: Redis, provider: PayoutProvider, now: datetime) -> list[PayoutBank]:
    """The provider's banks. Raises ``ExternalServiceError`` without any list to use."""
    stored = await redis.get(_key(provider))
    saved = json.loads(stored) if stored else None
    known = [PayoutBank(**bank) for bank in saved["banks"]] if saved else []
    if saved is not None and known and now - datetime.fromisoformat(saved["at"]) < FRESH_FOR:
        return known
    try:
        banks = await provider.banks()
    except ExternalServiceError:
        if saved is None:
            raise
        logger.warning("payouts.bank_list_outdated", listed_at=saved["at"])
        return known
    value = json.dumps({"at": now.isoformat(), "banks": [asdict(bank) for bank in banks]})
    await redis.set(_key(provider), value, ex=KEEP_SECONDS)
    return banks


def find(banks: list[PayoutBank], method: PayoutMethod, bank_name: str | None) -> PayoutBank | None:
    if method is PayoutMethod.TELEBIRR:
        return next((bank for bank in banks if bank.telebirr), None)
    wanted = (bank_name or "").strip().casefold()
    return next((b for b in banks if not b.telebirr and b.name.casefold() == wanted), None)


async def options(redis: Redis, provider: PayoutProvider, now: datetime) -> PayoutOptionsOut:
    if not provider.automatic:
        return PayoutOptionsOut(telebirr=True, banks=None)
    banks = await load(redis, provider, now)
    return PayoutOptionsOut(
        telebirr=any(bank.telebirr for bank in banks),
        banks=sorted((b.name for b in banks if not b.telebirr), key=str.casefold),
    )


async def check(
    redis: Redis,
    provider: PayoutProvider,
    method: PayoutMethod,
    bank_name: str | None,
    now: datetime,
) -> str | None:
    """The bank's name as the provider writes it; 422 if money cannot be sent there."""
    if not provider.automatic:
        return bank_name
    banks = await load(redis, provider, now)
    bank = find(banks, method, bank_name)
    if bank is None:
        raise PayoutDestinationUnsupported(details={"method": method.value})
    return None if bank.telebirr else bank.name
