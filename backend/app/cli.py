"""Operator commands. Run inside the api container::

    python -m app.cli create-admin --email ops@example.com --phone 0911234567 --full-name "Ops"
    python -m app.cli create-admin ... --role operations   # default: super_admin
    python -m app.cli seed-dev
    python -m app.cli chapa-smoke

The password is prompted for (twice), or read from stdin with ``--password-stdin``.
``seed-dev`` loads development data (see ``app/db/seed.py``) and is refused
unless ENV=dev.

``chapa-smoke`` checks a real Chapa account in test mode: it starts a 10 ETB
payment, prints the checkout URL, waits for it to be paid, verifies it, then
refunds it and verifies the refund. It needs a test ``CHAPA_SECRET_KEY`` (a
live one is refused, no real money moves) and writes nothing to the database.
See docs/payments.md.
"""

import argparse
import asyncio
import getpass
import sys
import time
from typing import TextIO

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import Settings, get_settings, is_chapa_test_key
from app.core.errors import AppError, ValidationFailed
from app.db.ids import uuid7
from app.db.seed import SeedError, SeedResult, seed_dev
from app.db.session import get_engine, get_sessionmaker
from app.modules.admins import repository as admins_repository
from app.modules.admins.permissions import SUPER_ADMIN, SYSTEM_ROLES
from app.modules.auth import service
from app.modules.payments.errors import PaymentProviderError
from app.modules.payments.models import CURRENCY_ETB, Payment, PaymentStatus, RefundStatus
from app.modules.payments.providers import (
    ChapaProvider,
    PaymentProvider,
    VerifiedStatus,
    santim_to_etb,
)
from app.modules.payments.service import new_tx_ref, refund_reference
from app.modules.users.models import User


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m app.cli")
    commands = parser.add_subparsers(dest="command", required=True)
    create_admin = commands.add_parser("create-admin", help="Create an admin user.")
    create_admin.add_argument("--email", required=True)
    create_admin.add_argument("--phone", required=True, help="Ethiopian mobile number.")
    create_admin.add_argument("--full-name", default=None)
    create_admin.add_argument(
        "--role",
        default=SUPER_ADMIN,
        help=f"Admin role name (default {SUPER_ADMIN}; also {', '.join(SYSTEM_ROLES)}).",
    )
    create_admin.add_argument(
        "--password-stdin", action="store_true", help="Read the password from stdin."
    )
    commands.add_parser("seed-dev", help="Load development data (ENV=dev only).")
    smoke = commands.add_parser(
        "chapa-smoke", help="Pay, verify and refund 10 ETB with Chapa (test keys only)."
    )
    smoke.add_argument(
        "--wait-seconds",
        type=int,
        default=600,
        help="How long to wait for the test payment (default 600).",
    )
    return parser


def read_password(*, from_stdin: bool, stdin: TextIO) -> str:
    if from_stdin:
        return stdin.readline().rstrip("\r\n")
    password = getpass.getpass("Password: ")
    if getpass.getpass("Repeat password: ") != password:
        raise SystemExit("Passwords do not match.")
    return password


async def create_admin(
    sessionmaker: async_sessionmaker[AsyncSession],
    *,
    email: str,
    phone: str,
    full_name: str | None,
    password: str,
    role: str = SUPER_ADMIN,
) -> User:
    async with sessionmaker() as session, session.begin():
        admin_role = await admins_repository.get_role_by_name(session, role)
        if admin_role is None:
            raise ValidationFailed(f"No admin role named {role!r}.", code="ADMIN_ROLE_NOT_FOUND")
        return await service.create_admin(
            session,
            email=email,
            phone=phone,
            full_name=full_name,
            password=password,
            admin_role_id=admin_role.id,
        )


async def _run_create_admin(args: argparse.Namespace, password: str) -> User:
    try:
        return await create_admin(
            get_sessionmaker(),
            email=args.email,
            phone=args.phone,
            full_name=args.full_name,
            password=password,
            role=args.role,
        )
    finally:
        await get_engine().dispose()


async def run_seed_dev(sessionmaker: async_sessionmaker[AsyncSession]) -> SeedResult:
    async with sessionmaker() as session, session.begin():
        return await seed_dev(session)


async def _run_seed_dev() -> SeedResult:
    try:
        return await run_seed_dev(get_sessionmaker())
    finally:
        await get_engine().dispose()


