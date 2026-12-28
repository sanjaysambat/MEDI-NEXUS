"""MediNexus AI API v2 - Request Context & Correlation Management.

Provides task-local request correlation and contextual metadata tracking using
Python contextvars, guaranteeing strict request isolation across concurrent coroutines.
"""

from contextvars import ContextVar
import re
import uuid

# Task-local context variables for request tracing and user role
_request_id_ctx: ContextVar[str | None] = ContextVar("request_id", default=None)
_user_role_ctx: ContextVar[str | None] = ContextVar("user_role", default=None)

# Strictly bounded identifier regex: 8-64 alphanumeric characters, underscores, or hyphens.
REQUEST_ID_REGEX = re.compile(r"^[a-zA-Z0-9_\-]{8,64}$")

# Disallowed injection characters for header and log safety
DISALLOWED_CHARS = frozenset("\r\n\0\t <>'\"\\{}[]|$`")


def is_valid_request_id(request_id: str | None) -> bool:
    """Verify that an incoming correlation ID satisfies length, format, and injection constraints.

    Rules:
    - Must be a non-empty string.
    - Length between 8 and 64 characters (inclusive).
    - Contains only alphanumeric characters, dashes, or underscores.
    - Absolutely no CRLF, control characters, quotes, or whitespace.
    """
    if not request_id or not isinstance(request_id, str):
        return False

    # Check bounds
    if len(request_id) < 8 or len(request_id) > 64:
        return False

    # Check forbidden injection characters
    if any(char in DISALLOWED_CHARS for char in request_id):
        return False

    return bool(REQUEST_ID_REGEX.match(request_id))


def generate_request_id() -> str:
    """Generate a cryptographically safe, standard UUID4 string for request correlation."""
    return str(uuid.uuid4())


def get_request_id() -> str:
    """Retrieve the current task-local request correlation ID, or a fallback if outside request."""
    req_id = _request_id_ctx.get()
    return req_id or "system"


def set_request_id(request_id: str) -> None:
    """Store the request correlation ID in the current task-local context."""
    _request_id_ctx.set(request_id)


def get_user_role() -> str | None:
    """Retrieve the current authenticated user's role from task-local context."""
    return _user_role_ctx.get()


def set_user_role(role: str | None) -> None:
    """Store the authenticated user's role in the current task-local context."""
    _user_role_ctx.set(role)


def clear_context() -> None:
    """Reset task-local correlation context."""
    _request_id_ctx.set(None)
    _user_role_ctx.set(None)
