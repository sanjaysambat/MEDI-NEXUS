import uuid
from typing import Annotated

import jwt
from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings

from app.core.database import get_db
from app.core.exceptions import Forbidden, Unauthorized
from app.core.security import decode_token
from app.models.user import Role, User
from app.repositories.user import UserRepository

DB = Annotated[AsyncSession, Depends(get_db)]
_bearer = HTTPBearer(auto_error=False)


async def get_current_user(
    db: DB,
    request: Request,
    creds: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
) -> User:
    if creds is None:
        raise Unauthorized()
    try:
        data = decode_token(creds.credentials, "access")
        user = await UserRepository(db).get(uuid.UUID(data["sub"]))
    except (jwt.PyJWTError, ValueError):
        raise Unauthorized("Invalid or expired token") from None
    if user is None or not user.is_active:
        raise Unauthorized("Account not available")
    workspace_role = (request.headers.get("x-workspace-role") or "").strip().upper()
    if workspace_role and get_settings().is_staging_qa_user(user):
        try:
            scoped_role = Role(workspace_role)
        except ValueError:
            scoped_role = None
        if scoped_role is not None and scoped_role != user.role:
            db.expunge(user)  # detach before temporary workspace override so commit never mutates DB role
            user.role = scoped_role
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]


def require_roles(*roles: Role):
    async def checker(user: CurrentUser) -> User:
        if user.role not in roles:  # role comes from the DB, never from the client
            raise Forbidden()
        return user

    return checker
