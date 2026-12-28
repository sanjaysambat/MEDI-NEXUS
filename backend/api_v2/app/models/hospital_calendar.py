"""MediNexus AI API v2 - Hospital Calendar Exception Database Model.

Stores institutional calendar exceptions such as public holidays, facility maintenance,
or emergency closures that affect practitioners affiliated with the hospital.
"""

from datetime import date
from typing import TYPE_CHECKING
import uuid

from sqlalchemy import Boolean, Date, ForeignKey, Index, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, IdMixin, TimestampMixin

if TYPE_CHECKING:
    from app.models.hospital import Hospital


class HospitalCalendarException(Base, IdMixin, TimestampMixin):
    """Hospital facility calendar exception matching 'hospital_calendar_exceptions' table."""

    __tablename__ = "hospital_calendar_exceptions"

    hospital_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("hospital_profiles.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    exception_date: Mapped[date] = mapped_column(Date, index=True, nullable=False)
    reason: Mapped[str] = mapped_column(String(255), nullable=False)
    exception_type: Mapped[str] = mapped_column(String(40), default="HOLIDAY", nullable=False)
    is_closed: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    # Relationships
    hospital: Mapped["Hospital"] = relationship("Hospital", lazy="selectin")

    __table_args__ = (
        Index("ix_hospital_calendar_date", "hospital_id", "exception_date"),
    )
