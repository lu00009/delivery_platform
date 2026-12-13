"""Google ID tokens for tests, signed with a local RSA key.

The app's real ``GoogleIdTokenVerifier`` checks them (signature, exp, aud,
iss); only the download of Google's public keys is replaced by ``StaticCerts``.
"""

import time
from collections.abc import Mapping
from typing import Any

import jwt
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.hazmat.primitives.asymmetric.rsa import RSAPrivateKey

ANDROID_CLIENT_ID = "android-client.apps.googleusercontent.com"
IOS_CLIENT_ID = "ios-client.apps.googleusercontent.com"
WEB_CLIENT_ID = "web-client.apps.googleusercontent.com"
CLIENT_IDS = (ANDROID_CLIENT_ID, IOS_CLIENT_ID, WEB_CLIENT_ID)

KEY_ID = "test-key-1"
GOOGLE_SUB = "109876543210987654321"
GOOGLE_EMAIL = "abebe@example.com"
GOOGLE_NAME = "Abebe Bikila"


def _new_key() -> RSAPrivateKey:
    return rsa.generate_private_key(public_exponent=65537, key_size=2048)


SIGNING_KEY = _new_key()
OTHER_KEY = _new_key()  # not published: tokens signed with it must be rejected


def public_pem(key: RSAPrivateKey) -> str:
    return (
        key.public_key()
        .public_bytes(serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo)
        .decode()
    )


class StaticCerts:
    """Stands in for ``HttpGoogleCerts``; counts fetches."""

    def __init__(self, certs: Mapping[str, str]) -> None:
        self.certs = dict(certs)
        self.refreshes = 0

    async def get(self, *, refresh: bool = False) -> Mapping[str, str]:
        if refresh:
            self.refreshes += 1
        return self.certs


def google_token(
    *,
    sub: str = GOOGLE_SUB,
    aud: str = WEB_CLIENT_ID,
    iss: str = "https://accounts.google.com",
    expires_in: int = 3600,
    email: str | None = GOOGLE_EMAIL,
    email_verified: bool = True,
    name: str | None = GOOGLE_NAME,
    key: RSAPrivateKey = SIGNING_KEY,
    key_id: str = KEY_ID,
    **extra_claims: Any,
) -> str:
    now = int(time.time())
    claims: dict[str, Any] = {
        "iss": iss,
        "aud": aud,
        "azp": aud,
        "sub": sub,
        "iat": now - 10,
        "exp": now + expires_in,
        "email_verified": email_verified,
        **extra_claims,
    }
    if email is not None:
        claims["email"] = email
    if name is not None:
        claims["name"] = name
    return jwt.encode(claims, key, algorithm="RS256", headers={"kid": key_id})
