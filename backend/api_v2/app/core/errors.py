"""MediNexus AI API v2 - Global Error Handling & Normalized Error Responses.

Provides standardized, secure error handling across all API v2 routes, preventing
leakage of stack traces, SQL queries, or filesystem internals while returning
deterministic machine-readable error envelopes with request correlation.
"""

from enum import Enum
import logging
from typing import Any

from fastapi import HTTPException, Request, status
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from sqlalchemy.exc import SQLAlchemyError

from app.core.context import get_request_id
from app.core.logging import app_logger

logger = logging.getLogger("medinexus.api_v2.errors")


class ErrorCode(str, Enum):
    """Machine-readable standardized error classifications."""

    BAD_REQUEST = "BAD_REQUEST"
    AUTHENTICATION_FAILED = "AUTHENTICATION_FAILED"
    PERMISSION_DENIED = "PERMISSION_DENIED"
    RESOURCE_NOT_FOUND = "RESOURCE_NOT_FOUND"
    CONFLICT = "CONFLICT"
    UNPROCESSABLE_ENTITY = "UNPROCESSABLE_ENTITY"
    VALIDATION_ERROR = "VALIDATION_ERROR"
    RATE_LIMIT_EXCEEDED = "RATE_LIMIT_EXCEEDED"
    DATABASE_ERROR = "DATABASE_ERROR"
    INTERNAL_SERVER_ERROR = "INTERNAL_SERVER_ERROR"
    SERVICE_UNAVAILABLE = "SERVICE_UNAVAILABLE"


STATUS_CODE_MAP: dict[int, ErrorCode] = {
    400: ErrorCode.BAD_REQUEST,
    401: ErrorCode.AUTHENTICATION_FAILED,
    403: ErrorCode.PERMISSION_DENIED,
    404: ErrorCode.RESOURCE_NOT_FOUND,
    409: ErrorCode.CONFLICT,
    422: ErrorCode.VALIDATION_ERROR,
    429: ErrorCode.RATE_LIMIT_EXCEEDED,
    500: ErrorCode.INTERNAL_SERVER_ERROR,
    503: ErrorCode.SERVICE_UNAVAILABLE,
}


class ErrorItem(BaseModel):
    """Detailed error issue or field-level validation failure."""

    field: str | None = Field(default=None, description="Request field or parameter associated with the error")
    message: str = Field(description="Human-readable explanation of the issue")
    type: str | None = Field(default=None, description="Validation failure type or constraint")


class ErrorEnvelope(BaseModel):
    """Standardized machine-readable error payload."""

    code: str = Field(description="Normalized error code enum")
    message: str = Field(description="High-level description of the error")
    request_id: str = Field(description="Unique correlation ID for tracing in server logs")
    details: list[dict[str, Any]] = Field(default_factory=list, description="Granular issue list")


def build_error_response(
    status_code: int,
    message: str,
    code: ErrorCode | str | None = None,
    details: list[dict[str, Any]] | None = None,
    raw_detail: Any = None,
    headers: dict[str, str] | None = None,
) -> JSONResponse:
    """Build a unified, standardized error JSONResponse with correlation header."""
    req_id = get_request_id()
    if not code:
        code_enum = STATUS_CODE_MAP.get(status_code, ErrorCode.INTERNAL_SERVER_ERROR if status_code >= 500 else ErrorCode.BAD_REQUEST)
        code_str = code_enum.value
    elif isinstance(code, ErrorCode):
        code_str = code.value
    else:
        code_str = str(code)

    resp_headers = dict(headers or {})
    resp_headers["X-Request-ID"] = req_id

    # The payload provides both 'detail' (for strict FastAPI backward-compatibility)
    # and 'error' (for the structured API v2 production contract).
    body = {
        "detail": jsonable_encoder(raw_detail) if raw_detail is not None else message,
        "error": {
            "code": code_str,
            "message": message,
            "request_id": req_id,
            "details": jsonable_encoder(details) if details else [],
        },
    }

    return JSONResponse(status_code=status_code, content=body, headers=resp_headers)


async def http_exception_handler(request: Request, exc: HTTPException) -> JSONResponse:
    """Handle explicit FastAPI HTTPExceptions with normalized error structure."""
    status_code = exc.status_code
    message = str(exc.detail) if isinstance(exc.detail, str) else "An HTTP error occurred"
    code = STATUS_CODE_MAP.get(status_code, ErrorCode.BAD_REQUEST)

    # Log 4xx warnings and 5xx errors
    if status_code >= 500:
        app_logger.error(f"HTTPException {status_code}: {message}", event_type="http_server_error")
    elif status_code in (401, 403):
        app_logger.warning(
            f"Auth failure {status_code} at {request.method} {request.url.path}: {message}",
            event_type="security_auth_failure",
        )

    return build_error_response(
        status_code=status_code,
        message=message,
        code=code,
        raw_detail=exc.detail,
        headers=exc.headers,
    )


async def validation_exception_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
    """Handle Pydantic request validation errors without leaking internal schema files."""
    errors = exc.errors()
    details: list[dict[str, Any]] = []
    for err in errors:
        loc = err.get("loc", ())
        field_name = ".".join(str(item) for item in loc if item != "body")
        details.append({
            "field": field_name or "body",
            "message": err.get("msg", "Invalid value"),
            "type": err.get("type", "value_error"),
        })

    app_logger.warning(
        f"Validation failed for {request.method} {request.url.path}: {len(details)} issues",
        event_type="validation_error",
    )

    return build_error_response(
        status_code=422,
        message="Request validation failed. Check request parameters or payload.",
        code=ErrorCode.VALIDATION_ERROR,
        details=details,
        raw_detail=errors,
    )


async def sqlalchemy_exception_handler(request: Request, exc: SQLAlchemyError) -> JSONResponse:
    """Handle database operational or integrity errors safely without leaking SQL queries."""
    req_id = get_request_id()
    # Log the complete error server-side with request correlation
    logger.error(
        f"Database exception during request {req_id} at {request.method} {request.url.path}: {exc}",
        exc_info=True,
    )
    app_logger.error(
        "Database operation failed safely; transaction rolled back",
        event_type="database_error",
        extra={"error_type": type(exc).__name__},
    )

    return build_error_response(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        message="A database operational error occurred. The transaction has been aborted safely.",
        code=ErrorCode.DATABASE_ERROR,
        raw_detail="A database operational error occurred. Please retry later.",
    )


async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    """Handle any uncaught application exceptions, preventing stack trace or internal path leaks."""
    req_id = get_request_id()
    logger.error(
        f"Unhandled exception during request {req_id} at {request.method} {request.url.path}: {exc}",
        exc_info=True,
    )
    app_logger.error(
        f"Unhandled exception: {type(exc).__name__}",
        event_type="unhandled_server_exception",
        extra={"exception_class": type(exc).__name__},
    )

    return build_error_response(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        message="An unexpected internal server error occurred.",
        code=ErrorCode.INTERNAL_SERVER_ERROR,
        raw_detail="An unexpected internal server error occurred.",
    )