def _seed_dev_command() -> int:
    if get_settings().env != "dev":
        print("seed-dev only runs with ENV=dev.", file=sys.stderr)
        return 1
    try:
        result = asyncio.run(_run_seed_dev())
    except SeedError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    if not result.created:
        print("Development data already present; nothing changed.")
    else:
        print(
            f"Seeded {result.merchants} merchants ({result.products} products), "
            f"{result.couriers} couriers, {result.customers} customer "
            f"and {result.zones} delivery zone."
        )
    return 0


SMOKE_AMOUNT_SANTIM = 1_000  # 10 ETB
SMOKE_POLL_SECONDS = 5.0


def chapa_smoke_provider(settings: Settings) -> ChapaProvider:
    key = settings.chapa_secret_key.get_secret_value() if settings.chapa_secret_key else ""
    if not is_chapa_test_key(key):
        raise SystemExit("chapa-smoke needs a test CHAPA_SECRET_KEY (CHASECK_TEST-...).")
    base = settings.public_api_base_url.rstrip("/")
    return ChapaProvider(
        base_url=settings.chapa_base_url,
        secret_key=key,
        return_url=settings.payment_return_url or base,
        callback_url=settings.payment_callback_url or f"{base}/api/v1/payments/callbacks/chapa",
    )


async def run_chapa_smoke(
    provider: PaymentProvider,
    *,
    wait_seconds: float,
    poll_seconds: float = SMOKE_POLL_SECONDS,
) -> int:
    """0 when the payment was verified and its refund accepted; 1 otherwise."""
    payment_id = uuid7()
    payment = Payment(  # never saved
        id=payment_id,
        checkout_group_id=payment_id,
        provider=provider.name,
        tx_ref=new_tx_ref(payment_id),
        amount_santim=SMOKE_AMOUNT_SANTIM,
        currency=CURRENCY_ETB,
        status=PaymentStatus.INITIATED,
    )
    init = await provider.initialize(payment, User(full_name="Smoke Test"))
    print(f"tx_ref:   {payment.tx_ref}")
    print(f"checkout: {init.checkout_url}")
    print("Open it and pay with a Chapa test number or card; waiting...", flush=True)

    deadline = time.monotonic() + wait_seconds
    paid = await provider.verify(payment.tx_ref)
    while paid.status in (VerifiedStatus.PENDING, VerifiedStatus.NOT_FOUND):
        if time.monotonic() >= deadline:
            print(f"Not paid within {wait_seconds:g} s.", file=sys.stderr)
            return 1
        await asyncio.sleep(poll_seconds)
        paid = await provider.verify(payment.tx_ref)
    amount = santim_to_etb(paid.amount_santim) if paid.amount_santim is not None else "?"
    print(
        f"payment:  {paid.status.value}, {amount} {paid.currency}, "
        f"reference {paid.provider_reference}"
    )
    if (paid.status, paid.amount_santim, paid.currency) != (
        VerifiedStatus.SUCCEEDED,
        SMOKE_AMOUNT_SANTIM,
        CURRENCY_ETB,
    ):
        print("Expected a successful payment of exactly 10.00 ETB.", file=sys.stderr)
        return 1

    payment.provider_reference = paid.provider_reference
    refund = await provider.refund(
        payment,
        SMOKE_AMOUNT_SANTIM,
        reference=refund_reference(payment_id),
        reason="Smoke test",
    )
    print(f"refund:   {refund.provider_status}, reference {refund.provider_reference}")
    if refund.status == RefundStatus.FAILED or refund.provider_reference is None:
        print(refund.failure_reason or "Chapa gave the refund no reference.", file=sys.stderr)
        return 1
    checked = await provider.verify_refund(refund.provider_reference)
    print(f"verified: {checked.provider_status}")
    return 1 if checked.status == RefundStatus.FAILED else 0


def _chapa_smoke_command(args: argparse.Namespace) -> int:
    provider = chapa_smoke_provider(get_settings())
    try:
        return asyncio.run(run_chapa_smoke(provider, wait_seconds=args.wait_seconds))
    except PaymentProviderError:
        print("Chapa did not answer as expected; see the log above.", file=sys.stderr)
        return 1


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.command == "seed-dev":
        return _seed_dev_command()
    if args.command == "chapa-smoke":
        return _chapa_smoke_command(args)
    if args.command == "create-admin":
        password = read_password(from_stdin=args.password_stdin, stdin=sys.stdin)
        try:
            user = asyncio.run(_run_create_admin(args, password))
        except AppError as exc:
            print(f"Error ({exc.code}): {exc.message}", file=sys.stderr)
            return 1
        print(f"Created admin {user.email} ({user.id}).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
