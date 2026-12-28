"""MediNexus AI API v2 - Multidisciplinary Clinical Care Plan Schemas."""

from datetime import date, datetime
from enum import Enum
import uuid

from pydantic import BaseModel, ConfigDict, Field


class CarePlanStatus(str, Enum):
    DRAFT = "DRAFT"
    ACTIVE = "ACTIVE"
    ON_HOLD = "ON_HOLD"
    COMPLETED = "COMPLETED"
    CLOSED = "CLOSED"
    CANCELLED = "CANCELLED"


class CarePlanItemType(str, Enum):
    GOAL = "GOAL"
    INTERVENTION = "INTERVENTION"


class CarePlanItemStatus(str, Enum):
    PLANNED = "PLANNED"
    IN_PROGRESS = "IN_PROGRESS"
    ACHIEVED = "ACHIEVED"
    MET = "MET"
    NOT_MET = "NOT_MET"
    DISCONTINUED = "DISCONTINUED"


class CarePlanItemCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    item_type: CarePlanItemType
    title: str = Field(..., min_length=2, max_length=250)
    description: str | None = Field(default=None, max_length=2000)
    responsible_user_id: uuid.UUID | None = None
    responsible_role: str | None = Field(default=None, max_length=40)
    target_date: date | None = None


class CarePlanItemUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str | None = Field(default=None, min_length=2, max_length=250)
    description: str | None = Field(default=None, max_length=2000)
    responsible_user_id: uuid.UUID | None = None
    responsible_role: str | None = Field(default=None, max_length=40)
    target_date: date | None = None
    status: CarePlanItemStatus | None = None
    outcome_notes: str | None = Field(default=None, max_length=2000)


class CarePlanItemOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    care_plan_id: uuid.UUID
    item_type: str
    title: str
    description: str | None = None
    responsible_user_id: uuid.UUID | None = None
    responsible_role: str | None = None
    target_date: date | None = None
    status: str
    outcome_notes: str | None = None
    completed_at: datetime | None = None
    completed_by_user_id: uuid.UUID | None = None
    created_at: datetime
    updated_at: datetime


class CarePlanCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    patient_id: uuid.UUID
    hospital_id: uuid.UUID | None = None
    admission_id: uuid.UUID | None = None
    title: str = Field(..., min_length=3, max_length=200)
    clinical_summary: str | None = Field(default=None, max_length=4000)
    primary_diagnosis_code: str | None = Field(default=None, max_length=64)
    priority: str = Field(default="ROUTINE", max_length=20)
    start_date: date
    review_date: date | None = None
    care_team_user_ids: list[uuid.UUID] = Field(default_factory=list)
    items: list[CarePlanItemCreate] = Field(default_factory=list)


class CarePlanUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str | None = Field(default=None, min_length=3, max_length=200)
    clinical_summary: str | None = Field(default=None, max_length=4000)
    primary_diagnosis_code: str | None = Field(default=None, max_length=64)
    status: CarePlanStatus | None = None
    priority: str | None = Field(default=None, max_length=20)
    review_date: date | None = None
    outcome_summary: str | None = Field(default=None, max_length=4000)
    care_team_user_ids: list[uuid.UUID] | None = None
    expected_version: int | None = Field(default=None, ge=1)


class CarePlanCloseIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    outcome_summary: str = Field(..., min_length=5, max_length=4000)
    final_status: CarePlanStatus = CarePlanStatus.CLOSED


class CarePlanOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    patient_id: uuid.UUID
    hospital_id: uuid.UUID | None = None
    lead_doctor_id: uuid.UUID | None = None
    admission_id: uuid.UUID | None = None
    title: str
    clinical_summary: str | None = None
    primary_diagnosis_code: str | None = None
    status: str
    priority: str
    start_date: date
    review_date: date | None = None
    closed_at: datetime | None = None
    outcome_summary: str | None = None
    care_team_user_ids: list[str] | None = None
    created_by_user_id: uuid.UUID | None = None
    closed_by_user_id: uuid.UUID | None = None
    version: int
    items: list[CarePlanItemOut] = []
    created_at: datetime
    updated_at: datetime
