import uuid
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query, Request, status
from redis.asyncio import Redis

from app.core.client_ip import get_client_ip
from app.core.config import Settings, get_settings
from app.core.errors import ErrorResponse
from app.core.pagination import Page, PageParamsDep
from app.core.redis import get_redis
from app.core.sms import SmsAdapterDep
from app.db.session import SessionDep
from app.modules.admins.dependencies import FinancePayout, FinanceView
from app.modules.auth.dependencies import CurrentUser, require_roles
from app.modules.auth.schemas import OtpRequestOut
from app.modules.browse.router import NowDep
from app.modules.idempotency.dependencies import IdempotencyKeyHeader
from app.modules.merchants.router import MerchantIdQuery
from app.modules.payouts import accounts, banks, funds, parties, service, withdrawals
from app.modules.payouts.models import PayoutKind, PayoutPartyType, PayoutStatus
from app.modules.payouts.providers import PayoutProvider, build_payout_provider
from app.modules.payouts.schemas import (
    AdminCourierBonusOut,
    CourierBonusIn,
    CourierBonusOut,
    CourierPayoutOut,
    FundsCheckOut,
    FundsReportIn,
    MerchantPayoutOut,
    NameApprovalIn,
    PartyBalanceOut,
    PayoutAccountChangeIn,
    PayoutAccountChangeOut,
    PayoutAccountOut,
    PayoutBatchOut,
    PayoutCreateIn,
    PayoutFailIn,
    PayoutMarkPaidIn,
    PayoutOptionsOut,
    PayoutOut,
    PayoutPreferencesIn,
    PayoutSummaryOut,
    WithdrawIn,
)
from app.modules.users.models import User, UserRole

admin_router = APIRouter(prefix="/admin/payouts", tags=["admin: payouts"])
courier_router = APIRouter(prefix="/courier/payouts", tags=["courier earnings"])
merchant_router = APIRouter(prefix="/merchant/payouts", tags=["merchant earnings"])
admin_bonus_router = APIRouter(prefix="/admin/couriers", tags=["admin: payouts"])
courier_bonus_router = APIRouter(prefix="/courier/bonuses", tags=["courier earnings"])
payout_options_router = APIRouter(prefix="/payout-options", tags=["payout accounts"])
courier_account_router = APIRouter(prefix="/couriers/me/payout-account", tags=["couriers"])
merchant_account_router = APIRouter(
    prefix="/merchants/{merchant_id}/payout-account", tags=["merchants"]
)

CourierUser = Annotated[User, Depends(require_roles(UserRole.COURIER))]
# Payouts are the owner's business, like earnings: staff get 403 FORBIDDEN.
MerchantOwner = Annotated[User, Depends(require_roles(UserRole.MERCHANT_OWNER))]
SettingsDep = Annotated[Settings, Depends(get_settings)]
RedisDep = Annotated[Redis, Depends(get_redis)]


def get_payout_provider(settings: SettingsDep) -> PayoutProvider:
    return build_payout_provider(settings)


ProviderDep = Annotated[PayoutProvider, Depends(get_payout_provider)]


def _errors(*statuses: int) -> dict[int | str, dict[str, Any]]:
    return {code: {"model": ErrorResponse} for code in statuses}


@admin_router.post(
    "",
    response_model=PayoutOut,
    status_code=status.HTTP_201_CREATED,
    responses=_errors(401, 403, 404, 409, 422),
)
async def create_payout(
    body: PayoutCreateIn,
    idempotency_key: IdempotencyKeyHeader,
    actor: FinancePayout,
    session: SessionDep,
    now: NowDep,
) -> PayoutOut:
    """Reserve a payout for a merchant or courier (``requested``). Audited.

    ``Idempotency-Key`` is required. 404 ``MERCHANT_NOT_FOUND`` /
    ``COURIER_NOT_FOUND``; 409 ``PAYOUT_EXCEEDS_BALANCE`` when the amount is
    more than the party's ledger balance minus its payouts already requested
    (``details.available_santim``). Unlike a withdrawal it may include money
    that is still pending.
    """
    return await service.create_payout(session, actor, now, idempotency_key, body)


