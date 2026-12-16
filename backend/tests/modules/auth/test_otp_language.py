"""FX12: the OTP SMS in the recipient's language, code first, in one SMS segment."""

from collections.abc import Callable

import pytest
from httpx import AsyncClient

from app.core.sms import InMemorySmsAdapter
from app.modules.auth import otp_sms
from app.modules.users.models import Language, User
from tests.factories import UserFactory
from tests.modules.auth.helpers import ME_PHONE_OTP_REQUEST_URL, OTP_REQUEST_URL

PHONE = "+251911000222"
LOCAL_PHONE = "0911000222"
# A word each language's text has, and the others' do not.
MARKER = {Language.EN: "verification", Language.AM: "ኮድ", Language.OM: "koodii"}


async def request(client: AsyncClient, accept_language: str | None = None) -> None:
    headers = {"Accept-Language": accept_language} if accept_language else {}
    response = await client.post(
        OTP_REQUEST_URL, json={"phone": LOCAL_PHONE, "purpose": "login"}, headers=headers
    )
    assert response.status_code == 200, response.text


def language_of(sms: InMemorySmsAdapter) -> Language:
    text = sms.outbox[-1].text
    (language,) = [lang for lang, word in MARKER.items() if word in text]
    return language


@pytest.mark.parametrize(
    ("preferred", "header"),
    [(Language.AM, "en"), (Language.OM, None), (Language.EN, "am")],
)
async def test_registered_user_gets_their_preferred_language(
    client: AsyncClient,
    sms: InMemorySmsAdapter,
    user_factory: UserFactory,
    preferred: Language,
    header: str | None,
) -> None:
    await user_factory(phone=PHONE, preferred_language=preferred)

    await request(client, header)

    assert language_of(sms) == preferred


@pytest.mark.parametrize(
    ("header", "expected"),
    [
        ("am", Language.AM),
        ("om-ET", Language.OM),
        ("fr-FR, om;q=0.5, am;q=0.9", Language.AM),
        ("am;q=0, en;q=0.1", Language.EN),
        ("fr, de", Language.EN),
        (None, Language.EN),
    ],
)
async def test_unregistered_phone_uses_accept_language_else_english(
    client: AsyncClient, sms: InMemorySmsAdapter, header: str | None, expected: Language
) -> None:
    await request(client, header)

    assert language_of(sms) == expected


async def test_phone_link_uses_the_callers_preferred_language(
    client: AsyncClient,
    sms: InMemorySmsAdapter,
    user_factory: UserFactory,
    auth_headers: Callable[[User], dict[str, str]],
) -> None:
    user = await user_factory(phone=None, email="g@example.com", preferred_language=Language.OM)

    response = await client.post(
        ME_PHONE_OTP_REQUEST_URL,
        json={"phone": LOCAL_PHONE},
        headers={**auth_headers(user), "Accept-Language": "am"},
    )

    assert response.status_code == 200, response.text
    assert language_of(sms) == Language.OM


async def test_response_is_identical_whether_or_not_the_phone_is_registered(
    client: AsyncClient, user_factory: UserFactory, sms: InMemorySmsAdapter
) -> None:
    unknown = await client.post(OTP_REQUEST_URL, json={"phone": "0911000333", "purpose": "login"})
    await user_factory(phone=PHONE, preferred_language=Language.AM)
    known = await client.post(OTP_REQUEST_URL, json={"phone": LOCAL_PHONE, "purpose": "login"})

    assert (known.status_code, known.json()) == (unknown.status_code, unknown.json())
    assert dict(known.headers).keys() == dict(unknown.headers).keys()


@pytest.mark.parametrize("language", list(Language))
def test_code_first_and_one_segment(language: Language) -> None:
    text = otp_sms.otp_text(language, code="123456", minutes=5)

    assert text.startswith("123456 ")
    if text.isascii():
        assert len(text) <= otp_sms.GSM7_SEGMENT
    else:
        assert len(text) <= otp_sms.UNICODE_SEGMENT


def test_amharic_is_unicode() -> None:
    assert not otp_sms.otp_text(Language.AM, code="123456", minutes=5).isascii()
