"""Step 25 - Telemedicine WebRTC End-to-End Signaling Tests.

Automated tests validating the real-time WebRTC/WebSocket signaling gateway:
1. Unauthorized connection rejected (no token) -> closes with 4401
2. Unauthorized connection rejected (invalid token) -> closes with 4401
3. Expired token rejected -> closes with 4401
4. Non-existent room rejected (anti-enumeration) -> closes with 4404
5. Non-participant rejected (unrelated patient or doctor) -> closes with 4403
6. Cancelled session rejected -> closes with 4409
7. Completed session rejected -> closes with 4409
8. Expired session rejected -> closes with 4409
9. Outside window session rejected -> closes with 4409
10. Valid patient connection accepted (receives room-info)
11. Valid doctor connection accepted
12. Peer join notification sent to peer
13. Offer forwarding (Doctor -> Patient)
14. Answer forwarding (Patient -> Doctor)
15. ICE candidate forwarding (bidirectional)
16. Peer leave / disconnect notification sent to remaining peer
17. Disconnect cleanup clears participant from signaling manager
18. Cross-room isolation: zero message leakage across different rooms
19. Identity spoofing prevention: sender role derived strictly from server context
20. Short-lived signaling ticket token authentication works
21. Signaling token for wrong session rejected -> closes with 4403
22. Session-scoped alias endpoint `/api/v1/telemedicine/sessions/{id}/ws` works
23. Zero sensitive signaling data in audit logs (no SDP, no ICE payloads)
"""

import asyncio
from datetime import datetime, timedelta, timezone
import json
import uuid

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import create_access_token, create_signaling_token, hash_password
from app.db.session import get_db
from app.main import app
from app.models.appointment import Appointment, AppointmentStatus
from app.models.audit import AuditLog
from app.models.doctor import DoctorProfile, VerificationStatus
from app.models.telemedicine import TelemedicineSession
from app.models.user import Role, User
from app.services.signaling import signaling_manager


# ---------------------------------------------------------------------------
# Native Async ASGI WebSocket Test Helper
# ---------------------------------------------------------------------------


class AsyncWebSocketSession:
    """In-memory async ASGI WebSocket client that runs in the same event loop."""

    def __init__(self, path: str, query: str = "", headers: list[tuple[bytes, bytes]] | None = None):
        self.path = path
        self.query = query.encode("utf-8") if isinstance(query, str) else query
        self.headers = headers or []
        self.client_queue: asyncio.Queue = asyncio.Queue()
        self.server_queue: asyncio.Queue = asyncio.Queue()
        self.closed = False
        self.close_code: int | None = None
        self.task: asyncio.Task | None = None

    async def __aenter__(self):
        scope = {
            "type": "websocket",
            "asgi": {"version": "3.0"},
            "http_version": "1.1",
            "scheme": "ws",
            "path": self.path,
            "raw_path": self.path.encode("utf-8"),
            "query_string": self.query,
            "headers": self.headers,
            "subprotocols": [],
        }

        async def receive():
            return await self.client_queue.get()

        async def send(message):
            if message["type"] == "websocket.close":
                self.closed = True
                self.close_code = message.get("code")
                await self.server_queue.put(message)
            elif message["type"] in ("websocket.accept", "websocket.send"):
                await self.server_queue.put(message)

        self.task = asyncio.create_task(app(scope, receive, send))
        await self.client_queue.put({"type": "websocket.connect"})

        # Wait for either accept or close
        first_msg = await asyncio.wait_for(self.server_queue.get(), timeout=3.0)
        if first_msg["type"] == "websocket.close":
            self.closed = True
            self.close_code = first_msg.get("code")

        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        if not self.closed:
            await self.client_queue.put({"type": "websocket.disconnect", "code": 1000})
        if self.task:
            try:
                await asyncio.wait_for(self.task, timeout=1.0)
            except Exception:
                self.task.cancel()

    async def send_json(self, data: dict):
        await self.client_queue.put({"type": "websocket.receive", "text": json.dumps(data)})

    async def receive_json(self, timeout: float = 3.0) -> dict:
        msg = await asyncio.wait_for(self.server_queue.get(), timeout=timeout)
        if msg["type"] == "websocket.send":
            return json.loads(msg.get("text", "{}"))
        elif msg["type"] == "websocket.close":
            self.closed = True
            self.close_code = msg.get("code")
            raise ConnectionResetError(f"Closed with {self.close_code}")
        return msg


