import uuid
from datetime import timedelta
import pytest
from sqlalchemy import select
from starlette.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from app.core.database import SessionLocal
from app.main import app
from app.models.appointment import Appointment, AppointmentStatus, AppointmentType
from app.models.base import utcnow
from app.models.profiles import DoctorProfile, Verification
from app.models.telemedicine import TelemedicineSession
from app.models.user import User
from tests.conftest import auth, signup


async def _setup_telemedicine_session(client):
    patient_tokens = await signup(
        client, f"patient-{uuid.uuid4()}@medinexus.health", "PATIENT", "Alice Patient"
    )
    doctor_tokens = await signup(
        client, f"doctor-{uuid.uuid4()}@medinexus.health", "DOCTOR", "Dr. Bob"
    )

    async with SessionLocal() as db:
        patient_user = await db.scalar(
            select(User).where(User.email == patient_tokens["user"]["email"])
        )
        doctor_user = await db.scalar(
            select(User).where(User.email == doctor_tokens["user"]["email"])
        )
        doctor_profile = await db.scalar(
            select(DoctorProfile).where(DoctorProfile.user_id == doctor_user.id)
        )
        doctor_profile.verification = Verification.VERIFIED
        doctor_profile.consultation_modes = "In-person,Video"

        appointment = Appointment(
            patient_user_id=patient_user.id,
            doctor_id=doctor_profile.id,
            start_time=utcnow() + timedelta(minutes=5),
            end_time=utcnow() + timedelta(minutes=35),
            status=AppointmentStatus.CONFIRMED,
            appointment_type=AppointmentType.TELEMEDICINE,
        )
        db.add(appointment)
        await db.commit()

        session = TelemedicineSession(
            appointment_id=appointment.id,
            patient_user_id=patient_user.id,
            doctor_id=doctor_profile.id,
            provider="WEBRTC_NATIVE",
            status="SCHEDULED",
            scheduled_start=appointment.start_time,
            scheduled_end=appointment.end_time,
        )
        db.add(session)
        await db.commit()

        return {
            "session_id": str(session.id),
            "appointment_id": str(appointment.id),
            "patient_token": patient_tokens["accessToken"],
            "doctor_token": doctor_tokens["accessToken"],
            "patient_id": str(patient_user.id),
            "doctor_id": str(doctor_user.id),
        }


@pytest.mark.asyncio
async def test_webrtc_ws_missing_token_rejected(client):
    data = await _setup_telemedicine_session(client)
    session_id = data["session_id"]

    with TestClient(app) as tc:
        with pytest.raises(WebSocketDisconnect) as exc:
            with tc.websocket_connect(f"/api/v1/telemedicine/sessions/{session_id}/ws"):
                pass
        assert exc.value.code == 4401


@pytest.mark.asyncio
async def test_webrtc_ws_invalid_token_rejected(client):
    data = await _setup_telemedicine_session(client)
    session_id = data["session_id"]

    with TestClient(app) as tc:
        with pytest.raises(WebSocketDisconnect) as exc:
            with tc.websocket_connect(
                f"/api/v1/telemedicine/sessions/{session_id}/ws?token=invalid.jwt.token"
            ):
                pass
        assert exc.value.code == 4401


@pytest.mark.asyncio
async def test_webrtc_ws_nonexistent_session_rejected(client):
    data = await _setup_telemedicine_session(client)
    fake_session_id = str(uuid.uuid4())

    with TestClient(app) as tc:
        with pytest.raises(WebSocketDisconnect) as exc:
            with tc.websocket_connect(
                f"/api/v1/telemedicine/sessions/{fake_session_id}/ws?token={data['patient_token']}"
            ):
                pass
        assert exc.value.code == 4404


@pytest.mark.asyncio
async def test_webrtc_ws_unauthorized_user_rejected(client):
    data = await _setup_telemedicine_session(client)
    outsider_tokens = await signup(
        client, f"outsider-{uuid.uuid4()}@medinexus.health", "PATIENT", "Eve Outsider"
    )

    with TestClient(app) as tc:
        with pytest.raises(WebSocketDisconnect) as exc:
            with tc.websocket_connect(
                f"/api/v1/telemedicine/sessions/{data['session_id']}/ws?token={outsider_tokens['accessToken']}"
            ):
                pass
        assert exc.value.code == 4403


@pytest.mark.asyncio
async def test_webrtc_ws_cancelled_session_rejected(client):
    data = await _setup_telemedicine_session(client)

    async with SessionLocal() as db:
        session = await db.scalar(
            select(TelemedicineSession).where(
                TelemedicineSession.id == uuid.UUID(data["session_id"])
            )
        )
        session.status = "CANCELLED"
        await db.commit()

    with TestClient(app) as tc:
        with pytest.raises(WebSocketDisconnect) as exc:
            with tc.websocket_connect(
                f"/api/v1/telemedicine/sessions/{data['session_id']}/ws?token={data['patient_token']}"
            ):
                pass
        assert exc.value.code == 4409


