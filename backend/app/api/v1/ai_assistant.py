import uuid

from fastapi import APIRouter, Query

from app.core.dependencies import DB, CurrentUser
from app.schemas.ai_assistant import (
    AIContextConsent,
    AIConversationCreate,
    AIConversationOut,
    AIConversationRename,
    AIKnowledgeDocumentCreate,
    AIKnowledgeDocumentListOut,
    AIKnowledgeDocumentSummary,
    AIMessageCreate,
    AIMessageOut,
)
from app.schemas.common import ok
from app.services.ai_assistant import AIAssistantService

router = APIRouter(prefix="/ai", tags=["AI Assistant"])


@router.get("/assistant/status")
async def provider_status(db: DB, user: CurrentUser):
    return ok(await AIAssistantService(db).provider_status(user))


@router.get("/assistant/context-consent")
async def context_consent(db: DB, user: CurrentUser):
    return ok(await AIAssistantService(db).context_consent(user))


@router.put("/assistant/context-consent")
async def set_context_consent(data: AIContextConsent, db: DB, user: CurrentUser):
    return ok(await AIAssistantService(db).set_context_consent(user, data.granted))


@router.get("/assistant/conversations")
async def list_conversations(db: DB, user: CurrentUser):
    items = await AIAssistantService(db).list_conversations(user)
    return ok([AIConversationOut.model_validate(item) for item in items])


@router.post("/assistant/conversations", status_code=201)
async def create_conversation(data: AIConversationCreate, db: DB, user: CurrentUser):
    conversation = await AIAssistantService(db).create_conversation(user, data)
    return ok(AIConversationOut.model_validate(conversation))


@router.get("/assistant/conversations/{conversation_id}")
async def get_conversation(conversation_id: uuid.UUID, db: DB, user: CurrentUser):
    conversation = await AIAssistantService(db).conversation(user, conversation_id)
    return ok(AIConversationOut.model_validate(conversation))


@router.patch("/assistant/conversations/{conversation_id}")
async def rename_conversation(
    conversation_id: uuid.UUID,
    data: AIConversationRename,
    db: DB,
    user: CurrentUser,
):
    conversation = await AIAssistantService(db).rename(
        user, conversation_id, data.title
    )
    return ok(AIConversationOut.model_validate(conversation))


@router.post("/assistant/conversations/{conversation_id}/archive")
async def archive_conversation(conversation_id: uuid.UUID, db: DB, user: CurrentUser):
    conversation = await AIAssistantService(db).archive(user, conversation_id)
    return ok(AIConversationOut.model_validate(conversation))


@router.delete("/assistant/conversations/{conversation_id}")
async def delete_conversation(conversation_id: uuid.UUID, db: DB, user: CurrentUser):
    await AIAssistantService(db).delete_conversation(user, conversation_id)
    return ok({"deleted": True})


@router.get("/assistant/conversations/{conversation_id}/messages")
async def list_messages(conversation_id: uuid.UUID, db: DB, user: CurrentUser):
    items = await AIAssistantService(db).messages(user, conversation_id)
    return ok([AIMessageOut.model_validate(item) for item in items])


@router.post("/assistant/conversations/{conversation_id}/messages", status_code=201)
async def send_message(
    conversation_id: uuid.UUID,
    data: AIMessageCreate,
    db: DB,
    user: CurrentUser,
):
    _, assistant_message = await AIAssistantService(db).send_message(
        user, conversation_id, data.content
    )
    return ok(AIMessageOut.model_validate(assistant_message))


@router.get("/knowledge/documents")
async def list_documents(
    db: DB,
    user: CurrentUser,
    status: str | None = Query(None, max_length=30),
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0),
):
    items, total = await AIAssistantService(db).list_knowledge_documents(
        user, status=status, limit=limit, offset=offset
    )
    return ok(
        AIKnowledgeDocumentListOut(
            items=[AIKnowledgeDocumentSummary.model_validate(item) for item in items],
            total=total,
            limit=limit,
            offset=offset,
        )
    )


@router.post("/knowledge/documents", status_code=201)
async def ingest_document(
    data: AIKnowledgeDocumentCreate, db: DB, user: CurrentUser
):
    document = await AIAssistantService(db).ingest_knowledge(user, data)
    return ok(
        {
            "id": document.id,
            "title": document.title,
            "status": document.status,
            "trustLevel": document.trust_level,
            "contentHash": document.content_hash,
        },
        "Knowledge document indexed and pending independent verification",
    )


@router.post("/knowledge/documents/{document_id}/verify")
async def verify_document(document_id: uuid.UUID, db: DB, user: CurrentUser):
    document = await AIAssistantService(db).approve_knowledge(user, document_id)
    return ok(
        {
            "id": document.id,
            "title": document.title,
            "status": document.status,
            "trustLevel": document.trust_level,
            "verifiedAt": document.verified_at,
        },
        "Knowledge source verified for retrieval",
    )
