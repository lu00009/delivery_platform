"""The FCM HTTP v1 adapter against a mocked Google, and the message bodies it sends."""

import json
from collections.abc import AsyncIterator, Iterator
from typing import Any

import httpx
import jwt
import pytest
import respx
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from pydantic import SecretStr

from app.core import push
from app.core.config import Settings
from app.core.push import (
    FCM_SCOPE,
    FakePushAdapter,
    FcmPushAdapter,
    PushMessage,
    PushOutcome,
    build_push_adapter,
    close_push_adapter,
    fcm_message_body,
)

TOKEN_URI = "https://oauth2.example.test/token"
SEND_URL = "https://fcm.googleapis.com/v1/projects/adama-delivery/messages:send"


@pytest.fixture(scope="module")
def private_key() -> rsa.RSAPrivateKey:
    return rsa.generate_private_key(public_exponent=65537, key_size=2048)


@pytest.fixture
def service_account(private_key: rsa.RSAPrivateKey) -> dict[str, Any]:
    pem = private_key.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    ).decode()
    return {
        "type": "service_account",
        "project_id": "adama-delivery",
        "private_key_id": "key-1",
        "private_key": pem,
        "client_email": "push@adama-delivery.iam.gserviceaccount.com",
        "token_uri": TOKEN_URI,
    }


@pytest.fixture(autouse=True)
def empty_token_cache() -> Iterator[None]:
    push._token_cache.clear()
    yield
    push._token_cache.clear()


@pytest.fixture
async def adapter(service_account: dict[str, Any]) -> AsyncIterator[FcmPushAdapter]:
    fcm = FcmPushAdapter(service_account, clock=lambda: 1_800_000_000.0)
    yield fcm
    await fcm.aclose()


MESSAGE = PushMessage(
    token="device-token",
    title="Order accepted",
    body="The store accepted order AD-1.",
    data={"type": "order_accepted", "order_id": "o-1"},
)


def _token_ok() -> httpx.Response:
    return httpx.Response(200, json={"access_token": "ya29.access", "expires_in": 3600})


@respx.mock
async def test_sends_with_a_bearer_token_from_a_signed_assertion(
    adapter: FcmPushAdapter, private_key: rsa.RSAPrivateKey
) -> None:
    token_route = respx.post(TOKEN_URI).mock(return_value=_token_ok())
    send_route = respx.post(SEND_URL).respond(200, json={"name": "projects/x/messages/1"})

    assert await adapter.send(MESSAGE) == PushOutcome.SENT
    assert await adapter.send(MESSAGE) == PushOutcome.SENT

    assert token_route.call_count == 1  # cached for the next send
    form = dict(httpx.QueryParams(token_route.calls[0].request.content.decode()))
    assert form["grant_type"] == "urn:ietf:params:oauth:grant-type:jwt-bearer"
    claims = jwt.decode(
        form["assertion"],
        private_key.public_key(),
        algorithms=["RS256"],
        audience=TOKEN_URI,
        options={"verify_exp": False, "verify_iat": False},
    )
    assert claims["iss"] == "push@adama-delivery.iam.gserviceaccount.com"
    assert claims["scope"] == FCM_SCOPE
    sent = send_route.calls[0].request
    assert sent.headers["Authorization"] == "Bearer ya29.access"
    assert json.loads(sent.content) == fcm_message_body(MESSAGE)


@respx.mock
async def test_unregistered_token_is_reported(adapter: FcmPushAdapter) -> None:
    respx.post(TOKEN_URI).mock(return_value=_token_ok())
    respx.post(SEND_URL).respond(
        404,
        json={
            "error": {
                "code": 404,
                "status": "NOT_FOUND",
                "details": [
                    {
                        "@type": "type.googleapis.com/google.firebase.fcm.v1.FcmError",
                        "errorCode": "UNREGISTERED",
                    }
                ],
            }
        },
    )

    assert await adapter.send(MESSAGE) == PushOutcome.UNREGISTERED


@pytest.mark.parametrize("status", [400, 429, 500, 503])
@respx.mock
async def test_other_failures_are_not_retried(adapter: FcmPushAdapter, status: int) -> None:
    respx.post(TOKEN_URI).mock(return_value=_token_ok())
    send_route = respx.post(SEND_URL).respond(status, json={"error": {"code": status}})

    assert await adapter.send(MESSAGE) == PushOutcome.FAILED
    assert send_route.call_count == 1


@respx.mock
async def test_unreachable_fcm_fails_without_raising(adapter: FcmPushAdapter) -> None:
    respx.post(TOKEN_URI).mock(return_value=_token_ok())
    send_route = respx.post(SEND_URL).mock(side_effect=httpx.ConnectTimeout("timed out"))

    assert await adapter.send(MESSAGE) == PushOutcome.FAILED
    assert send_route.call_count == 1


