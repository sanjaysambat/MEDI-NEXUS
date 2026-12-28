"""MediNexus AI API v2 - Core Module.

Exports configuration, authentication dependencies, security utilities,
structured logging, metrics collector, error handlers, and middleware.
"""

from app.core.audit_helper import log_security_audit_event
from app.core.config import Settings, get_settings
from app.core.context import (
    clear_context,
    generate_request_id,
    get_request_id,
    get_user_role,
    is_valid_request_id,
    set_request_id,
    set_user_role,
)
# Lazy import for dependencies to break circular import with app.db.session
def __getattr__(name: str):
    if name in ("get_current_active_user", "get_current_user", "require_roles"):
        from app.core import dependencies
        return getattr(dependencies, name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")

from app.core.errors import (
    ErrorCode,
    ErrorEnvelope,
    ErrorItem,
    build_error_response,
    http_exception_handler,
    sqlalchemy_exception_handler,
    unhandled_exception_handler,
    validation_exception_handler,
)
from app.core.logging import (
    StructuredLogger,
    StructuredLogRecord,
    app_logger,
    redact_sensitive_data,
)
from app.core.metrics import MetricsCollector, metrics
from app.core.middleware import (
    CorrelationIdMiddleware,
    RequestTimingMiddleware,
    SecurityHeadersMiddleware,
)
from app.core.rate_limit import SlidingWindowRateLimiter, rate_limiter
from app.core.safety import (
    DEFAULT_PAGE_SIZE,
    MAX_HEADER_BYTES,
    MAX_PAGE_SIZE,
    MAX_REQUEST_BODY_BYTES,
    check_database_health,
    validate_pagination,
)
from app.core.security import (
    create_access_token,
    create_refresh_token,
    decode_token,
    hash_password,
    verify_password,
)

__all__ = [
    "Settings",
    "get_settings",
    "get_current_user",
    "get_current_active_user",
    "require_roles",
    "create_access_token",
    "create_refresh_token",
    "decode_token",
    "hash_password",
    "verify_password",
    # Step 18 Observability & Reliability
    "get_request_id",
    "set_request_id",
    "generate_request_id",
    "is_valid_request_id",
    "get_user_role",
    "set_user_role",
    "clear_context",
    "app_logger",
    "StructuredLogger",
    "StructuredLogRecord",
    "redact_sensitive_data",
    "ErrorCode",
    "ErrorItem",
    "ErrorEnvelope",
    "build_error_response",
    "http_exception_handler",
    "validation_exception_handler",
    "sqlalchemy_exception_handler",
    "unhandled_exception_handler",
    "metrics",
    "MetricsCollector",
    "rate_limiter",
    "SlidingWindowRateLimiter",
    "validate_pagination",
    "check_database_health",
    "DEFAULT_PAGE_SIZE",
    "MAX_PAGE_SIZE",
    "MAX_REQUEST_BODY_BYTES",
    "MAX_HEADER_BYTES",
    "CorrelationIdMiddleware",
    "SecurityHeadersMiddleware",
    "RequestTimingMiddleware",
    "log_security_audit_event",
]
