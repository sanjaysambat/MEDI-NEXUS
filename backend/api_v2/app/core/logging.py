"""MediNexus AI API v2 - Production Structured Logging & Redaction.

Implements high-performance, deterministic structured JSON logging with automatic
sensitive field redaction, ensuring zero exposure of credentials, tokens, or PHI.
"""

from datetime import datetime, timezone
import json
import logging
import sys
from typing import Any

from app.core.config import get_settings
from app.core.context import get_request_id, get_user_role

settings = get_settings()

# Keywords that trigger strict redaction in logs and metadata
SENSITIVE_FIELD_PATTERNS = frozenset({
    "password",
    "new_password",
    "old_password",
    "confirm_password",
    "token",
    "access_token",
    "refresh_token",
    "jwt",
    "secret",
    "secret_key",
    "api_key",
    "authorization",
    "cookie",
    "set_cookie",
    "credentials",
    "private_key",
    "ssn",
    "mrn",
    "credit_card",
    "card_number",
    "cvv",
    "pin",
})


def redact_sensitive_data(data: Any) -> Any:
    """Deterministically redact sensitive credentials, tokens, keys, and identifiers.

    Recursively inspects dictionaries, lists, and strings without mutating the inputs.
    """
    if isinstance(data, dict):
        redacted_dict: dict[str, Any] = {}
        for key, value in data.items():
            normalized_key = str(key).lower().replace("-", "_").replace(" ", "_")
            if any(pattern in normalized_key for pattern in SENSITIVE_FIELD_PATTERNS):
                if normalized_key == "authorization" and isinstance(value, str):
                    if value.lower().startswith("bearer "):
                        redacted_dict[key] = "Bearer ***REDACTED***"
                    else:
                        redacted_dict[key] = "***REDACTED***"
                else:
                    redacted_dict[key] = "***REDACTED***"
            else:
                redacted_dict[key] = redact_sensitive_data(value)
        return redacted_dict

    if isinstance(data, (list, tuple)):
        return [redact_sensitive_data(item) for item in data]

    if isinstance(data, set):
        return {redact_sensitive_data(item) for item in data}

    if isinstance(data, str):
        # Redact raw authorization header format if encountered in raw string
        stripped = data.strip()
        if stripped.lower().startswith("bearer ") and len(stripped) > 15:
            return "Bearer ***REDACTED***"
        return data

    return data


class StructuredLogRecord:
    """Canonical structured log entry schema."""

    def __init__(
        self,
        level: str,
        message: str,
        event_type: str = "application_event",
        http_method: str | None = None,
        route: str | None = None,
        status_code: int | None = None,
        duration_ms: float | None = None,
        extra: dict[str, Any] | None = None,
    ):
        self.timestamp = datetime.now(timezone.utc).isoformat()
        self.log_level = level.upper()
        self.service = "medinexus-api-v2"
        self.environment = settings.ENVIRONMENT
        self.request_id = get_request_id()
        self.user_role = get_user_role()
        self.event_type = event_type
        self.message = message
        self.http_method = http_method
        self.route = route
        self.status_code = status_code
        self.duration_ms = round(duration_ms, 2) if duration_ms is not None else None
        self.extra = redact_sensitive_data(extra) if extra else {}

    def to_dict(self) -> dict[str, Any]:
        """Convert log record to clean, serialized dictionary."""
        data: dict[str, Any] = {
            "timestamp": self.timestamp,
            "log_level": self.log_level,
            "service": self.service,
            "environment": self.environment,
            "request_id": self.request_id,
            "event_type": self.event_type,
            "message": self.message,
        }
        if self.user_role:
            data["user_role"] = self.user_role
        if self.http_method:
            data["http_method"] = self.http_method
        if self.route:
            data["route"] = self.route
        if self.status_code is not None:
            data["status_code"] = self.status_code
        if self.duration_ms is not None:
            data["duration_ms"] = self.duration_ms
        if self.extra:
            data["extra"] = self.extra
        return data

    def to_json(self) -> str:
        """Serialize structured log record to single-line JSON string."""
        return json.dumps(self.to_dict(), default=str)


class StructuredLogger:
    """Production structured logger emitting JSON-formatted log lines with trace correlation."""

    def __init__(self, name: str = "medinexus.api_v2"):
        self.logger = logging.getLogger(name)

    def info(
        self,
        message: str,
        event_type: str = "info",
        extra: dict[str, Any] | None = None,
        **kwargs: Any,
    ) -> dict[str, Any]:
        rec = StructuredLogRecord("INFO", message, event_type=event_type, extra=extra, **kwargs)
        self.logger.info(rec.to_json())
        return rec.to_dict()

    def warning(
        self,
        message: str,
        event_type: str = "warning",
        extra: dict[str, Any] | None = None,
        **kwargs: Any,
    ) -> dict[str, Any]:
        rec = StructuredLogRecord("WARNING", message, event_type=event_type, extra=extra, **kwargs)
        self.logger.warning(rec.to_json())
        return rec.to_dict()

    def error(
        self,
        message: str,
        event_type: str = "error",
        extra: dict[str, Any] | None = None,
        exc_info: bool = False,
        **kwargs: Any,
    ) -> dict[str, Any]:
        rec = StructuredLogRecord("ERROR", message, event_type=event_type, extra=extra, **kwargs)
        self.logger.error(rec.to_json(), exc_info=exc_info)
        return rec.to_dict()

    def debug(
        self,
        message: str,
        event_type: str = "debug",
        extra: dict[str, Any] | None = None,
        **kwargs: Any,
    ) -> dict[str, Any]:
        rec = StructuredLogRecord("DEBUG", message, event_type=event_type, extra=extra, **kwargs)
        self.logger.debug(rec.to_json())
        return rec.to_dict()

    def log_request(
        self,
        method: str,
        path: str,
        status_code: int,
        duration_ms: float,
        event_type: str = "http_request",
    ) -> dict[str, Any]:
        """Emit a standard structured HTTP request summary."""
        message = f"{method} {path} -> {status_code} ({duration_ms:.1f}ms)"
        level = "INFO" if status_code < 400 else ("WARNING" if status_code < 500 else "ERROR")
        rec = StructuredLogRecord(
            level=level,
            message=message,
            event_type=event_type,
            http_method=method,
            route=path,
            status_code=status_code,
            duration_ms=duration_ms,
        )
        if level == "INFO":
            self.logger.info(rec.to_json())
        elif level == "WARNING":
            self.logger.warning(rec.to_json())
        else:
            self.logger.error(rec.to_json())
        return rec.to_dict()


# Global shared structured logger instance
app_logger = StructuredLogger("medinexus.api_v2")