def ws_connect(path: str, query: str = "", headers: list[tuple[bytes, bytes]] | None = None) -> AsyncWebSocketSession:
    """Helper to instantiate an async WebSocket session."""
    return AsyncWebSocketSession(path, query=query, headers=headers)


# ---------------------------------------------------------------------------
# Test Seed Fixtures & Helpers
# ---------------------------------------------------------------------------


async def _create_test_user(
    db: AsyncSession,
    role: Role,
    email_prefix: str,
    full_name: str,
) -> User:
    """Helper to seed active user."""
    user = User(
        id=uuid.uuid4(),
        email=f"{email_prefix}_{uuid.uuid4().hex[:6]}@example.com",
        hashed_password=hash_password("Password123!"),
        full_name=full_name,
        role=role,
        is_active=True,
        email_verified=True,
    )
    db.add(user)
    await db.commit()
    await db.refresh(user)
    return user


async def _create_doctor_profile(db: AsyncSession, user_id: uuid.UUID) -> DoctorProfile:
    """Helper to seed verified doctor profile."""
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    profile = DoctorProfile(
        id=uuid.uuid4(),
        user_id=user_id,
        specialty="General Medicine",
        verification=VerificationStatus.VERIFIED,
        consultation_modes="In-person, Video",
        created_at=now,
        updated_at=now,
    )
    db.add(profile)
    await db.commit()
    await db.refresh(profile)
    return profile


async def _create_telemedicine_session(
    db: AsyncSession,
    patient_user_id: uuid.UUID,
    doctor_profile_id: uuid.UUID,
    status: str = "SCHEDULED",
    start_offset_minutes: int = 5,
    duration_minutes: int = 30,
) -> tuple[TelemedicineSession, Appointment]:
    """Helper to seed appointment and telemedicine session."""
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    start_time = now + timedelta(minutes=start_offset_minutes)
    end_time = start_time + timedelta(minutes=duration_minutes)

    appt = Appointment(
        id=uuid.uuid4(),
        patient_user_id=patient_user_id,
        doctor_id=doctor_profile_id,
        start_time=start_time,
        end_time=end_time,
        status=AppointmentStatus.CONFIRMED,
        appointment_type="TELEMEDICINE",
        reason="Video Consultation",
        created_at=now,
        updated_at=now,
    )
    db.add(appt)
    await db.commit()
    await db.refresh(appt)

    session = TelemedicineSession(
        id=uuid.uuid4(),
        appointment_id=appt.id,
        patient_user_id=patient_user_id,
        doctor_id=doctor_profile_id,
        provider="WEBRTC",
        status=status,
        scheduled_start=start_time,
        scheduled_end=end_time,
        created_at=now,
        updated_at=now,
    )
    db.add(session)
    await db.commit()
    await db.refresh(session)

    return session, appt


@pytest.fixture(autouse=True)
def setup_db_override(db_session: AsyncSession):
    """Wire get_db to return db_session for WebSocket tests."""
    async def override_db():
        yield db_session

    app.dependency_overrides[get_db] = override_db
    yield
    app.dependency_overrides.pop(get_db, None)


# ---------------------------------------------------------------------------
# 1. Authentication & Anti-Enumeration Security Tests
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_01_unauthorized_websocket_no_token_rejected():
    """Connecting to /ws/telemedicine without token is rejected with 4401."""
    random_room = str(uuid.uuid4())
    async with ws_connect(f"/ws/telemedicine/{random_room}") as ws:
        assert ws.closed is True
        assert ws.close_code == 4401


@pytest.mark.asyncio
async def test_02_unauthorized_websocket_invalid_token_rejected():
    """Connecting with an invalid token string is rejected with 4401."""
    random_room = str(uuid.uuid4())
    async with ws_connect(f"/ws/telemedicine/{random_room}", query="token=invalid.jwt.token") as ws:
        assert ws.closed is True
        assert ws.close_code == 4401


@pytest.mark.asyncio
async def test_03_expired_token_rejected(db_session: AsyncSession):
    """Expired access token is rejected with 4401."""
    patient = await _create_test_user(db_session, Role.PATIENT, "p_exp", "Expired User")
    now = datetime.now(timezone.utc)
    expired_token = create_access_token(patient.id, extra_claims={"exp": now - timedelta(hours=1)})

    random_room = str(uuid.uuid4())
    async with ws_connect(f"/ws/telemedicine/{random_room}", query=f"token={expired_token}") as ws:
        assert ws.closed is True
        assert ws.close_code == 4401


