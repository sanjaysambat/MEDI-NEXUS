"""MediNexus AI API v2 - Authentication Service.

Orchestrates user registration, credential validation, token rotation,
profile management, password changes, and timing-attack protections.
"""

from datetime import timedelta
import uuid

from fastapi import HTTPException, status
import jwt
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.security import (
    create_access_token,
    create_refresh_token,
    decode_token,
    hash_jti,
    hash_password,
    verify_dummy,
    verify_password,
)
from app.db.base import utcnow
from app.models.audit import AuditLog
from app.models.user import RefreshToken, Role, User
from app.schemas.auth import (
    ChangePasswordRequest,
    LoginRequest,
    LogoutRequest,
    MessageResponse,
    ProfileUpdateRequest,
    PUBLIC_REGISTRATION_ROLES,
    RefreshRequest,
    RegisterRequest,
    TokenResponse,
    UserProfileResponse,
    UserResponse,
    WorkspaceAuditRequest,
)


class AuthService:
    """Authentication, profile, and token lifecycle management service."""

    def __init__(self, db: AsyncSession):
        self.db = db
        self.settings = get_settings()

    async def register(self, data: RegisterRequest) -> UserResponse:
        """Register a new user account with role guardrails and duplicate email prevention."""
        # Enforce role guardrails
        if data.role not in PUBLIC_REGISTRATION_ROLES:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Role '{data.role.value if hasattr(data.role, 'value') else data.role}' cannot be self-registered",
            )

        # Normalize email
        email_clean = data.email.lower().strip()

        # Prevent duplicate email registration
        stmt = select(User).where(User.email == email_clean, User.deleted_at.is_(None))
        result = await self.db.execute(stmt)
        existing_user = result.scalar_one_or_none()

        if existing_user is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="An account with this email already exists",
            )

        # Hash password using Argon2id
        hashed = hash_password(data.password)

        new_user = User(
            email=email_clean,
            hashed_password=hashed,
            full_name=data.full_name.strip(),
            phone=data.phone.strip() if data.phone else None,
            role=data.role,
            is_active=True,
            email_verified=False,
        )

        self.db.add(new_user)
        await self.db.commit()
        await self.db.refresh(new_user)

        return UserResponse(
            id=new_user.id,
            email=new_user.email,
            full_name=new_user.full_name,
            role=new_user.role,
            is_active=new_user.is_active,
            email_verified=new_user.email_verified,
            phone=new_user.phone,
        )

    async def login(self, data: LoginRequest) -> TokenResponse:
        """Authenticate user by email and password, returning access and refresh tokens."""
        email_clean = data.email.lower().strip()
        stmt = select(User).where(User.email == email_clean, User.deleted_at.is_(None))
        result = await self.db.execute(stmt)
        user = result.scalar_one_or_none()

        if user is None:
            # Timing mitigation for unknown accounts
            verify_dummy(data.password)
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid email or password",
                headers={"WWW-Authenticate": "Bearer"},
            )

        # Check account lockout
        if user.locked_until and user.locked_until > utcnow():
            raise HTTPException(
                status_code=status.HTTP_423_LOCKED,
                detail="Too many failed attempts. Account is temporarily locked.",
            )

        # Verify password hash
        if not verify_password(user.hashed_password, data.password):
            user.failed_logins += 1
            if user.failed_logins >= self.settings.MAX_FAILED_LOGINS:
                user.locked_until = utcnow() + timedelta(minutes=self.settings.LOCKOUT_MINUTES)
                user.failed_logins = 0
            self.db.add(
                AuditLog(
                    user_id=user.id,
                    action="LOGIN_FAILED",
                    entity_type="auth_session",
                    entity_id=str(user.id),
                    log_metadata={"failed_logins": user.failed_logins, "locked": bool(user.locked_until)},
                )
            )
            await self.db.commit()
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid email or password",
                headers={"WWW-Authenticate": "Bearer"},
            )

        # Check user active state
        if not user.is_active:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Account is deactivated",
                headers={"WWW-Authenticate": "Bearer"},
            )

        # Reset failed login count on success
        user.failed_logins = 0
        user.locked_until = None

        # Issue minimal technical tokens; authoritative roles are served via /auth/me & DB
        access_token = create_access_token(user.id)
        refresh_token_str, jti = create_refresh_token(user.id)

        token_record = RefreshToken(
            user_id=user.id,
            jti_hash=hash_jti(jti),
            expires_at=utcnow() + timedelta(days=self.settings.REFRESH_TOKEN_DAYS),
            revoked=False,
        )
        self.db.add(token_record)

        if self.settings.is_qa_unified_email(user.email):
            self.db.add(
                AuditLog(
                    user_id=user.id,
                    action="QA_UNIFIED_LOGIN",
                    entity_type="auth_session",
                    entity_id=str(user.id),
                    log_metadata={"qa_unified": True, "environment": self.settings.ENVIRONMENT},
                )
            )

        await self.db.commit()

        return TokenResponse(
            access_token=access_token,
            refresh_token=refresh_token_str,
            token_type="bearer",
        )

    async def refresh(self, data: RefreshRequest) -> TokenResponse:
        """Validate and rotate refresh token, issuing a new token pair."""
        try:
            payload = decode_token(data.refresh_token, expected_type="refresh")
            jti = payload.get("jti")
            sub = payload.get("sub")
            if not jti or not sub:
                raise ValueError("Missing JTI or subject")
        except (jwt.InvalidTokenError, ValueError):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid or expired refresh token",
                headers={"WWW-Authenticate": "Bearer"},
            )

        target_hash = hash_jti(jti)
        stmt = select(RefreshToken).where(RefreshToken.jti_hash == target_hash)
        result = await self.db.execute(stmt)
        token_record = result.scalar_one_or_none()

        if token_record is None or token_record.expires_at < utcnow():
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid or expired refresh token",
                headers={"WWW-Authenticate": "Bearer"},
            )

        # Token reuse detection
        if token_record.revoked:
            await self.db.execute(
                update(RefreshToken)
                .where(RefreshToken.user_id == token_record.user_id)
                .values(revoked=True)
            )
            await self.db.commit()
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Refresh token has been revoked",
                headers={"WWW-Authenticate": "Bearer"},
            )

        # Atomic single-use token consumption prevents concurrent replay races
        consume_stmt = (
            update(RefreshToken)
            .where(RefreshToken.id == token_record.id, RefreshToken.revoked.is_(False))
            .values(revoked=True)
        )
        consume_res = await self.db.execute(consume_stmt)
        if (consume_res.rowcount or 0) != 1:
            await self.db.execute(
                update(RefreshToken)
                .where(RefreshToken.user_id == token_record.user_id)
                .values(revoked=True)
            )
            await self.db.commit()
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Refresh token has been revoked",
                headers={"WWW-Authenticate": "Bearer"},
            )

        # Ensure user is still valid and active
        user = await self.db.get(User, uuid.UUID(sub))
        if user is None or not user.is_active or user.deleted_at is not None:
            await self.db.commit()
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="User account is unavailable",
                headers={"WWW-Authenticate": "Bearer"},
            )

        # Issue rotated token pair (minimal technical claims)
        new_access = create_access_token(user.id)
        new_refresh, new_jti = create_refresh_token(user.id)

        new_token_record = RefreshToken(
            user_id=user.id,
            jti_hash=hash_jti(new_jti),
            expires_at=utcnow() + timedelta(days=self.settings.REFRESH_TOKEN_DAYS),
            revoked=False,
        )
        self.db.add(new_token_record)
        await self.db.commit()

        return TokenResponse(
            access_token=new_access,
            refresh_token=new_refresh,
            token_type="bearer",
        )

    def get_profile(self, user: User) -> UserProfileResponse:
        """Return safe user profile model without sensitive internals."""
        return UserProfileResponse(
            id=user.id,
            email=user.email,
            full_name=user.full_name,
            phone=user.phone,
            role=user.role,
            roles=user.roles_list,
            is_active=user.is_active,
            email_verified=user.email_verified,
            created_at=user.created_at,
        )

    async def update_profile(self, user: User, data: ProfileUpdateRequest) -> UserProfileResponse:
        """Update only safe, self-editable user profile attributes."""
        if data.full_name is not None:
            user.full_name = data.full_name.strip()
        if data.phone is not None:
            user.phone = data.phone.strip() if data.phone else None

        await self.db.commit()
        await self.db.refresh(user)
        return self.get_profile(user)

    async def change_password(self, user: User, data: ChangePasswordRequest) -> MessageResponse:
        """Change user password, verifying current credentials and revoking active refresh sessions."""
        if not verify_password(user.hashed_password, data.current_password):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Incorrect current password",
            )

        if data.new_password == data.current_password:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="New password cannot be identical to current password",
            )

        # Update password hash
        user.hashed_password = hash_password(data.new_password)

        # Revoke existing refresh tokens for security
        await self.db.execute(
            update(RefreshToken)
            .where(RefreshToken.user_id == user.id)
            .values(revoked=True)
        )
        await self.db.commit()

        return MessageResponse(
            message="Password changed successfully. Please log in with your new password."
        )

    async def logout(
        self,
        data: LogoutRequest | None = None,
        current_user: User | None = None,
    ) -> MessageResponse:
        """Revoke presented refresh token (or all sessions for authenticated user) cleanly."""
        revoked_any = False

        if data and data.refresh_token:
            try:
                payload = decode_token(data.refresh_token, expected_type="refresh")
                jti = payload.get("jti")
                sub = payload.get("sub")
                if jti:
                    target_hash = hash_jti(jti)
                    await self.db.execute(
                        update(RefreshToken)
                        .where(RefreshToken.jti_hash == target_hash)
                        .values(revoked=True)
                    )
                    revoked_any = True
                if data.revoke_all and sub:
                    user_uuid = uuid.UUID(str(sub))
                    await self.db.execute(
                        update(RefreshToken)
                        .where(RefreshToken.user_id == user_uuid)
                        .values(revoked=True)
                    )
            except (jwt.InvalidTokenError, ValueError, TypeError):
                # Do not leak token state on logout when refresh token is already malformed/expired
                pass

        if current_user is not None and (not revoked_any or (data and data.revoke_all)):
            await self.db.execute(
                update(RefreshToken)
                .where(RefreshToken.user_id == current_user.id)
                .values(revoked=True)
            )

        await self.db.commit()
        return MessageResponse(message="Logged out successfully")

    async def record_qa_workspace_access(
        self,
        current_user: User,
        data: WorkspaceAuditRequest,
    ) -> MessageResponse:
        """Record an auditable QA workspace navigation entry strictly for staging QA sessions."""
        if not current_user.is_qa_unified:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Staging QA workspace audit endpoint requires an authorized staging QA account",
            )
        self.db.add(
            AuditLog(
                user_id=current_user.id,
                action="QA_UNIFIED_WORKSPACE_ACCESS",
                entity_type="workspace",
                entity_id=data.workspace_id.strip()[:80],
                log_metadata={
                    "target_path": data.target_path.strip()[:160],
                    "environment": self.settings.ENVIRONMENT,
                    "qa_unified": True,
                },
            )
        )
        await self.db.commit()
        return MessageResponse(message="QA workspace access recorded")
