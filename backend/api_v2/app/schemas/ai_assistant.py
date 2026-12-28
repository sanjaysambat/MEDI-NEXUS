"""MediNexus AI API v2 - Conversational AI Assistant, Local Ollama & RAG Schemas."""

from datetime import date, datetime
from typing import Any, Literal
import uuid

from pydantic import AliasChoices, BaseModel, ConfigDict, Field, HttpUrl, field_validator

AssistantMode = Literal[
    "GENERAL",
    "PATIENT_RECORD",
    "LAB_REPORT",
    "MEDICATION_INFORMATION",
    "DOCTOR_CLINICAL_DRAFT",
]


class AIConversationCreate(BaseModel):
    """Payload to open a new local AI assistant conversation."""

    model_config = ConfigDict(populate_by_name=True, extra="forbid")

    mode: AssistantMode = "GENERAL"
    title: str | None = Field(default=None, min_length=1, max_length=200)
    appointment_id: uuid.UUID | None = Field(
        default=None,
        validation_alias=AliasChoices("appointment_id", "appointmentId"),
    )

    @field_validator("title")
    @classmethod
    def title_not_blank(cls, value: str | None) -> str | None:
        if value is not None and not value.strip():
            raise ValueError("Title must not be blank")
        return value.strip() if value else value


class AIConversationRename(BaseModel):
    """Payload to rename an existing AI conversation."""

    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=1, max_length=200)

    @field_validator("title")
    @classmethod
    def title_not_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Title must not be blank")
        return value.strip()


class AIMessageCreate(BaseModel):
    """Payload to submit a user prompt to an existing AI conversation."""

    model_config = ConfigDict(extra="forbid")

    content: str = Field(min_length=1, max_length=4000)

    @field_validator("content")
    @classmethod
    def content_not_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Message must not be blank")
        return value.strip()


class AIContextConsent(BaseModel):
    """Patient AI personal-context consent update."""

    model_config = ConfigDict(extra="forbid")

    granted: bool


class AIContextConsentOut(BaseModel):
    """Serialized patient AI personal-context consent status."""

    model_config = ConfigDict(from_attributes=True)

    consent_type: str
    granted: bool


class AIKnowledgeDocumentCreate(BaseModel):
    """Payload for submitting curated clinical knowledge for RAG ingestion."""

    model_config = ConfigDict(populate_by_name=True, extra="forbid")

    title: str = Field(min_length=3, max_length=300)
    source_url: HttpUrl = Field(validation_alias=AliasChoices("source_url", "sourceUrl"))
    source_type: Literal[
        "GOVERNMENT_HEALTH",
        "CLINICAL_GUIDELINE",
        "PEER_REVIEWED",
        "INSTITUTION_APPROVED",
        "MEDICATION_INFORMATION",
    ] = Field(validation_alias=AliasChoices("source_type", "sourceType"))
    publisher: str = Field(min_length=2, max_length=200)
    publication_date: date | None = Field(
        default=None,
        validation_alias=AliasChoices("publication_date", "publicationDate"),
    )
    version: str = Field(min_length=1, max_length=100)
    language: str = Field(default="en", min_length=2, max_length=20)
    category: str = Field(min_length=2, max_length=100)
    specialty: str | None = Field(default=None, max_length=100)
    effective_date: date | None = Field(
        default=None,
        validation_alias=AliasChoices("effective_date", "effectiveDate"),
    )
    expires_at: date | None = Field(
        default=None,
        validation_alias=AliasChoices("expires_at", "expiresAt"),
    )
    source_text: str = Field(
        min_length=40,
        max_length=1_000_000,
        validation_alias=AliasChoices("source_text", "sourceText"),
    )
    supersedes_id: uuid.UUID | None = Field(
        default=None,
        validation_alias=AliasChoices("supersedes_id", "supersedesId"),
    )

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


class AIConversationOut(BaseModel):
    """Serialized conversation metadata."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    topic: str | None
    mode: AssistantMode
    status: str
    context_appointment_id: uuid.UUID | None = None
    created_at: datetime
    updated_at: datetime


class AIMessageOut(BaseModel):
    """Serialized conversation message turn including RAG citations and safety flags."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    conversation_id: uuid.UUID | None = None
    sender: str
    content: str
    message_metadata: dict[str, Any] | None = None
    created_at: datetime


class AIMessageTurnOut(BaseModel):
    """Response wrapper containing the persisted user message and assistant reply."""

    conversation_id: uuid.UUID
    user_message: AIMessageOut
    assistant_message: AIMessageOut


class AIProviderStatus(BaseModel):
    """Truthful local Ollama runtime & pgvector RAG diagnostics."""

    configured: bool
    reachable: bool
    available: bool
    provider: str
    base_url: str | None = None
    model: str | None = None
    selected_model: str | None = None
    embedding_model: str | None = None
    embedding_dimensions: int = 768
    embedding_ready: bool = False
    chat_model_available: bool = False
    embedding_model_available: bool = False
    installed_models: list[str] = Field(default_factory=list)
    retrieval_ready: bool = False
    knowledge_retrieval_status: str = "offline"
    verified_knowledge_documents: int = 0
    verified_knowledge_chunks: int = 0
    status_detail: str = ""
    limitations: list[str] = Field(default_factory=list)


class AIKnowledgeDocumentSummary(BaseModel):
    """Serialized knowledge document record without raw source_text payload."""

    model_config = ConfigDict(from_attributes=True)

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


class AIKnowledgeDocumentListOut(BaseModel):
    """Paginated listing of AI knowledge documents."""

    items: list[AIKnowledgeDocumentSummary]
    total: int
    limit: int
    offset: int
