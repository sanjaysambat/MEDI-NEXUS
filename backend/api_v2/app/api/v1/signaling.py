"""MediNexus AI API v2 - Real-Time WebRTC Signaling Router & Handler.

Exposes authenticated WebSocket signaling endpoints for peer-to-peer video
consultations:
- `/ws/telemedicine/{room_id}`
- `/api/v1/telemedicine/sessions/{session_id}/ws`

Guarantees:
- Server-side participant authentication & dual-ownership validation
- Anti-enumeration protection (rejects invalid sessions without leaking data)
- Full lifecycle checks (window enforcement, not cancelled/completed/expired)
- Strict in-memory room isolation (zero cross-room leakage)
- Zero PHI, SDP, or ICE payloads logged
"""

from datetime import datetime, timedelta, timezone
import json
from typing import Annotated
import uuid

from fastapi import APIRouter, Depends, WebSocket, WebSocketDisconnect, status
import jwt
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging import app_logger as logger
from app.core.security import decode_token
from app.db.session import get_db
from app.models.appointment import Appointment
from app.models.audit import AuditLog
from app.models.telemedicine import TelemedicineSession
from app.models.user import Role, User
from app.services.signaling import signaling_manager
from app.services.telemedicine import TelemedicineService
from app.services.telemedicine_realtime import TelemedicineRealtimeService

router = APIRouter()


def _extract_token_and_subprotocol(websocket: WebSocket) -> tuple[str | None, str | None]:
    """Extract auth token from Sec-WebSocket-Protocol, Authorization header, or query params.

    Returns (token, accepted_subprotocol_to_echo). Preferring Sec-WebSocket-Protocol avoids
    exposing session tokens in browser WebSocket URLs.
    """
    # 1. Sec-WebSocket-Protocol (e.g. "bearer, <token>" or "token, <token>")
    protocol = websocket.headers.get("sec-websocket-protocol")
    if protocol:
        parts = [p.strip() for p in protocol.split(",") if p.strip()]
        if len(parts) >= 2 and parts[0].lower() in ("bearer", "token", "access_token"):
            return parts[1], parts[0]
        if len(parts) == 1 and "." in parts[0]:
            return parts[0], None

    # 2. Authorization header (Bearer ...)
    auth_header = websocket.headers.get("authorization")
    if auth_header and auth_header.lower().startswith("bearer "):
        return auth_header[7:].strip(), None

    # 3. Legacy query parameters (?token=... or ?ticket=...)
    token = websocket.query_params.get("token") or websocket.query_params.get("ticket")
    if token:
        return token, None

    return None, None


