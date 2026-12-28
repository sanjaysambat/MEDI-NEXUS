"""MediNexus AI API v2 - Authentication & Profile Endpoints.

Handles user registration, login, token refresh, current user inspection,
profile retrieval/updates, and password changes.
"""

from typing import Annotated

from fastapi import APIRouter, Body, Depends, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.context import get_request_id
from app.core.dependencies import get_current_user, get_optional_current_user
from app.core.rate_limit import rate_limiter
from app.db.session import get_db
from app.models.user import User
from app.schemas.auth import (
    ChangePasswordRequest,
    LoginRequest,
    LogoutRequest,
    MessageResponse,
    ProfileUpdateRequest,
    ProtectedTestResponse,
    RefreshRequest,
    RegisterRequest,
    TokenResponse,
    UserMeResponse,
    UserProfileResponse,
    UserResponse,
    WorkspaceAuditRequest,
)
from app.services.auth import AuthService

router = APIRouter()


def _extract_client_ip(request: Request) -> str:
    """Resolve client IP safely, trusting X-Forwarded-For only from configured trusted proxies."""
    peer_host = request.client.host if request.client else "unknown"
    trusted = set(get_settings().TRUSTED_PROXY_IPS or ["127.0.0.1", "::1", "testclient"])
    if peer_host in trusted:
        forwarded = request.headers.get("X-Forwarded-For", "").strip()
        if forwarded:
            first_hop = forwarded.split(",")[0].strip()
            if first_hop:
                return first_hop
    return peer_host or "unknown"


@router.post(
    "/register",
    response_model=UserResponse,
    status_code=status.HTTP_201_CREATED,
    summary="User Registration",
    description="Register a new patient or doctor account with role guardrails and duplicate email protection.",
)
async def register(
    request: Request,
    data: RegisterRequest,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> UserResponse:
    """Create a new user account with public role restrictions and sliding-window rate limiting."""
    client_ip = _extract_client_ip(request)
    await rate_limiter.enforce_async(
        f"auth:register:ip:{client_ip}",
        limit=15,
        window_seconds=300,
        dedup_token=get_request_id(),
    )
    service = AuthService(db)
    return await service.register(data)


@router.post(
    "/login",
    response_model=TokenResponse,
    status_code=status.HTTP_200_OK,
    summary="User Login",
    description="Authenticate with email and password to receive access and refresh tokens.",
)
async def login(
    request: Request,
    data: LoginRequest,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> TokenResponse:
    """Authenticate user credentials with rate-limit + lockout protection and issue JWT token pair."""
    client_ip = _extract_client_ip(request)
    email_key = data.email.lower().strip()
    dedup = get_request_id()
    acct_bucket = f"auth:login:acct:{client_ip}:{email_key}"

    await rate_limiter.enforce_async(acct_bucket, limit=10, window_seconds=60, dedup_token=dedup)
    await rate_limiter.enforce_async(f"auth:login:ip:{client_ip}", limit=40, window_seconds=60, dedup_token=dedup)

    service = AuthService(db)
    token_response = await service.login(data)
    await rate_limiter.clear_async(acct_bucket)
    return token_response


@router.post(
    "/refresh",
    response_model=TokenResponse,
    status_code=status.HTTP_200_OK,
    summary="Refresh Access Token",
    description="Rotate the refresh token and obtain a fresh access token.",
)
async def refresh(
    request: Request,
    data: RefreshRequest,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> TokenResponse:
    """Rotate an existing valid refresh token with rate limiting and concurrency protection."""
    client_ip = _extract_client_ip(request)
    await rate_limiter.enforce_async(
        f"auth:refresh:ip:{client_ip}",
        limit=30,
        window_seconds=60,
        dedup_token=get_request_id(),
    )
    service = AuthService(db)
    return await service.refresh(data)


@router.post(
    "/logout",
    response_model=MessageResponse,
    status_code=status.HTTP_200_OK,
    summary="User Logout",
    description="Revoke presented refresh token (or active user sessions) cleanly.",
)
async def logout(
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[User | None, Depends(get_optional_current_user)],
    data: LogoutRequest | None = Body(default=None),
) -> MessageResponse:
    """Revoke refresh tokens on logout."""
    service = AuthService(db)
    return await service.logout(data=data, current_user=current_user)


@router.get(
    "/me",
    response_model=UserMeResponse,
    status_code=status.HTTP_200_OK,
    summary="Current Authenticated User Profile",
    description="Returns the profile and role details of the authenticated user without sensitive data.",
)
async def get_me(
    current_user: Annotated[User, Depends(get_current_user)],
) -> UserMeResponse:
    """Return profile details for the authenticated user."""
    return UserMeResponse(
        id=current_user.id,
        email=current_user.email,
        full_name=current_user.full_name,
        role=current_user.role,
        roles=current_user.roles_list,
        is_active=current_user.is_active,
        email_verified=current_user.email_verified,
        phone=current_user.phone,
        qa_unified=current_user.is_qa_unified,
    )


@router.post(
    "/qa-workspace-audit",
    response_model=MessageResponse,
    status_code=status.HTTP_200_OK,
    summary="Audit Staging QA Workspace Switch",
    description="Records an explicit non-PHI audit entry when an authorized staging QA user accesses a workspace.",
)
async def audit_qa_workspace_access(
    data: WorkspaceAuditRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> MessageResponse:
    """Audit staging QA workspace navigation without weakling production RBAC."""
    service = AuthService(db)
    return await service.record_qa_workspace_access(current_user, data)


@router.get(
    "/profile",
    response_model=UserProfileResponse,
    status_code=status.HTTP_200_OK,
    summary="Get User Profile",
    description="Retrieve the profile of the currently authenticated user.",
)
async def get_profile(
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> UserProfileResponse:
    """Return full safe profile information for the authenticated user."""
    service = AuthService(db)
    return service.get_profile(current_user)


@router.patch(
    "/profile",
    response_model=UserProfileResponse,
    status_code=status.HTTP_200_OK,
    summary="Update User Profile",
    description="Update permitted self-editable fields (full_name, phone) for the authenticated user.",
)
async def update_profile(
    data: ProfileUpdateRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> UserProfileResponse:
    """Update profile attributes for the authenticated user."""
    service = AuthService(db)
    return await service.update_profile(current_user, data)


@router.post(
    "/change-password",
    response_model=MessageResponse,
    status_code=status.HTTP_200_OK,
    summary="Change Password",
    description="Change password for the authenticated user and revoke active refresh tokens.",
)
async def change_password(
    data: ChangePasswordRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> MessageResponse:
    """Change user password after verifying current credentials."""
    service = AuthService(db)
    return await service.change_password(current_user, data)


@router.get(
    "/protected-test",
    response_model=ProtectedTestResponse,
    status_code=status.HTTP_200_OK,
    summary="Protected Test Endpoint",
    description="Demonstrates authentication and role retrieval for authorized requests.",
)
async def protected_test(
    current_user: Annotated[User, Depends(get_current_user)],
) -> ProtectedTestResponse:
    """Simple verification route confirming that authentication was successful."""
    return ProtectedTestResponse(
        message="Authentication successful",
        user_id=current_user.id,
        email=current_user.email,
        roles=current_user.roles_list,
    )
