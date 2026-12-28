import uuid
from datetime import timedelta

import jwt
from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.exceptions import AppError, Unauthorized
from app.core.security import (
    create_access_token,
    create_refresh_token,
    decode_token,
    hash_jti,
    hash_password,
    verify_password,
)
from app.models.base import utcnow
from app.models.profiles import DoctorProfile, PatientProfile
from app.models.user import RefreshToken, Role, User
from app.repositories.user import UserRepository
from app.schemas.auth import LoginIn, RegisterIn, TokenOut, UserMeOut, UserOut
from app.services.audit import AuditService

_DUMMY = hash_password("not-a-real-password")  # equalises timing for unknown emails
_QA_WORKSPACE_ROLES = [
    "PATIENT",
    "DOCTOR",
    "HOSPITAL_ADMIN",
    "LAB_ADMIN",
    "PHARMACY_ADMIN",
    "INSURANCE_AGENT",
    "SYSTEM_ADMIN",
    "NURSE",
    "PARAMEDIC",
    "RADIOLOGIST",
    "HR_ADMIN",
    "QUALITY_ADMIN",
]


class AuthService:
    def __init__(self, db: AsyncSession):
        self.db, self.users, self.s = db, UserRepository(db), get_settings()

    async def register(self, data: RegisterIn) -> User:
        email = data.email.strip().lower()
        if await self.users.by_email(email):
            raise AppError("EMAIL_EXISTS", "An account with this email already exists", 409)
        user = await self.users.add(User(email=email, hashed_password=hash_password(data.password),
                                         full_name=data.full_name, phone=data.phone, role=data.role))
        if user.role == Role.PATIENT:
            await self.users.add(PatientProfile(user_id=user.id))
        elif user.role == Role.DOCTOR:  # verification stays PENDING until an admin verifies
            await self.users.add(DoctorProfile(user_id=user.id, specialty="Unspecified"))
        await self.db.commit()
        return user

    def build_user_out(self, user: User) -> UserOut:
        is_qa = self.s.is_staging_qa_user(user)
        return UserOut(
            id=user.id,
            email=user.email,
            full_name=user.full_name,
            role=user.role,
            email_verified=user.email_verified,
            roles=list(_QA_WORKSPACE_ROLES) if is_qa else [user.role.value],
            qa_unified=is_qa,
        )

    def build_user_me_out(self, user: User) -> UserMeOut:
        base = self.build_user_out(user)
        return UserMeOut(**base.model_dump(), is_active=user.is_active)

    async def _issue(self, user: User) -> TokenOut:
        refresh, jti = create_refresh_token(user.id)
        await self.users.add(RefreshToken(user_id=user.id, jti_hash=hash_jti(jti),
                                          expires_at=utcnow() + timedelta(days=self.s.refresh_token_days)))
        return TokenOut(
            access_token=create_access_token(user.id),
            refresh_token=refresh,
            user=self.build_user_out(user),
        )

    async def login(self, data: LoginIn) -> TokenOut:
        user = await self.users.by_email(data.email.strip().lower())
        if user is None:
            verify_password(_DUMMY, data.password)
            raise Unauthorized("Invalid email or password")
        if user.locked_until and user.locked_until > utcnow():
            raise AppError("ACCOUNT_LOCKED", "Too many failed attempts. Try again later.", 423)
        if user.locked_until and user.locked_until <= utcnow():
            user.locked_until = None
        if not verify_password(user.hashed_password, data.password):
            user.failed_logins += 1
            if user.failed_logins >= self.s.max_failed_logins:
                user.locked_until, user.failed_logins = utcnow() + timedelta(minutes=self.s.lockout_minutes), 0
            await self.db.commit()  # persist the counter even though we raise
            raise Unauthorized("Invalid email or password")
        if not user.is_active:
            raise Unauthorized("Account not available")
        user.failed_logins, user.locked_until = 0, None
        return await self._issue(user)

    async def unlock_user_account(self, actor: User, target_user_id: uuid.UUID) -> User:
        """Clear lockout state for a user and record an administrative audit event."""
        target = await self.users.get(target_user_id)
        if target is None or target.deleted_at is not None:
            raise AppError("RESOURCE_NOT_FOUND", "User account was not found", 404)
        had_lockout = bool(target.locked_until) or target.failed_logins > 0
        target.failed_logins = 0
        target.locked_until = None
        await AuditService(self.db).log(
            user_id=actor.id,
            action="USER_ACCOUNT_UNLOCKED",
            entity_type="User",
            entity_id=str(target.id),
            metadata={"cleared_lockout": had_lockout},
        )
        await self.db.commit()
        return target

    async def refresh(self, token: str) -> TokenOut:
        try:
            data = decode_token(token, "refresh")
        except jwt.PyJWTError:
            raise Unauthorized("Invalid refresh token") from None
        row = await self.users.token(hash_jti(data["jti"]))
        if row is None or row.expires_at < utcnow():
            raise Unauthorized("Invalid refresh token")
        if row.revoked:  # reuse of a rotated token: revoke all sessions for this user
            await self.db.execute(update(RefreshToken).where(RefreshToken.user_id == row.user_id).values(revoked=True))
            await self.db.commit()
            raise Unauthorized("Refresh token reuse detected")
        row.revoked = True
        user = await self.users.get(uuid.UUID(data["sub"]))
        if user is None or not user.is_active:
            raise Unauthorized("Account not available")
        return await self._issue(user)

    async def logout(self, token: str) -> None:
        try:
            row = await self.users.token(hash_jti(decode_token(token, "refresh")["jti"]))
        except jwt.PyJWTError:
            return
        if row:
            row.revoked = True
