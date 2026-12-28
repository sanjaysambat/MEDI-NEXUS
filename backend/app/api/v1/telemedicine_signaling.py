import json
import logging
import time
import uuid
from typing import Any

from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from sqlalchemy import select

from app.core.config import get_settings
from app.core.database import SessionLocal
from app.core.security import decode_token
from app.models.appointment import Appointment, AppointmentStatus, AppointmentType
from app.models.profiles import DoctorProfile
from app.models.telemedicine import TelemedicineSession
from app.models.user import Role, User
from app.repositories.user import UserRepository

logger = logging.getLogger("medinexus.telemedicine.signaling")

router = APIRouter(tags=["Telemedicine Real-Time Signaling"])

MAX_PAYLOAD_BYTES = 64 * 1024  # 64 KB
RATE_LIMIT_WINDOW_SECONDS = 60
MAX_MESSAGES_PER_WINDOW = 120

DEFAULT_ICE_SERVERS = [
    {"urls": ["stun:stun.l.google.com:19302", "stun:stun1.l.google.com:19302"]}
]


class TelemedicineRoomManager:
    """Manages active WebSocket connections per consultation session.
    
    Guarantees strict 2-party isolation: at most one 'patient' and one 'doctor'
    per session room. Messages are never leaked outside the session.
    """

    def __init__(self) -> None:
        self._rooms: dict[str, dict[str, WebSocket]] = {}
        self._room_users: dict[str, dict[str, dict[str, Any]]] = {}
        self._rate_limits: dict[WebSocket, list[float]] = {}

    def get_room(self, session_id: str) -> dict[str, WebSocket]:
        return self._rooms.setdefault(session_id, {})

    def has_peer(self, session_id: str, peer_role: str) -> bool:
        room = self._rooms.get(session_id, {})
        return peer_role in room

    async def connect(
        self,
        session_id: str,
        role: str,
        websocket: WebSocket,
        user_info: dict[str, Any],
    ) -> None:
        await websocket.accept()
        room = self.get_room(session_id)
        users = self._room_users.setdefault(session_id, {})

        # If a peer of the same role already exists (e.g. refreshed page), close old socket
        old_ws = room.get(role)
        if old_ws and old_ws != websocket:
            try:
                await old_ws.close(code=4409, reason="Replaced by new connection")
            except Exception:
                pass
            self._rate_limits.pop(old_ws, None)

        room[role] = websocket
        users[role] = user_info
        self._rate_limits[websocket] = []

    async def disconnect(self, session_id: str, role: str, websocket: WebSocket) -> None:
        self._rate_limits.pop(websocket, None)
        room = self._rooms.get(session_id)
        if not room:
            return

        if room.get(role) == websocket:
            room.pop(role, None)
            users = self._room_users.get(session_id, {})
            users.pop(role, None)

            # Notify the other peer if still connected
            other_role = "doctor" if role == "patient" else "patient"
            other_ws = room.get(other_role)
            if other_ws:
                try:
                    await other_ws.send_json(
                        {"type": "peer-left", "role": role, "reason": "disconnected"}
                    )
                except Exception:
                    pass

        if not room:
            self._rooms.pop(session_id, None)
            self._room_users.pop(session_id, None)

    async def send_to_peer(
        self, session_id: str, sender_role: str, message: dict[str, Any]
    ) -> bool:
        room = self._rooms.get(session_id, {})
        target_role = "doctor" if sender_role == "patient" else "patient"
        target_ws = room.get(target_role)
        if not target_ws:
            return False
        try:
            await target_ws.send_json(message)
            return True
        except Exception:
            return False

    def check_rate_limit(self, ws: WebSocket) -> bool:
        now = time.time()
        times = self._rate_limits.setdefault(ws, [])
        times = [t for t in times if now - t < RATE_LIMIT_WINDOW_SECONDS]
        self._rate_limits[ws] = times
        if len(times) >= MAX_MESSAGES_PER_WINDOW:
            return False
        times.append(now)
        return True


manager = TelemedicineRoomManager()


async def _authenticate_ws(websocket: WebSocket) -> tuple[User | None, str | None]:
    token = websocket.query_params.get("token")
    if not token:
        auth_header = websocket.headers.get("authorization")
        if auth_header and auth_header.startswith("Bearer "):
            token = auth_header[7:]
    if not token:
        return None, "Token missing"
    try:
        data = decode_token(token, "access")
        user_id = uuid.UUID(data["sub"])
    except Exception:
        return None, "Invalid or expired token"

    async with SessionLocal() as db:
        user = await UserRepository(db).get(user_id)
        if not user or not user.is_active:
            return None, "User not active"
        return user, None


