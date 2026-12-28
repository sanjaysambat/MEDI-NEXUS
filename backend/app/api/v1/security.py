import uuid
from typing import Annotated

from fastapi import APIRouter, Depends

from app.core.dependencies import DB, CurrentUser, require_roles
from app.models.user import Role, User
from app.schemas.common import ok
from app.services.auth import AuthService
from app.services.security import SecurityService

router = APIRouter(prefix="/security", tags=["Security"])


@router.get("/privacy", summary="Return current privacy and security posture for the signed-in user")
async def privacy_summary(db: DB, user: CurrentUser):
    return ok(await SecurityService(db).privacy(user))


@router.get("/sessions", summary="Return refresh-token sessions for the signed-in user")
async def user_sessions(db: DB, user: CurrentUser):
    return ok(await SecurityService(db).sessions(user))


@router.post("/users/{user_id}/unlock", summary="Administratively clear a user account lockout")
async def unlock_user_account(
    user_id: uuid.UUID,
    db: DB,
    actor: Annotated[User, Depends(require_roles(Role.SYSTEM_ADMIN))],
):
    unlocked = await AuthService(db).unlock_user_account(actor, user_id)
    return ok({"userId": str(unlocked.id), "unlocked": True}, "Account lockout cleared")