@admin_router.get(
    "/balances", response_model=Page[PartyBalanceOut], responses=_errors(401, 403, 422)
)
async def party_balances(
    _: FinanceView,
    session: SessionDep,
    settings: SettingsDep,
    now: NowDep,
    page: PageParamsDep,
    party_type: PayoutPartyType,
    q: Annotated[str | None, Query(max_length=100, description="Part of the name.")] = None,
    nonzero_only: Annotated[
        bool, Query(description="Only parties with a balance or a requested payout.")
    ] = True,
) -> Page[PartyBalanceOut]:
    """Merchant or courier balances, largest first: what the platform owes each one.

    ``available_santim`` is what ``POST /admin/payouts`` may still take.
    """
    return await service.party_balances(
        session,
        party_type,
        page,
        q=q,
        nonzero_only=nonzero_only,
        settled_before=withdrawals.settled_before(now, settings.settlement_hold_days),
        now=now,
    )


@admin_router.get("/batches", response_model=Page[PayoutBatchOut], responses=_errors(401, 403, 422))
async def list_batches(
    _: FinanceView, session: SessionDep, page: PageParamsDep
) -> Page[PayoutBatchOut]:
    """The automatic weekly runs, newest first. Their payouts: ``?batch_id=``."""
    return await withdrawals.list_batches(session, page)


@admin_router.get(
    "/account-changes",
    response_model=Page[PayoutAccountChangeOut],
    responses=_errors(401, 403, 422),
)
async def list_account_changes(
    _: FinanceView,
    session: SessionDep,
    page: PageParamsDep,
    party_type: PayoutPartyType | None = None,
    party_id: uuid.UUID | None = None,
) -> Page[PayoutAccountChangeOut]:
    """Every payout account entered or changed, newest first. Numbers are masked."""
    return await accounts.list_changes(session, page, party_type=party_type, party_id=party_id)


@admin_router.get("/funds-check", response_model=FundsCheckOut, responses=_errors(401, 403))
async def funds_check(_: FinanceView, session: SessionDep) -> FundsCheckOut:
    """What the open payouts need, against the bank balance finance last reported."""
    return await funds.check(session)


@admin_router.post(
    "/funds-check",
    response_model=FundsCheckOut,
    status_code=status.HTTP_201_CREATED,
    responses=_errors(401, 403, 422),
)
async def report_funds(
    body: FundsReportIn, actor: FinancePayout, session: SessionDep
) -> FundsCheckOut:
    """Report what is in the platform's bank account now. Audited."""
    return await funds.report(session, actor, body)


@admin_router.post(
    "/accounts/{party_type}/{party_id}/approve-name",
    response_model=PayoutAccountOut,
    responses=_errors(401, 403, 404, 422),
)
async def approve_account_name(
    party_type: PayoutPartyType,
    party_id: uuid.UUID,
    body: NameApprovalIn,
    actor: FinancePayout,
    session: SessionDep,
    now: NowDep,
) -> PayoutAccountOut:
    """Accept an account holder's name that is not the payee's own, with a reason. Audited.

    Holds until the account next changes. 404 ``PAYOUT_ACCOUNT_NOT_FOUND``
    without an account; ``MERCHANT_NOT_FOUND`` / ``COURIER_NOT_FOUND``.
    """
    return await accounts.approve_name(session, actor, party_type, party_id, body, now)


@admin_router.get("", response_model=Page[PayoutOut], responses=_errors(401, 403, 422))
async def list_payouts(
    _: FinanceView,
    session: SessionDep,
    page: PageParamsDep,
    now: NowDep,
    status: PayoutStatus | None = None,
    kind: PayoutKind | None = None,
    batch_id: Annotated[uuid.UUID | None, Query(description="One weekly run.")] = None,
    party_type: PayoutPartyType | None = None,
    party_id: uuid.UUID | None = None,
) -> Page[PayoutOut]:
    """Payouts, newest first."""
    return await service.list_payouts(
        session,
        status=status,
        kind=kind,
        batch_id=batch_id,
        party_type=party_type,
        party_id=party_id,
        page=page,
        now=now,
    )


@admin_router.get("/{payout_id}", response_model=PayoutOut, responses=_errors(401, 403, 404, 422))
async def get_payout(
    payout_id: uuid.UUID, _: FinanceView, session: SessionDep, now: NowDep
) -> PayoutOut:
    """One payout with its ``history``."""
    return await service.get_payout(session, payout_id, now)


