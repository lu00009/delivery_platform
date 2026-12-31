"""Application settings, read only from environment variables.

Instantiating ``Settings`` fails with a ``ValidationError`` when a required
variable is missing or a production safety check fails, so the app refuses to
start without a valid configuration.
"""

import ipaddress
import sys
from functools import lru_cache
from typing import Annotated, Literal, NoReturn

from pydantic import Field, SecretStr, ValidationError, field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

Environment = Literal["dev", "staging", "prod"]
# console: log messages (dev only). gateway: the Ethiopian SMS provider (placeholder).
SmsProvider = Literal["console", "gateway"]
# s3: S3 or an S3-compatible service (MinIO in dev). cloudinary: Cloudinary, with
# uploads relayed through this API (app/core/cloudinary.py).
StorageProvider = Literal["s3", "cloudinary"]
# google: verify ID tokens against Google's keys. fake: accept dev tokens (dev only).
GoogleAuthProvider = Literal["google", "fake"]
# chapa: Chapa hosted checkout. fake: a local page with Success/Fail buttons (dev only).
PaymentProviderSetting = Literal["chapa", "fake"]
# manual: finance sends payouts outside the app and records the reference.
# chapa: sent from our Chapa balance.
PayoutProviderSetting = Literal["manual", "chapa"]
# fcm: Firebase Cloud Messaging HTTP v1. fake: log and record pushes (dev only).
PushProviderSetting = Literal["fcm", "fake"]
# Place search besides our own landmarks (app/core/geocoder.py). none: no external search.
GeocoderProviderSetting = Literal["photon", "maptiler", "google", "none"]

MIN_PROD_JWT_SECRET_LENGTH = 32


def is_chapa_test_key(key: str) -> bool:
    """Chapa's test keys look like ``CHAPA_TEST_...``, live ones like ``CHAPA_LIVE_...``."""
    return key.upper().startswith("CHAPA_TEST_")


