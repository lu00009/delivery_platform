import json
from typing import Any
from unittest.mock import MagicMock

import pytest
from pydantic import ValidationError

from app.core.config import (
    Settings,
    describe_settings_error,
    get_settings,
    load_settings_or_exit,
)
from app.core.sentry import init_sentry

LONG_SECRET = "s" * 32
# Only parsed as JSON here; the FCM adapter tests use a real key.
SERVICE_ACCOUNT_JSON = json.dumps(
    {
        "type": "service_account",
        "project_id": "adama-delivery",
        "client_email": "push@adama-delivery.iam.gserviceaccount.com",
        "private_key": "-----BEGIN PRIVATE KEY-----\nsecret-key-material\n-----END ...",
    }
)


LIVE_CHAPA_KEY = "CHAPA_LIVE_PRIV_key"


def make_settings(**overrides: Any) -> Settings:
    """Build settings from explicit values only, ignoring the environment."""
    values: dict[str, Any] = {
        "env": "dev",
        "database_url": "postgresql+asyncpg://u:p@db:5432/x",
        "redis_url": "redis://redis:6379/0",
        "celery_broker_url": "redis://redis:6379/1",
        "celery_result_backend": "redis://redis:6379/2",
        "jwt_access_secret": LONG_SECRET,
        "jwt_refresh_secret": LONG_SECRET,
        "otp_hash_secret": LONG_SECRET,
        "sms_provider": "gateway",
        "google_auth_provider": "google",
        "google_client_ids": "android.apps.googleusercontent.com",
        "s3_region": "us-east-1",
        "s3_access_key_id": "key",
        "s3_secret_access_key": "secret",
        "s3_public_bucket": "public",
        "s3_private_bucket": "private",
        "payment_provider": "chapa",
        "chapa_secret_key": "CHAPA_TEST_PRIV_key",
        "chapa_webhook_secret": "webhook-secret",
        "payment_return_url": "https://app.example/payments/return",
        "push_provider": "fcm",
        "fcm_service_account_json": SERVICE_ACCOUNT_JSON,
    }
    if overrides.get("env") == "prod":
        values["chapa_secret_key"] = LIVE_CHAPA_KEY  # a test key is refused there
    return Settings.model_validate(values | overrides)


def test_prod_accepts_long_secrets_without_debug() -> None:
    settings = make_settings(env="prod")

    assert settings.env == "prod"
    assert settings.debug is False


@pytest.mark.parametrize("field", ["jwt_access_secret", "jwt_refresh_secret", "otp_hash_secret"])
def test_prod_refuses_short_secret(field: str) -> None:
    with pytest.raises(ValidationError, match=f"{field.upper()} must be at least 32"):
        make_settings(env="prod", **{field: "s" * 31})


def test_validation_errors_do_not_echo_secrets() -> None:
    with pytest.raises(ValidationError) as excinfo:
        make_settings(env="prod", jwt_access_secret="tiny-but-secret")

    assert "tiny-but-secret" not in str(excinfo.value)


def test_prod_refuses_debug() -> None:
    with pytest.raises(ValidationError, match="DEBUG must be false"):
        make_settings(env="prod", debug=True)


@pytest.mark.parametrize("env", ["dev", "staging"])
def test_non_prod_allows_short_secret_and_debug(env: str) -> None:
    settings = make_settings(env=env, debug=True, jwt_access_secret="short")

    assert settings.debug is True