@admin_router.post(
    "/{payout_id}/start",
    response_model=PayoutOut,
    responses=_errors(401, 403, 404, 409, 422),
)
async def start_payout(
    payout_id: uuid.UUID, actor: FinancePayout, session: SessionDep, now: NowDep
) -> PayoutOut:
    """``requested`` -> ``processing``: the money is about to be sent. Audited.

    It can no longer be cancelled. 409 ``INVALID_PAYOUT_STATUS`` unless it is
    ``requested``; 409 ``PAYOUT_EXCEEDS_BALANCE`` as for ``mark-paid``.
    """
    return await service.start_by_admin(session, actor, payout_id, now)


@admin_router.post(
    "/{payout_id}/fail",
    response_model=PayoutOut,
    responses=_errors(401, 403, 404, 409, 422),
)
async def fail_payout(
    payout_id: uuid.UUID,
    body: PayoutFailIn,
    actor: FinancePayout,
    session: SessionDep,
    now: NowDep,
) -> PayoutOut:
    """The transfer did not go through: the amount returns to the payee's balance. Audited.

    The payee gets a push and an SMS. 409 ``INVALID_PAYOUT_STATUS`` unless it
    is ``requested`` or ``processing``.
    """
    return await service.fail_by_admin(session, actor, payout_id, body, now)


@admin_router.post(
    "/{payout_id}/mark-paid",
    response_model=PayoutOut,
    responses=_errors(401, 403, 404, 409, 422),
)
async def mark_paid(
    payout_id: uuid.UUID,
    body: PayoutMarkPaidIn,
    idempotency_key: IdempotencyKeyHeader,
    actor: FinancePayout,
    session: SessionDep,
    now: NowDep,
) -> PayoutOut:
    """Record that the money was sent (bank or Telebirr, with its reference). Audited.

    Writes the payout's ledger entries. ``Idempotency-Key`` is required: a
    retry with the same key and body returns the first response. 409
    ``INVALID_PAYOUT_STATUS`` unless the payout is ``requested`` or
    ``processing`` (a payout is never paid twice); 409
    ``PAYOUT_EXCEEDS_BALANCE`` if a refund has dropped the balance below the
    amount. The payee gets a push and an SMS.
    """
    return await service.mark_paid(session, actor, payout_id, body, now, idempotency_key)


@admin_router.post(
    "/{payout_id}/cancel",
    response_model=PayoutOut,
    responses=_errors(401, 403, 404, 409, 422),
)
async def cancel_payout(
    payout_id: uuid.UUID, actor: FinancePayout, session: SessionDep, now: NowDep
) -> PayoutOut:
    """Cancel a ``requested`` payout, releasing its amount. Audited.

    409 ``INVALID_PAYOUT_STATUS`` unless it is ``requested``.
    """
    return await service.cancel_payout(session, actor, payout_id, now)


@courier_router.get(
    "", response_model=Page[CourierPayoutOut], responses=_errors(401, 403, 404, 422)
)
async def courier_payouts(
    user: CourierUser, session: SessionDep, page: PageParamsDep
) -> Page[CourierPayoutOut]:
    """The calling courier's payouts in every status, newest first.

    404 ``COURIER_NOT_FOUND`` without a courier profile.
    """
    return await service.list_courier_payouts(session, user, page)


@courier_router.get(
    "/summary", response_model=PayoutSummaryOut, responses=_errors(401, 403, 404, 422)
)
async def courier_payout_summary(
    user: CourierUser, session: SessionDep, settings: SettingsDep, now: NowDep
) -> PayoutSummaryOut:
    """Available and pending balance, withdrawal rules, next weekly payout and payout account.

    404 ``COURIER_NOT_FOUND`` without a courier profile.
    """
    party = await parties.of_courier(session, user)
    return await withdrawals.summary(session, party, now, settings.settlement_hold_days)


@courier_router.patch(
    "/settings", response_model=PayoutSummaryOut, responses=_errors(401, 403, 404, 422)
)
async def update_courier_payout_settings(
    body: PayoutPreferencesIn,
    user: CourierUser,
    session: SessionDep,
    settings: SettingsDep,
    now: NowDep,
) -> PayoutSummaryOut:
    """Switch the automatic weekly payout on or off. 404 ``COURIER_NOT_FOUND``."""
    party = await parties.of_courier(session, user)
    return await withdrawals.set_preferences(
        session, party, body, now, settings.settlement_hold_days
    )