class Settings(BaseSettings):
    # hide_input_in_errors: a startup error must not print secret values.
    model_config = SettingsConfigDict(
        case_sensitive=False, extra="ignore", hide_input_in_errors=True
    )

    env: Environment
    debug: bool = False
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"

    # URLs carry credentials, so they are kept out of repr() and logs.
    database_url: str = Field(repr=False)
    redis_url: str = Field(repr=False)
    celery_broker_url: str = Field(repr=False)
    celery_result_backend: str = Field(repr=False)

    jwt_access_secret: SecretStr
    jwt_refresh_secret: SecretStr
    # HMAC key for the OTP hashes kept in Redis. Without it, a Redis dump would
    # let anyone brute-force the 10^6 possible codes offline.
    otp_hash_secret: SecretStr

    # A refresh token rotated less than this many seconds ago may be presented
    # again (two requests at once, a retried request) and gets the same new pair,
    # if that pair is still unused. Later reuse revokes the whole session family.
    # 0 disables the grace window.
    refresh_reuse_grace_seconds: int = Field(default=20, ge=0, le=300)

    sms_provider: SmsProvider = "console"
    # Testing aid: the OTP request response carries the code (``test_code``) so
    # the apps can show it on screen. Anyone can then sign in as any phone, so
    # the API refuses to start with it when ENV=prod.
    otp_show_code: bool = False

    google_auth_provider: GoogleAuthProvider = "fake"
    # OAuth client IDs (Android, iOS, web) a Google ID token may be issued to.
    # Comma-separated in the environment. Required when GOOGLE_AUTH_PROVIDER=google.
    google_client_ids: Annotated[list[str], NoDecode] = []

    payment_provider: PaymentProviderSetting = "fake"
    # Where customers' browsers reach this API; the fake checkout page lives here.
    public_api_base_url: str = "http://localhost:8000"
    # The recipient's parcel tracking link is "<this>/<token>" (customer-web's page).
    parcel_tracking_url_base: str = "http://localhost:3000/track"
    # The website page the provider opens after a payment made on the website (it then
    # polls GET /payments/{id}/status). None: customers stay on the provider's receipt,
    # as they always do when paying in the app.
    payment_return_url: str | None = None
    chapa_base_url: str = "https://api.chapa.global/v2"
    chapa_secret_key: SecretStr | None = None
    # The "secret hash" set in Chapa's dashboard > Webhooks; signs their webhooks.
    chapa_webhook_secret: SecretStr | None = None

    payout_provider: PayoutProviderSetting = "manual"
    # Earnings can be withdrawn this many days after the delivery: the payment
    # provider settles to the platform's bank one to two business days later.
    settlement_hold_days: int = Field(default=2, ge=0, le=30)

    push_provider: PushProviderSetting = "fake"
    # The Firebase service account key file's JSON, on one line. Required for fcm;
    # its project_id names the Firebase project.
    fcm_service_account_json: SecretStr | None = None

    geocoder_provider: GeocoderProviderSetting = "none"
    # The public Photon server is for light use; point this at your own in production.
    photon_base_url: str = "https://photon.komoot.io"
    # Required for maptiler / google. Server-side keys: never put them in an app.
    maptiler_api_key: SecretStr | None = None
    google_geocoding_api_key: SecretStr | None = None

    storage_provider: StorageProvider = "s3"
    # Required when STORAGE_PROVIDER=cloudinary:
    # cloudinary://<api_key>:<api_secret>@<cloud_name>[/<folder>].
    cloudinary_url: SecretStr | None = None

    # Required when STORAGE_PROVIDER=s3 (the default).
    s3_endpoint_url: str | None = None
    # Endpoint used in URLs handed to clients (presigned and public). Defaults to
    # S3_ENDPOINT_URL; set it when that host is not reachable from outside Docker.
    s3_public_endpoint_url: str | None = None
    s3_region: str | None = None
    s3_access_key_id: str | None = Field(default=None, repr=False)
    s3_secret_access_key: SecretStr | None = None
    s3_public_bucket: str | None = None
    s3_private_bucket: str | None = None

    sentry_dsn: SecretStr | None = None

    # Catalog rule 13 (restricted products): products that require a
    # prescription stay out of every public listing until this is enabled.
    public_prescription_products_enabled: bool = False

    # Comma-separated in the environment, e.g. "https://a.example,https://b.example".
    cors_origins: Annotated[list[str], NoDecode] = []

    # Reverse proxies whose X-Forwarded-For / X-Forwarded-Proto uvicorn trusts
    # (its forwarded_allow_ips; see app/server.py). IPs or CIDR networks,
    # comma-separated. Requests from any other peer keep their socket address.
    # '*' is rejected: anyone could then forge their IP past the rate limits.
    trusted_proxy_ips: Annotated[list[str], NoDecode] = ["127.0.0.1"]

    @field_validator(
        "sentry_dsn",
        "s3_endpoint_url",
        "s3_public_endpoint_url",
        "payment_return_url",
        "chapa_secret_key",
        "chapa_webhook_secret",
        "fcm_service_account_json",
        "cloudinary_url",
        "maptiler_api_key",
        "google_geocoding_api_key",
        mode="before",
    )
    @classmethod
    def _empty_string_is_none(cls, value: object) -> object:
        if isinstance(value, str) and not value.strip():
            return None
        return value

    @field_validator("cors_origins", "google_client_ids", "trusted_proxy_ips", mode="before")
    @classmethod
    def _split_comma_separated(cls, value: object) -> object:
        if isinstance(value, str):
            return [origin.strip() for origin in value.split(",") if origin.strip()]
        return value

    @field_validator("cors_origins")
    @classmethod
    def _reject_wildcard_origin(cls, value: list[str]) -> list[str]:
        # Credentials (auth cookies) are allowed cross-origin, so a wildcard
        # would let any site make authenticated requests.
        if "*" in value:
            raise ValueError("CORS_ORIGINS must list explicit origins, not '*'")
        return value

    @field_validator("trusted_proxy_ips")
    @classmethod
    def _check_trusted_proxy_ips(cls, value: list[str]) -> list[str]:
        if "*" in value:
            raise ValueError("TRUSTED_PROXY_IPS must list explicit proxy addresses, not '*'")
        for entry in value:
            try:
                ipaddress.ip_network(entry, strict=False)
            except ValueError:
                raise ValueError(
                    f"TRUSTED_PROXY_IPS entry {entry!r} is not an IP address or network"
                ) from None
        return value

    @model_validator(mode="after")
    def _check_google_auth(self) -> "Settings":
        if self.google_auth_provider == "google" and not self.google_client_ids:
            raise ValueError("GOOGLE_CLIENT_IDS is required when GOOGLE_AUTH_PROVIDER=google")
        # The fake verifier signs anyone in as any Google account.
        if self.google_auth_provider == "fake" and self.env != "dev":
            raise ValueError("GOOGLE_AUTH_PROVIDER must be 'google' unless ENV=dev")
        return self

    @model_validator(mode="after")
    def _check_payments(self) -> "Settings":
        if self.payment_provider == "chapa":
            missing = [
                name.upper()
                for name in (
                    "chapa_secret_key",
                    "chapa_webhook_secret",
                )
                if getattr(self, name) is None
            ]
            if missing:
                raise ValueError(f"PAYMENT_PROVIDER=chapa requires {', '.join(missing)}")
        if self.payout_provider == "chapa" and (
            self.chapa_secret_key is None or self.chapa_webhook_secret is None
        ):
            raise ValueError(
                "PAYOUT_PROVIDER=chapa requires CHAPA_SECRET_KEY and CHAPA_WEBHOOK_SECRET"
            )
        # The fake provider lets anyone mark a payment as paid: never in production.
        if self.payment_provider == "fake" and self.env == "prod":
            raise ValueError("PAYMENT_PROVIDER must not be 'fake' when ENV=prod")
        if self.chapa_secret_key is not None:
            test_key = is_chapa_test_key(self.chapa_secret_key.get_secret_value())
            if test_key and self.env == "prod":
                raise ValueError("CHAPA_SECRET_KEY must be a live key when ENV=prod")
            if not test_key and self.env == "staging":
                raise ValueError("CHAPA_SECRET_KEY must be a test key when ENV=staging")
        return self

    @model_validator(mode="after")
    def _check_push(self) -> "Settings":
        if self.push_provider == "fcm":
            if self.fcm_service_account_json is None:
                raise ValueError("FCM_SERVICE_ACCOUNT_JSON is required when PUSH_PROVIDER=fcm")
            # Imported here: app.core.push imports this module.
            from app.core.push import parse_service_account

            parse_service_account(self.fcm_service_account_json.get_secret_value())
        # The fake adapter never reaches a phone: fine for testing, never in production.
        if self.push_provider == "fake" and self.env == "prod":
            raise ValueError("PUSH_PROVIDER must not be 'fake' when ENV=prod")
        return self

    @model_validator(mode="after")
    def _check_geocoder(self) -> "Settings":
        if self.geocoder_provider == "maptiler" and self.maptiler_api_key is None:
            raise ValueError("MAPTILER_API_KEY is required when GEOCODER_PROVIDER=maptiler")
        if self.geocoder_provider == "google" and self.google_geocoding_api_key is None:
            raise ValueError("GOOGLE_GEOCODING_API_KEY is required when GEOCODER_PROVIDER=google")
        return self

    @model_validator(mode="after")
    def _check_storage(self) -> "Settings":
        if self.storage_provider == "cloudinary":
            if self.cloudinary_url is None:
                raise ValueError("CLOUDINARY_URL is required when STORAGE_PROVIDER=cloudinary")
            # Imported here: app.core.cloudinary -> app.core.storage -> this module.
            from app.core.cloudinary import parse_cloudinary_url

            parse_cloudinary_url(self.cloudinary_url.get_secret_value())
            return self
        missing = [
            name.upper()
            for name in (
                "s3_region",
                "s3_access_key_id",
                "s3_secret_access_key",
                "s3_public_bucket",
                "s3_private_bucket",
            )
            if not _filled(getattr(self, name))
        ]
        if missing:
            raise ValueError(f"STORAGE_PROVIDER=s3 requires {', '.join(missing)}")
        return self

    @model_validator(mode="after")
    def _check_production_safety(self) -> "Settings":
        if self.env != "prod":
            return self
        if self.debug:
            raise ValueError("DEBUG must be false when ENV=prod")
        for name in ("jwt_access_secret", "jwt_refresh_secret", "otp_hash_secret"):
            secret: SecretStr = getattr(self, name)
            if len(secret.get_secret_value()) < MIN_PROD_JWT_SECRET_LENGTH:
                raise ValueError(
                    f"{name.upper()} must be at least {MIN_PROD_JWT_SECRET_LENGTH} "
                    "characters when ENV=prod"
                )
        # The console adapter logs the message text, which holds the OTP code.
        if self.sms_provider == "console":
            raise ValueError("SMS_PROVIDER must not be 'console' when ENV=prod")
        if self.otp_show_code:
            raise ValueError("OTP_SHOW_CODE must be false when ENV=prod")
        return self


