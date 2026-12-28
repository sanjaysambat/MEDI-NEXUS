"""MediNexus AI API v2 - Authentication & Profile Pydantic Schemas.

Strict validation for registration, login, token refresh, profile inspection/update,
and password modification.
Passwords, password hashes, and sensitive PHI are strictly excluded from response models.
"""

from datetime import datetime
from typing import Annotated
import uuid

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

from app.core.security import validate_password_strength
from app.models.user import Role

# Permitted roles for public self-registration
PUBLIC_REGISTRATION_ROLES = {Role.PATIENT, Role.DOCTOR}


class RegisterRequest(BaseModel):
    """Payload for public user self-registration."""

    model_config = ConfigDict(extra="forbid")

    email: EmailStr
    password: str = Field(min_length=8, max_length=128, description="Strong user password")
    full_name: str = Field(min_length=2, max_length=200, description="Full legal name")
    phone: str | None = Field(default=None, max_length=32, description="Contact phone number")
    role: Role = Field(default=Role.PATIENT, description="Requested role (PATIENT or DOCTOR)")

    @field_validator("password")
    @classmethod
    def validate_password_complexity(cls, v: str) -> str:
        return validate_password_strength(v)

    @field_validator("role")
    @classmethod
    def validate_role_eligibility(cls, v: Role) -> Role:
        if v not in PUBLIC_REGISTRATION_ROLES:
            raise ValueError(
                f"Role '{v.value if hasattr(v, 'value') else v}' is privileged and cannot be self-registered"
            )
        return v


class UserResponse(BaseModel):
    """Safe representation of a newly registered user account."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    email: EmailStr
    full_name: str
    role: Role
    is_active: bool
    email_verified: bool
    phone: str | None = None


class LoginRequest(BaseModel):
    """Credentials payload for user login."""

    model_config = ConfigDict(extra="forbid")

    email: EmailStr
    password: str = Field(min_length=1, max_length=128, description="User plaintext password")


class TokenResponse(BaseModel):
    """Standard OAuth2 / JWT bearer token response."""

    access_token: str
    refresh_token: str
    token_type: str = "bearer"


class RefreshRequest(BaseModel):
    """Payload for rotating refresh token."""

    model_config = ConfigDict(extra="forbid")

    refresh_token: str = Field(min_length=10, description="Valid refresh JWT")


class LogoutRequest(BaseModel):
    """Payload for logging out and revoking refresh token sessions."""

    model_config = ConfigDict(extra="forbid")

    refresh_token: str | None = Field(default=None, description="Refresh JWT to revoke")
    revoke_all: bool = Field(default=False, description="Revoke all active refresh sessions for this user")


class UserMeResponse(BaseModel):
    """Safe user profile response for /auth/me."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    email: EmailStr
    full_name: str
    role: Role
    roles: list[str]
    is_active: bool
    email_verified: bool
    phone: str | None = None
    qa_unified: bool = False


class WorkspaceAuditRequest(BaseModel):
    """Payload to record an explicit audit log entry on QA workspace switch."""

    model_config = ConfigDict(extra="forbid")

    workspace_id: str = Field(min_length=1, max_length=64)
    target_path: str = Field(min_length=1, max_length=200)


class UserProfileResponse(BaseModel):
    """Detailed safe profile response for /auth/profile."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    email: EmailStr
    full_name: str
    phone: str | None = None
    role: Role
    roles: list[str]
    is_active: bool
    email_verified: bool
    created_at: datetime | None = None


class ProfileUpdateRequest(BaseModel):
    """Permitted self-editable fields for authenticated profile update."""

    model_config = ConfigDict(extra="forbid")

    full_name: str | None = Field(default=None, min_length=2, max_length=200)
    phone: str | None = Field(default=None, max_length=32)


class ChangePasswordRequest(BaseModel):
    """Payload for authenticated password change."""

    model_config = ConfigDict(extra="forbid")

    current_password: str = Field(min_length=1, max_length=128, description="Current plaintext password")
    new_password: str = Field(min_length=8, max_length=128, description="New strong password")

    @field_validator("new_password")
    @classmethod
    def validate_new_password_complexity(cls, v: str) -> str:
        return validate_password_strength(v)


class MessageResponse(BaseModel):
    """Generic status and message response."""

    message: str


class ProtectedTestResponse(BaseModel):
    """Test response demonstrating successful authenticated access."""

    message: str = "Authentication successful"
    user_id: uuid.UUID
    email: str
    roles: list[str]
