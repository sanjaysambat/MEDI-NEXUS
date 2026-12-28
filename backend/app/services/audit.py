import uuid
from sqlalchemy.ext.asyncio import AsyncSession
from app.models.audit import AuditLog
from app.repositories.domain import AuditLogRepository

class AuditService:
    def __init__(self, db: AsyncSession):
        self.repo = AuditLogRepository(db)

    async def log(self, user_id: uuid.UUID | None, action: str, entity_type: str, entity_id: str | None = None, metadata: dict | None = None) -> AuditLog:
        entry = AuditLog(user_id=user_id, action=action, entity_type=entity_type, entity_id=entity_id, log_metadata=metadata)
        return await self.repo.create(entry)