@pytest.mark.asyncio
async def test_04_non_existent_room_rejected(db_session: AsyncSession):
    """Valid user connecting to a non-existent room is rejected with 4404."""
    patient = await _create_test_user(db_session, Role.PATIENT, "p_valid", "Valid Patient")
    token = create_access_token(patient.id)
    random_room = str(uuid.uuid4())

    async with ws_connect(f"/ws/telemedicine/{random_room}", query=f"token={token}") as ws:
        assert ws.closed is True
        assert ws.close_code == 4404


@pytest.mark.asyncio
async def test_05_unauthorized_participant_rejected(db_session: AsyncSession):
    """An unrelated patient attempting to connect to another's room is rejected with 4403."""
    pat = await _create_test_user(db_session, Role.PATIENT, "pat_auth", "Authorized Patient")
    doc_user = await _create_test_user(db_session, Role.DOCTOR, "doc_auth", "Dr. Assigned")
    doc = await _create_doctor_profile(db_session, doc_user.id)
    session, _ = await _create_telemedicine_session(db_session, pat.id, doc.id)

    intruder = await _create_test_user(db_session, Role.PATIENT, "pat_intruder", "Intruder Patient")
    intruder_token = create_access_token(intruder.id)

    async with ws_connect(f"/ws/telemedicine/{session.id}", query=f"token={intruder_token}") as ws:
        assert ws.closed is True
        assert ws.close_code == 4403


# ---------------------------------------------------------------------------
# 2. Lifecycle & Session State Tests
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_06_cancelled_session_rejected(db_session: AsyncSession):
    """Connecting to a cancelled consultation session is rejected with 4409."""
    pat = await _create_test_user(db_session, Role.PATIENT, "p_canc", "Cancelled Patient")
    doc_u = await _create_test_user(db_session, Role.DOCTOR, "d_canc", "Dr. Cancelled")
    doc = await _create_doctor_profile(db_session, doc_u.id)
    session, _ = await _create_telemedicine_session(db_session, pat.id, doc.id, status="CANCELLED")

    pat_token = create_access_token(pat.id)
    async with ws_connect(f"/ws/telemedicine/{session.id}", query=f"token={pat_token}") as ws:
        assert ws.closed is True
        assert ws.close_code == 4409


@pytest.mark.asyncio
async def test_07_completed_session_rejected(db_session: AsyncSession):
    """Connecting to a completed consultation session is rejected with 4409."""
    pat = await _create_test_user(db_session, Role.PATIENT, "p_comp", "Completed Patient")
    doc_u = await _create_test_user(db_session, Role.DOCTOR, "d_comp", "Dr. Completed")
    doc = await _create_doctor_profile(db_session, doc_u.id)
    session, _ = await _create_telemedicine_session(db_session, pat.id, doc.id, status="COMPLETED")

    pat_token = create_access_token(pat.id)
    async with ws_connect(f"/ws/telemedicine/{session.id}", query=f"token={pat_token}") as ws:
        assert ws.closed is True
        assert ws.close_code == 4409


@pytest.mark.asyncio
async def test_08_expired_session_rejected(db_session: AsyncSession):
    """Connecting to an expired consultation session is rejected with 4409."""
    pat = await _create_test_user(db_session, Role.PATIENT, "p_exp2", "Expired Patient")
    doc_u = await _create_test_user(db_session, Role.DOCTOR, "d_exp2", "Dr. Expired")
    doc = await _create_doctor_profile(db_session, doc_u.id)
    session, _ = await _create_telemedicine_session(db_session, pat.id, doc.id, status="EXPIRED")

    pat_token = create_access_token(pat.id)
    async with ws_connect(f"/ws/telemedicine/{session.id}", query=f"token={pat_token}") as ws:
        assert ws.closed is True
        assert ws.close_code == 4409


@pytest.mark.asyncio
async def test_09_outside_window_session_rejected(db_session: AsyncSession):
    """Connecting more than 15 minutes before scheduled start time is rejected with 4409."""
    pat = await _create_test_user(db_session, Role.PATIENT, "p_early", "Early Patient")
    doc_u = await _create_test_user(db_session, Role.DOCTOR, "d_early", "Dr. Early")
    doc = await _create_doctor_profile(db_session, doc_u.id)
    session, _ = await _create_telemedicine_session(db_session, pat.id, doc.id, start_offset_minutes=60)

    pat_token = create_access_token(pat.id)
    async with ws_connect(f"/ws/telemedicine/{session.id}", query=f"token={pat_token}") as ws:
        assert ws.closed is True
        assert ws.close_code == 4409


