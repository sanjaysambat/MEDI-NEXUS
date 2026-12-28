"""MediNexus AI API v2 - Structured Clinical Coding (ICD-10, SNOMED CT, LOINC) Schemas."""

from datetime import datetime
from enum import Enum
import uuid

from pydantic import BaseModel, ConfigDict, Field


class TerminologySystemKey(str, Enum):
    ICD10 = "ICD10"
    SNOMED_CT = "SNOMED_CT"
    LOINC = "LOINC"


class CodedEntityType(str, Enum):
    DIAGNOSIS = "DIAGNOSIS"
    PROCEDURE = "PROCEDURE"
    OBSERVATION = "OBSERVATION"
    LAB_TEST = "LAB_TEST"
    LAB_RESULT = "LAB_RESULT"


class TerminologyCodeSystemOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    system_key: str
    system_uri: str
    name: str
    version: str
    publisher: str
    license_required: bool
    dataset_status: str
    license_notice: str
    imported_concept_count: int = 0


class TerminologyConceptCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    system_key: TerminologySystemKey
    code: str = Field(..., min_length=2, max_length=64)
    version: str = Field(..., min_length=1, max_length=64)
    display: str = Field(..., min_length=2, max_length=300)
    concept_domain: CodedEntityType
    source_reference: str = Field(..., min_length=3, max_length=255)


class TerminologyConceptOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    code_system_id: uuid.UUID
    system_key: str
    code: str
    version: str
    display: str
    concept_domain: str
    is_active: bool
    source_reference: str
    created_at: datetime


class ClinicalCodeLinkCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    entity_type: CodedEntityType
    entity_id: uuid.UUID
    system_key: TerminologySystemKey
    code: str = Field(..., min_length=2, max_length=64)
    code_version: str | None = Field(default=None, min_length=1, max_length=64)
    display: str = Field(..., min_length=2, max_length=300)


class ClinicalCodeLinkOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    patient_id: uuid.UUID | None = None
    entity_type: str
    entity_id: uuid.UUID
    system_key: str
    system_uri: str
    code: str
    code_version: str
    display: str
    concept_id: uuid.UUID | None = None
    verification_status: str
    created_by_user_id: uuid.UUID | None = None
    created_at: datetime


class TerminologyCatalogSearchResponse(BaseModel):
    items: list[TerminologyConceptOut]
    total: int
    license_notices: list[dict[str, str]]
