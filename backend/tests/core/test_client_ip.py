"""The client IP behind the reverse proxy (TRUSTED_PROXY_IPS, app.server, get_client_ip).

Requests go through uvicorn's own proxy-headers middleware configured exactly
as ``app.server`` configures uvicorn, with the peer address set to a trusted or
an untrusted proxy. The rate limiter and the audit log must see the forwarded
address only in the first case.
"""

from collections.abc import AsyncIterator, Callable
from typing import Any, cast

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from pydantic import ValidationError
from redis.asyncio import Redis
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.requests import Request
from uvicorn.middleware.proxy_headers import ProxyHeadersMiddleware

from app.core.client_ip import get_client_ip
from app.core.config import Settings
from app.core.sms import InMemorySmsAdapter, get_sms_adapter
from app.modules.audit.models import AuditLog
from app.modules.merchants.models import MerchantStatus
from app.modules.users.models import User, UserRole
from app.server import build_parser, uvicorn_options
from tests.core.test_config import make_settings
from tests.factories import UserFactory
from tests.modules.merchants.helpers import admin_url, insert_merchant

TRUSTED_PROXY = "10.0.0.5"
UNTRUSTED_PEER = "203.0.113.9"
REAL_CLIENT = "196.188.10.20"
FORGED = {"X-Forwarded-For": REAL_CLIENT}


# ---------------------------------------------------------------------------
# Settings and the uvicorn launcher


def test_trusted_proxy_ips_default_to_localhost() -> None:
    values = make_settings().model_dump()
    del values["trusted_proxy_ips"]

    assert Settings.model_validate(values).trusted_proxy_ips == ["127.0.0.1"]


def test_trusted_proxy_ips_are_comma_separated_ips_or_networks() -> None:
    settings = make_settings(trusted_proxy_ips="10.0.0.5, 172.18.0.0/16,::1")

    assert settings.trusted_proxy_ips == ["10.0.0.5", "172.18.0.0/16", "::1"]


@pytest.mark.parametrize("value", ["*", "10.0.0.5,*"])
def test_trusted_proxy_ips_refuse_wildcard(value: str) -> None:
    with pytest.raises(ValidationError, match="not '\\*'"):
        make_settings(trusted_proxy_ips=value)


def test_trusted_proxy_ips_refuse_non_addresses() -> None:
    with pytest.raises(ValidationError, match="not an IP address or network"):
        make_settings(trusted_proxy_ips="proxy.internal")


def test_uvicorn_trusts_proxy_headers_only_from_trusted_proxy_ips() -> None:
    settings = make_settings(trusted_proxy_ips="10.0.0.5,172.18.0.0/16")

    assert uvicorn_options(settings) == {
        "proxy_headers": True,
        "forwarded_allow_ips": ["10.0.0.5", "172.18.0.0/16"],
    }


def test_server_parser_defaults() -> None:
    args = build_parser().parse_args(["--reload"])

    assert (args.host, args.port, args.reload) == ("0.0.0.0", 8000, True)  # noqa: S104


# ---------------------------------------------------------------------------
# get_client_ip


def _request(client: tuple[str, int] | None) -> Request:
    return Request(
        {"type": "http", "client": client, "headers": [(b"x-forwarded-for", b"1.2.3.4")]}
    )


@pytest.mark.parametrize(
    ("peer", "expected"),
    [
        (("196.188.10.20", 1), "196.188.10.20"),
        (("2001:0db8::0001", 1), "2001:db8::1"),
        (("testclient", 1), None),
        (None, None),
    ],
)
def test_get_client_ip_reads_only_the_peer(
    peer: tuple[str, int] | None, expected: str | None
) -> None:
    # The X-Forwarded-For header on the request is never read here.
    assert get_client_ip(_request(peer)) == expected


# ---------------------------------------------------------------------------
# Through the app, behind uvicorn's proxy-headers middleware

ClientFor = Callable[[str], AsyncClient]