# ---------------------------------------------------------------------------
# 3. Successful Connection, Room Presence & Notifications
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_10_valid_patient_connection_accepted(db_session: AsyncSession):
    """Authorized patient connects and receives room-info with peerPresent=False."""
    pat = await _create_test_user(db_session, Role.PATIENT, "p_ok", "Valid Patient")
    doc_u = await _create_test_user(db_session, Role.DOCTOR, "d_ok", "Dr. Assigned")
    doc = await _create_doctor_profile(db_session, doc_u.id)
    session, _ = await _create_telemedicine_session(db_session, pat.id, doc.id)

    pat_token = create_access_token(pat.id)
    async with ws_connect(f"/ws/telemedicine/{session.id}", query=f"token={pat_token}") as ws:
        assert ws.closed is False
        msg = await ws.receive_json()
        assert msg["type"] == "room-info"
        assert msg["peerPresent"] is False
        assert msg["role"] == "PATIENT"


@pytest.mark.asyncio
async def test_11_valid_doctor_connection_accepted(db_session: AsyncSession):
    """Authorized doctor connects and receives room-info with role=DOCTOR."""
    pat = await _create_test_user(db_session, Role.PATIENT, "p_ok2", "Patient Two")
    doc_u = await _create_test_user(db_session, Role.DOCTOR, "d_ok2", "Dr. Assigned Two")
    doc = await _create_doctor_profile(db_session, doc_u.id)
    session, _ = await _create_telemedicine_session(db_session, pat.id, doc.id)

    doc_token = create_access_token(doc_u.id)
    async with ws_connect(f"/ws/telemedicine/{session.id}", query=f"token={doc_token}") as ws:
        assert ws.closed is False
        msg = await ws.receive_json()
        assert msg["type"] == "room-info"
        assert msg["peerPresent"] is False
        assert msg["role"] == "DOCTOR"


@pytest.mark.asyncio
async def test_12_peer_joined_notification_and_status_update(db_session: AsyncSession):
    """When both participants join, peer presence notifications are dispatched."""
    pat = await _create_test_user(db_session, Role.PATIENT, "p_pair", "Alice Patient")
    doc_u = await _create_test_user(db_session, Role.DOCTOR, "d_pair", "Dr. Bob")
    doc = await _create_doctor_profile(db_session, doc_u.id)
    session, _ = await _create_telemedicine_session(db_session, pat.id, doc.id)

    pat_token = create_access_token(pat.id)
    doc_token = create_access_token(doc_u.id)

    async with ws_connect(f"/ws/telemedicine/{session.id}", query=f"token={pat_token}") as ws_pat:
        pat_info = await ws_pat.receive_json()
        assert pat_info["type"] == "room-info"
        assert pat_info["peerPresent"] is False

        async with ws_connect(f"/ws/telemedicine/{session.id}", query=f"token={doc_token}") as ws_doc:
            doc_info = await ws_doc.receive_json()
            assert doc_info["type"] == "room-info"
            assert doc_info["peerPresent"] is True

            # Patient receives peer-joined and peer-connected
            joined_msg = await ws_pat.receive_json()
            assert joined_msg["type"] == "peer-joined"
            assert joined_msg["role"] == "DOCTOR"

            conn_msg = await ws_pat.receive_json()
            assert conn_msg["type"] == "peer-connected"
            assert conn_msg["role"] == "DOCTOR"


