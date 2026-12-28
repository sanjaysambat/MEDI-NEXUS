import os
from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


def _default_medical_document_storage_path() -> str:
    local_app_data = os.environ.get("LOCALAPPDATA")
    if local_app_data:
        return str(Path(local_app_data) / "MediNexus" / "medical-documents")
    return str(Path.home() / ".local" / "share" / "medinexus" / "medical-documents")


BACKEND_DIR = Path(__file__).resolve().parent.parent.parent
ENV_PATH = BACKEND_DIR / ".env"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=ENV_PATH,
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_env: str = "development"
    enable_staging_qa_access: bool = False
    staging_qa_emails: str = ""
    feature_flags: str = "security,analytics,telemedicine,ai_assistant"
    database_url: str = "postgresql+asyncpg://postgres:postgres@localhost:5432/medinexus"
    db_host: str = "localhost"
    db_port: int = 5432
    db_name: str = "medinexus"
    db_user: str = "postgres"
    db_password: str = "postgres"
    redis_url: str | None = None
    jwt_secret: str = Field(default="change-me-in-env-at-least-32-chars", min_length=32)
    jwt_refresh_secret: str = Field(default="change-me-in-env-at-least-32-chars", min_length=32)
    access_token_minutes: int = 15
    refresh_token_days: int = 7
    cors_origins: str = "http://localhost:3000,http://127.0.0.1:3000"
    max_failed_logins: int = 5
    lockout_minutes: int = 15
    ai_provider: str = "disabled"
    ai_ollama_base_url: str = "http://127.0.0.1:11434"
    ai_chat_model: str | None = None
    ai_embedding_model: str | None = None
    ai_embedding_dimensions: int = Field(default=768, gt=0)
    ai_rate_limit_per_minute: int = Field(default=12, gt=0)
    medical_document_storage_path: str = Field(
        default_factory=_default_medical_document_storage_path
    )
    medical_document_encryption_key: str | None = None
    medical_document_max_bytes: int = Field(default=10 * 1024 * 1024, gt=0, le=10 * 1024 * 1024)
    medical_ai_worker_lease_minutes: int = Field(default=30, gt=0)
    ocr_provider: str = "tesseract"
    tesseract_cmd: str = "tesseract"
    ocr_language: str = "eng"
    medical_imaging_provider: str = "disabled"

    @property
    def cors_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def enabled_feature_flags(self) -> set[str]:
        return {flag.strip().lower() for flag in self.feature_flags.split(",") if flag.strip()}

    @property
    def staging_qa_email_set(self) -> set[str]:
        return {e.strip().lower() for e in self.staging_qa_emails.split(",") if e.strip()}

    def is_staging_qa_user(self, user: object) -> bool:
        """Allow multi-workspace switching only for designated active SYSTEM_ADMINs outside production."""
        if self.app_env.lower().strip() == "production" or not self.enable_staging_qa_access:
            return False
        email = str(getattr(user, "email", "") or "").strip().lower()
        is_active = bool(getattr(user, "is_active", False))
        role = getattr(user, "role", None)
        role_val = getattr(role, "value", role)
        return is_active and role_val == "SYSTEM_ADMIN" and email in self.staging_qa_email_set


@lru_cache
def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]