@pytest.fixture
def proxied_settings(settings: Settings) -> Settings:
    return settings.model_copy(update={"trusted_proxy_ips": [TRUSTED_PROXY]})


@pytest.fixture
def sms(app: FastAPI) -> InMemorySmsAdapter:
    adapter = InMemorySmsAdapter()
    app.dependency_overrides[get_sms_adapter] = lambda: adapter
    return adapter


@pytest.fixture
async def client_from(app: FastAPI, proxied_settings: Settings) -> AsyncIterator[ClientFor]:
    """``client_from(peer)``: a client whose TCP peer is ``peer``, as uvicorn would serve it."""
    options: dict[str, Any] = uvicorn_options(proxied_settings)
    # uvicorn and Starlette type ASGI apps differently; both are plain ASGI callables.
    served: Any = ProxyHeadersMiddleware(
        cast(Any, app), trusted_hosts=options["forwarded_allow_ips"]
    )
    clients: list[AsyncClient] = []

    def make(peer: str) -> AsyncClient:
        transport = ASGITransport(app=served, client=(peer, 50000))
        client = AsyncClient(transport=transport, base_url="http://test")
        clients.append(client)
        return client

    yield make
    for client in clients:
        await client.aclose()


async def _otp_request(client: AsyncClient) -> None:
    response = await client.post(
        "/api/v1/auth/otp/request",
        json={"phone": "0911000222", "purpose": "login"},
        headers=FORGED,
    )
    assert response.status_code == 200, response.text


async def test_rate_limiter_uses_forwarded_ip_from_trusted_proxy(
    client_from: ClientFor, sms: InMemorySmsAdapter, redis: Redis
) -> None:
    await _otp_request(client_from(TRUSTED_PROXY))

    assert await redis.exists(f"rl:otp:ip:hour:{REAL_CLIENT}")
    assert not await redis.exists(f"rl:otp:ip:hour:{TRUSTED_PROXY}")


async def test_rate_limiter_ignores_forwarded_header_from_untrusted_peer(
    client_from: ClientFor, sms: InMemorySmsAdapter, redis: Redis
) -> None:
    await _otp_request(client_from(UNTRUSTED_PEER))

    assert await redis.exists(f"rl:otp:ip:hour:{UNTRUSTED_PEER}")
    assert not await redis.exists(f"rl:otp:ip:hour:{REAL_CLIENT}")


async def _approve_and_read_audit_ip(
    client: AsyncClient,
    db_session: AsyncSession,
    user_factory: UserFactory,
    auth_headers: Callable[[User], dict[str, str]],
) -> str:
    admin = await user_factory(role=UserRole.ADMIN)
    owner = await user_factory(role=UserRole.MERCHANT_OWNER)
    merchant = await insert_merchant(db_session, owner, status=MerchantStatus.SUBMITTED)

    response = await client.post(
        admin_url(merchant.id, "approve"), headers={**auth_headers(admin), **FORGED}
    )

    assert response.status_code == 200, response.text
    entry = await db_session.scalar(select(AuditLog).where(AuditLog.entity_id == merchant.id))
    assert entry is not None
    return str(entry.ip)


async def test_audit_log_uses_forwarded_ip_from_trusted_proxy(
    client_from: ClientFor,
    db_session: AsyncSession,
    user_factory: UserFactory,
    auth_headers: Callable[[User], dict[str, str]],
) -> None:
    ip = await _approve_and_read_audit_ip(
        client_from(TRUSTED_PROXY), db_session, user_factory, auth_headers
    )

    assert ip == REAL_CLIENT


async def test_audit_log_ignores_forwarded_header_from_untrusted_peer(
    client_from: ClientFor,
    db_session: AsyncSession,
    user_factory: UserFactory,
    auth_headers: Callable[[User], dict[str, str]],
) -> None:
    ip = await _approve_and_read_audit_ip(
        client_from(UNTRUSTED_PEER), db_session, user_factory, auth_headers
    )

    assert ip == UNTRUSTED_PEER
