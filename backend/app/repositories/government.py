from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.production import GovernmentHealthResource, GovernmentScheme, GovernmentSchemeRevision


class GovernmentRepository:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def schemes(
        self,
        *,
        page: int,
        limit: int,
        search: str | None,
        category: str | None,
        region: str | None,
        target_group: str | None,
        include_inactive: bool = False,
    ) -> tuple[list[GovernmentScheme], int]:
        statement = select(GovernmentScheme)
        if not include_inactive:
            statement = statement.where(
                GovernmentScheme.active_status.is_(True),
                GovernmentScheme.scheme_status == "ACTIVE",
            )
        if search:
            term = f"%{search.strip()}%"
            statement = statement.where(
                GovernmentScheme.name.ilike(term)
                | GovernmentScheme.description.ilike(term)
                | GovernmentScheme.benefits.ilike(term)
            )
        if category:
            statement = statement.where(GovernmentScheme.category.ilike(category))
        if region:
            statement = statement.where(GovernmentScheme.state_or_region.ilike(f"%{region}%"))
        if target_group:
            statement = statement.where(GovernmentScheme.target_group.ilike(f"%{target_group}%"))
        count_statement = select(func.count()).select_from(statement.subquery())
        total = (await self.db.execute(count_statement)).scalar_one()
        result = await self.db.execute(
            statement.order_by(GovernmentScheme.name)
            .offset((page - 1) * limit)
            .limit(limit)
        )
        return list(result.scalars().all()), total

    async def scheme(self, scheme_id):
        return await self.db.get(GovernmentScheme, scheme_id)

    async def revisions(self, scheme_id):
        result = await self.db.execute(
            select(GovernmentSchemeRevision)
            .where(GovernmentSchemeRevision.scheme_id == scheme_id)
            .order_by(GovernmentSchemeRevision.version.desc())
        )
        return list(result.scalars().all())

    async def has_revision(self, scheme_id, version: int) -> bool:
        count = await self.db.scalar(
            select(func.count())
            .select_from(GovernmentSchemeRevision)
            .where(
                GovernmentSchemeRevision.scheme_id == scheme_id,
                GovernmentSchemeRevision.version == version,
            )
        )
        return bool(count)

    async def resources(
        self,
        *,
        page: int,
        limit: int,
        category: str | None,
        search: str | None,
        include_inactive: bool = False,
    ) -> tuple[list[GovernmentHealthResource], int]:
        statement = select(GovernmentHealthResource)
        if not include_inactive:
            statement = statement.where(GovernmentHealthResource.active_status.is_(True))
        if category:
            statement = statement.where(GovernmentHealthResource.category.ilike(category))
        if search:
            term = f"%{search.strip()}%"
            statement = statement.where(
                GovernmentHealthResource.title.ilike(term)
                | GovernmentHealthResource.description.ilike(term)
            )
        total = (
            await self.db.execute(select(func.count()).select_from(statement.subquery()))
        ).scalar_one()
        result = await self.db.execute(
            statement.order_by(GovernmentHealthResource.title)
            .offset((page - 1) * limit)
            .limit(limit)
        )
        return list(result.scalars().all()), total
