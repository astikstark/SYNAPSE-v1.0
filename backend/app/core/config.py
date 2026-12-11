from __future__ import annotations

import os
import secrets
from functools import lru_cache
from pathlib import Path
from typing import Literal

from cryptography.fernet import Fernet
from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT_DIR = Path(__file__).resolve().parents[3]
IS_VERCEL = bool(os.getenv("VERCEL") or os.getenv("VERCEL_URL"))
DEFAULT_SQLITE_PATH = "/tmp/synapse_vercel.db" if IS_VERCEL else (ROOT_DIR / "synapse_local.db").as_posix()
DEFAULT_CHROMA_DIR = "/tmp/.synapse_chroma" if IS_VERCEL else str(ROOT_DIR / ".synapse_chroma")


class Settings(BaseSettings):
    """Application settings loaded from environment variables and .env."""

    model_config = SettingsConfigDict(
        env_file=str(ROOT_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # Core platform
    synapse_env: Literal["development", "production", "test"] = "development"
    synapse_operating_mode: Literal["CLOUD", "LOCAL", "HYBRID"] = "HYBRID"
    synapse_workspace_name: str = "SYNAPSE-CORE"
    api_host: str = "0.0.0.0"
    api_port: int = 8000
    frontend_url: str = "http://localhost:5173"
    allowed_origins: str = "http://localhost:5173,http://localhost:3000,http://127.0.0.1:5173"

    # Security & Auth
    jwt_secret_key: str = ""
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 1440
    fernet_encryption_key: str = ""
    local_agent_token: str = ""

    # Operator bootstrap
    bootstrap_admin_username: str = "operator"
    bootstrap_admin_email: str = "operator@synapse.local"
    bootstrap_admin_password: str = "synapse-operator-dev"

    # Database
    database_url: str = f"sqlite+aiosqlite:///{DEFAULT_SQLITE_PATH}"
    sync_database_url: str = f"sqlite:///{DEFAULT_SQLITE_PATH}"

    # Redis & Celery
    redis_url: str = "redis://localhost:6379/0"
    celery_broker_url: str = "redis://localhost:6379/1"
    celery_result_backend: str = "redis://localhost:6379/2"

    # ChromaDB
    chroma_host: str = "localhost"
    chroma_port: int = 8001
    chroma_collection: str = "synapse_semantic_memory"
    chroma_persist_dir: str = DEFAULT_CHROMA_DIR

    # AI Providers
    gemini_api_key: str = ""
    gemini_default_model: str = "gemini-2.5-flash"
    openai_api_key: str = ""
    openai_default_model: str = "gpt-4o-mini"
    anthropic_api_key: str = ""
    anthropic_default_model: str = "claude-3-5-sonnet-latest"
    ollama_base_url: str = "http://localhost:11434"
    ollama_default_model: str = "qwen2.5:3b"

    # Local Agent
    local_agent_host: str = "127.0.0.1"
    local_agent_port: int = 8765
    local_agent_url: str = "http://127.0.0.1:8765"
    synapse_backend_url: str = "http://127.0.0.1:8000"
    watchdog_paths: str = ""

    # OAuth Integrations
    google_client_id: str = ""
    google_client_secret: str = ""
    google_redirect_uri: str = "http://localhost:8000/api/integrations/google/callback"
    github_client_id: str = ""
    github_client_secret: str = ""
    notion_client_id: str = ""
    notion_client_secret: str = ""
    slack_client_id: str = ""
    slack_client_secret: str = ""
    discord_client_id: str = ""
    discord_client_secret: str = ""
    spotify_client_id: str = ""
    spotify_client_secret: str = ""
    microsoft_client_id: str = ""
    microsoft_client_secret: str = ""
    microsoft_tenant_id: str = "common"

    # Runtime flags
    app_version: str = "1.0.0"
    hud_auto_auth: bool = True
    excluded_memory_paths: list[str] = Field(default_factory=lambda: [".ssh", ".gnupg", "AppData\\Local\\Microsoft\\Credentials"])

    @model_validator(mode="after")
    def validate_secrets(self) -> "Settings":
        placeholders = {
            "",
            "replace-with-strong-random-jwt-secret",
            "replace-with-32-byte-url-safe-base64-fernet-key",
            "replace-with-shared-local-agent-token",
        }
        if self.synapse_env == "production":
            if self.jwt_secret_key in placeholders:
                raise ValueError("JWT_SECRET_KEY must be set in production")
            if self.fernet_encryption_key in placeholders:
                raise ValueError("FERNET_ENCRYPTION_KEY must be set in production")
            if self.local_agent_token in placeholders:
                raise ValueError("LOCAL_AGENT_TOKEN must be set in production")
        else:
            if self.jwt_secret_key in placeholders:
                self.jwt_secret_key = os.environ.get("SYNAPSE_EPHEMERAL_JWT") or secrets.token_urlsafe(48)
                os.environ["SYNAPSE_EPHEMERAL_JWT"] = self.jwt_secret_key
            if self.fernet_encryption_key in placeholders:
                self.fernet_encryption_key = os.environ.get("SYNAPSE_EPHEMERAL_FERNET") or Fernet.generate_key().decode()
                os.environ["SYNAPSE_EPHEMERAL_FERNET"] = self.fernet_encryption_key
            if self.local_agent_token in placeholders:
                self.local_agent_token = os.environ.get("SYNAPSE_EPHEMERAL_AGENT_TOKEN") or secrets.token_urlsafe(32)
                os.environ["SYNAPSE_EPHEMERAL_AGENT_TOKEN"] = self.local_agent_token
        return self

    @property
    def cors_origins(self) -> list[str]:
        return [o.strip() for o in self.allowed_origins.split(",") if o.strip()]


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()


def reset_settings_cache() -> None:
    get_settings.cache_clear()
