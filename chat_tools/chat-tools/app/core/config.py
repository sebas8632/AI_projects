from functools import lru_cache

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables or `.env`."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str
    openai_api_key: SecretStr
    llm_model: str
    fx_base_url: str = "https://open.er-api.com/v6"
    fx_timeout_seconds: float = 10.0
    max_tool_iterations: int = Field(5, ge=1, le=20)
    log_level: str = "INFO"


@lru_cache
def get_settings() -> Settings:
    """Build settings lazily so importing this module never requires a `.env`."""
    return Settings()
