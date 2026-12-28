import uuid
from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.production import Consent
from app.models.user import RefreshToken, User
from app.models.base import utcnow


class SecurityService:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def privacy(self, user: User) -> dict:
        active_sessions = await self.db.scalar(
            select(func.count(RefreshToken.id)).where(
                RefreshToken.user_id == user.id,
                RefreshToken.revoked.is_(False),
                RefreshToken.expires_at > utcnow(),
            )
        )
        consent_rows = (
            await self.db.execute(
                select(Consent).where(Consent.user_id == user.id).order_by(Consent.updated_at.desc())
            )
        ).scalars().all()
        total_consent_entries = len(consent_rows)
        granted = sum(1 for c in consent_rows if c.granted)
        revoked = sum(1 for c in consent_rows if c.revoked_at is not None)
        pending = total_consent_entries - granted - revoked

        return {
            "securityMode": "ZERO_TRUST" if active_sessions else "HYBRID",
            "activeSessions": int(active_sessions or 0),
            "userId": str(user.id),
            "privacyControls": [
                "JWT scope validation",
                "Session revocation checks",
                "Consent-aware data access",
                "Audited access events",
            ],
            "auditReady": True,
            "consentSummary": {
                "totalConsentEntries": total_consent_entries,
                "granted": granted,
                "revoked": revoked,
                "pending": pending,
            },
            "enforcedPolicies": ["RBAC", "ABAC", "Consent", "Audit logging"],
        }

    async def sessions(self, user: User) -> list[dict]:
        rows = (
            await self.db.execute(
                select(RefreshToken)
                .where(RefreshToken.user_id == user.id)
                .order_by(RefreshToken.created_at.desc())
            )
        ).scalars().all()

        items: list[dict] = []
        for row in rows:
            active = (not row.revoked) and (row.expires_at > datetime.now(UTC).replace(tzinfo=None))
            items.append(
                {
                    "id": str(row.id),
                    "userId": str(user.id),
                    "active": active,
                    "revoked": row.revoked,
                    "expiresAt": row.expires_at.isoformat(),
                    "createdAt": row.created_at.isoformat(),
                }
            )
        return items
