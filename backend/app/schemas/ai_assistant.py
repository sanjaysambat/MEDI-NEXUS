import uuid
from datetime import date, datetime
from typing import Literal

from pydantic import Field, HttpUrl, field_validator

from app.schemas.common import CamelModel

AssistantMode = Literal[
    "GENERAL",
    "PATIENT_RECORD",
    "LAB_REPORT",
    "MEDICATION_INFORMATION",
    "DOCTOR_CLINICAL_DRAFT",
]


class AIConversationCreate(CamelModel):
    mode: AssistantMode = "GENERAL"
    title: str | None = Field(None, min_length=1, max_length=200)
    appointment_id: uuid.UUID | None = None

    @field_validator("title")
    @classmethod
    def title_not_blank(cls, value: str | None) -> str | None:
        if value is not None and not value.strip():
            raise ValueError("Title must not be blank")
        return value.strip() if value else value


class AIConversationRename(CamelModel):
    title: str = Field(min_length=1, max_length=200)

    @field_validator("title")
    @classmethod
    def title_not_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Title must not be blank")
        return value.strip()


class AIMessageCreate(CamelModel):
    content: str = Field(min_length=1, max_length=4000)

    @field_validator("content")
    @classmethod
    def content_not_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Message must not be blank")
        return value.strip()


class AIContextConsent(CamelModel):
    granted: bool


class AIKnowledgeDocumentCreate(CamelModel):
    title: str = Field(min_length=3, max_length=300)
    source_url: HttpUrl
    source_type: Literal[
        "GOVERNMENT_HEALTH",
        "CLINICAL_GUIDELINE",
        "PEER_REVIEWED",
        "INSTITUTION_APPROVED",
        "MEDICATION_INFORMATION",
    ]
    publisher: str = Field(min_length=2, max_length=200)
    publication_date: date | None = None
    version: str = Field(min_length=1, max_length=100)
    language: str = Field(default="en", min_length=2, max_length=20)
    category: str = Field(min_length=2, max_length=100)
    specialty: str | None = Field(None, max_length=100)
    effective_date: date | None = None
    expires_at: date | None = None
    source_text: str = Field(min_length=40, max_length=1_000_000)
    supersedes_id: uuid.UUID | None = None

    @field_validator("source_url")
    @classmethod
    def require_https_source(cls, value: HttpUrl) -> HttpUrl:
        if value.scheme != "https":
            raise ValueError("Trusted knowledge sources must use HTTPS")
        return value

    @field_validator("title", "publisher", "version", "language", "category")
    @classmethod
    def metadata_not_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Knowledge metadata must not be blank")
        return value.strip()


class AIConversationOut(CamelModel):
    id: uuid.UUID
    topic: str | None
    mode: AssistantMode
    status: str
    created_at: datetime
    updated_at: datetime


class AIMessageOut(CamelModel):
    id: uuid.UUID
    sender: str
    content: str
    message_metadata: dict | None
    created_at: datetime


class AIProviderStatus(CamelModel):
    configured: bool
    reachable: bool
    provider: str
    model: str | None
    embedding_model: str | None
    retrieval_ready: bool
    verified_knowledge_documents: int
    limitations: list[str]


class AIKnowledgeDocumentSummary(CamelModel):
    id: uuid.UUID
    title: str
    source_url: str
    source_type: str
    publisher: str
    publication_date: date | None
    version: str
    language: str
    category: str
    specialty: str | None
    trust_level: str
    effective_date: date | None
    expires_at: date | None
    content_hash: str
    status: str
    submitted_by_user_id: uuid.UUID
    verified_by_user_id: uuid.UUID | None
    verified_at: datetime | None
    supersedes_id: uuid.UUID | None
    chunk_count: int
    created_at: datetime
    updated_at: datetime


class AIKnowledgeDocumentListOut(CamelModel):
    items: list[AIKnowledgeDocumentSummary]
    total: int
    limit: int
    offset: int

