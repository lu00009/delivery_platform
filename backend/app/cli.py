"""Operator commands. Run inside the api container::

    python -m app.cli create-admin --email ops@example.com --phone 0911234567 --full-name "Ops"

The password is prompted for (twice), or read from stdin with ``--password-stdin``.
"""

import argparse
import asyncio
import getpass
import sys
from typing import TextIO

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.errors import AppError
from app.db.session import get_engine, get_sessionmaker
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
        "--password-stdin", action="store_true", help="Read the password from stdin."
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
) -> User:
    async with sessionmaker() as session, session.begin():
        return await service.create_admin(
            session, email=email, phone=phone, full_name=full_name, password=password
        )


async def _run_create_admin(args: argparse.Namespace, password: str) -> User:
    try:
        return await create_admin(
            get_sessionmaker(),
            email=args.email,
            phone=args.phone,
            full_name=args.full_name,
            password=password,
        )
    finally:
        await get_engine().dispose()


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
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
