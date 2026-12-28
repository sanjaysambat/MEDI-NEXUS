import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.user import RefreshToken, User


class UserRepository:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def get(self, id_: uuid.UUID) -> User | None:
        return await self.db.get(User, id_)

    async def by_email(self, email: str) -> User | None:
        q = select(User).where(User.email == email.lower(), User.deleted_at.is_(None))
        return (await self.db.execute(q)).scalar_one_or_none()

    async def add(self, obj):
        self.db.add(obj)
        await self.db.flush()
        return obj

    async def token(self, jti_hash: str) -> RefreshToken | None:
        q = select(RefreshToken).where(RefreshToken.jti_hash == jti_hash)
        return (await self.db.execute(q)).scalar_one_or_none()