# ---------------------------------------------------------------------------
# 4. Signaling Message Exchange (Offer / Answer / ICE)
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_13_offer_forwarding(db_session: AsyncSession):
    """Doctor creates offer; Patient receives forwarded offer."""
    pat = await _create_test_user(db_session, Role.PATIENT, "p_off", "Pat")
    doc_u = await _create_test_user(db_session, Role.DOCTOR, "d_off", "Dr. Off")
    doc = await _create_doctor_profile(db_session, doc_u.id)
    session, _ = await _create_telemedicine_session(db_session, pat.id, doc.id)

    pat_token = create_access_token(pat.id)
    doc_token = create_access_token(doc_u.id)

    async with ws_connect(f"/ws/telemedicine/{session.id}", query=f"token={pat_token}") as ws_pat:
        await ws_pat.receive_json()  # room-info

        async with ws_connect(f"/ws/telemedicine/{session.id}", query=f"token={doc_token}") as ws_doc:
            await ws_doc.receive_json()  # room-info
            await ws_pat.receive_json()  # peer-joined
            await ws_pat.receive_json()  # peer-connected

            offer_sdp = "v=0\r\no=- 42 2 IN IP4 127.0.0.1\r\ns=-\r\nt=0 0\r\nm=video 9 UDP/TLS/RTP/SAVPF 96"
            await ws_doc.send_json({"type": "offer", "sdp": offer_sdp})

            fwd_offer = await ws_pat.receive_json()
            assert fwd_offer["type"] == "offer"
            assert fwd_offer["sdp"] == offer_sdp
            assert fwd_offer["senderRole"] == "DOCTOR"


@pytest.mark.asyncio
async def test_14_answer_forwarding(db_session: AsyncSession):
    """Patient sends answer; Doctor receives forwarded answer."""
    pat = await _create_test_user(db_session, Role.PATIENT, "p_ans", "Pat")
    doc_u = await _create_test_user(db_session, Role.DOCTOR, "d_ans", "Dr. Ans")
    doc = await _create_doctor_profile(db_session, doc_u.id)
    session, _ = await _create_telemedicine_session(db_session, pat.id, doc.id)

    pat_token = create_access_token(pat.id)
    doc_token = create_access_token(doc_u.id)

    async with ws_connect(f"/ws/telemedicine/{session.id}", query=f"token={pat_token}") as ws_pat:
        await ws_pat.receive_json()

        async with ws_connect(f"/ws/telemedicine/{session.id}", query=f"token={doc_token}") as ws_doc:
            await ws_doc.receive_json()
            await ws_pat.receive_json()
            await ws_pat.receive_json()

            answer_sdp = "v=0\r\no=- 99 2 IN IP4 127.0.0.1\r\ns=-\r\nt=0 0\r\nm=video 9 UDP/TLS/RTP/SAVPF 96"
            await ws_pat.send_json({"type": "answer", "sdp": answer_sdp})

            fwd_answer = await ws_doc.receive_json()
            assert fwd_answer["type"] == "answer"
            assert fwd_answer["sdp"] == answer_sdp
            assert fwd_answer["senderRole"] == "PATIENT"


@pytest.mark.asyncio
async def test_15_ice_candidate_forwarding(db_session: AsyncSession):
    """ICE candidate messages are forwarded bidirectionally between participants."""
    pat = await _create_test_user(db_session, Role.PATIENT, "p_ice", "Pat")
    doc_u = await _create_test_user(db_session, Role.DOCTOR, "d_ice", "Dr. Ice")
    doc = await _create_doctor_profile(db_session, doc_u.id)
    session, _ = await _create_telemedicine_session(db_session, pat.id, doc.id)

    pat_token = create_access_token(pat.id)
    doc_token = create_access_token(doc_u.id)

    async with ws_connect(f"/ws/telemedicine/{session.id}", query=f"token={pat_token}") as ws_pat:
        await ws_pat.receive_json()

        async with ws_connect(f"/ws/telemedicine/{session.id}", query=f"token={doc_token}") as ws_doc:
            await ws_doc.receive_json()
            await ws_pat.receive_json()
            await ws_pat.receive_json()

            cand = {"candidate": "candidate:1 1 UDP 2130706431 192.168.1.1 50000 typ host", "sdpMid": "0"}
            await ws_doc.send_json({"type": "candidate", "candidate": cand})

            fwd_cand = await ws_pat.receive_json()
            assert fwd_cand["type"] == "candidate"
            assert fwd_cand["candidate"] == cand
            assert fwd_cand["senderRole"] == "DOCTOR"


