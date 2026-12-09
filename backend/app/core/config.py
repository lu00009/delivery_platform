"""Application settings, read only from environment variables.

Instantiating ``Settings`` fails with a ``ValidationError`` when a required
variable is missing, so the app refuses to start without its configuration.
"""

from functools import lru_cache
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(case_sensitive=False, extra="ignore")

    app_env: Literal["development", "test", "staging", "production"]
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"

    database_url: str
    redis_url: str
    celery_broker_url: str
    celery_result_backend: str

    s3_endpoint_url: str | None = None
    s3_region: str
    s3_access_key_id: str = Field(repr=False)
    s3_secret_access_key: str = Field(repr=False)
    s3_public_bucket: str
    s3_private_bucket: str


@lru_cache
def get_settings() -> Settings:
    return Settings()