@courier_router.post(
    "/withdraw",
    response_model=CourierPayoutOut,
    status_code=status.HTTP_201_CREATED,
    responses=_errors(401, 403, 404, 409, 422),
)
async def courier_withdraw(
    body: WithdrawIn,
    idempotency_key: IdempotencyKeyHeader,
    user: CourierUser,
    session: SessionDep,
    settings: SettingsDep,
    provider: ProviderDep,
    now: NowDep,
) -> CourierPayoutOut:
    """Withdraw part of the available balance. The amount is reserved at once.

    ``Idempotency-Key`` is required: a retry returns the first response. 404
    ``COURIER_NOT_FOUND`` / ``PAYOUT_ACCOUNT_NOT_FOUND``; 422
    ``WITHDRAWAL_BELOW_MINIMUM``; 409 ``PAYEE_NOT_ACTIVE``,
    ``WITHDRAWALS_PAUSED`` (24 h after the account changed),
    ``PAYOUT_ACCOUNT_UNVERIFIED``, ``WITHDRAWAL_LIMIT_REACHED`` or
    ``AVAILABLE_BALANCE_TOO_LOW``.
    """
    party = await parties.of_courier(session, user)
    return await withdrawals.withdraw(
        session, provider, user, party, body, now, idempotency_key, settings.settlement_hold_days
    )


@merchant_router.get(
    "", response_model=Page[MerchantPayoutOut], responses=_errors(401, 403, 404, 422)
)
async def merchant_payouts(
    user: MerchantOwner,
    session: SessionDep,
    page: PageParamsDep,
    merchant_id: MerchantIdQuery = None,
) -> Page[MerchantPayoutOut]:
    """The owner's merchant's payouts in every status, newest first.

    404 ``MERCHANT_NOT_FOUND`` for a merchant the caller does not own; 422
    ``MERCHANT_ID_REQUIRED`` when they own several and sent none.
    """
    return await service.list_merchant_payouts(session, user, merchant_id, page)


@merchant_router.get(
    "/summary", response_model=PayoutSummaryOut, responses=_errors(401, 403, 404, 422)
)
async def merchant_payout_summary(
    user: MerchantOwner,
    session: SessionDep,
    settings: SettingsDep,
    now: NowDep,
    merchant_id: MerchantIdQuery = None,
) -> PayoutSummaryOut:
    """As ``GET /courier/payouts/summary``, for the owner's merchant. Errors as the list."""
    party = await parties.of_owner(session, user, merchant_id)
    return await withdrawals.summary(session, party, now, settings.settlement_hold_days)


@merchant_router.patch(
    "/settings", response_model=PayoutSummaryOut, responses=_errors(401, 403, 404, 422)
)
async def update_merchant_payout_settings(
    body: PayoutPreferencesIn,
    user: MerchantOwner,
    session: SessionDep,
    settings: SettingsDep,
    now: NowDep,
    merchant_id: MerchantIdQuery = None,
) -> PayoutSummaryOut:
    """Switch the automatic weekly payout on or off. Owner only."""
    party = await parties.of_owner(session, user, merchant_id)
    return await withdrawals.set_preferences(
        session, party, body, now, settings.settlement_hold_days
    )


@merchant_router.post(
    "/withdraw",
    response_model=MerchantPayoutOut,
    status_code=status.HTTP_201_CREATED,
    responses=_errors(401, 403, 404, 409, 422),
)
async def merchant_withdraw(
    body: WithdrawIn,
    idempotency_key: IdempotencyKeyHeader,
    user: MerchantOwner,
    session: SessionDep,
    settings: SettingsDep,
    provider: ProviderDep,
    now: NowDep,
    merchant_id: MerchantIdQuery = None,
) -> MerchantPayoutOut:
    """Withdraw part of the merchant's available balance. Owner only.

    Rules and errors as ``POST /courier/payouts/withdraw``; 404
    ``MERCHANT_NOT_FOUND`` for a merchant the caller does not own.
    """
    party = await parties.of_owner(session, user, merchant_id)
    payout = await withdrawals.withdraw(
        session, provider, user, party, body, now, idempotency_key, settings.settlement_hold_days
    )
    return MerchantPayoutOut.model_validate(payout.model_dump())