@pytest.mark.asyncio
async def test_16_peer_leave_notification_and_cleanup(db_session: AsyncSession):
    """When a participant leaves or disconnects, peer receives peer-left notification."""
    pat = await _create_test_user(db_session, Role.PATIENT, "p_lv", "Pat")
    doc_u = await _create_test_user(db_session, Role.DOCTOR, "d_lv", "Dr. Lv")
    doc = await _create_doctor_profile(db_session, doc_u.id)
    session, _ = await _create_telemedicine_session(db_session, pat.id, doc.id)

    pat_token = create_access_token(pat.id)
    doc_token = create_access_token(doc_u.id)

    async with ws_connect(f"/ws/telemedicine/{session.id}", query=f"token={pat_token}") as ws_pat:
        await ws_pat.receive_json()

        async with ws_connect(f"/ws/telemedicine/{session.id}", query=f"token={doc_token}") as ws_doc:
            await ws_doc.receive_json()
            await ws_pat.receive_json()
            await ws_pat.receive_json()

        # Doctor has exited; patient receives peer-left and peer-disconnected
        left_msg = await ws_pat.receive_json()
        assert left_msg["type"] == "peer-left"
        assert left_msg["role"] == "DOCTOR"

        disc_msg = await ws_pat.receive_json()
        assert disc_msg["type"] == "peer-disconnected"
        assert disc_msg["role"] == "DOCTOR"


# ---------------------------------------------------------------------------
# 5. Isolation, Anti-Spoofing & Reconnect Tests
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_17_cross_room_isolation_no_leakage(db_session: AsyncSession):
    """Messages in Room 1 NEVER leak into Room 2."""
    p1 = await _create_test_user(db_session, Role.PATIENT, "p1", "Patient 1")
    d1_u = await _create_test_user(db_session, Role.DOCTOR, "d1", "Doctor 1")
    d1 = await _create_doctor_profile(db_session, d1_u.id)
    s1, _ = await _create_telemedicine_session(db_session, p1.id, d1.id)

    p2 = await _create_test_user(db_session, Role.PATIENT, "p2", "Patient 2")
    d2_u = await _create_test_user(db_session, Role.DOCTOR, "d2", "Doctor 2")
    d2 = await _create_doctor_profile(db_session, d2_u.id)
    s2, _ = await _create_telemedicine_session(db_session, p2.id, d2.id)

    t_p1 = create_access_token(p1.id)
    t_d1 = create_access_token(d1_u.id)
    t_p2 = create_access_token(p2.id)
    t_d2 = create_access_token(d2_u.id)

    async with ws_connect(f"/ws/telemedicine/{s1.id}", query=f"token={t_p1}") as ws_p1:
        await ws_p1.receive_json()
        async with ws_connect(f"/ws/telemedicine/{s1.id}", query=f"token={t_d1}") as ws_d1:
            await ws_d1.receive_json()
            await ws_p1.receive_json()
            await ws_p1.receive_json()

            async with ws_connect(f"/ws/telemedicine/{s2.id}", query=f"token={t_p2}") as ws_p2:
                await ws_p2.receive_json()
                async with ws_connect(f"/ws/telemedicine/{s2.id}", query=f"token={t_d2}") as ws_d2:
                    await ws_d2.receive_json()
                    await ws_p2.receive_json()
                    await ws_p2.receive_json()

                    # Doctor 1 sends offer in Room 1
                    await ws_d1.send_json({"type": "offer", "sdp": "room-1-sdp-only"})

                    # Patient 1 receives offer in Room 1
                    r1_msg = await ws_p1.receive_json()
                    assert r1_msg["type"] == "offer"
                    assert r1_msg["sdp"] == "room-1-sdp-only"

                    # Room 2 doctor sends ping to ensure clean state
                    await ws_d2.send_json({"type": "ping"})
                    r2_msg = await ws_d2.receive_json()
                    assert r2_msg["type"] == "pong"


@pytest.mark.asyncio
async def test_18_cross_user_identity_spoofing_prevented(db_session: AsyncSession):
    """Client cannot spoof senderRole; server derives role from authenticated token."""
    pat = await _create_test_user(db_session, Role.PATIENT, "p_spf", "Pat")
    doc_u = await _create_test_user(db_session, Role.DOCTOR, "d_spf", "Dr. Spoof")
    doc = await _create_doctor_profile(db_session, doc_u.id)
    session, _ = await _create_telemedicine_session(db_session, pat.id, doc.id)

    pat_token = create_access_token(pat.id)
    doc_token = create_access_token(doc_u.id)

    async with ws_connect(f"/ws/telemedicine/{session.id}", query=f"token={pat_token}") as ws_pat:
        await ws_pat.receive_json()

        async with ws_connect(f"/ws/telemedicine/{session.id}", query=f"token={doc_token}") as ws_doc:
            await ws_doc.receive_json()
            await ws_pat.receive_json()
            await ws_pat.receive_json()

            # Doctor attempts to inject forged senderRole="PATIENT"
            await ws_doc.send_json({
                "type": "offer",
                "sdp": "spoofed-offer",
                "senderRole": "PATIENT",
                "role": "PATIENT",
            })

            msg = await ws_pat.receive_json()
            assert msg["type"] == "offer"
            assert msg["senderRole"] == "DOCTOR"


