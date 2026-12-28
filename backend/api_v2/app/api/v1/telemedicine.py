"""MediNexus AI API v2 - Telemedicine & Secure Real-Time Communication Router.

Exposes REST control-plane endpoints for video consultation sessions, WebRTC signaling
coordination, consultation chat messaging, clinician consultation notes, EHR evidence
linkage, and in-session emergency escalation.
"""

from datetime import datetime
from typing import Annotated, Any
import uuid

from fastapi import APIRouter, Depends, Query, WebSocket, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.signaling import handle_telemedicine_signaling

from app.core.dependencies import get_current_user, require_roles
from app.db.session import get_db
from app.models.user import Role, User
from app.schemas.telemedicine import (
    ConversationCreate,
    ConversationListResponse,
    ConversationOut,
    MessageCreate,
    MessageOut,
    MessagePage,
    TelemedicineAppointmentListResponse,
    TelemedicineClinicalNoteIn,
    TelemedicineClinicalNoteOut,
    TelemedicineEHRLinkIn,
    TelemedicineEHRLinkOut,
    TelemedicineEmergencyEscalationIn,
    TelemedicineEmergencyEscalationOut,
    TelemedicineIceConfigResponse,
    TelemedicineJoinResponse,
    TelemedicineProviderStatus,
    TelemedicineSessionCreate,
    TelemedicineSessionListResponse,
    TelemedicineSessionOut,
)
from app.services.telemedicine import TelemedicineService

router = APIRouter()


# ---------------------------------------------------------------------------
# 1. Provider & Signaling Capability Status
# ---------------------------------------------------------------------------


