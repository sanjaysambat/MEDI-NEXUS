import enum
import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, Enum, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, IdMixin, TimestampMixin


class Role(str, enum.Enum):
    PATIENT = "PATIENT"
    DOCTOR = "DOCTOR"
    HOSPITAL_ADMIN = "HOSPITAL_ADMIN"
    LAB_ADMIN = "LAB_ADMIN"
    PHARMACY_ADMIN = "PHARMACY_ADMIN"
    INSURANCE_AGENT = "INSURANCE_AGENT"
    SYSTEM_ADMIN = "SYSTEM_ADMIN"


class User(Base, IdMixin, TimestampMixin):
    __tablename__ = "users"
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    hashed_password: Mapped[str] = mapped_column(String(255))
    full_name: Mapped[str] = mapped_column(String(200))
    phone: Mapped[str | None] = mapped_column(String(32))
    role: Mapped[Role] = mapped_column(Enum(Role, native_enum=False, length=30), index=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    email_verified: Mapped[bool] = mapped_column(Boolean, default=False)
    failed_logins: Mapped[int] = mapped_column(Integer, default=0)
    locked_until: Mapped[datetime | None] = mapped_column(DateTime)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime)
    role_assignments: Mapped[list["UserRoleAssociation"]] = relationship(back_populates="user", cascade="all, delete-orphan")


class RefreshToken(Base, IdMixin, TimestampMixin):
    __tablename__ = "refresh_tokens"
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    jti_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime)
    revoked: Mapped[bool] = mapped_column(Boolean, default=False)


class RoleCatalog(Base, IdMixin, TimestampMixin):
    __tablename__ = "roles"
    name: Mapped[Role] = mapped_column(Enum(Role, native_enum=False, length=30), unique=True, index=True)
    description: Mapped[str | None] = mapped_column(String(255), nullable=True)
    assignments: Mapped[list["UserRoleAssociation"]] = relationship(back_populates="role", cascade="all, delete-orphan")


class UserRoleAssociation(Base, IdMixin, TimestampMixin):
    __tablename__ = "user_roles"
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    role_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("roles.id", ondelete="CASCADE"), index=True)
    user: Mapped["User"] = relationship(back_populates="role_assignments")
    role: Mapped[RoleCatalog] = relationship(back_populates="assignments")
    __table_args__ = (UniqueConstraint("user_id", "role_id", name="uq_user_roles"),)