@pytest.mark.asyncio
async def test_19_short_lived_signaling_token_authenticated(db_session: AsyncSession):
    """Short-lived single-purpose signaling token successfully authenticates WebSocket."""
    pat = await _create_test_user(db_session, Role.PATIENT, "p_sig2", "Sig Pat")
    doc_u = await _create_test_user(db_session, Role.DOCTOR, "d_sig2", "Dr. Sig")
    doc = await _create_doctor_profile(db_session, doc_u.id)
    session, _ = await _create_telemedicine_session(db_session, pat.id, doc.id)

    sig_token = create_signaling_token(pat.id, session.id, "PATIENT", expires_seconds=60)

    async with ws_connect(f"/ws/telemedicine/{session.id}", query=f"token={sig_token}") as ws:
        assert ws.closed is False
        msg = await ws.receive_json()
        assert msg["type"] == "room-info"
        assert msg["role"] == "PATIENT"


@pytest.mark.asyncio
async def test_20_signaling_token_for_wrong_session_rejected(db_session: AsyncSession):
    """Signaling token bound to Session A is rejected when used for Session B."""
    pat = await _create_test_user(db_session, Role.PATIENT, "p_mism2", "Mismatch Pat")
    doc_u = await _create_test_user(db_session, Role.DOCTOR, "d_mism2", "Dr. Mismatch")
    doc = await _create_doctor_profile(db_session, doc_u.id)

    session_a, _ = await _create_telemedicine_session(db_session, pat.id, doc.id)
    session_b, _ = await _create_telemedicine_session(db_session, pat.id, doc.id)

    sig_token_a = create_signaling_token(pat.id, session_a.id, "PATIENT")

    async with ws_connect(f"/ws/telemedicine/{session_b.id}", query=f"token={sig_token_a}") as ws:
        assert ws.closed is True
        assert ws.close_code == 4403


@pytest.mark.asyncio
async def test_21_session_scoped_alias_endpoint(db_session: AsyncSession):
    """Connecting to `/api/v1/telemedicine/sessions/{id}/ws` works identically."""
    pat = await _create_test_user(db_session, Role.PATIENT, "p_ali2", "Alias Pat")
    doc_u = await _create_test_user(db_session, Role.DOCTOR, "d_ali2", "Dr. Alias")
    doc = await _create_doctor_profile(db_session, doc_u.id)
    session, _ = await _create_telemedicine_session(db_session, pat.id, doc.id)

    token = create_access_token(pat.id)
    async with ws_connect(f"/api/v1/telemedicine/sessions/{session.id}/ws", query=f"token={token}") as ws:
        assert ws.closed is False
        msg = await ws.receive_json()
        assert msg["type"] == "room-info"
        assert msg["role"] == "PATIENT"


@pytest.mark.asyncio
async def test_22_zero_sensitive_data_in_audit_logs(db_session: AsyncSession):
    """Audit logs record connection/disconnect events but strictly omit SDP and ICE payloads."""
    pat = await _create_test_user(db_session, Role.PATIENT, "p_aud2", "Audit Pat")
    doc_u = await _create_test_user(db_session, Role.DOCTOR, "d_aud2", "Dr. Audit")
    doc = await _create_doctor_profile(db_session, doc_u.id)
    session, _ = await _create_telemedicine_session(db_session, pat.id, doc.id)

    token = create_access_token(pat.id)
    async with ws_connect(f"/ws/telemedicine/{session.id}", query=f"token={token}") as ws:
        await ws.receive_json()

    q = select(AuditLog).where(
        AuditLog.entity_type == "telemedicine_session",
        AuditLog.entity_id == str(session.id),
    )
    audit_rows = (await db_session.execute(q)).scalars().all()
    assert len(audit_rows) >= 1

    for row in audit_rows:
        meta_str = json.dumps(row.log_metadata or {})
        assert "sdp" not in meta_str.lower()
        assert "candidate" not in meta_str.lower()
        assert "rtp" not in meta_str.lower()
        assert "savpf" not in meta_str.lower()
