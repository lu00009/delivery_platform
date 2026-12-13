"""Removing committed ledger entries after a ``live`` test.

``ledger_entries`` refuses DELETE (trigger ``ledger_entries_append_only``).
Tests that commit real rows switch the trigger off for their cleanup only:
``ALTER TABLE`` is transactional, so it is back on when the cleanup commits,
and no other session ever sees it off.
"""

from sqlalchemy import ColumnElement, delete, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.ledger.models import APPEND_ONLY_TRIGGER, LedgerEntry


async def delete_ledger_entries(session: AsyncSession, where: ColumnElement[bool]) -> None:
    await session.execute(text(f"ALTER TABLE ledger_entries DISABLE TRIGGER {APPEND_ONLY_TRIGGER}"))
    await session.execute(delete(LedgerEntry).where(where))
    await session.execute(text(f"ALTER TABLE ledger_entries ENABLE TRIGGER {APPEND_ONLY_TRIGGER}"))
