import uuid

from pydantic import EmailStr, Field, field_validator

from app.models.user import Role
from app.schemas.common import CamelModel

PUBLIC_ROLES = {Role.PATIENT, Role.DOCTOR}


class RegisterIn(CamelModel):
    full_name: str = Field(min_length=2, max_length=200)
    email: EmailStr
    password: str = Field(min_length=10, max_length=128)
    phone: str | None = None
    role: Role = Role.PATIENT

    @field_validator("role")
    @classmethod
    def _public_only(cls, v: Role) -> Role:
        if v not in PUBLIC_ROLES:  # hospital/lab/admin accounts are provisioned by an admin
            raise ValueError("This role cannot self-register")
        return v


class LoginIn(CamelModel):
    email: EmailStr
    password: str


class RefreshIn(CamelModel):
    refresh_token: str


class UserOut(CamelModel):
    id: uuid.UUID
    email: EmailStr
    full_name: str
    role: Role
    email_verified: bool
    roles: list[str] = []
    qa_unified: bool = False


class UserMeOut(UserOut):
    is_active: bool


class QaWorkspaceAuditIn(CamelModel):
    workspace_id: str = Field(min_length=1, max_length=64)
    target_path: str = Field(min_length=1, max_length=200)


class TokenOut(CamelModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    user: UserOut