# ---------------------------------------------------------------------------
# Courier bonuses


@admin_bonus_router.post(
    "/{courier_id}/bonuses",
    response_model=AdminCourierBonusOut,
    status_code=status.HTTP_201_CREATED,
    responses=_errors(401, 403, 404, 422),
)
async def grant_courier_bonus(
    courier_id: uuid.UUID,
    body: CourierBonusIn,
    idempotency_key: IdempotencyKeyHeader,
    actor: FinancePayout,
    session: SessionDep,
    now: NowDep,
) -> AdminCourierBonusOut:
    """Give a courier a bonus. All of it is theirs: no commission or share is taken.

    Credited to the courier's balance at once and paid out with their next
    payout. ``Idempotency-Key`` is required. Audited. 404 ``COURIER_NOT_FOUND``.
    """
    return await service.grant_courier_bonus(session, actor, now, idempotency_key, courier_id, body)


@admin_bonus_router.get(
    "/{courier_id}/bonuses",
    response_model=Page[AdminCourierBonusOut],
    responses=_errors(401, 403, 404, 422),
)
async def list_courier_bonuses(
    courier_id: uuid.UUID, actor: FinanceView, session: SessionDep, page: PageParamsDep
) -> Page[AdminCourierBonusOut]:
    """One courier's bonuses, newest first. 404 ``COURIER_NOT_FOUND``."""
    return await service.list_courier_bonuses(session, courier_id, page)


@courier_bonus_router.get(
    "", response_model=Page[CourierBonusOut], responses=_errors(401, 403, 404, 422)
)
async def list_my_bonuses(
    user: CourierUser, session: SessionDep, page: PageParamsDep
) -> Page[CourierBonusOut]:
    """The calling courier's bonuses, newest first. They are in the earnings'
    ``adjustments_santim`` too. 404 ``COURIER_NOT_FOUND`` before registering."""
    return await service.list_my_bonuses(session, user, page)


# ---------------------------------------------------------------------------
# Payout accounts


@payout_options_router.get("", response_model=PayoutOptionsOut, responses=_errors(401, 502))
async def payout_options(
    _: CurrentUser, redis: RedisDep, provider: ProviderDep, now: NowDep
) -> PayoutOptionsOut:
    """What a payout account may be: the banks to choose from, and whether Telebirr is offered."""
    return await banks.options(redis, provider, now)


@courier_account_router.get(
    "", response_model=PayoutAccountOut, responses=_errors(401, 403, 404, 422)
)
async def get_courier_payout_account(
    user: CourierUser, session: SessionDep, now: NowDep
) -> PayoutAccountOut:
    """Where the calling courier's payouts are sent.

    404 ``COURIER_NOT_FOUND`` without a courier profile; 404
    ``PAYOUT_ACCOUNT_NOT_FOUND`` until one is entered.
    """
    return await accounts.get_account(session, await parties.of_courier(session, user), now)


@courier_account_router.post(
    "/otp", response_model=OtpRequestOut, responses=_errors(401, 403, 404, 429, 502)
)
async def request_courier_payout_account_otp(
    user: CourierUser,
    request: Request,
    session: SessionDep,
    redis: RedisDep,
    sms: SmsAdapterDep,
    settings: SettingsDep,
) -> OtpRequestOut:
    """Text the code that confirms a change to the payout account to the courier's phone.

    404 ``COURIER_NOT_FOUND``; 403 ``PHONE_REQUIRED`` without a phone; 429
    when codes are asked for too often.
    """
    await parties.of_courier(session, user)
    return await accounts.request_otp(
        session, redis, sms, settings, user, get_client_ip(request) or "unknown"
    )