def test_otp_hash_secret_is_required(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("OTP_HASH_SECRET", raising=False)
    values = make_settings().model_dump()
    del values["otp_hash_secret"]

    with pytest.raises(ValidationError, match="otp_hash_secret"):
        Settings.model_validate(values)


def test_sms_provider_defaults_to_console(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("SMS_PROVIDER", raising=False)
    values = make_settings().model_dump()
    del values["sms_provider"]

    assert Settings.model_validate(values).sms_provider == "console"


def test_prod_refuses_console_sms() -> None:
    with pytest.raises(ValidationError, match="SMS_PROVIDER must not be 'console'"):
        make_settings(env="prod", sms_provider="console")


@pytest.mark.parametrize("env", ["dev", "staging"])
def test_non_prod_allows_console_sms(env: str) -> None:
    assert make_settings(env=env, sms_provider="console").sms_provider == "console"


def test_prod_refuses_otp_show_code() -> None:
    with pytest.raises(ValidationError, match="OTP_SHOW_CODE must be false"):
        make_settings(env="prod", otp_show_code=True)


@pytest.mark.parametrize("env", ["dev", "staging"])
def test_non_prod_allows_otp_show_code(env: str) -> None:
    assert make_settings(env=env, otp_show_code=True).otp_show_code is True


def test_otp_show_code_is_off_by_default() -> None:
    assert make_settings().otp_show_code is False


def test_cloudinary_storage_needs_only_cloudinary_url() -> None:
    settings = make_settings(
        storage_provider="cloudinary",
        cloudinary_url="cloudinary://key:secret@cloud",
        s3_region="",
        s3_access_key_id="",
        s3_secret_access_key="",
        s3_public_bucket="",
        s3_private_bucket="",
    )

    assert settings.storage_provider == "cloudinary"


@pytest.mark.parametrize("url", ["", "https://key:secret@cloud"])
def test_cloudinary_storage_requires_a_valid_cloudinary_url(url: str) -> None:
    with pytest.raises(ValidationError, match="CLOUDINARY_URL"):
        make_settings(storage_provider="cloudinary", cloudinary_url=url)


@pytest.mark.parametrize("name", ["s3_private_bucket", "s3_secret_access_key", "s3_region"])
def test_s3_storage_requires_its_settings(name: str) -> None:
    with pytest.raises(ValidationError, match=name.upper()):
        make_settings(**{name: " "})


def test_rejects_unknown_env() -> None:
    with pytest.raises(ValidationError):
        make_settings(env="production")


def test_cors_origins_are_comma_separated() -> None:
    settings = make_settings(cors_origins=" https://a.example , https://b.example ,")

    assert settings.cors_origins == ["https://a.example", "https://b.example"]


def test_cors_origins_reject_wildcard() -> None:
    with pytest.raises(ValidationError, match="not '\\*'"):
        make_settings(cors_origins="*")


def test_secrets_are_hidden_in_repr() -> None:
    text = repr(make_settings(jwt_access_secret="visible-jwt-secret-value-123456789"))

    assert "visible-jwt-secret-value" not in text
    assert "u:p@db" not in text


def test_empty_sentry_dsn_means_disabled(monkeypatch: pytest.MonkeyPatch) -> None:
    sentry_init = MagicMock()
    monkeypatch.setattr("app.core.sentry.sentry_sdk.init", sentry_init)

    assert init_sentry(make_settings(sentry_dsn="")) is False
    sentry_init.assert_not_called()


def test_sentry_initialised_when_dsn_set(monkeypatch: pytest.MonkeyPatch) -> None:
    sentry_init = MagicMock()
    monkeypatch.setattr("app.core.sentry.sentry_sdk.init", sentry_init)

    assert init_sentry(make_settings(env="staging", sentry_dsn="https://k@sentry.example/1"))

    sentry_init.assert_called_once()
    kwargs = sentry_init.call_args.kwargs
    assert kwargs["dsn"] == "https://k@sentry.example/1"
    assert kwargs["environment"] == "staging"
    assert kwargs["data_collection"] == {
        "user_info": False,
        "http_bodies": [],
        "stack_frame_variables": False,
    }


def test_google_client_ids_are_comma_separated() -> None:
    settings = make_settings(google_client_ids=" a.apps , b.apps,,c.apps ")

    assert settings.google_client_ids == ["a.apps", "b.apps", "c.apps"]


def test_google_provider_requires_client_ids() -> None:
    with pytest.raises(ValidationError, match="GOOGLE_CLIENT_IDS is required"):
        make_settings(google_client_ids="")


@pytest.mark.parametrize("env", ["staging", "prod"])
def test_fake_google_provider_refused_outside_dev(env: str) -> None:
    with pytest.raises(ValidationError, match="GOOGLE_AUTH_PROVIDER must be 'google'"):
        make_settings(env=env, google_auth_provider="fake")


def test_fake_google_provider_allowed_in_dev() -> None:
    settings = make_settings(google_auth_provider="fake", google_client_ids="")

    assert settings.google_auth_provider == "fake"


@pytest.mark.parametrize(
    "missing",
    ["chapa_secret_key", "chapa_webhook_secret"],
)
def test_chapa_provider_requires_its_settings(missing: str) -> None:
    with pytest.raises(ValidationError, match=missing.upper()):
        make_settings(**{missing: ""})


def test_payment_return_url_is_optional() -> None:
    assert make_settings(payment_return_url="").payment_return_url is None


@pytest.mark.parametrize("missing", ["chapa_secret_key", "chapa_webhook_secret"])
def test_chapa_payouts_require_their_settings(missing: str) -> None:
    changes = {"payout_provider": "chapa", "payment_provider": "fake"}
    assert make_settings(**changes).payout_provider == "chapa"
    with pytest.raises(ValidationError, match=missing.upper()):
        make_settings(**changes, **{missing: ""})


def test_fake_payment_provider_refused_in_prod() -> None:
    with pytest.raises(ValidationError, match="PAYMENT_PROVIDER must not be 'fake'"):
        make_settings(env="prod", payment_provider="fake")


@pytest.mark.parametrize("env", ["dev", "staging"])
def test_fake_payment_provider_allowed_outside_prod_without_chapa_settings(env: str) -> None:
    settings = make_settings(
        env=env,
        payment_provider="fake",
        chapa_secret_key="",
        chapa_webhook_secret="",
        payment_return_url="",
    )

    assert settings.payment_provider == "fake"
    assert settings.chapa_secret_key is None


def test_fcm_provider_requires_a_service_account() -> None:
    with pytest.raises(ValidationError, match="FCM_SERVICE_ACCOUNT_JSON is required"):
        make_settings(fcm_service_account_json="")


def test_fcm_service_account_must_be_json() -> None:
    with pytest.raises(ValidationError, match="not valid JSON") as excinfo:
        make_settings(fcm_service_account_json="{not json secret-key-material")

    assert "secret-key-material" not in str(excinfo.value)


@pytest.mark.parametrize("missing", ["project_id", "client_email", "private_key"])
def test_fcm_service_account_needs_its_keys(missing: str) -> None:
    account = json.loads(SERVICE_ACCOUNT_JSON)
    del account[missing]

    with pytest.raises(ValidationError, match=f"lacks {missing}") as excinfo:
        make_settings(fcm_service_account_json=json.dumps(account))

    assert "secret-key-material" not in str(excinfo.value)


def test_fake_push_provider_refused_in_prod() -> None:
    with pytest.raises(ValidationError, match="PUSH_PROVIDER must not be 'fake'"):
        make_settings(env="prod", push_provider="fake")


@pytest.mark.parametrize("env", ["dev", "staging"])
def test_fake_push_provider_allowed_outside_prod_without_a_service_account(env: str) -> None:
    settings = make_settings(env=env, push_provider="fake", fcm_service_account_json="")

    assert settings.push_provider == "fake"
    assert settings.fcm_service_account_json is None


@pytest.mark.parametrize(
    ("provider", "name"),
    [("maptiler", "maptiler_api_key"), ("google", "google_geocoding_api_key")],
)
def test_geocoder_provider_requires_its_key(provider: str, name: str) -> None:
    with pytest.raises(ValidationError, match=name.upper()):
        make_settings(geocoder_provider=provider, **{name: ""})

    assert make_settings(geocoder_provider=provider, **{name: "key"}).geocoder_provider == provider


def test_geocoder_is_off_by_default(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("GEOCODER_PROVIDER", raising=False)

    assert make_settings().geocoder_provider == "none"


def test_startup_error_names_each_missing_variable(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("OTP_HASH_SECRET", raising=False)
    monkeypatch.delenv("JWT_REFRESH_SECRET", raising=False)
    with pytest.raises(ValidationError) as excinfo:
        Settings()

    message = describe_settings_error(excinfo.value)

    assert "Missing required environment variable(s): JWT_REFRESH_SECRET, OTP_HASH_SECRET" in (
        message
    )


def test_startup_error_reports_invalid_values_without_echoing_them() -> None:
    with pytest.raises(ValidationError) as excinfo:
        make_settings(env="prod", jwt_access_secret="tiny-but-secret")

    message = describe_settings_error(excinfo.value)

    assert "JWT_ACCESS_SECRET must be at least 32" in message
    assert "tiny-but-secret" not in message


def test_load_settings_or_exit_prints_missing_variable_and_exits(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.delenv("OTP_HASH_SECRET", raising=False)
    get_settings.cache_clear()
    try:
        with pytest.raises(SystemExit) as excinfo:
            load_settings_or_exit("worker")
    finally:
        get_settings.cache_clear()

    assert excinfo.value.code == 1
    err = capsys.readouterr().err
    assert "[worker]" in err
    assert "Missing required environment variable(s): OTP_HASH_SECRET" in err


def test_load_settings_or_exit_returns_settings_when_valid() -> None:
    get_settings.cache_clear()
    try:
        assert load_settings_or_exit("worker").env in ("dev", "staging", "prod")
    finally:
        get_settings.cache_clear()


def test_prod_refuses_a_chapa_test_key() -> None:
    with pytest.raises(ValidationError, match="CHAPA_SECRET_KEY must be a live key"):
        make_settings(env="prod", chapa_secret_key="CHAPA_TEST_PRIV_key")


@pytest.mark.parametrize("provider", ["chapa", "fake"])
def test_staging_refuses_a_chapa_live_key(provider: str) -> None:
    with pytest.raises(ValidationError, match="CHAPA_SECRET_KEY must be a test key"):
        make_settings(env="staging", payment_provider=provider, chapa_secret_key=LIVE_CHAPA_KEY)
    assert make_settings(env="staging").chapa_secret_key is not None
