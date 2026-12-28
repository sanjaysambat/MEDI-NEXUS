"""MediNexus AI API v2 - Operational & Security Audit Correlation.

Helper for creating metadata-only compliance audit trail records linked with
the active request correlation ID while ensuring sensitive keys are redacted.
"""

from typing import Any
import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.context import get_request_id
from app.core.logging import redact_sensitive_data
from app.models.audit import AuditLog


async def log_security_audit_event(
    db: AsyncSession,
    action: str,
    entity_type: str,
    user_id: uuid.UUID | None = None,
    entity_id: str | None = None,
    ip_address: str | None = None,
    user_agent: str | None = None,
    metadata: dict[str, Any] | None = None,
) -> AuditLog:
    """Create and persist an operational audit record with request correlation and redacted metadata."""
    req_id = get_request_id()

    payload_metadata = dict(metadata or {})
    payload_metadata["request_id"] = req_id

    # Strictly redact any sensitive tokens or credential fields
    sanitized_metadata = redact_sensitive_data(payload_metadata)

    entry = AuditLog(
        id=uuid.uuid4(),
        user_id=user_id,
        action=action,
        entity_type=entity_type,
        entity_id=entity_id,
        ip_address=ip_address,
        user_agent=user_agent,
        log_metadata=sanitized_metadata,
    )
    db.add(entry)
    await db.commit()
    await db.refresh(entry)
    return entry
