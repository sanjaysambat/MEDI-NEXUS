import uuid
from sqlalchemy.ext.asyncio import AsyncSession

class HospitalAdminService:
    def __init__(self, db: AsyncSession):
        self.db = db
