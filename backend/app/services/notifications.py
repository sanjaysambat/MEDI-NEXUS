import uuid
from sqlalchemy.ext.asyncio import AsyncSession
from app.models.notification import Notification
from app.repositories.domain import NotificationRepository

class NotificationService:
    def __init__(self, db: AsyncSession):
        self.db = db
        self.repo = NotificationRepository(db)

    async def send(self, user_id: uuid.UUID, type_: str, title: str, message: str) -> Notification:
        n = Notification(user_id=user_id, type=type_, title=title, message=message)
        return await self.repo.create(n)

    async def list_for_user(self, user_id: uuid.UUID, page: int, limit: int):
        return await self.repo.list_for_user(user_id, page, limit)

    async def mark_read(self, user_id: uuid.UUID, notif_id: uuid.UUID) -> bool:
        return await self.repo.mark_read(user_id, notif_id)

    async def mark_all_read(self, user_id: uuid.UUID):
        await self.repo.mark_all_read(user_id)