@courier_account_router.put(
    "", response_model=PayoutAccountOut, responses=_errors(401, 403, 404, 409, 422, 429, 502)
)
async def put_courier_payout_account(
    body: PayoutAccountChangeIn,
    user: CourierUser,
    session: SessionDep,
    redis: RedisDep,
    settings: SettingsDep,
    provider: ProviderDep,
    now: NowDep,
) -> PayoutAccountOut:
    """Enter or replace the account the courier is paid to. Required to submit for review.

    404 ``COURIER_NOT_FOUND`` without a courier profile.

    ``method`` ``bank_transfer`` needs ``bank_name`` and ``account_number``;
    ``telebirr`` needs ``telebirr_phone``. The other method's fields are a 422
    ``VALIDATION_FAILED``; a Telebirr number that is not an Ethiopian mobile
    is a 422 ``INVALID_PHONE``. A bank (or Telebirr) that is not in
    ``GET /payout-options`` is a 422 ``PAYOUT_DESTINATION_UNSUPPORTED``.
    Payouts requested from now on go to the new account.

    Once approved, or with any earnings, a change needs ``otp_code`` from the
    ``/otp`` endpoint (409 ``PAYOUT_OTP_REQUIRED``, 422 ``OTP_INVALID`` or ``OTP_EXPIRED``),
    pauses withdrawals for 24 hours and is confirmed by SMS. Sending the saved
    values again changes nothing.
    """
    party = await parties.of_courier(session, user)
    return await accounts.put_account(
        session, redis, settings, provider, user, party.party_type, party.id, body, now
    )


@merchant_account_router.get(
    "", response_model=PayoutAccountOut, responses=_errors(401, 403, 404, 422)
)
async def get_merchant_payout_account(
    merchant_id: uuid.UUID, user: MerchantOwner, session: SessionDep, now: NowDep
) -> PayoutAccountOut:
    """Where the merchant's payouts are sent. Owner only (staff get 403 ``FORBIDDEN``).

    404 ``MERCHANT_NOT_FOUND`` for a merchant the caller does not own; 404
    ``PAYOUT_ACCOUNT_NOT_FOUND`` until one is entered.
    """
    party = await parties.of_owner(session, user, merchant_id)
    return await accounts.get_account(session, party, now)


@merchant_account_router.post(
    "/otp", response_model=OtpRequestOut, responses=_errors(401, 403, 404, 422, 429, 502)
)
async def request_merchant_payout_account_otp(
    merchant_id: uuid.UUID,
    user: MerchantOwner,
    request: Request,
    session: SessionDep,
    redis: RedisDep,
    sms: SmsAdapterDep,
    settings: SettingsDep,
) -> OtpRequestOut:
    """Text the code that confirms a change to the payout account to the owner's phone.

    404 ``MERCHANT_NOT_FOUND`` for a merchant the caller does not own; 403
    ``PHONE_REQUIRED`` without a phone; 429 when codes are asked for too often.
    """
    await parties.of_owner(session, user, merchant_id)
    return await accounts.request_otp(
        session, redis, sms, settings, user, get_client_ip(request) or "unknown"
    )


@merchant_account_router.put(
    "", response_model=PayoutAccountOut, responses=_errors(401, 403, 404, 409, 422, 429, 502)
)
async def put_merchant_payout_account(
    merchant_id: uuid.UUID,
    body: PayoutAccountChangeIn,
    user: MerchantOwner,
    session: SessionDep,
    redis: RedisDep,
    settings: SettingsDep,
    provider: ProviderDep,
    now: NowDep,
) -> PayoutAccountOut:
    """Enter or replace the account the merchant is paid to. Required to submit for review.

    Owner only (staff get 403 ``FORBIDDEN``); 404 ``MERCHANT_NOT_FOUND`` for a
    merchant the caller does not own.

    ``method`` ``bank_transfer`` needs ``bank_name`` and ``account_number``;
    ``telebirr`` needs ``telebirr_phone``. The other method's fields are a 422
    ``VALIDATION_FAILED``; a Telebirr number that is not an Ethiopian mobile
    is a 422 ``INVALID_PHONE``. A bank (or Telebirr) that is not in
    ``GET /payout-options`` is a 422 ``PAYOUT_DESTINATION_UNSUPPORTED``.
    Payouts requested from now on go to the new account.

    Once approved, or with any earnings, a change needs ``otp_code`` from the
    ``/otp`` endpoint (409 ``PAYOUT_OTP_REQUIRED``, 422 ``OTP_INVALID`` or ``OTP_EXPIRED``),
    pauses withdrawals for 24 hours and is confirmed by SMS. Sending the saved
    values again changes nothing.
    """
    party = await parties.of_owner(session, user, merchant_id)
    return await accounts.put_account(
        session, redis, settings, provider, user, party.party_type, party.id, body, now
    )
