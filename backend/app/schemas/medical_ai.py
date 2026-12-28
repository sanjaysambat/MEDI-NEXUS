import uuid
from typing import Any, Literal

from pydantic import Field, field_validator

from app.schemas.common import CamelModel


class MedicalAIReviewInput(CamelModel):
    decision: Literal["ACCEPTED", "REJECTED", "MODIFIED"]
    notes: str | None = Field(default=None, max_length=2000)
    modifications: dict[str, Any] = Field(default_factory=dict)

    @field_validator("notes")
    @classmethod
    def strip_notes(cls, value: str | None) -> str | None:
        if value is not None and not value.strip():
            return None
        return value.strip() if value else value

    @field_validator("modifications")
    @classmethod
    def bound_modifications(cls, value: dict[str, Any]) -> dict[str, Any]:
        if len(value) > 100 or len(str(value)) > 20_000:
            raise ValueError("Review modifications exceed the allowed size")
        return value


class MedicalReportChatInput(CamelModel):
    question: str = Field(min_length=1, max_length=2000)

    @field_validator("question")
    @classmethod
    def strip_question(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("Question cannot be empty")
        return stripped


class MedicalDocumentOut(CamelModel):
    id: uuid.UUID
    file_name: str
    document_type: str
    mime_type: str | None
    file_size: int | None
    uploaded_at: Any
    status: str
    is_image: bool


class MedicalAIJobOut(CamelModel):
    id: uuid.UUID
    document_id: uuid.UUID
    job_type: str
    status: str
    stage: str
    attempts: int
    error_code: str | None
    created_at: Any
    updated_at: Any
