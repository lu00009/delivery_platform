"""Operator commands. Run inside the api container::

    python -m app.cli create-admin --email ops@example.com --phone 0911234567 --full-name "Ops"
    python -m app.cli create-admin ... --role operations   # default: super_admin
    python -m app.cli seed-dev

The password is prompted for (twice), or read from stdin with ``--password-stdin``.
``seed-dev`` loads development data (see ``app/db/seed.py``) and is refused
unless ENV=dev.
"""

import argparse
import asyncio
import getpass
import sys
from typing import TextIO

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import get_settings
from app.core.errors import AppError, ValidationFailed
from app.db.seed import SeedError, SeedResult, seed_dev
from app.db.session import get_engine, get_sessionmaker
from app.modules.admins import repository as admins_repository
from app.modules.admins.permissions import SUPER_ADMIN, SYSTEM_ROLES
from app.modules.auth import service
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
        added = f"added {result.landmarks} landmarks" if result.landmarks else "nothing changed"
        print(f"Development data already present; {added}.")
    else:
        print(
            f"Seeded {result.merchants} merchants ({result.products} products), "
            f"{result.couriers} couriers, {result.customers} customer, "
            f"{result.zones} delivery zone and {result.landmarks} landmarks to verify."
        )
    return 0


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.command == "seed-dev":
        return _seed_dev_command()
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
