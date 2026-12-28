"""MediNexus AI API v2 - Resource Safety & Health Checking Utilities.

Provides application-level protections against unbounded queries, excessive payload
allocations, and connection failure handling without exposing infrastructure internals.
"""

from typing import Any

from fastapi import HTTPException, status
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings

settings = get_settings()

DEFAULT_PAGE_SIZE = 20
MAX_PAGE_SIZE = 100
MAX_REQUEST_BODY_BYTES = 10 * 1024 * 1024  # 10 MB
MAX_HEADER_BYTES = 8192  # 8 KB


def validate_pagination(
    page: int = 1,
    page_size: int = DEFAULT_PAGE_SIZE,
    max_page_size: int = MAX_PAGE_SIZE,
) -> tuple[int, int]:
    """Validate and bound pagination parameters safely to prevent unbounded memory allocation.

    Raises HTTP 422 Unprocessable Entity if pagination parameters violate constraints.
    """
    if page < 1:
        raise HTTPException(
            status_code=422,
            detail="Page number must be greater than or equal to 1",
        )

    if page_size < 1:
        raise HTTPException(
            status_code=422,
            detail="Page size must be greater than or equal to 1",
        )

    if page_size > max_page_size:
        raise HTTPException(
            status_code=422,
            detail=f"Page size exceeds maximum allowed of {max_page_size}",
        )

    return page, page_size


async def check_database_health(session: AsyncSession) -> tuple[bool, str]:
    """Execute a lightweight connectivity probe against the database.

    Guarantees zero exposure of database credentials, hosts, or schema details.
    Returns:
        (is_healthy, message)
    """
    try:
        result = await session.execute(text("SELECT 1"))
        val = result.scalar()
        if val == 1:
            return True, "connected"
        return False, "unexpected_response"
    except Exception:
        # Catch any connection or engine errors without leaking internal connection info
        return False, "unreachable"
