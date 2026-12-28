from fastapi import APIRouter

from app.core.config import get_settings
from app.core.dependencies import DB, CurrentUser
from app.core.exceptions import Forbidden
from app.schemas.auth import LoginIn, QaWorkspaceAuditIn, RefreshIn, RegisterIn, UserOut
from app.schemas.common import ok
from app.services.audit import AuditService
from app.services.auth import AuthService

router = APIRouter(prefix="/auth", tags=["Auth"])


@router.post("/register", status_code=201, summary="Register a patient or doctor account")
async def register(data: RegisterIn, db: DB):
    user = await AuthService(db).register(data)
    return ok(AuthService(db).build_user_out(user), "Account created")


@router.post("/login", summary="Log in and receive access + refresh tokens")
async def login(data: LoginIn, db: DB):
    return ok(await AuthService(db).login(data))


@router.post("/refresh", summary="Rotate the refresh token")
async def refresh(data: RefreshIn, db: DB):
    return ok(await AuthService(db).refresh(data.refresh_token))


@router.get("/me", summary="Return current authenticated user profile and authoritative role")
async def me(db: DB, user: CurrentUser):
    return ok(AuthService(db).build_user_me_out(user))


@router.post("/qa-workspace-audit", summary="Record staging QA workspace navigation audit entry")
async def qa_workspace_audit(data: QaWorkspaceAuditIn, db: DB, user: CurrentUser):
    if not get_settings().is_staging_qa_user(user):
        raise Forbidden("Staging QA workspace audit is restricted to authorized QA accounts")
    await AuditService(db).log(
        user_id=user.id,
        action="QA_WORKSPACE_SWITCH",
        entity_type="Workspace",
        entity_id=data.workspace_id,
        metadata={"target_path": data.target_path},
    )
    return ok({"logged": True})


@router.post("/logout", summary="Revoke a refresh token")
async def logout(data: RefreshIn, db: DB):
    await AuthService(db).logout(data.refresh_token)
    return ok(None, "Logged out")