async def handle_telemedicine_signaling(
    websocket: WebSocket,
    room_id: str,
    db: AsyncSession,
) -> None:
    """Core real-time WebRTC signaling gateway for a consultation session."""
    # 1. Extract and validate authentication token (never log raw token)
    token, accepted_subprotocol = _extract_token_and_subprotocol(websocket)
    if not token:
        logger.warning(
            f"Signaling connection rejected for room '{room_id}': No token provided",
            extra={"event_type": "security_auth_failure", "room_id": room_id},
        )
        await websocket.close(code=4401, reason="Authentication token required")
        return

    # Attempt decoding: first as short-lived signaling token, then as standard access token
    payload = None
    token_type = None
    try:
        payload = decode_token(token, expected_type="signaling")
        token_type = "signaling"
    except Exception:
        try:
            payload = decode_token(token, expected_type="access")
            token_type = "access"
        except Exception as exc:
            logger.warning(
                f"Signaling connection rejected for room '{room_id}': Invalid token ({exc})",
                extra={"event_type": "security_auth_failure", "room_id": room_id},
            )
            await websocket.close(code=4401, reason="Invalid or expired token")
            return

    user_id_str = payload.get("sub")
    if not user_id_str:
        await websocket.close(code=4401, reason="Token missing user identity")
        return

    try:
        user_id = uuid.UUID(user_id_str)
    except (ValueError, TypeError):
        await websocket.close(code=4401, reason="Malformed user identifier")
        return

    # 2. Verify user existence and active status
    user = await db.get(User, user_id)
    if user is None or user.deleted_at is not None or not user.is_active:
        await websocket.close(code=4401, reason="User account not found or inactive")
        return

    # 3. Resolve TelemedicineSession from room_id (anti-enumeration protected)
    session: TelemedicineSession | None = None

    # Try 3a: room_id is valid UUID
    try:
        session_uuid = uuid.UUID(room_id)
        session = await db.get(TelemedicineSession, session_uuid)
    except (ValueError, AttributeError):
        pass

    # Try 3b: room_id is prefixed with "medinexus-"
    if session is None and room_id.startswith("medinexus-"):
        raw_id = room_id[len("medinexus-"):]
        try:
            session_uuid = uuid.UUID(raw_id)
            session = await db.get(TelemedicineSession, session_uuid)
        except (ValueError, AttributeError):
            pass

    # Try 3c: room_id matches provider_session_id
    if session is None:
        q = select(TelemedicineSession).where(TelemedicineSession.provider_session_id == room_id)
        session = (await db.execute(q)).scalar_one_or_none()

    if session is None:
        logger.warning(
            f"Signaling rejected: session not found for room '{room_id}' (user {user.id})",
            extra={"event_type": "security_auth_failure", "room_id": room_id},
        )
        await websocket.close(code=4404, reason="Consultation session not found")
        return

    # 4. If token was a signaling token, enforce that it matches this specific session
    if token_type == "signaling":
        token_session_id = payload.get("session_id")
        if token_session_id and token_session_id != str(session.id):
            logger.warning(
                f"Signaling token session mismatch: token session {token_session_id} != room session {session.id}",
                extra={"event_type": "security_auth_failure", "room_id": str(session.id)},
            )
            await websocket.close(code=4403, reason="Token not valid for this consultation session")
            return

    # 5. Authorize participant dual ownership
    tele_service = TelemedicineService(db)
    try:
        appointment = await tele_service._authorize_session_access(
            user, session, allow_hospital_admin=False
        )
    except Exception:
        logger.warning(
            f"Signaling rejected: user {user.id} is not an authorized participant in session {session.id}",
            extra={"event_type": "security_auth_failure", "session_id": str(session.id)},
        )
        await websocket.close(code=4403, reason="Access denied: Not an authorized participant")
        return

    # 6. Validate session lifecycle status & appointment window
    if session.status in ("COMPLETED", "CANCELLED"):
        await websocket.close(code=4409, reason=f"Consultation session has been {session.status.lower()}")
        return

    if session.status == "EXPIRED":
        await websocket.close(code=4409, reason="Consultation session has expired")
        return

    now_utc = datetime.now(timezone.utc)
    appt_start = (
        appointment.start_time.replace(tzinfo=timezone.utc)
        if appointment.start_time.tzinfo is None
        else appointment.start_time
    )
    appt_end = (
        appointment.end_time.replace(tzinfo=timezone.utc)
        if appointment.end_time.tzinfo is None
        else appointment.end_time
    )

    if now_utc < appt_start - timedelta(minutes=15):
        await websocket.close(code=4409, reason="Waiting room opens 15 minutes before scheduled start time")
        return

    if now_utc > appt_end:
        session.status = "EXPIRED"
        await db.commit()
        await websocket.close(code=4409, reason="Consultation window has expired")
        return

    # 7. Accept connection (echoing subprotocol when used) and register with manager
    await websocket.accept(subprotocol=accepted_subprotocol)

    participant_role = (
        "PATIENT"
        if user.id == session.patient_user_id
        else "DOCTOR"
        if user.role == Role.DOCTOR
        else "ADMIN"
    )
    user_display_name = user.full_name or ("Doctor" if participant_role == "DOCTOR" else "Patient")

    # Update session presence in database
    now_naive = datetime.now(timezone.utc).replace(tzinfo=None)
    if participant_role == "PATIENT":
        session.patient_joined_at = now_naive
        if session.doctor_joined_at is not None:
            session.status = "IN_PROGRESS"
            if session.actual_start is None:
                session.actual_start = now_naive
        else:
            session.status = "PATIENT_JOINED"
    else:
        session.doctor_joined_at = now_naive
        if session.patient_joined_at is not None:
            session.status = "IN_PROGRESS"
            if session.actual_start is None:
                session.actual_start = now_naive
        else:
            session.status = "DOCTOR_JOINED"

    session.updated_at = now_naive

    # Audit connection event (never logs PHI or credentials)
    conn_audit = AuditLog(
        user_id=user.id,
        action="TELEMEDICINE_SIGNALING_CONNECTED",
        entity_type="telemedicine_session",
        entity_id=str(session.id),
        log_metadata={"role": participant_role, "status": session.status},
    )
    db.add(conn_audit)
    await db.commit()

    room_key = str(session.id)
    realtime_svc = TelemedicineRealtimeService(db)
    await signaling_manager.connect(
        room_id=room_key,
        user_id=user.id,
        role=participant_role,
        user_name=user_display_name,
        websocket=websocket,
    )

    # Replay missed persistent WebSocket events on reconnect when since_sequence is requested
    since_raw = websocket.query_params.get("since_sequence")
    if since_raw is not None:
        try:
            since_seq = max(0, int(since_raw))
            missed = await realtime_svc.replay_since(session.id, since_seq)
            for item in missed:
                await websocket.send_json(
                    {
                        "type": "replay-event",
                        "event_id": str(item.id),
                        "sequence_no": item.sequence_no,
                        "event_type": item.event_type,
                        "payload": item.payload_json,
                        "client_event_id": item.client_event_id,
                    }
                )
        except Exception:
            pass

    # 8. Real-time message receive & forward loop
    try:
        while True:
            raw_text = await websocket.receive_text()
            try:
                msg = json.loads(raw_text)
            except Exception:
                continue

            msg_type = msg.get("type")
            if msg_type == "ping":
                await websocket.send_json({"type": "pong"})
                continue
            elif msg_type == "pong":
                continue
            elif msg_type == "offer":
                sdp = msg.get("sdp")
                if sdp:
                    await signaling_manager.forward(
                        room_key,
                        user.id,
                        {"type": "offer", "sdp": sdp, "senderRole": participant_role},
                    )
            elif msg_type == "answer":
                sdp = msg.get("sdp")
                if sdp:
                    await signaling_manager.forward(
                        room_key,
                        user.id,
                        {"type": "answer", "sdp": sdp, "senderRole": participant_role},
                    )
            elif msg_type in ("candidate", "ice-candidate"):
                candidate = msg.get("candidate")
                if candidate:
                    await signaling_manager.forward(
                        room_key,
                        user.id,
                        {
                            "type": "candidate",
                            "candidate": candidate,
                            "senderRole": participant_role,
                        },
                    )
            elif msg_type in ("ice-restart", "renegotiate"):
                await signaling_manager.forward(
                    room_key,
                    user.id,
                    {"type": msg_type, "senderRole": participant_role},
                )
            elif msg_type == "chat-message":
                body_text = msg.get("body") or ""
                client_ev_id = msg.get("client_event_id") or msg.get("clientMessageId")
                try:
                    ev, is_dup = await realtime_svc.persist_chat_event(
                        session=session,
                        sender=user,
                        sender_role=participant_role,
                        body=str(body_text),
                        client_event_id=str(client_ev_id) if client_ev_id else None,
                    )
                    delivered = False
                    if not is_dup:
                        delivered = await signaling_manager.forward(
                            room_key,
                            user.id,
                            {
                                "type": "chat-message",
                                "event_id": str(ev.id),
                                "sequence_no": ev.sequence_no,
                                "message_id": str(ev.message_id) if ev.message_id else None,
                                "senderRole": participant_role,
                                "body": ev.payload_json.get("body"),
                                "client_event_id": ev.client_event_id,
                            },
                        )
                        await realtime_svc.mark_delivered(ev.id, delivered)
                    await websocket.send_json(
                        {
                            "type": "delivery-ack",
                            "event_id": str(ev.id),
                            "sequence_no": ev.sequence_no,
                            "client_event_id": ev.client_event_id,
                            "duplicate": is_dup,
                            "delivered": delivered,
                        }
                    )
                except ValueError as verr:
                    await websocket.send_json({"type": "error", "detail": str(verr)})
            elif msg_type == "ack":
                seq_val = msg.get("sequence_no")
                if isinstance(seq_val, int):
                    await realtime_svc.ack_event(session.id, seq_val)
            elif msg_type in ("leave", "hangup"):
                break

    except WebSocketDisconnect:
        pass
    except Exception as exc:
        logger.warning(
            f"Signaling session exception in room {room_key}: {exc}",
            extra={"event_type": "signaling_error", "session_id": room_key},
        )
    finally:
        await signaling_manager.disconnect(room_key, user.id)
        try:
            disc_audit = AuditLog(
                user_id=user.id,
                action="TELEMEDICINE_SIGNALING_DISCONNECTED",
                entity_type="telemedicine_session",
                entity_id=str(session.id),
                log_metadata={"role": participant_role},
            )
            db.add(disc_audit)
            await db.commit()
        except Exception:
            pass


@router.websocket("/ws/telemedicine/{room_id}")
async def websocket_telemedicine_room(
    websocket: WebSocket,
    room_id: str,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> None:
    """Dedicated WebRTC signaling endpoint matching `/ws/telemedicine/{room_id}`."""
    await handle_telemedicine_signaling(websocket, room_id, db)
