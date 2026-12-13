import io

import pytest
from argon2 import PasswordHasher
from httpx import AsyncClient, Response
from redis.asyncio import Redis
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app import cli
from app.core.errors import AppError, Conflict, ValidationFailed
from app.core.phone import InvalidPhone
from app.modules.auth import redis_store
from app.modules.auth.security import hash_password
from app.modules.users.models import User, UserRole, UserStatus
from tests.factories import UserFactory
from tests.modules.auth.helpers import ADMIN_LOGIN_URL, error_code

EMAIL = "ops@example.com"
PASSWORD = "correct horse battery staple"


async def post_login(client: AsyncClient, email: str = EMAIL, password: str = PASSWORD) -> Response:
    return await client.post(ADMIN_LOGIN_URL, json={"email": email, "password": password})


@pytest.fixture
async def admin(user_factory: UserFactory) -> User:
    return await user_factory(
        role=UserRole.ADMIN, email=EMAIL, password_hash=await hash_password(PASSWORD)
    )


# ---------------------------------------------------------------------------
# POST /auth/admin/login


async def test_admin_login_success(client: AsyncClient, admin: User) -> None:
    response = await post_login(client)

    assert response.status_code == 200
    body = response.json()
    assert body["user"]["id"] == str(admin.id)
    assert body["user"]["role"] == "admin"
    assert body["access_token"] and body["refresh_token"]


async def test_admin_login_email_is_case_insensitive(client: AsyncClient, admin: User) -> None:
    assert (await post_login(client, email="OPS@Example.com")).status_code == 200


@pytest.mark.parametrize(
    ("email", "password"),
    [(EMAIL, "wrong password"), ("nobody@example.com", PASSWORD)],
)
async def test_admin_login_invalid_credentials(
    client: AsyncClient, admin: User, email: str, password: str
) -> None:
    response = await post_login(client, email, password)

    assert response.status_code == 401
    assert error_code(response) == "INVALID_CREDENTIALS"


async def test_non_admin_cannot_use_admin_login(
    client: AsyncClient, user_factory: UserFactory
) -> None:
    await user_factory(role=UserRole.CUSTOMER, email=EMAIL)

    response = await post_login(client)

    assert response.status_code == 401
    assert error_code(response) == "INVALID_CREDENTIALS"


@pytest.mark.parametrize(
    "body",
    [
        {"email": EMAIL},
        {"email": "not-an-email", "password": "x"},
        {"email": EMAIL, "password": ""},
    ],
)
async def test_admin_login_validation_error(client: AsyncClient, body: dict[str, str]) -> None:
    response = await client.post(ADMIN_LOGIN_URL, json=body)

    assert response.status_code == 422
    assert error_code(response) == "VALIDATION_FAILED"


async def test_suspended_admin_is_forbidden(client: AsyncClient, user_factory: UserFactory) -> None:
    await user_factory(
        role=UserRole.ADMIN,
        email=EMAIL,
        password_hash=await hash_password(PASSWORD),
        status=UserStatus.SUSPENDED,
    )

    response = await post_login(client)

    assert response.status_code == 403
    assert error_code(response) == "ACCOUNT_SUSPENDED"


async def test_admin_locked_for_15_minutes_after_10_failures(
    client: AsyncClient, admin: User, redis: Redis
) -> None:
    for _ in range(9):
        assert (await post_login(client, password="wrong")).status_code == 401

    tenth = await post_login(client, password="wrong")

    assert tenth.status_code == 429
    assert error_code(tenth) == "ACCOUNT_LOCKED"
    assert tenth.json()["error"]["details"]["retry_after"] == 15 * 60
    # The right password is refused while locked.
    locked = await post_login(client)
    assert locked.status_code == 429
    assert error_code(locked) == "ACCOUNT_LOCKED"
    assert 895 <= await redis.ttl(redis_store.admin_lock_key(EMAIL)) <= 900

    # Once the lock expires, the right password works again.
    await redis.delete(redis_store.admin_lock_key(EMAIL))
    assert (await post_login(client)).status_code == 200


async def test_successful_login_resets_the_failure_count(client: AsyncClient, admin: User) -> None:
    for _ in range(9):
        await post_login(client, password="wrong")
    assert (await post_login(client)).status_code == 200

    for _ in range(9):
        assert (await post_login(client, password="wrong")).status_code == 401


async def test_unknown_email_is_locked_like_a_real_one(client: AsyncClient) -> None:
    # Same behaviour either way, so lockouts do not reveal which emails exist.
    for _ in range(9):
        assert (await post_login(client, "nobody@example.com")).status_code == 401

    assert error_code(await post_login(client, "nobody@example.com")) == "ACCOUNT_LOCKED"


