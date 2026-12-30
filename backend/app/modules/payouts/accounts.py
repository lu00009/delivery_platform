"""Payout accounts: where a courier's or merchant's money goes.

- While the party registers, the account is entered and changed freely. Once
  it was approved, or has earned money, every change needs an OTP sent to the
  signed-in user's phone (409 ``PAYOUT_OTP_REQUIRED``) and pauses withdrawals
  for ``CHANGE_BLOCK``, so whoever takes over a session cannot redirect money.
- The user gets an SMS (and a push) about every change to a protected account.
- Money is only sent on request or weekly to a verified account: its holder's
  name matches the party's (``names_match``), or an admin accepted the name
  with a reason. The match is worked out on every read, so a merchant who
  renames the store must match the new name.
- Every change is in ``payout_account_changes``, with numbers masked.
"""

import re
import unicodedata
import uuid
from datetime import datetime, timedelta
from typing import Any

from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.errors import ValidationFailed
from app.core.pagination import Page, PageParams
from app.core.phone import mask_phone, normalize_phone
from app.core.sms import SmsAdapter
from app.modules.audit.dependencies import AdminActor
from app.modules.audit.service import record_admin_action
from app.modules.auth import service as auth_service
from app.modules.auth.errors import OtpExpired, OtpInvalid, PhoneRequired
from app.modules.auth.schemas import OtpRequestOut
from app.modules.ledger import service as ledger
from app.modules.payouts import banks, notify, parties, repository
from app.modules.payouts.errors import PayoutAccountNotFound, PayoutOtpRequired
from app.modules.payouts.models import (
    PayoutAccount,
    PayoutAccountChange,
    PayoutAccountEvent,
    PayoutMethod,
    PayoutPartyType,
)
from app.modules.payouts.providers import PayoutProvider
from app.modules.payouts.repository import PartyInfo
from app.modules.payouts.schemas import (
    NameApprovalIn,
    PayoutAccountChangeIn,
    PayoutAccountChangeOut,
    PayoutAccountOut,
)
from app.modules.users.models import User

OTP_PURPOSE = "payout_account"
CHANGE_BLOCK = timedelta(hours=24)
AUDIT_ENTITY_TYPE = "payout_account"
MIN_NAME_WORDS = 2


def _words(name: str) -> list[str]:
    """The name's words without case, accents or punctuation."""
    plain = "".join(c for c in unicodedata.normalize("NFKD", name) if not unicodedata.combining(c))
    return re.sub(r"[^\w]+", " ", plain.casefold()).split()


def names_match(party_type: PayoutPartyType, expected: str, holder: str) -> bool:
    """Is ``holder`` the party's name?

    Case, spacing and punctuation do not count. A courier's names may also
    differ in how many are written, as banks add the grandfather's name:
    "Abebe Kebede" matches "Abebe Kebede Bekele", in the same order and with
    at least two names. A business name must match in full.
    """
    ours, theirs = _words(expected), _words(holder)
    if not ours or not theirs:
        return False
    if ours == theirs:
        return True
    if party_type == PayoutPartyType.MERCHANT:
        return False
    shared = min(len(ours), len(theirs))
    return shared >= MIN_NAME_WORDS and ours[:shared] == theirs[:shared]


def is_verified(account: PayoutAccount, party_type: PayoutPartyType, party_name: str) -> bool:
    return account.name_approved_at is not None or names_match(
        party_type, party_name, account.account_holder_name
    )


def account_out(account: PayoutAccount, party_name: str, now: datetime) -> PayoutAccountOut:
    blocked = account.withdrawals_blocked_until
    return PayoutAccountOut(
        method=account.method,
        account_holder_name=account.account_holder_name,
        bank_name=account.bank_name,
        account_number=account.account_number,
        telebirr_phone=account.telebirr_phone,
        updated_at=account.updated_at,
        verified=is_verified(account, account.party_type, party_name),
        expected_name=party_name,
        withdrawals_blocked_until=blocked if blocked is not None and blocked > now else None,
    )


def describe(method: PayoutMethod, bank_name: str | None, number: str) -> str:
    """The account with its number masked, e.g. "Telebirr +2519******12"."""
    if method is PayoutMethod.TELEBIRR:
        return f"Telebirr {mask_phone(number)}"
    return f"{bank_name} {'*' * (len(number) - 4)}{number[-4:]}"


def number_of(account: PayoutAccount) -> str:
    """The bank account number or the Telebirr phone, whichever the method uses."""
    return account.telebirr_phone or account.account_number or ""


def _describe_account(account: PayoutAccount) -> str:
    label = describe(account.method, account.bank_name, number_of(account))
    return f"{label}, {account.account_holder_name}"


async def needs_otp(session: AsyncSession, party: PartyInfo) -> bool:
    return party.reviewed or await ledger.has_entries(
        session, parties.account_of(party.party_type, party.id)
    )


async def get_account(session: AsyncSession, party: PartyInfo, now: datetime) -> PayoutAccountOut:
    account = await repository.get_account(session, party.party_type, party.id)
    if account is None:
        raise PayoutAccountNotFound()
    return account_out(account, party.name, now)


