"""MediNexus AI API v2 - Production Observability & Security Middleware.

Includes:
1. SecurityHeadersMiddleware: Content security, anti-clickjacking, header/payload bounds checking.
2. CorrelationIdMiddleware: Cryptographic request ID generation, validation, and context propagation.
3. RequestTimingMiddleware: High-precision latency tracking, slow-request detection, and metrics.
"""

import time
from typing import Callable

from fastapi import Request, Response
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware

from app.core.config import get_settings
from app.core.context import (
    clear_context,
    generate_request_id,
    get_request_id,
    is_valid_request_id,
    set_request_id,
)
from app.core.logging import app_logger
from app.core.metrics import metrics
from app.core.safety import MAX_HEADER_BYTES, MAX_REQUEST_BODY_BYTES

settings = get_settings()


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    """Enforce defense-in-depth security response headers and bounded request parameters."""

    async def dispatch(self, request: Request, call_next: Callable) -> Response:
        # 1. Inspect request header sizes to prevent header overflow / smuggling attacks
        for header_name, header_value in request.headers.raw:
            if len(header_name) + len(header_value) > MAX_HEADER_BYTES:
                req_id = get_request_id()
                return JSONResponse(
                    status_code=400,
                    content={
                        "detail": "Header size exceeds maximum allowed length of 8KB",
                        "error": {
                            "code": "BAD_REQUEST",
                            "message": "Header size exceeds maximum allowed length of 8KB",
                            "request_id": req_id,
                            "details": [],
                        },
                    },
                    headers={"X-Request-ID": req_id},
                )

        # 2. Inspect Content-Length to guard against memory exhaustion
        content_length = request.headers.get("content-length")
        if content_length:
            try:
                length_int = int(content_length)
                if length_int > MAX_REQUEST_BODY_BYTES:
                    req_id = get_request_id()
                    return JSONResponse(
                        status_code=413,
                        content={
                            "detail": "Request payload exceeds maximum allowed size of 10MB",
                            "error": {
                                "code": "PAYLOAD_TOO_LARGE",
                                "message": "Request payload exceeds maximum allowed size of 10MB",
                                "request_id": req_id,
                                "details": [],
                            },
                        },
                        headers={"X-Request-ID": req_id},
                    )
            except ValueError:
                pass

        # 3. Call downstream handlers
        response: Response = await call_next(request)

        # 4. Inject standard security headers
        if settings.ENABLE_SECURITY_HEADERS:
            response.headers["X-Content-Type-Options"] = "nosniff"
            response.headers["X-Frame-Options"] = "DENY"
            response.headers["X-XSS-Protection"] = "1; mode=block"
            response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
            is_https = (
                request.url.scheme.lower() == "https"
                or request.headers.get("x-forwarded-proto", "").split(",")[0].strip().lower() == "https"
            )
            if settings.is_production_environment and settings.ENABLE_HSTS and is_https:
                response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"

        return response


class CorrelationIdMiddleware(BaseHTTPMiddleware):
    """Extract or generate a cryptographically safe request correlation ID.

    Validates incoming headers, sets task-local context, and appends the correlation ID
    to outgoing HTTP response headers.
    """

    async def dispatch(self, request: Request, call_next: Callable) -> Response:
        # Check incoming candidate correlation headers
        incoming_id = request.headers.get("X-Request-ID") or request.headers.get("X-Correlation-ID")

        if incoming_id and is_valid_request_id(incoming_id):
            request_id = incoming_id
        else:
            request_id = generate_request_id()

        set_request_id(request_id)

        try:
            response: Response = await call_next(request)
            response.headers["X-Request-ID"] = request_id
            return response
        finally:
            # We preserve context during request handling and clear on exit
            clear_context()


class RequestTimingMiddleware(BaseHTTPMiddleware):
    """Measure request latency, log slow requests without PHI, and record in-process metrics."""

    async def dispatch(self, request: Request, call_next: Callable) -> Response:
        start_time = time.perf_counter()
        req_id = get_request_id()

        try:
            response: Response = await call_next(request)
            status_code = response.status_code
        except Exception:
            status_code = 500
            metrics.record_domain_error()
            raise
        finally:
            duration_ms = (time.perf_counter() - start_time) * 1000.0

            # Record in-process metrics
            metrics.record_request(
                method=request.method,
                path=request.url.path,
                status_code=status_code,
                duration_ms=duration_ms,
            )

            # Detect slow requests exceeding configured threshold
            if duration_ms >= settings.SLOW_REQUEST_THRESHOLD_MS:
                metrics.record_slow_request()
                app_logger.warning(
                    f"Slow request: {request.method} {request.url.path} took {duration_ms:.2f}ms",
                    event_type="slow_request",
                    extra={
                        "http_method": request.method,
                        "path": request.url.path,
                        "duration_ms": round(duration_ms, 2),
                        "threshold_ms": settings.SLOW_REQUEST_THRESHOLD_MS,
                    },
                )
            else:
                app_logger.log_request(
                    method=request.method,
                    path=request.url.path,
                    status_code=status_code,
                    duration_ms=duration_ms,
                )

        return response