async def _authorize_ws_session(
    user: User, session_id: uuid.UUID
) -> tuple[TelemedicineSession | None, str | None, str | None]:
    async with SessionLocal() as db:
        session = await db.scalar(
            select(TelemedicineSession).where(TelemedicineSession.id == session_id)
        )
        if not session:
            return None, None, "Session not found"
        if session.status in ("CANCELLED", "COMPLETED", "EXPIRED"):
            return None, None, f"Session is {session.status.lower()}"
        appointment = await db.scalar(
            select(Appointment).where(Appointment.id == session.appointment_id)
        )
        if not appointment or appointment.appointment_type != AppointmentType.TELEMEDICINE:
            return None, None, "Telemedicine appointment not found"
        if appointment.status in (AppointmentStatus.CANCELLED, AppointmentStatus.NO_SHOW):
            return None, None, "Appointment is cancelled"

        if user.role == Role.PATIENT:
            if appointment.patient_user_id != user.id:
                return None, None, "Forbidden: not appointment patient"
            return session, "patient", None
        elif user.role == Role.DOCTOR:
            doctor = await db.scalar(
                select(DoctorProfile).where(DoctorProfile.user_id == user.id)
            )
            if not doctor or appointment.doctor_id != doctor.id:
                return None, None, "Forbidden: not assigned doctor"
            return session, "doctor", None
        else:
            return None, None, "Forbidden: role not authorized"


@router.websocket("/telemedicine/sessions/{session_id}/ws")
async def telemedicine_signaling_ws(websocket: WebSocket, session_id: uuid.UUID) -> None:
    session_id_str = str(session_id)

    # 1. Authenticate WebSocket Handshake
    user, auth_err = await _authenticate_ws(websocket)
    if not user:
        await websocket.close(code=4401, reason=auth_err or "Unauthorized")
        return

    # 2. Authorize Session Scoping & Role Assignment
    session, role_key, authz_err = await _authorize_ws_session(user, session_id)
    if not session or not role_key:
        if authz_err and "not found" in authz_err.lower():
            code = 4404
        elif authz_err and "session is" in authz_err.lower():
            code = 4409
        elif authz_err and "cancelled" in authz_err.lower():
            code = 4409
        else:
            code = 4403
        await websocket.close(code=code, reason=authz_err or "Forbidden")
        return

    other_role = "doctor" if role_key == "patient" else "patient"

    # 3. Join Session Room
    await manager.connect(
        session_id_str,
        role_key,
        websocket,
        {"userId": str(user.id), "name": user.full_name, "role": role_key},
    )

    try:
        # Send room status & STUN configuration
        peer_present = manager.has_peer(session_id_str, other_role)
        await websocket.send_json(
            {
                "type": "room-info",
                "role": role_key,
                "userId": str(user.id),
                "userName": user.full_name,
                "iceServers": DEFAULT_ICE_SERVERS,
                "peerPresent": peer_present,
                "sessionStatus": session.status,
            }
        )

        # If other peer is already present, notify them of our arrival
        if peer_present:
            await manager.send_to_peer(
                session_id_str,
                role_key,
                {"type": "peer-joined", "role": role_key, "userName": user.full_name},
            )

        # 4. Message Relay Loop
        while True:
            text = await websocket.receive_text()

            # Enforce payload limit
            if len(text.encode("utf-8")) > MAX_PAYLOAD_BYTES:
                await websocket.send_json({"type": "error", "message": "Payload too large"})
                continue

            # Enforce rate limit
            if not manager.check_rate_limit(websocket):
                await websocket.send_json({"type": "error", "message": "Rate limit exceeded"})
                continue

            try:
                msg = json.loads(text)
            except json.JSONDecodeError:
                await websocket.send_json({"type": "error", "message": "Invalid JSON"})
                continue

            msg_type = msg.get("type")
            if msg_type == "ping":
                await websocket.send_json({"type": "pong"})
            elif msg_type in ("offer", "answer", "candidate"):
                if msg_type in ("offer", "answer") and not msg.get("sdp"):
                    await websocket.send_json({"type": "error", "message": "SDP missing"})
                    continue
                if msg_type == "candidate" and "candidate" not in msg:
                    await websocket.send_json({"type": "error", "message": "Candidate missing"})
                    continue

                relayed: dict[str, Any] = {"type": msg_type, "from": role_key}
                if "sdp" in msg:
                    relayed["sdp"] = msg["sdp"]
                if "candidate" in msg:
                    relayed["candidate"] = msg["candidate"]

                delivered = await manager.send_to_peer(session_id_str, role_key, relayed)
                if not delivered:
                    await websocket.send_json(
                        {
                            "type": "peer-missing",
                            "message": f"Remote {other_role} is not connected in this room",
                        }
                    )
            elif msg_type == "hangup":
                await manager.send_to_peer(
                    session_id_str,
                    role_key,
                    {"type": "peer-left", "role": role_key, "reason": "hangup"},
                )
                break
            else:
                await websocket.send_json(
                    {"type": "error", "message": f"Unsupported message type: {msg_type}"}
                )

    except WebSocketDisconnect:
        pass
    except Exception as e:
        logger.warning(f"WebSocket error in consultation {session_id_str}: {e}")
    finally:
        await manager.disconnect(session_id_str, role_key, websocket)
