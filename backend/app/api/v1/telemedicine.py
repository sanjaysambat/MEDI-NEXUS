import uuid
from datetime import datetime

from fastapi import APIRouter, Query

from app.core.dependencies import CurrentUser, DB
from app.schemas.common import ok, paged
from app.schemas.telemedicine import (
    ConversationCreate,
    MessageCreate,
    TelemedicineClinicalNoteIn,
    TelemedicineSessionCreate,
)
from app.services.telemedicine import TelemedicineService

router = APIRouter(tags=["Telemedicine and Secure Communication"])


@router.get("/telemedicine/provider-status")
async def provider_status(db: DB, user: CurrentUser):
    return ok(await TelemedicineService(db).provider_status())


@router.get("/telemedicine/appointments")
async def eligible_appointments(
    db: DB,
    user: CurrentUser,
    page: int = Query(1, ge=1),
    limit: int = Query(20, ge=1, le=100),
):
    items, total = await TelemedicineService(db).appointments(user, page, limit)
    return paged(items, page, limit, total)


@router.post("/telemedicine/sessions", status_code=201)
async def create_session(
    data: TelemedicineSessionCreate, db: DB, user: CurrentUser
):
    result = await TelemedicineService(db).create_session(user, data.appointment_id)
    return ok(result, "Telemedicine session created for the scheduled appointment")


@router.get("/telemedicine/my-sessions")
async def my_sessions(
    db: DB,
    user: CurrentUser,
    page: int = Query(1, ge=1),
    limit: int = Query(20, ge=1, le=100),
):
    items, total = await TelemedicineService(db).my_sessions(user, page, limit)
    return paged(items, page, limit, total)


@router.get("/telemedicine/sessions/{session_id}")
async def get_session(session_id: uuid.UUID, db: DB, user: CurrentUser):
    result = await TelemedicineService(db).get_session(user, session_id)
    return ok(result)


@router.post("/telemedicine/sessions/{session_id}/join")
async def join_session(session_id: uuid.UUID, db: DB, user: CurrentUser):
    result = await TelemedicineService(db).join_session(user, session_id)
    return ok(result, "Consultation authorization issued")


@router.post("/telemedicine/sessions/{session_id}/leave")
async def leave_session(session_id: uuid.UUID, db: DB, user: CurrentUser):
    return ok(await TelemedicineService(db).leave_session(user, session_id))


@router.post("/telemedicine/sessions/{session_id}/end")
async def end_session(session_id: uuid.UUID, db: DB, user: CurrentUser):
    return ok(await TelemedicineService(db).end_session(user, session_id))


@router.get("/telemedicine/sessions/{session_id}/clinical-note")
async def get_clinical_note(session_id: uuid.UUID, db: DB, user: CurrentUser):
    result = await TelemedicineService(db).clinical_note(user, session_id)
    return ok(result)


@router.put("/telemedicine/sessions/{session_id}/clinical-note")
async def save_clinical_note(
    session_id: uuid.UUID,
    data: TelemedicineClinicalNoteIn,
    db: DB,
    user: CurrentUser,
):
    result = await TelemedicineService(db).save_clinical_note(user, session_id, data)
    return ok(result, "Clinician-authored note saved")


@router.get("/conversations")
async def list_conversations(
    db: DB,
    user: CurrentUser,
    page: int = Query(1, ge=1),
    limit: int = Query(20, ge=1, le=100),
):
    items, total = await TelemedicineService(db).list_conversations(user, page, limit)
    return paged(items, page, limit, total)


@router.post("/conversations", status_code=201)
async def create_conversation(
    data: ConversationCreate, db: DB, user: CurrentUser
):
    result = await TelemedicineService(db).create_conversation(
        user, data.appointment_id
    )
    return ok(result, "Secure conversation is ready")


@router.get("/conversations/{conversation_id}")
async def get_conversation(
    conversation_id: uuid.UUID, db: DB, user: CurrentUser
):
    return ok(
        await TelemedicineService(db).conversation(user, conversation_id)
    )


@router.get("/conversations/{conversation_id}/messages")
async def list_messages(
    conversation_id: uuid.UUID,
    db: DB,
    user: CurrentUser,
    before: datetime | None = None,
    limit: int = Query(50, ge=1, le=100),
):
    items, next_before, has_more = await TelemedicineService(db).messages(
        user, conversation_id, before, limit
    )
    return ok(
        {"items": items, "nextBefore": next_before, "hasMore": has_more}
    )


@router.post("/conversations/{conversation_id}/messages", status_code=201)
async def send_message(
    conversation_id: uuid.UUID,
    data: MessageCreate,
    db: DB,
    user: CurrentUser,
):
    result = await TelemedicineService(db).send_message(
        user, conversation_id, data.client_message_id, data.body
    )
    return ok(result, "Secure message sent")


@router.post("/conversations/{conversation_id}/read")
async def mark_conversation_read(
    conversation_id: uuid.UUID, db: DB, user: CurrentUser
):
    return ok(
        await TelemedicineService(db).mark_read(user, conversation_id),
        "Conversation marked as read",
    )