@router.get(
    "/provider-status",
    response_model=TelemedicineProviderStatus,
    status_code=status.HTTP_200_OK,
    summary="Get Telemedicine Provider & Signaling Status",
    description="Returns platform WebRTC media configuration, STUN ICE server definitions, and control-plane disclaimer notices.",
)
async def get_provider_status(
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> TelemedicineProviderStatus:
    """Return provider and media engine status."""
    service = TelemedicineService(db)
    return await service.get_provider_status()


# ---------------------------------------------------------------------------
# 2. Eligible Appointments Discovery
# ---------------------------------------------------------------------------


@router.get(
    "/appointments",
    response_model=TelemedicineAppointmentListResponse,
    status_code=status.HTTP_200_OK,
    summary="List Eligible Telemedicine Appointments",
    description="Lists confirmed, active telemedicine appointments for the authenticated patient or doctor.",
)
async def list_eligible_appointments(
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
    page: Annotated[int, Query(ge=1, description="Page number")] = 1,
    limit: Annotated[int, Query(ge=1, le=100, description="Items per page")] = 20,
) -> TelemedicineAppointmentListResponse:
    """List appointments eligible for video consultation."""
    service = TelemedicineService(db)
    return await service.list_eligible_appointments(current_user, page=page, limit=limit)


# ---------------------------------------------------------------------------
# 3. Video Consultation Sessions & Lifecycle
# ---------------------------------------------------------------------------


@router.post(
    "/sessions",
    response_model=TelemedicineSessionOut,
    status_code=status.HTTP_201_CREATED,
    summary="Create Video Consultation Session",
    description="Initializes or retrieves an idempotent telemedicine session for a confirmed appointment.",
)
async def create_session(
    data: TelemedicineSessionCreate,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> TelemedicineSessionOut:
    """Create or retrieve a video consultation session."""
    service = TelemedicineService(db)
    return await service.create_session(current_user, data.appointment_id)


@router.get(
    "/sessions",
    response_model=TelemedicineSessionListResponse,
    status_code=status.HTTP_200_OK,
    summary="List Telemedicine Sessions",
    description="Lists telemedicine sessions scoped to the authenticated user's role and facility permissions.",
)
async def list_sessions(
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
    page: Annotated[int, Query(ge=1, description="Page number")] = 1,
    limit: Annotated[int, Query(ge=1, le=100, description="Items per page")] = 20,
) -> TelemedicineSessionListResponse:
    """List consultation sessions."""
    service = TelemedicineService(db)
    return await service.list_sessions(current_user, page=page, limit=limit)


@router.get(
    "/my-sessions",
    response_model=TelemedicineSessionListResponse,
    status_code=status.HTTP_200_OK,
    summary="List Current User Sessions",
    description="Convenient alias to list consultation sessions for the calling user.",
)
async def list_my_sessions(
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
    page: Annotated[int, Query(ge=1, description="Page number")] = 1,
    limit: Annotated[int, Query(ge=1, le=100, description="Items per page")] = 20,
) -> TelemedicineSessionListResponse:
    """List sessions for authenticated user."""
    service = TelemedicineService(db)
    return await service.list_sessions(current_user, page=page, limit=limit)


@router.get(
    "/sessions/{session_id}",
    response_model=TelemedicineSessionOut,
    status_code=status.HTTP_200_OK,
    summary="Get Telemedicine Session Details",
    description="Retrieves session details and participant metadata with dual ownership verification.",
)
async def get_session(
    session_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> TelemedicineSessionOut:
    """Get session by ID."""
    service = TelemedicineService(db)
    return await service.get_session(current_user, session_id)


@router.post(
    "/sessions/{session_id}/start",
    response_model=TelemedicineSessionOut,
    status_code=status.HTTP_200_OK,
    summary="Start Consultation Session",
    description="Transitions session state to IN_PROGRESS and initializes timer.",
)
async def start_session(
    session_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> TelemedicineSessionOut:
    """Start consultation session."""
    service = TelemedicineService(db)
    return await service.start_session(current_user, session_id)


@router.post(
    "/sessions/{session_id}/join",
    response_model=TelemedicineJoinResponse,
    status_code=status.HTTP_200_OK,
    summary="Join Consultation Room",
    description="Validates access window (opens 15 min prior) and returns WebRTC signaling parameters.",
)
async def join_session(
    session_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> TelemedicineJoinResponse:
    """Authorize participant join flow and return WebRTC parameters."""
    service = TelemedicineService(db)
    return await service.join_session(current_user, session_id)


@router.get(
    "/sessions/{session_id}/ice-config",
    response_model=TelemedicineIceConfigResponse,
    status_code=status.HTTP_200_OK,
    summary="Get Session-Scoped WebRTC ICE Configuration",
    description="Returns participant-authorized STUN/TURN configuration (short-lived ephemeral TURN credentials when configured).",
)
async def get_session_ice_config(
    session_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> TelemedicineIceConfigResponse:
    """Return authorized ICE servers for this consultation session."""
    service = TelemedicineService(db)
    return await service.get_session_ice_config(current_user, session_id)


@router.post(
    "/sessions/{session_id}/leave",
    response_model=dict[str, Any],
    status_code=status.HTTP_200_OK,
    summary="Leave Consultation Session",
    description="Records participant departure and updates presence status.",
)
async def leave_session(
    session_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> dict[str, Any]:
    """Leave consultation session."""
    service = TelemedicineService(db)
    return await service.leave_session(current_user, session_id)


@router.post(
    "/sessions/{session_id}/end",
    response_model=TelemedicineSessionOut,
    status_code=status.HTTP_200_OK,
    summary="Conclude Consultation Session",
    description="Doctor or Administrator concludes the video consultation and records actual end time.",
)
async def end_session(
    session_id: uuid.UUID,
    current_user: Annotated[User, Depends(require_roles(Role.DOCTOR, Role.SYSTEM_ADMIN))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> TelemedicineSessionOut:
    """Conclude consultation session."""
    service = TelemedicineService(db)
    return await service.end_session(current_user, session_id)


@router.post(
    "/sessions/{session_id}/cancel",
    response_model=TelemedicineSessionOut,
    status_code=status.HTTP_200_OK,
    summary="Cancel Consultation Session",
    description="Cancels an active or scheduled consultation session prior to completion.",
)
async def cancel_session(
    session_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> TelemedicineSessionOut:
    """Cancel consultation session."""
    service = TelemedicineService(db)
    return await service.cancel_session(current_user, session_id)


@router.websocket("/sessions/{session_id}/ws")
async def websocket_session_alias(
    websocket: WebSocket,
    session_id: uuid.UUID,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> None:
    """Session-scoped WebRTC signaling WebSocket endpoint."""
    await handle_telemedicine_signaling(websocket, str(session_id), db)


# ---------------------------------------------------------------------------
# 4. Clinical Consultation Notes
# ---------------------------------------------------------------------------


@router.get(
    "/sessions/{session_id}/clinical-note",
    response_model=TelemedicineClinicalNoteOut,
    status_code=status.HTTP_200_OK,
    summary="Get Consultation Clinical Note",
    description="Retrieves clinician-authored consultation notes for an authorized session.",
)
async def get_clinical_note(
    session_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> TelemedicineClinicalNoteOut:
    """Get clinical note for session."""
    service = TelemedicineService(db)
    return await service.get_clinical_note(current_user, session_id)


@router.post(
    "/sessions/{session_id}/clinical-note",
    response_model=TelemedicineClinicalNoteOut,
    status_code=status.HTTP_200_OK,
    summary="Save Consultation Clinical Note (POST)",
    description="Allows assigned doctor to author or update structured clinical notes.",
)
async def create_clinical_note(
    session_id: uuid.UUID,
    data: TelemedicineClinicalNoteIn,
    current_user: Annotated[User, Depends(require_roles(Role.DOCTOR))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> TelemedicineClinicalNoteOut:
    """Save consultation clinical note."""
    service = TelemedicineService(db)
    return await service.save_clinical_note(current_user, session_id, data)


@router.put(
    "/sessions/{session_id}/clinical-note",
    response_model=TelemedicineClinicalNoteOut,
    status_code=status.HTTP_200_OK,
    summary="Update Consultation Clinical Note (PUT)",
    description="Allows assigned doctor to update structured clinical notes.",
)
async def update_clinical_note(
    session_id: uuid.UUID,
    data: TelemedicineClinicalNoteIn,
    current_user: Annotated[User, Depends(require_roles(Role.DOCTOR))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> TelemedicineClinicalNoteOut:
    """Update consultation clinical note."""
    service = TelemedicineService(db)
    return await service.save_clinical_note(current_user, session_id, data)


# ---------------------------------------------------------------------------
# 5. Consultation Chat Messaging
# ---------------------------------------------------------------------------


@router.get(
    "/sessions/{session_id}/messages",
    response_model=MessagePage,
    status_code=status.HTTP_200_OK,
    summary="Get Consultation Chat Messages",
    description="Retrieves paginated consultation messages with anti-enumeration protection.",
)
async def get_session_messages(
    session_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
    before: Annotated[datetime | None, Query(description="Cursor timestamp for pagination")] = None,
    limit: Annotated[int, Query(ge=1, le=100, description="Items per page")] = 50,
) -> MessagePage:
    """Get chat messages for session."""
    service = TelemedicineService(db)
    return await service.get_messages_for_session(current_user, session_id, before=before, limit=limit)


@router.post(
    "/sessions/{session_id}/messages",
    response_model=MessageOut,
    status_code=status.HTTP_201_CREATED,
    summary="Send Message in Consultation Session",
    description="Sends a text message with idempotency enforcement and rate-limiting (30 msgs/min).",
)
async def send_session_message(
    session_id: uuid.UUID,
    data: MessageCreate,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> MessageOut:
    """Send text message within consultation session."""
    service = TelemedicineService(db)
    return await service.send_message_in_session(
        current_user, session_id, data.client_message_id, data.body
    )


# ---------------------------------------------------------------------------
# 6. Direct Conversation Endpoints
# ---------------------------------------------------------------------------


@router.post(
    "/conversations",
    response_model=ConversationOut,
    status_code=status.HTTP_201_CREATED,
    summary="Get or Create Telemedicine Conversation",
    description="Initializes or retrieves a direct conversation thread for an appointment.",
)
async def get_or_create_conversation(
    data: ConversationCreate,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> ConversationOut:
    """Get or create appointment conversation."""
    service = TelemedicineService(db)
    return await service.get_or_create_conversation(current_user, data.appointment_id)


@router.get(
    "/conversations",
    response_model=ConversationListResponse,
    status_code=status.HTTP_200_OK,
    summary="List Active Telemedicine Conversations",
    description="Lists active conversation threads for authenticated user.",
)
async def list_conversations(
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
    page: Annotated[int, Query(ge=1, description="Page number")] = 1,
    limit: Annotated[int, Query(ge=1, le=100, description="Items per page")] = 20,
) -> ConversationListResponse:
    """List conversations for user."""
    service = TelemedicineService(db)
    return await service.list_conversations(current_user, page=page, limit=limit)


@router.get(
    "/conversations/{conversation_id}",
    response_model=ConversationOut,
    status_code=status.HTTP_200_OK,
    summary="Get Conversation Details",
    description="Retrieves conversation metadata and participant details.",
)
async def get_conversation(
    conversation_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> ConversationOut:
    """Get conversation by ID."""
    service = TelemedicineService(db)
    return await service.get_conversation(current_user, conversation_id)


@router.get(
    "/conversations/{conversation_id}/messages",
    response_model=MessagePage,
    status_code=status.HTTP_200_OK,
    summary="Get Conversation Messages",
    description="Retrieves messages for a specific conversation thread.",
)
async def get_conversation_messages(
    conversation_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
    before: Annotated[datetime | None, Query(description="Cursor timestamp for pagination")] = None,
    limit: Annotated[int, Query(ge=1, le=100, description="Items per page")] = 50,
) -> MessagePage:
    """Get conversation messages."""
    service = TelemedicineService(db)
    return await service.get_messages_for_conversation(current_user, conversation_id, before=before, limit=limit)


@router.post(
    "/conversations/{conversation_id}/messages",
    response_model=MessageOut,
    status_code=status.HTTP_201_CREATED,
    summary="Send Message in Conversation",
    description="Sends a text message within a specific conversation thread.",
)
async def send_conversation_message(
    conversation_id: uuid.UUID,
    data: MessageCreate,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> MessageOut:
    """Send text message to conversation."""
    service = TelemedicineService(db)
    return await service.send_message_in_conversation(
        current_user, conversation_id, data.client_message_id, data.body
    )


@router.post(
    "/conversations/{conversation_id}/read",
    response_model=dict[str, Any],
    status_code=status.HTTP_200_OK,
    summary="Mark Conversation Messages Read",
    description="Updates the participant's read receipt watermark timestamp.",
)
async def mark_conversation_read(
    conversation_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> dict[str, Any]:
    """Mark conversation messages read."""
    service = TelemedicineService(db)
    return await service.mark_conversation_read(current_user, conversation_id)


# ---------------------------------------------------------------------------
# 7. Emergency Escalation
# ---------------------------------------------------------------------------


@router.post(
    "/sessions/{session_id}/emergency",
    response_model=TelemedicineEmergencyEscalationOut,
    status_code=status.HTTP_200_OK,
    summary="Escalate Emergency in Consultation",
    description="Records emergency alert and provides EMS 911 dispatch guidance.",
)
async def escalate_emergency(
    session_id: uuid.UUID,
    data: TelemedicineEmergencyEscalationIn,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> TelemedicineEmergencyEscalationOut:
    """Trigger in-session emergency escalation."""
    service = TelemedicineService(db)
    return await service.escalate_emergency(current_user, session_id, data)


# ---------------------------------------------------------------------------
# 8. EHR Evidence Linkage
# ---------------------------------------------------------------------------


@router.post(
    "/sessions/{session_id}/ehr-link",
    response_model=TelemedicineEHRLinkOut,
    status_code=status.HTTP_200_OK,
    summary="Link EHR Evidence to Consultation",
    description="Links consultation session to patient's medical record, prescription, or diagnostic report.",
)
async def link_ehr_evidence(
    session_id: uuid.UUID,
    data: TelemedicineEHRLinkIn,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> TelemedicineEHRLinkOut:
    """Link EHR clinical evidence to consultation."""
    service = TelemedicineService(db)
    return await service.link_ehr_evidence(current_user, session_id, data)
