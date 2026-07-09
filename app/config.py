"""Application configuration loaded from environment variables / .env file."""

from functools import lru_cache
from typing import List

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Central application settings.

    Values are read from environment variables (or a .env file) and can be
    overridden per-deployment without touching code.
    """

    model_config = SettingsConfigDict(
        env_file=("multi_tool_agent/.env", ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # --- App metadata ---
    app_name: str = Field(default="CodePipelineAgentAPI", description="Application/ADK app name")
    api_title: str = Field(default="Code Pipeline Agent API")
    api_version: str = Field(default="1.0.0")
    environment: str = Field(default="production", description="deployment environment")
    debug: bool = Field(default=False)

    # --- Google / ADK ---
    google_api_key: str = Field(default="", alias="GOOGLE_API_KEY")

    # --- Server ---
    host: str = Field(default="0.0.0.0")
    port: int = Field(default=8000)

    # --- CORS ---
    cors_allow_origins: List[str] = Field(default_factory=lambda: ["*"])

    # --- Request handling ---
    request_timeout_seconds: float = Field(default=120.0)
    max_message_length: int = Field(default=8000)

    # --- Rate limiting ---
    rate_limit_per_minute: int = Field(default=30)


@lru_cache
def get_settings() -> Settings:
    """Returns a cached Settings instance."""
    return Settings()