from __future__ import annotations

from functools import lru_cache
from typing import Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Typed runtime settings loaded from environment / .env."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    app_name: str = "SentinelAI API"
    app_env: Literal["development", "staging", "production", "test"] = "development"
    api_prefix: str = "/api/v1"
    cors_origins: str = "http://localhost:3000"

    # Supabase
    supabase_url: str = ""
    supabase_anon_key: str = ""
    supabase_service_role_key: str = ""
    supabase_jwt_secret: str = ""
    supabase_jwks_url: str = ""
    supabase_storage_bucket: str = "incident-evidence"
    database_url: str = ""

    # Pipeline defaults
    vision_provider: Literal["onnx_yolo", "mock"] = "mock"
    vision_model_path: str = "./models/yolo11n.onnx"
    frame_sample_fps: float = Field(default=2.0, gt=0.1, le=15.0)
    motion_gate_enabled: bool = True
    privacy_blur_enabled: bool = False
    max_upload_mb: int = Field(default=50, ge=1, le=500)
    max_video_duration_sec: int = Field(default=180, ge=5, le=1800)

    # VLM & Embeddings
    vlm_provider: Literal["gemini", "openai", "mock"] = "mock"
    vlm_model_name: str = ""
    vlm_api_key: str = ""
    vlm_daily_budget_usd: float = Field(default=0.10, ge=0.0, le=50.0)
    vlm_allow_escalation: bool = True
    vlm_active_start_utc: int | None = Field(default=None, ge=0, le=23)
    vlm_active_end_utc: int | None = Field(default=None, ge=0, le=23)
    embedding_provider: Literal["gemini", "openai", "mock"] = "mock"
    embedding_model: str = ""
    embedding_api_key: str = ""

    # Observability
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"
    langfuse_public_key: str = ""
    langfuse_secret_key: str = ""
    langfuse_host: str = ""
    langfuse_prompt_name: str = "sentinelai-triage-system"

    # Optional AI Infrastructure (Serverless HTTP — zero Docker)
    upstash_redis_rest_url: str = ""
    upstash_redis_rest_token: str = ""
    qstash_url: str = ""
    qstash_token: str = ""
    ai_gateway_base_url: str = ""
    ai_gateway_api_key: str = ""

    @field_validator("api_prefix")
    @classmethod
    def normalize_prefix(cls, value: str) -> str:
        prefix = value.strip()
        if not prefix.startswith("/"):
            prefix = f"/{prefix}"
        return prefix.rstrip("/")

    @property
    def cors_origin_list(self) -> list[str]:
        return [item.strip() for item in self.cors_origins.split(",") if item.strip()]

    @property
    def supabase_configured(self) -> bool:
        return bool(self.supabase_url and self.supabase_service_role_key)

    def validate_for_runtime(self) -> None:
        """Fail fast with a clear message when required prod secrets are missing."""
        if self.app_env in {"staging", "production"}:
            missing: list[str] = []
            if not self.supabase_url:
                missing.append("SUPABASE_URL")
            if not self.supabase_anon_key:
                missing.append("SUPABASE_ANON_KEY")
            if not self.supabase_service_role_key:
                missing.append("SUPABASE_SERVICE_ROLE_KEY")
            if missing:
                joined = ", ".join(missing)
                raise RuntimeError(
                    f"Missing required environment variables for {self.app_env}: {joined}"
                )


@lru_cache
def get_settings() -> Settings:
    return Settings()
