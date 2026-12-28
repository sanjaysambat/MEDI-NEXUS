import uuid

from sqlalchemy import Boolean, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, IdMixin, TimestampMixin


class HospitalDepartment(Base, IdMixin, TimestampMixin):
    __tablename__ = "hospital_departments"
    hospital_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("hospital_profiles.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(120), index=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    head_doctor_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("doctor_profiles.id", ondelete="SET NULL"), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)


class HospitalService(Base, IdMixin, TimestampMixin):
    __tablename__ = "hospital_services"
    hospital_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("hospital_profiles.id", ondelete="CASCADE"), index=True)
    service_type: Mapped[str] = mapped_column(String(60))  # consultation, diagnostics, surgery, imaging, emergency, laboratory, pharmacy
    name: Mapped[str] = mapped_column(String(200))
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    procedure_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("medical_procedures.id", ondelete="SET NULL"), nullable=True, index=True
    )
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