@respx.mock
async def test_token_fetch_is_retried(
    adapter: FcmPushAdapter, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(push, "_TOKEN_BACKOFF_SECONDS", 0)
    token_route = respx.post(TOKEN_URI).mock(
        side_effect=[httpx.ConnectError("down"), httpx.Response(503), _token_ok()]
    )
    respx.post(SEND_URL).respond(200, json={})

    assert await adapter.send(MESSAGE) == PushOutcome.SENT
    assert token_route.call_count == 3


@respx.mock
async def test_rejected_key_fails_the_send_without_retrying(adapter: FcmPushAdapter) -> None:
    token_route = respx.post(TOKEN_URI).respond(400, json={"error": "invalid_grant"})
    send_route = respx.post(SEND_URL).respond(200, json={})

    assert await adapter.send(MESSAGE) == PushOutcome.FAILED
    assert token_route.call_count == 1
    assert not send_route.called


@respx.mock
async def test_401_drops_the_cached_token(adapter: FcmPushAdapter) -> None:
    token_route = respx.post(TOKEN_URI).mock(return_value=_token_ok())
    respx.post(SEND_URL).mock(side_effect=[httpx.Response(401), httpx.Response(200, json={})])

    assert await adapter.send(MESSAGE) == PushOutcome.FAILED
    assert await adapter.send(MESSAGE) == PushOutcome.SENT
    assert token_route.call_count == 2


def test_notification_message_body() -> None:
    body = fcm_message_body(MESSAGE)["message"]

    assert body["token"] == "device-token"
    assert body["notification"] == {"title": MESSAGE.title, "body": MESSAGE.body}
    assert body["data"] == {"type": "order_accepted", "order_id": "o-1"}
    assert body["android"] == {"priority": "normal"}
    assert body["apns"]["headers"]["apns-priority"] == "5"


def test_high_priority_notification_body() -> None:
    body = fcm_message_body(
        PushMessage(token="t", title="New order", body="b", data={}, high_priority=True)
    )["message"]

    assert body["android"] == {"priority": "high"}
    assert body["apns"]["headers"]["apns-priority"] == "10"


def test_data_message_body_has_no_notification() -> None:
    body = fcm_message_body(
        PushMessage(
            token="t",
            title="x",
            body="y",
            data={"type": "new_offer"},
            high_priority=True,
            data_only=True,
        )
    )["message"]

    assert "notification" not in body
    assert body["data"] == {"type": "new_offer"}
    assert body["android"] == {"priority": "high"}
    assert body["apns"]["payload"] == {"aps": {"content-available": 1}}


async def test_fake_adapter_records_and_reports_unregistered_tokens() -> None:
    fake = FakePushAdapter(unregistered={"dead"})

    assert await fake.send(MESSAGE) == PushOutcome.SENT
    assert await fake.send(PushMessage(token="dead", title="", body="", data={})) == (
        PushOutcome.UNREGISTERED
    )
    assert fake.sent == [MESSAGE]


async def test_builds_the_adapter_the_settings_name(
    settings: Settings, service_account: dict[str, Any]
) -> None:
    assert isinstance(build_push_adapter(settings), FakePushAdapter)
    fcm_settings = settings.model_copy(
        update={
            "push_provider": "fcm",
            "fcm_service_account_json": SecretStr(json.dumps(service_account)),
        }
    )
    fcm = build_push_adapter(fcm_settings)
    assert isinstance(fcm, FcmPushAdapter)
    await close_push_adapter(fcm)


def test_android_alarm_body_is_data_only_on_android_and_an_alert_on_ios() -> None:
    body = fcm_message_body(
        PushMessage(
            token="t",
            title="New order",
            body="Order AD-1 is waiting",
            data={"type": "new_order", "order_id": "o-1"},
            high_priority=True,
            android_alarm=True,
        )
    )["message"]

    assert "notification" not in body
    assert body["data"] == {"type": "new_order", "order_id": "o-1"}
    assert body["android"] == {"priority": "high"}
    assert body["apns"]["headers"] == {"apns-push-type": "alert", "apns-priority": "10"}
    assert body["apns"]["payload"]["aps"] == {
        "alert": {"title": "New order", "body": "Order AD-1 is waiting"},
        "sound": "default",
    }


def test_android_alarm_is_always_high_priority_on_android() -> None:
    body = fcm_message_body(
        PushMessage(token="t", title="x", body="y", data={}, android_alarm=True)
    )["message"]

    assert body["android"] == {"priority": "high"}