@pytest.mark.asyncio
async def test_webrtc_ws_authorized_patient_and_doctor_signaling_exchange(client):
    data = await _setup_telemedicine_session(client)
    session_id = data["session_id"]
    patient_tok = data["patient_token"]
    doctor_tok = data["doctor_token"]

    with TestClient(app) as tc:
        # 1. Patient connects first
        with tc.websocket_connect(
            f"/api/v1/telemedicine/sessions/{session_id}/ws?token={patient_tok}"
        ) as patient_ws:
            p_info = patient_ws.receive_json()
            assert p_info["type"] == "room-info"
            assert p_info["role"] == "patient"
            assert p_info["peerPresent"] is False
            assert "iceServers" in p_info

            # 2. Doctor connects
            with tc.websocket_connect(
                f"/api/v1/telemedicine/sessions/{session_id}/ws?token={doctor_tok}"
            ) as doc_ws:
                d_info = doc_ws.receive_json()
                assert d_info["type"] == "room-info"
                assert d_info["role"] == "doctor"
                assert d_info["peerPresent"] is True

                # Patient receives notification that doctor joined
                p_notif = patient_ws.receive_json()
                assert p_notif["type"] == "peer-joined"
                assert p_notif["role"] == "doctor"

                # 3. Doctor sends SDP Offer -> Patient receives it
                doc_ws.send_json(
                    {
                        "type": "offer",
                        "sdp": "v=0\r\no=doctor 12345 12345 IN IP4 0.0.0.0\r\ns=-\r\nt=0 0\r\n",
                    }
                )
                p_msg = patient_ws.receive_json()
                assert p_msg["type"] == "offer"
                assert p_msg["from"] == "doctor"
                assert "v=0" in p_msg["sdp"]

                # 4. Patient sends SDP Answer -> Doctor receives it
                patient_ws.send_json(
                    {
                        "type": "answer",
                        "sdp": "v=0\r\no=patient 54321 54321 IN IP4 0.0.0.0\r\ns=-\r\nt=0 0\r\n",
                    }
                )
                d_msg = doc_ws.receive_json()
                assert d_msg["type"] == "answer"
                assert d_msg["from"] == "patient"
                assert "v=0" in d_msg["sdp"]

                # 5. Doctor sends ICE candidate -> Patient receives it
                doc_ws.send_json(
                    {
                        "type": "candidate",
                        "candidate": {"candidate": "candidate:1 1 UDP 2122260223 192.168.1.1 50000 typ host"},
                    }
                )
                p_cand = patient_ws.receive_json()
                assert p_cand["type"] == "candidate"
                assert p_cand["from"] == "doctor"
                assert "candidate:1" in p_cand["candidate"]["candidate"]

                # 6. Ping / Pong
                patient_ws.send_json({"type": "ping"})
                assert patient_ws.receive_json() == {"type": "pong"}

                # 7. Doctor sends hangup
                doc_ws.send_json({"type": "hangup"})
                p_hangup = patient_ws.receive_json()
                assert p_hangup["type"] == "peer-left"
                assert p_hangup["role"] == "doctor"
                assert p_hangup["reason"] == "hangup"


@pytest.mark.asyncio
async def test_webrtc_ws_session_isolation(client):
    data_a = await _setup_telemedicine_session(client)
    data_b = await _setup_telemedicine_session(client)

    with TestClient(app) as tc:
        with tc.websocket_connect(
            f"/api/v1/telemedicine/sessions/{data_a['session_id']}/ws?token={data_a['patient_token']}"
        ) as ws_a, tc.websocket_connect(
            f"/api/v1/telemedicine/sessions/{data_b['session_id']}/ws?token={data_b['patient_token']}"
        ) as ws_b:
            # Drain room-info
            assert ws_a.receive_json()["type"] == "room-info"
            assert ws_b.receive_json()["type"] == "room-info"

            # Connect Doctor in Session A
            with tc.websocket_connect(
                f"/api/v1/telemedicine/sessions/{data_a['session_id']}/ws?token={data_a['doctor_token']}"
            ) as ws_doc_a:
                assert ws_doc_a.receive_json()["type"] == "room-info"
                # ws_a receives peer-joined
                assert ws_a.receive_json()["type"] == "peer-joined"

                # Send offer in Session A
                ws_doc_a.send_json({"type": "offer", "sdp": "sdp-for-room-a"})
                offer_a = ws_a.receive_json()
                assert offer_a["sdp"] == "sdp-for-room-a"

                # Session B sends ping and verifies it receives ONLY pong, never Session A's offer
                ws_b.send_json({"type": "ping"})
                assert ws_b.receive_json() == {"type": "pong"}


@pytest.mark.asyncio
async def test_webrtc_ws_invalid_messages_and_payload_limits(client):
    data = await _setup_telemedicine_session(client)

    with TestClient(app) as tc:
        with tc.websocket_connect(
            f"/api/v1/telemedicine/sessions/{data['session_id']}/ws?token={data['patient_token']}"
        ) as ws:
            assert ws.receive_json()["type"] == "room-info"

            # 1. Invalid JSON
            ws.send_text("not a json string")
            err = ws.receive_json()
            assert err["type"] == "error"
            assert err["message"] == "Invalid JSON"

            # 2. Offer missing SDP
            ws.send_json({"type": "offer"})
            err2 = ws.receive_json()
            assert err2["type"] == "error"
            assert "SDP missing" in err2["message"]

            # 3. Candidate missing candidate
            ws.send_json({"type": "candidate"})
            err3 = ws.receive_json()
            assert err3["type"] == "error"
            assert "Candidate missing" in err3["message"]

            # 4. Unknown message type
            ws.send_json({"type": "unknown_action"})
            err4 = ws.receive_json()
            assert err4["type"] == "error"
            assert "Unsupported" in err4["message"]

            # 5. Peer missing notification
            ws.send_json({"type": "offer", "sdp": "dummy-sdp"})
            missing = ws.receive_json()
            assert missing["type"] == "peer-missing"
