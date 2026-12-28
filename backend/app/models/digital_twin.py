import enum
import uuid

from sqlalchemy import JSON, Enum, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, IdMixin, TimestampMixin


class DigitalTwinStatus(str, enum.Enum):
    HEALTHY = "HEALTHY"
    MONITORING = "MONITORING"
    AT_RISK = "AT_RISK"
    INSUFFICIENT_DATA = "INSUFFICIENT_DATA"


class DigitalTwinSnapshot(Base, IdMixin, TimestampMixin):
    __tablename__ = "digital_twin_snapshots"

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    patient_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("patient_profiles.id", ondelete="SET NULL"), nullable=True, index=True)
    status: Mapped[str] = mapped_column(Enum(DigitalTwinStatus, native_enum=False, length=30), default=DigitalTwinStatus.INSUFFICIENT_DATA, index=True)
    summary_json: Mapped[dict] = mapped_column(JSON, default=dict)
    evidence_json: Mapped[dict] = mapped_column(JSON, default=dict)
    world_model_json: Mapped[dict] = mapped_column(JSON, default=dict)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)


class DigitalTwinScenarioRun(Base, IdMixin, TimestampMixin):
    __tablename__ = "digital_twin_scenario_runs"

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    patient_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("patient_profiles.id", ondelete="SET NULL"), nullable=True, index=True)
    scenario_name: Mapped[str] = mapped_column(String(120), index=True)
    scenario_input_json: Mapped[dict] = mapped_column(JSON, default=dict)
    outcome_json: Mapped[dict] = mapped_column(JSON, default=dict)
    safety_status: Mapped[str] = mapped_column(String(30), default="READ_ONLY")
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