async def request_otp(
    session: AsyncSession,
    redis: Redis,
    sms: SmsAdapter,
    settings: Settings,
    user: User,
    client_ip: str,
) -> OtpRequestOut:
    """Send the code that confirms a change to the signed-in user's own phone."""
    if user.phone is None:
        raise PhoneRequired()
    return await auth_service.request_otp(
        session,
        redis,
        sms,
        settings,
        phone=user.phone,
        purpose=OTP_PURPOSE,
        client_ip=client_ip,
        user=user,
    )


async def _confirm_code(redis: Redis, settings: Settings, phone: str, code: str) -> None:
    """Check the code; wrong or expired is a 422, not the 401 of signing in.

    The apps answer a 401 by refreshing the session and sending the request
    again, which would count every wrong code twice.
    """
    try:
        await auth_service.confirm_code(
            redis, settings, purpose=OTP_PURPOSE, phone=phone, code=code
        )
    except (OtpInvalid, OtpExpired) as error:
        raise ValidationFailed(error.message, code=error.code, details=error.details) from error


def _values(data: PayoutAccountChangeIn) -> dict[str, Any]:
    # Every column is written, so switching method clears the other one's fields.
    return {
        "method": data.method,
        "account_holder_name": data.account_holder_name,
        "bank_name": data.bank_name,
        "account_number": data.account_number,
        "telebirr_phone": (
            normalize_phone(data.telebirr_phone)
            if data.method is PayoutMethod.TELEBIRR and data.telebirr_phone is not None
            else None
        ),
    }


async def put_account(
    session: AsyncSession,
    redis: Redis,
    settings: Settings,
    provider: PayoutProvider,
    user: User,
    party_type: PayoutPartyType,
    party_id: uuid.UUID,
    data: PayoutAccountChangeIn,
    now: datetime,
) -> PayoutAccountOut:
    """Enter or change the account. Sending the values already saved changes nothing."""
    values = _values(data)
    party = await parties.lock(session, party_type, party_id)
    current = await repository.get_account(session, party_type, party_id)
    if current is not None and all(getattr(current, k) == v for k, v in values.items()):
        return account_out(current, party.name, now)
    values["bank_name"] = await banks.check(redis, provider, data.method, data.bank_name, now)
    protected = await needs_otp(session, party)
    if protected:
        if user.phone is None:
            raise PhoneRequired()
        if data.otp_code is None:
            raise PayoutOtpRequired()
        await _confirm_code(redis, settings, user.phone, data.otp_code)
    before = _describe_account(current) if current is not None else None
    account = await repository.put_account(
        session,
        party_type,
        party_id,
        {
            **values,
            "withdrawals_blocked_until": now + CHANGE_BLOCK if protected else None,
            "name_approved_at": None,
            "name_approved_by_admin_id": None,
            "name_approval_reason": None,
        },
    )
    change = PayoutAccountChange(
        party_type=party_type,
        party_id=party_id,
        event=PayoutAccountEvent.ADDED if current is None else PayoutAccountEvent.CHANGED,
        actor_user_id=user.id,
        before=before,
        after=_describe_account(account),
    )
    await repository.add_account_change(session, change)
    if protected:
        notify.account_changed(
            session,
            event_id=change.id,
            user_id=party.user_id,
            sent_to=describe(account.method, account.bank_name, number_of(account)),
        )
    return account_out(account, party.name, now)


async def approve_name(
    session: AsyncSession,
    actor: AdminActor,
    party_type: PayoutPartyType,
    party_id: uuid.UUID,
    data: NameApprovalIn,
    now: datetime,
) -> PayoutAccountOut:
    """Accept a holder's name that does not match, until the account next changes. Audited."""
    party = await parties.lock(session, party_type, party_id)
    account = await repository.get_account(session, party_type, party_id)
    if account is None:
        raise PayoutAccountNotFound()
    was_verified = is_verified(account, party_type, party.name)
    account.name_approved_at = now
    account.name_approved_by_admin_id = actor.user.id
    account.name_approval_reason = data.reason
    await repository.save(session)
    label = _describe_account(account)
    await repository.add_account_change(
        session,
        PayoutAccountChange(
            party_type=party_type,
            party_id=party_id,
            event=PayoutAccountEvent.NAME_APPROVED,
            actor_user_id=actor.user.id,
            before=None,
            after=label,
            reason=data.reason,
        ),
    )
    await record_admin_action(
        session,
        actor,
        action="payout_account.approve_name",
        entity_type=AUDIT_ENTITY_TYPE,
        entity_id=account.id,
        before={"verified": was_verified},
        after={
            "verified": True,
            "reason": data.reason,
            "party_type": party_type.value,
            "party_id": str(party_id),
        },
    )
    return account_out(account, party.name, now)


async def list_changes(
    session: AsyncSession,
    page: PageParams,
    *,
    party_type: PayoutPartyType | None,
    party_id: uuid.UUID | None,
) -> Page[PayoutAccountChangeOut]:
    rows = await repository.list_account_changes(
        session,
        party_type=party_type,
        party_id=party_id,
        limit=page.fetch_limit,
        offset=page.offset,
    )
    names = await repository.party_names(session, [(c.party_type, c.party_id) for c, _ in rows])
    return page.build(
        [
            PayoutAccountChangeOut(
                id=change.id,
                party_type=change.party_type,
                party_id=change.party_id,
                party_name=names.get((change.party_type, change.party_id)),
                event=change.event,
                before=change.before,
                after=change.after,
                reason=change.reason,
                by=parties.user_label(user),
                created_at=change.created_at,
            )
            for change, user in rows
        ]
    )
