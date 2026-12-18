"""CloudinaryStorage: URLs, signatures and relay tokens (no network calls)."""

import base64
import hashlib
import time

import pytest

from app.core.cloudinary import (
    CloudinaryCredentials,
    CloudinaryStorage,
    InvalidRelayToken,
    parse_cloudinary_url,
)

CREDENTIALS = CloudinaryCredentials(
    cloud_name="demo-cloud", api_key="1234567890", api_secret="test-api-secret", folder="staging"
)
API = "https://api.example.test"


def make_storage(credentials: CloudinaryCredentials = CREDENTIALS) -> CloudinaryStorage:
    return CloudinaryStorage(credentials, relay_base_url=f"{API}/")


def token_of(url: str) -> str:
    prefix = f"{API}/api/v1/uploads/relay/"
    assert url.startswith(prefix)
    return url.removeprefix(prefix)


def test_parse_cloudinary_url() -> None:
    assert parse_cloudinary_url("cloudinary://1234567890:test-api-secret@demo-cloud/staging/") == (
        CREDENTIALS
    )
    assert parse_cloudinary_url("cloudinary://k:s@cloud").folder == ""


@pytest.mark.parametrize(
    "url", ["", "https://k:s@cloud", "cloudinary://k@cloud", "cloudinary://:s@cloud"]
)
def test_parse_cloudinary_url_rejects_malformed(url: str) -> None:
    with pytest.raises(ValueError, match="CLOUDINARY_URL"):
        parse_cloudinary_url(url)


def test_public_url_is_the_raw_asset_under_the_folder() -> None:
    assert make_storage().public_url("products/a b.png") == (
        "https://res.cloudinary.com/demo-cloud/raw/upload/staging/products/a%20b.png"
    )


def test_presign_get_signs_private_files() -> None:
    url = make_storage().presign_get("private", "docs/licence.pdf", expires_in=300)

    digest = hashlib.sha1(b"staging/docs/licence.pdftest-api-secret").digest()  # noqa: S324
    signature = base64.urlsafe_b64encode(digest).decode()[:8]
    assert url == (
        "https://res.cloudinary.com/demo-cloud/raw/authenticated/"
        f"s--{signature}--/staging/docs/licence.pdf"
    )


def test_presign_get_of_a_public_file_is_its_public_url() -> None:
    storage = make_storage()
    assert storage.presign_get("public", "p.png", expires_in=60) == storage.public_url("p.png")


def test_relay_token_round_trip() -> None:
    storage = make_storage()
    url = storage.presign_put(
        "private", "docs/x.pdf", content_type="application/pdf", size=1000, expires_in=300
    )

    ticket = storage.read_relay_token(token_of(url))

    assert (ticket.bucket, ticket.key, ticket.content_type, ticket.size) == (
        "private",
        "docs/x.pdf",
        "application/pdf",
        1000,
    )
    assert time.time() + 290 < ticket.expires_at <= time.time() + 300


def test_relay_token_rejects_tampering() -> None:
    storage = make_storage()
    token = token_of(
        storage.presign_put("public", "p.png", content_type="image/png", size=10, expires_in=300)
    )
    other = token_of(
        storage.presign_put("public", "q.png", content_type="image/png", size=99, expires_in=300)
    )
    payload, signature = token.split(".")
    other_payload = other.split(".")[0]

    for bad in (f"{other_payload}.{signature}", f"{payload}.", payload, "", "a.b", f"{payload}.x"):
        with pytest.raises(InvalidRelayToken):
            storage.read_relay_token(bad)


def test_relay_token_from_another_account_is_rejected() -> None:
    other = make_storage(
        CloudinaryCredentials(cloud_name="demo-cloud", api_key="1234567890", api_secret="other")
    )
    token = token_of(
        other.presign_put("public", "p.png", content_type="image/png", size=10, expires_in=300)
    )

    with pytest.raises(InvalidRelayToken):
        make_storage().read_relay_token(token)


def test_relay_token_expires() -> None:
    storage = make_storage()
    token = token_of(
        storage.presign_put("public", "p.png", content_type="image/png", size=10, expires_in=-1)
    )

    with pytest.raises(InvalidRelayToken):
        storage.read_relay_token(token)
