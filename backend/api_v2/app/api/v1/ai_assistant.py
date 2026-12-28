"""MediNexus AI API v2 - Local Ollama Conversational Assistant & RAG Knowledge Router."""

from typing import Annotated
import uuid

from fastapi import APIRouter, Depends, Query, status
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import get_current_user, require_roles
from app.db.session import get_db
from app.models.user import Role, User
from app.schemas.ai_assistant import (
    AIConversationCreate,
    AIConversationOut,
    AIConversationRename,
    AIContextConsent,
    AIContextConsentOut,
    AIKnowledgeDocumentCreate,
    AIKnowledgeDocumentListOut,
    AIKnowledgeDocumentSummary,
    AIMessageCreate,
    AIMessageOut,
    AIMessageTurnOut,
    AIProviderStatus,
)
from app.services.ai_assistant import AIAssistantService
from app.services.ai_provider import LocalAIProvider, build_local_ai_provider

router = APIRouter()


def get_local_ai_provider() -> LocalAIProvider | None:
    """FastAPI dependency returning the local Ollama provider (overridable in tests)."""
    return build_local_ai_provider()


@router.get(
    "/assistant/status",
    response_model=AIProviderStatus,
    status_code=status.HTTP_200_OK,
    summary="Inspect Local Ollama Runtime & RAG Status",
)
async def get_assistant_status(
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
    provider: Annotated[LocalAIProvider | None, Depends(get_local_ai_provider)],
) -> AIProviderStatus:
    service = AIAssistantService(db, provider=provider)
    return await service.get_provider_status()


@router.get(
    "/assistant/context-consent",
    response_model=AIContextConsentOut,
    status_code=status.HTTP_200_OK,
    summary="Read Patient AI Personal Context Consent",
)
async def get_context_consent(
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
    provider: Annotated[LocalAIProvider | None, Depends(get_local_ai_provider)],
) -> AIContextConsentOut:
    service = AIAssistantService(db, provider=provider)
    return await service.get_context_consent(user=current_user)


@router.put(
    "/assistant/context-consent",
    response_model=AIContextConsentOut,
    status_code=status.HTTP_200_OK,
    summary="Grant or Revoke Patient AI Personal Context Consent",
)
async def set_context_consent(
    payload: AIContextConsent,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
    provider: Annotated[LocalAIProvider | None, Depends(get_local_ai_provider)],
) -> AIContextConsentOut:
    service = AIAssistantService(db, provider=provider)
    return await service.set_context_consent(user=current_user, granted=payload.granted)


@router.get(
    "/assistant/conversations",
    response_model=list[AIConversationOut],
    status_code=status.HTTP_200_OK,
    summary="List User AI Conversations",
)
async def list_conversations(
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
    provider: Annotated[LocalAIProvider | None, Depends(get_local_ai_provider)],
) -> list[AIConversationOut]:
    service = AIAssistantService(db, provider=provider)
    return await service.list_conversations(user=current_user)


@router.post(
    "/assistant/conversations",
    response_model=AIConversationOut,
    status_code=status.HTTP_201_CREATED,
    summary="Create AI Assistant Conversation",
)
async def create_conversation(
    payload: AIConversationCreate,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
    provider: Annotated[LocalAIProvider | None, Depends(get_local_ai_provider)],
) -> AIConversationOut:
    service = AIAssistantService(db, provider=provider)
    return await service.create_conversation(user=current_user, payload=payload)


@router.patch(
    "/assistant/conversations/{conversation_id}",
    response_model=AIConversationOut,
    status_code=status.HTTP_200_OK,
    summary="Rename AI Assistant Conversation",
)
async def rename_conversation(
    conversation_id: uuid.UUID,
    payload: AIConversationRename,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
    provider: Annotated[LocalAIProvider | None, Depends(get_local_ai_provider)],
) -> AIConversationOut:
    service = AIAssistantService(db, provider=provider)
    return await service.rename_conversation(
        user=current_user,
        conversation_id=conversation_id,
        payload=payload,
    )


@router.post(
    "/assistant/conversations/{conversation_id}/archive",
    response_model=AIConversationOut,
    status_code=status.HTTP_200_OK,
    summary="Archive AI Assistant Conversation",
)
async def archive_conversation(
    conversation_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
    provider: Annotated[LocalAIProvider | None, Depends(get_local_ai_provider)],
) -> AIConversationOut:
    service = AIAssistantService(db, provider=provider)
    return await service.archive_conversation(
        user=current_user,
        conversation_id=conversation_id,
    )