def _filled(value: object) -> bool:
    if isinstance(value, SecretStr):
        return bool(value.get_secret_value().strip())
    return bool(value.strip()) if isinstance(value, str) else value is not None


@lru_cache
def get_settings() -> Settings:
    return Settings()


def describe_settings_error(exc: ValidationError) -> str:
    """A startup message for ``exc`` that names every missing or invalid variable.

    Missing variables are listed by their environment name (``OTP_HASH_SECRET``),
    so the operator knows exactly what to add. Values are never included.
    """
    missing: list[str] = []
    invalid: list[str] = []
    for error in exc.errors(include_input=False, include_url=False):
        name = ".".join(str(part) for part in error["loc"]).upper()
        if error["type"] == "missing":
            missing.append(name)
        else:
            invalid.append(f"{name}: {error['msg']}" if name else error["msg"])
    lines = ["Invalid configuration; refusing to start."]
    if missing:
        lines.append(f"Missing required environment variable(s): {', '.join(missing)}")
    lines += [f"Invalid: {item}" for item in invalid]
    return "\n".join(lines)


def _exit_with(message: str) -> NoReturn:
    print(message, file=sys.stderr)
    raise SystemExit(1)


def load_settings_or_exit(component: str) -> Settings:
    """``get_settings()``, or print which variables are wrong and exit with status 1.

    Used by processes that start without the API's error handling (the Celery
    worker and beat), so they validate the same ``Settings`` and stop with a
    readable message instead of a traceback.
    """
    try:
        return get_settings()
    except ValidationError as exc:
        _exit_with(f"[{component}] {describe_settings_error(exc)}")
