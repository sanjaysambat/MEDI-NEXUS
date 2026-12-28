"""MediNexus AI API v2 - User, Role, and Authentication Database Models.

Reuses the exact schema, table names, and constraints of the existing MediNexus
database to ensure 100% data compatibility with zero schema drift.
"""

from datetime import datetime
import enum
import uuid

from sqlalchemy import Boolean, DateTime, Enum, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, IdMixin, TimestampMixin


class Role(str, enum.Enum):
    """System-wide RBAC role catalog."""

    PATIENT = "PATIENT"
    DOCTOR = "DOCTOR"
    HOSPITAL_ADMIN = "HOSPITAL_ADMIN"
    LAB_ADMIN = "LAB_ADMIN"
    PHARMACY_ADMIN = "PHARMACY_ADMIN"
    INSURANCE_AGENT = "INSURANCE_AGENT"
    SYSTEM_ADMIN = "SYSTEM_ADMIN"
    NURSE = "NURSE"
    PARAMEDIC = "PARAMEDIC"
    RADIOLOGIST = "RADIOLOGIST"
    HR_ADMIN = "HR_ADMIN"
    QUALITY_ADMIN = "QUALITY_ADMIN"


# All 15 workspaces map to these 12 platform role keys (the 7 canonical DB roles
# plus 5 governance/clinical specialist workspace keys enabled only in isolated
# staging/development QA unified sessions, never in production).
QA_UNIFIED_WORKSPACE_ROLES: tuple[str, ...] = (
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
)


class User(Base, IdMixin, TimestampMixin):
    """User account model matching legacy 'users' table exactly."""

    __tablename__ = "users"

    email: Mapped[str] = mapped_column(String(255), unique=True, index=True, nullable=False)
    hashed_password: Mapped[str] = mapped_column(String(255), nullable=False)
    full_name: Mapped[str] = mapped_column(String(200), nullable=False)
    phone: Mapped[str | None] = mapped_column(String(32), nullable=True)
    role: Mapped[Role] = mapped_column(
        Enum(Role, native_enum=False, length=30),
        index=True,
        nullable=False,
    )
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    email_verified: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    failed_logins: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    locked_until: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    role_assignments: Mapped[list["UserRoleAssociation"]] = relationship(
        back_populates="user",
        cascade="all, delete-orphan",
        lazy="selectin",
    )

    @property
    def is_qa_unified(self) -> bool:
        """Transient flag indicating active environment-gated staging QA elevation."""
        return bool(getattr(self, "_qa_unified_active", False))

    @property
    def effective_role(self) -> Role:
        """Return active workspace Role override during staging QA sessions, else persistent DB role."""
        if self.is_qa_unified:
            override = getattr(self, "_qa_workspace_role", None)
            if isinstance(override, Role):
                return override
            if isinstance(override, str) and override.strip():
                try:
                    return Role(override.strip().upper())
                except ValueError:
                    pass
        return self.role

    @property
    def roles_list(self) -> list[str]:
        """Return unified list of user roles (primary role + explicit role associations)."""
        roles: set[str] = set()
        if self.role:
            primary = self.role.value if hasattr(self.role, "value") else str(self.role)
            roles.add(primary)
        if self.role_assignments:
            for assignment in self.role_assignments:
                if assignment.role and assignment.role.name:
                    assigned = (
                        assignment.role.name.value
                        if hasattr(assignment.role.name, "value")
                        else str(assignment.role.name)
                    )
                    roles.add(assigned)
        if self.is_qa_unified:
            roles.update(QA_UNIFIED_WORKSPACE_ROLES)
        return sorted(roles)


class RefreshToken(Base, IdMixin, TimestampMixin):
    """Refresh token storage matching legacy 'refresh_tokens' table exactly."""

    __tablename__ = "refresh_tokens"

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    jti_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    revoked: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class RoleCatalog(Base, IdMixin, TimestampMixin):
    """Role catalog matching legacy 'roles' table exactly."""

    __tablename__ = "roles"

    name: Mapped[Role] = mapped_column(
        Enum(Role, native_enum=False, length=30),
        unique=True,
        index=True,
        nullable=False,
    )
    description: Mapped[str | None] = mapped_column(String(255), nullable=True)

    assignments: Mapped[list["UserRoleAssociation"]] = relationship(
        back_populates="role",
        cascade="all, delete-orphan",
        lazy="selectin",
    )


class UserRoleAssociation(Base, IdMixin, TimestampMixin):
    """Join table matching legacy 'user_roles' table exactly."""

    __tablename__ = "user_roles"

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    role_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("roles.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )

    user: Mapped["User"] = relationship(back_populates="role_assignments")
    role: Mapped[RoleCatalog] = relationship(back_populates="assignments", lazy="selectin")

    __table_args__ = (
        UniqueConstraint("user_id", "role_id", name="uq_user_roles"),
    )