@router.delete(
    "/assistant/conversations/{conversation_id}",
    status_code=status.HTTP_200_OK,
    summary="Delete AI Assistant Conversation",
)
async def delete_conversation(
    conversation_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
    provider: Annotated[LocalAIProvider | None, Depends(get_local_ai_provider)],
) -> dict[str, str]:
    service = AIAssistantService(db, provider=provider)
    return await service.delete_conversation(
        user=current_user,
        conversation_id=conversation_id,
    )


@router.get(
    "/assistant/conversations/{conversation_id}/messages",
    response_model=list[AIMessageOut],
    status_code=status.HTTP_200_OK,
    summary="List Messages in an AI Conversation",
)
async def list_messages(
    conversation_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
    provider: Annotated[LocalAIProvider | None, Depends(get_local_ai_provider)],
) -> list[AIMessageOut]:
    service = AIAssistantService(db, provider=provider)
    return await service.list_messages(
        user=current_user,
        conversation_id=conversation_id,
    )


@router.post(
    "/assistant/conversations/{conversation_id}/messages",
    response_model=AIMessageTurnOut,
    status_code=status.HTTP_200_OK,
    summary="Send Prompt & Receive Grounded Local Ollama Response",
)
async def send_message(
    conversation_id: uuid.UUID,
    payload: AIMessageCreate,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
    provider: Annotated[LocalAIProvider | None, Depends(get_local_ai_provider)],
) -> AIMessageTurnOut:
    service = AIAssistantService(db, provider=provider)
    return await service.send_message(
        user=current_user,
        conversation_id=conversation_id,
        payload=payload,
    )


@router.post(
    "/assistant/conversations/{conversation_id}/messages/stream",
    status_code=status.HTTP_200_OK,
    summary="Stream Grounded Local Ollama Response (SSE)",
)
async def stream_message(
    conversation_id: uuid.UUID,
    payload: AIMessageCreate,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
    provider: Annotated[LocalAIProvider | None, Depends(get_local_ai_provider)],
) -> StreamingResponse:
    service = AIAssistantService(db, provider=provider)
    return StreamingResponse(
        service.stream_message_events(
            user=current_user,
            conversation_id=conversation_id,
            payload=payload,
        ),
        media_type="text/event-stream",
    )


@router.post(
    "/knowledge/documents",
    response_model=AIKnowledgeDocumentSummary,
    status_code=status.HTTP_201_CREATED,
    summary="Ingest Clinical Reference Document into Local pgvector RAG Store",
)
async def create_knowledge_document(
    payload: AIKnowledgeDocumentCreate,
    current_user: Annotated[
        User,
        Depends(require_roles(Role.DOCTOR, Role.HOSPITAL_ADMIN, Role.SYSTEM_ADMIN)),
    ],
    db: Annotated[AsyncSession, Depends(get_db)],
    provider: Annotated[LocalAIProvider | None, Depends(get_local_ai_provider)],
) -> AIKnowledgeDocumentSummary:
    service = AIAssistantService(db, provider=provider)
    return await service.create_knowledge_document(user=current_user, payload=payload)


@router.get(
    "/knowledge/documents",
    response_model=AIKnowledgeDocumentListOut,
    status_code=status.HTTP_200_OK,
    summary="List Curated RAG Knowledge Documents",
)
async def list_knowledge_documents(
    current_user: Annotated[
        User,
        Depends(require_roles(Role.DOCTOR, Role.HOSPITAL_ADMIN, Role.SYSTEM_ADMIN)),
    ],
    db: Annotated[AsyncSession, Depends(get_db)],
    provider: Annotated[LocalAIProvider | None, Depends(get_local_ai_provider)],
    status_filter: str | None = Query(default=None, alias="status"),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
) -> AIKnowledgeDocumentListOut:
    service = AIAssistantService(db, provider=provider)
    return await service.list_knowledge_documents(
        user=current_user,
        status_filter=status_filter,
        limit=limit,
        offset=offset,
    )


@router.post(
    "/knowledge/documents/{document_id}/verify",
    response_model=AIKnowledgeDocumentSummary,
    status_code=status.HTTP_200_OK,
    summary="Verify Curated RAG Knowledge Document for Retrieval",
)
async def verify_knowledge_document(
    document_id: uuid.UUID,
    current_user: Annotated[
        User,
        Depends(require_roles(Role.HOSPITAL_ADMIN, Role.SYSTEM_ADMIN)),
    ],
    db: Annotated[AsyncSession, Depends(get_db)],
    provider: Annotated[LocalAIProvider | None, Depends(get_local_ai_provider)],
) -> AIKnowledgeDocumentSummary:
    service = AIAssistantService(db, provider=provider)
    return await service.verify_knowledge_document(
        user=current_user,
        document_id=document_id,
    )
