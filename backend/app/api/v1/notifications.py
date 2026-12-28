from fastapi import APIRouter, Depends, Query
from app.core.dependencies import DB, CurrentUser
from app.schemas.common import paged, ok
from app.schemas.domain import NotificationOut
from app.services.notifications import NotificationService

router = APIRouter(prefix="/notifications", tags=["Notifications"])

@router.get("")
async def list_notifications(db: DB, user: CurrentUser, page: int = Query(1), limit: int = Query(20)):
    rows, total = await NotificationService(db).list_for_user(user.id, page, limit)
    out = [NotificationOut.model_validate(r, from_attributes=True) for r in rows]
    return paged(out, page, limit, total)
