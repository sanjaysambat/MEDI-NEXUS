"""MediNexus AI API v2 - Application Configuration.

Implements robust configuration management via pydantic-settings.
Secrets, passwords, and sensitive keys are NEVER hardcoded.
"""

from functools import lru_cache
import base64
import binascii
import json
from pathlib import Path
import ssl
from typing import Literal

from pydantic import computed_field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

API_V2_DIR = Path(__file__).resolve().parent.parent.parent
BACKEND_ROOT_DIR = API_V2_DIR.parent
ENV_FILE = API_V2_DIR / ".env"

_ENV_CANDIDATES = (
    BACKEND_ROOT_DIR / ".env",
    BACKEND_ROOT_DIR / ".env.api_v2",
    ENV_FILE,
)
_EXISTING_ENV_FILES = tuple(str(p) for p in _ENV_CANDIDATES if p.exists())


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=_EXISTING_ENV_FILES if _EXISTING_ENV_FILES else ".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # Application
    PROJECT_NAME: str = "MediNexus AI API"
    VERSION: str = "2.0.0"
    ENVIRONMENT: str = "development"
    DEBUG: bool = False
    API_V1_STR: str = "/api/v1"

    # Production Observability & Reliability (Step 18)
    SLOW_REQUEST_THRESHOLD_MS: float = 1000.0
    ENABLE_SECURITY_HEADERS: bool = True
    MAX_REQUEST_BODY_BYTES: int = 10 * 1024 * 1024  # 10 MB
    MAX_HEADER_BYTES: int = 8192  # 8 KB
    DEFAULT_PAGE_SIZE: int = 20
    MAX_PAGE_SIZE: int = 100

    # Server
    HOST: str = "0.0.0.0"
    PORT: int = 8000

    # CORS
    CORS_ORIGINS: list[str] | str = [
        "http://localhost:3000",
        "http://127.0.0.1:3000",
        "http://localhost:3100",
        "http://127.0.0.1:3100",
    ]

    # Temporary Staging/Development Unified QA Access (strictly disabled in production)
    QA_UNIFIED_AUTH_ENABLED: bool = False
    QA_UNIFIED_EMAILS: list[str] | str = []

    # Database Configuration (PostgreSQL Async)
    POSTGRES_SERVER: str = "localhost"
    POSTGRES_PORT: int = 5432
    POSTGRES_DB: str = "medinexus"
    POSTGRES_USER: str = "postgres"
    POSTGRES_PASSWORD: str = ""
    DATABASE_URL: str | None = None
    DB_ECHO: bool = False
    DB_POOL_SIZE: int = 10
    DB_MAX_OVERFLOW: int = 10
    DB_POOL_TIMEOUT: int = 30
    DB_POOL_RECYCLE: int = 1800
    DB_SSL_MODE: Literal["disable", "allow", "prefer", "require", "verify-ca", "verify-full"] | None = None
    DB_SSL_ROOT_CERT: str | None = None

    # Security & JWT Configuration
    JWT_SECRET: str = "change-me-in-production-at-least-32-chars-long-secret"
    JWT_REFRESH_SECRET: str = "change-me-in-production-at-least-32-chars-refresh-secret"
    SECRET_KEY: str | None = None
    AUTH_SESSION_SECRET: str | None = None
    ACCESS_TOKEN_MINUTES: int = 15
    REFRESH_TOKEN_DAYS: int = 7
    MAX_FAILED_LOGINS: int = 5
    LOCKOUT_MINUTES: int = 15
    ALGORITHM: str = "HS256"
    ENABLE_HSTS: bool = True

    # Trusted Reverse Proxy IPs for X-Forwarded-For extraction
    TRUSTED_PROXY_IPS: list[str] | str = ["127.0.0.1", "::1", "testclient"]

    # Rate Limiting & Distributed Redis Cache / Job Queue Configuration
    RATE_LIMIT_BACKEND: Literal["memory", "redis"] = "memory"
    REDIS_URL: str | None = None
    REDIS_MAX_CONNECTIONS: int = 50
    REDIS_SOCKET_TIMEOUT: float = 2.0
    REDIS_KEY_PREFIX: str = "medinexus:"
    RATE_LIMIT_FAIL_CLOSED: bool = False
    JOB_QUEUE_BACKEND: Literal["db", "arq"] = "db"

    # External Interoperability & Integration Configuration (Never hardcode secrets)
    HL7_MLLP_HOST: str | None = None
    HL7_MLLP_PORT: int | None = None
    DICOMWEB_BASE_URL: str | None = None
    DICOMWEB_QIDO_PATH: str = "/qido-rs"
    DICOMWEB_WADO_PATH: str = "/wado-rs"
    DICOMWEB_STOW_PATH: str = "/stow-rs"
    DICOMWEB_AUTH_TOKEN: str | None = None
    ABDM_MODE: Literal["UNCONFIGURED", "SANDBOX", "PRODUCTION"] = "UNCONFIGURED"
    ABDM_BASE_URL: str | None = None
    ABDM_CLIENT_ID: str | None = None
    ABDM_CLIENT_SECRET: str | None = None
    SMTP_HOST: str | None = None
    SMTP_PORT: int = 587
    SMTP_FROM_EMAIL: str | None = None
    SMS_PROVIDER_NAME: str | None = None
    SMS_API_KEY: str | None = None
    PUSH_PROVIDER_NAME: str | None = None
    PUSH_SERVER_KEY: str | None = None

    # Medical Document & Imaging Vault Configuration
    MEDICAL_DOCUMENT_STORAGE_PATH: str = str(BACKEND_ROOT_DIR / "storage" / "medical_documents")
    MEDICAL_DOCUMENT_ENCRYPTION_KEY: str | None = None
    MEDICAL_DOCUMENT_MAX_BYTES: int = 10 * 1024 * 1024
    MEDICAL_IMAGING_PROVIDER: str = "disabled"

    # Telemedicine WebRTC STUN/TURN Media Configuration (Never hardcode TURN secrets)
    WEBRTC_STUN_URLS: list[str] | str = [
        "stun:stun.l.google.com:19302",
        "stun:stun1.l.google.com:19302",
    ]
    WEBRTC_TURN_URLS: list[str] | str = []
    WEBRTC_TURN_USERNAME: str | None = None
    WEBRTC_TURN_CREDENTIAL: str | None = None
    WEBRTC_TURN_SHARED_SECRET: str | None = None
    WEBRTC_TURN_CREDENTIAL_TTL_SECONDS: int = 300
    WEBRTC_TURN_VERIFIED: bool = False

    # Local Clinical AI, Ollama Runtime & RAG Vector Configuration (No Cloud LLM Fallback)
    AI_PROVIDER: str = "ollama"
    AI_OLLAMA_BASE_URL: str = "http://127.0.0.1:11434"
    AI_CHAT_MODEL: str | None = "llama3.2:3b"
    AI_EMBEDDING_MODEL: str | None = "nomic-embed-text:latest"
    AI_EMBEDDING_DIMENSIONS: int = 768
    AI_TIMEOUT_SECONDS: float = 45.0
    AI_STATUS_TIMEOUT_SECONDS: float = 3.0
    AI_RATE_LIMIT_PER_MINUTE: int = 15
    AI_MAX_CONTEXT_CHUNKS: int = 4
    AI_MIN_SIMILARITY_THRESHOLD: float = 0.2

    @field_validator("WEBRTC_STUN_URLS", "WEBRTC_TURN_URLS", mode="before")
    @classmethod
    def assemble_ice_urls(cls, v: str | list[str] | None) -> list[str]:
        if v is None:
            return []
        if isinstance(v, str):
            v_trimmed = v.strip()
            if not v_trimmed:
                return []
            if v_trimmed.startswith("[") and v_trimmed.endswith("]"):
                try:
                    parsed = json.loads(v_trimmed)
                    if isinstance(parsed, list):
                        return [str(item).strip() for item in parsed if str(item).strip()]
                except json.JSONDecodeError:
                    pass
            return [part.strip() for part in v_trimmed.split(",") if part.strip()]
        if isinstance(v, list):
            return [str(item).strip() for item in v if str(item).strip()]
        return []

    @field_validator("CORS_ORIGINS", "QA_UNIFIED_EMAILS", "TRUSTED_PROXY_IPS", mode="before")
    @classmethod
    def assemble_cors_origins(cls, v: str | list[str]) -> list[str]:
        if isinstance(v, str):
            v_trimmed = v.strip()
            if v_trimmed.startswith("[") and v_trimmed.endswith("]"):
                try:
                    parsed = json.loads(v_trimmed)
                    if isinstance(parsed, list):
                        return [str(item).strip() for item in parsed if str(item).strip()]
                except json.JSONDecodeError:
                    pass
            return [part.strip() for part in v_trimmed.split(",") if part.strip()]
        elif isinstance(v, list):
            return [str(item).strip() for item in v if str(item).strip()]
        return []

    @computed_field  # type: ignore[prop-decorator]
    @property
    def is_production_environment(self) -> bool:
        """True only when ENVIRONMENT explicitly selects production."""
        return self.ENVIRONMENT.strip().lower() == "production"

    @computed_field  # type: ignore[prop-decorator]
    @property
    def is_qa_staging_environment(self) -> bool:
        """Temporary unified QA privileges are allowed only in non-production staging/dev runtimes."""
        return self.ENVIRONMENT.strip().lower() in {"development", "staging", "local", "test"}

    def validate_production_readiness(self) -> None:
        """Fail closed at startup if ENVIRONMENT=production has insecure or missing configuration.

        Never prints or includes secret values in exception messages.
        """
        if not self.is_production_environment:
            return

        failures: list[str] = []
        default_jwt = "change-me-in-production-at-least-32-chars-long-secret"
        default_refresh = "change-me-in-production-at-least-32-chars-refresh-secret"

        if self.DEBUG:
            failures.append("DEBUG must be False in production")
        if self.QA_UNIFIED_AUTH_ENABLED:
            failures.append("QA_UNIFIED_AUTH_ENABLED must be False in production")

        jwt_secret = (self.effective_jwt_secret or "").strip()
        if not jwt_secret or jwt_secret == default_jwt or len(jwt_secret) < 32:
            failures.append("JWT_SECRET/SECRET_KEY must be a non-default secret of at least 32 characters")

        refresh_secret = (self.effective_jwt_refresh_secret or "").strip()
        if not refresh_secret or refresh_secret == default_refresh or len(refresh_secret) < 32:
            failures.append("JWT_REFRESH_SECRET must be a non-default secret of at least 32 characters")
        elif refresh_secret == jwt_secret:
            failures.append("JWT_REFRESH_SECRET must be distinct from JWT_SECRET")

        auth_session = (self.AUTH_SESSION_SECRET or "").strip()
        if not auth_session or len(auth_session) < 32:
            failures.append("AUTH_SESSION_SECRET must be configured with at least 32 characters")

        enc_key = (self.MEDICAL_DOCUMENT_ENCRYPTION_KEY or "").strip()
        valid_enc_key = False
        if enc_key:
            try:
                decoded = base64.urlsafe_b64decode(enc_key.encode("ascii"))
                if len(decoded) >= 32:
                    valid_enc_key = True
            except (ValueError, binascii.Error, UnicodeEncodeError):
                pass
            if not valid_enc_key and len(enc_key) == 64:
                try:
                    valid_enc_key = len(bytes.fromhex(enc_key)) == 32
                except ValueError:
                    valid_enc_key = False
        if not valid_enc_key:
            failures.append("MEDICAL_DOCUMENT_ENCRYPTION_KEY must be configured with a valid 32-byte key")

        if self.RATE_LIMIT_BACKEND != "redis":
            failures.append("RATE_LIMIT_BACKEND must be 'redis' in production")
        elif not (self.REDIS_URL or "").strip():
            failures.append("REDIS_URL is required when RATE_LIMIT_BACKEND=redis")

        raw_db_url = (self.DATABASE_URL or "").lower()
        if self.DB_SSL_MODE == "disable" or "sslmode=disable" in raw_db_url or "ssl=disable" in raw_db_url:
            failures.append("PostgreSQL TLS must not be disabled in production")

        if failures:
            raise RuntimeError(
                "Production configuration validation failed: " + "; ".join(failures)
            )

    def is_qa_unified_email(self, email: str | None) -> bool:
        """Return True strictly when QA unified mode is enabled in staging/dev and email is allowlisted."""
        if not self.QA_UNIFIED_AUTH_ENABLED or not self.is_qa_staging_environment or not email:
            return False
        normalized = email.lower().strip()
        allowed = {item.lower().strip() for item in self.QA_UNIFIED_EMAILS if item and item.strip()}
        return normalized in allowed

    @computed_field  # type: ignore[prop-decorator]
    @property
    def effective_jwt_secret(self) -> str:
        """Return JWT secret, falling back to SECRET_KEY if provided."""
        return self.SECRET_KEY or self.JWT_SECRET

    @computed_field  # type: ignore[prop-decorator]
    @property
    def effective_jwt_refresh_secret(self) -> str:
        """Return refresh JWT secret, falling back to effective_jwt_secret."""
        return self.JWT_REFRESH_SECRET or self.effective_jwt_secret

    @computed_field  # type: ignore[prop-decorator]
    @property
    def db_ssl_connect_args(self) -> dict[str, object]:
        """Return asyncpg SSL connect_args when managed PostgreSQL TLS mode is configured."""
        mode = (self.DB_SSL_MODE or "").strip().lower()
        if not mode or mode in {"disable", "allow", "prefer"}:
            return {}
        if mode == "require":
            ctx = ssl.create_default_context()
            ctx.check_hostname = False
            ctx.verify_mode = ssl.CERT_NONE
            return {"ssl": ctx}
        cafile = (self.DB_SSL_ROOT_CERT or "").strip() or None
        ctx = ssl.create_default_context(cafile=cafile)
        ctx.verify_mode = ssl.CERT_REQUIRED
        ctx.check_hostname = mode == "verify-full"
        return {"ssl": ctx}

    @property
    def async_database_url(self) -> str:
        """Construct or normalize async PostgreSQL database URL.

        Ensures postgresql+asyncpg driver prefix is applied for PostgreSQL,
        normalizes managed-PG ?sslmode=... parameters for asyncpg compatibility,
        or passes SQLite async URLs through as-is for isolated testing.
        """
        if self.DATABASE_URL:
            url = self.DATABASE_URL
            if url.startswith("postgresql://"):
                url = url.replace("postgresql://", "postgresql+asyncpg://", 1)
            elif url.startswith("postgres://"):
                url = url.replace("postgres://", "postgresql+asyncpg://", 1)
            if "sslmode=" in url and url.startswith("postgresql+asyncpg://"):
                url = url.replace("sslmode=", "ssl=")
            return url

        # Construct from components
        auth = self.POSTGRES_USER
        if self.POSTGRES_PASSWORD:
            auth = f"{auth}:{self.POSTGRES_PASSWORD}"
        return (
            f"postgresql+asyncpg://{auth}@{self.POSTGRES_SERVER}:"
            f"{self.POSTGRES_PORT}/{self.POSTGRES_DB}"
        )


@lru_cache
def get_settings() -> Settings:
    """Return cached application settings singleton."""
    return Settings()