async def test_outdated_password_hash_is_upgraded_on_login(
    client: AsyncClient, user_factory: UserFactory, db_session: AsyncSession
) -> None:
    weak_hash = PasswordHasher(time_cost=1, memory_cost=8, parallelism=1).hash(PASSWORD)
    user = await user_factory(role=UserRole.ADMIN, email=EMAIL, password_hash=weak_hash)

    assert (await post_login(client)).status_code == 200

    await db_session.refresh(user)
    assert user.password_hash != weak_hash
    assert user.password_hash is not None and user.password_hash.startswith("$argon2id$")


# ---------------------------------------------------------------------------
# create-admin (service and CLI)


async def test_create_admin_then_log_in(
    client: AsyncClient, db_sessionmaker: async_sessionmaker[AsyncSession], db_session: AsyncSession
) -> None:
    user = await cli.create_admin(
        db_sessionmaker, email=EMAIL, phone="0911000777", full_name="Ops", password=PASSWORD
    )

    stored = await db_session.scalar(select(User).where(User.id == user.id))
    assert stored is not None
    assert stored.role is UserRole.ADMIN
    assert stored.phone == "+251911000777"
    assert stored.password_hash is not None and stored.password_hash.startswith("$argon2id$")
    assert PASSWORD not in stored.password_hash
    assert (await post_login(client)).status_code == 200


@pytest.mark.parametrize(
    ("overrides", "error", "code"),
    [
        ({"password": "short"}, ValidationFailed, "PASSWORD_TOO_SHORT"),
        ({"phone": "12345"}, InvalidPhone, "INVALID_PHONE"),
        ({"email": "no-at-sign"}, ValidationFailed, "INVALID_EMAIL"),
    ],
)
async def test_create_admin_rejects_bad_input(
    db_sessionmaker: async_sessionmaker[AsyncSession],
    overrides: dict[str, str],
    error: type[AppError],
    code: str,
) -> None:
    values = {"email": EMAIL, "phone": "0911000777", "full_name": None, "password": PASSWORD}

    with pytest.raises(error) as excinfo:
        await cli.create_admin(db_sessionmaker, **(values | overrides))  # type: ignore[arg-type]

    assert excinfo.value.code == code


async def test_create_admin_rejects_duplicates(
    db_sessionmaker: async_sessionmaker[AsyncSession], user_factory: UserFactory
) -> None:
    await user_factory(phone="+251911000777")
    await user_factory(email=EMAIL)

    with pytest.raises(Conflict) as by_email:
        await cli.create_admin(
            db_sessionmaker, email=EMAIL, phone="0911000888", full_name=None, password=PASSWORD
        )
    with pytest.raises(Conflict) as by_phone:
        await cli.create_admin(
            db_sessionmaker,
            email="new@example.com",
            phone="0911000777",
            full_name=None,
            password=PASSWORD,
        )

    assert by_email.value.code == "EMAIL_TAKEN"
    assert by_phone.value.code == "PHONE_TAKEN"


def test_cli_reads_password_from_stdin() -> None:
    assert cli.read_password(from_stdin=True, stdin=io.StringIO(PASSWORD + "\n")) == PASSWORD


def test_cli_requires_email_and_phone() -> None:
    with pytest.raises(SystemExit):
        cli.build_parser().parse_args(["create-admin", "--email", EMAIL])


def test_cli_main_creates_admin(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    calls = []

    async def fake_run(args: object, password: str) -> User:
        calls.append((args, password))
        return User(email=EMAIL, phone="+251911000777", role=UserRole.ADMIN)

    monkeypatch.setattr(cli, "_run_create_admin", fake_run)
    monkeypatch.setattr("sys.stdin", io.StringIO(PASSWORD + "\n"))

    exit_code = cli.main(
        ["create-admin", "--email", EMAIL, "--phone", "0911000777", "--password-stdin"]
    )

    assert exit_code == 0
    assert calls[0][1] == PASSWORD
    assert f"Created admin {EMAIL}" in capsys.readouterr().out


def test_cli_main_reports_errors(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    async def fake_run(args: object, password: str) -> User:
        raise Conflict("A user with this email already exists.", code="EMAIL_TAKEN")

    monkeypatch.setattr(cli, "_run_create_admin", fake_run)
    monkeypatch.setattr("sys.stdin", io.StringIO(PASSWORD + "\n"))

    exit_code = cli.main(
        ["create-admin", "--email", EMAIL, "--phone", "0911000777", "--password-stdin"]
    )

    assert exit_code == 1
    assert "EMAIL_TAKEN" in capsys.readouterr().err
