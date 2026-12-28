"""MediNexus AI API v2 - Authentication & RBAC Dependencies.

Provides reusable FastAPI dependencies for user extraction and role-based access control.
"""

from typing import Annotated
import uuid

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
import jwt
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.security import decode_token
from app.db.session import get_db
from app.models.user import Role, User

bearer_scheme = HTTPBearer(
    auto_error=False,
    scheme_name="BearerAuth",
    description="Bearer token authentication using JWT",
)


def _apply_staging_qa_context(user: User, request: Request | None) -> User:
    """Apply transient staging QA elevation strictly for allowlisted accounts in non-production."""
    settings = get_settings()
    if settings.is_qa_unified_email(user.email):
        user._qa_unified_active = True  # type: ignore[attr-defined]
        if request is not None:
            raw_ws_role = request.headers.get("X-Workspace-Role", "").strip().upper()
            if raw_ws_role:
                try:
                    user._qa_workspace_role = Role(raw_ws_role)  # type: ignore[attr-defined]
                except ValueError:
                    pass
    else:
        user._qa_unified_active = False  # type: ignore[attr-defined]
        user._qa_workspace_role = None  # type: ignore[attr-defined]
    return user


async def get_current_user(
    db: Annotated[AsyncSession, Depends(get_db)],
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)],
    request: Request,
) -> User:
    """Extract and validate the currently authenticated user from Bearer JWT."""
    if credentials is None or not credentials.credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Not authenticated",
            headers={"WWW-Authenticate": "Bearer"},
        )

    try:
        payload = decode_token(credentials.credentials, expected_type="access")
        user_id_str = payload.get("sub")
        if not user_id_str:
            raise ValueError("Token missing subject claim")
        user_id = uuid.UUID(user_id_str)
    except (jwt.InvalidTokenError, ValueError, TypeError):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired token",
            headers={"WWW-Authenticate": "Bearer"},
        )

    user = await db.get(User, user_id)
    if user is None or user.deleted_at is not None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User account not found",
            headers={"WWW-Authenticate": "Bearer"},
        )

    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Inactive user account",
            headers={"WWW-Authenticate": "Bearer"},
        )

    return _apply_staging_qa_context(user, request)


async def get_current_active_user(
    current_user: Annotated[User, Depends(get_current_user)],
) -> User:
    """Dependency ensuring the user is active."""
    return current_user


def require_roles(*allowed_roles: Role | str):
    """Reusable RBAC dependency enforcing that the user has at least one of the allowed roles.

    Usage:
        @router.get("/doctors-only", dependencies=[Depends(require_roles(Role.DOCTOR))])
    """
    allowed_set = {
        r.value if hasattr(r, "value") else str(r)
        for r in allowed_roles
    }

    def role_checker(
        current_user: Annotated[User, Depends(get_current_user)],
    ) -> User:
        user_roles = set(current_user.roles_list)
        if not (user_roles & allowed_set):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Insufficient permissions for this resource",
            )
        return current_user

    return role_checker


async def get_optional_current_user(
    db: Annotated[AsyncSession, Depends(get_db)],
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)],
    request: Request,
) -> User | None:
    """Extract authenticated user if Bearer token present, otherwise return None without raising 401."""
    if credentials is None or not credentials.credentials:
        return None

    try:
        payload = decode_token(credentials.credentials, expected_type="access")
        user_id_str = payload.get("sub")
        if not user_id_str:
            return None
        user_id = uuid.UUID(user_id_str)
    except Exception:
        return None

    user = await db.get(User, user_id)
    if user is None or user.deleted_at is not None or not user.is_active:
        return None

    return _apply_staging_qa_context(user, request)

