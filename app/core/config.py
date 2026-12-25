"""Application settings, read from environment variables or the .env file."""

from functools import lru_cache
from typing import Literal, Self

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_name: str = "Home Service Booking System"
    database_url: str
    base_url: str = "http://127.0.0.1:8000"
    # Signs the login tokens. There is no default: a known key would let anyone log in.
    secret_key: SecretStr = Field(min_length=32)

    # "local" sends nothing and keeps emails readable at GET /admin/emails.
    email_delivery: Literal["local", "smtp"] = "local"
    email_worker_enabled: bool = True
    email_from: str = ""
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_security: Literal["starttls", "tls", "none"] = "starttls"
    smtp_username: str = ""
    smtp_password: SecretStr = SecretStr("")

    @model_validator(mode="after")
    def check_smtp(self) -> Self:
        """Stop at startup with a clear message instead of failing on the first email."""
        if self.email_delivery == "smtp" and not (self.smtp_host and self.email_from):
            raise ValueError("EMAIL_DELIVERY=smtp needs SMTP_HOST and EMAIL_FROM")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
