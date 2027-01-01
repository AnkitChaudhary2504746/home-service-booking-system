"""Settings of the WhatsApp assistant, read from environment variables or the .env file."""

from functools import lru_cache

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class AiSettings(BaseSettings):
    """What the AI needs. The test chat in the terminal needs nothing else."""

    # A wrong value is named in the error, but never shown: most of these are secret.
    model_config = SettingsConfigDict(env_file=".env", extra="ignore", hide_input_in_errors=True)

    # The address of the backend, which knows all services, prices and free times.
    base_url: str = "http://127.0.0.1:8000"
    gemini_api_key: SecretStr = Field(min_length=1)
    gemini_model: str = "gemini-3.5-flash-lite"


class Settings(AiSettings):
    # Lets us send messages.
    whatsapp_token: SecretStr = Field(min_length=1)
    # Meta's ID of our number, not the number itself.
    whatsapp_phone_number_id: str = Field(pattern=r"^\d+$")
    # Proves that a message really comes from Meta.
    whatsapp_app_secret: SecretStr = Field(min_length=1)
    # A word we make up. Meta repeats it once, when the webhook is connected.
    whatsapp_verify_token: SecretStr = Field(min_length=16)


@lru_cache
def get_settings() -> Settings:
    return Settings()
