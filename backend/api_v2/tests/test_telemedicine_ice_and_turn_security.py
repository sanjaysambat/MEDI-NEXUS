"""MediNexus AI API v2 - Task 25: Telemedicine WebRTC ICE/TURN Security & Signaling Tests.

Verifies:
- Dedicated /sessions/{id}/ice-config endpoint authentication, cross-patient/cross-doctor IDOR, lifecycle window/expiry
- Dynamic STUN/TURN configuration from environment variables with truthful NOT CONNECTED / CONFIGURED_UNVERIFIED / CONNECTED states
- RFC 5769 / Coturn ephemeral HMAC-SHA1 credential minting without leaking shared secrets in responses or audit logs
- Provider status endpoint omits TURN secrets/credentials
- Sec-WebSocket-Protocol bearer token handshake support (avoiding tokens in URL query strings)
"""

import asyncio
import base64
from datetime import datetime, timedelta, timezone
import hashlib
import hmac
import uuid

from httpx import AsyncClient
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.security import create_signaling_token, hash_password
from app.db.session import get_db
from app.main import app
from app.models.appointment import Appointment, AppointmentStatus
from app.models.audit import AuditLog
from app.models.doctor import DoctorProfile, VerificationStatus
from app.models.patient import PatientProfile
from app.models.telemedicine import TelemedicineSession
from app.models.user import Role, User


@pytest.fixture(autouse=True)
def setup_db_override(db_session: AsyncSession):
    """Wire get_db to SQLite test session for standalone ASGI WebSocket calls."""
    async def override_db():
        yield db_session

    app.dependency_overrides[get_db] = override_db
    yield
    app.dependency_overrides.pop(get_db, None)


def _now_utc() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


async def _seed_user(db: AsyncSession, role: Role, prefix: str, name: str) -> tuple[User, str]:
    from app.core.security import create_access_token

    u = User(
        id=uuid.uuid4(),
        email=f"{prefix}_{uuid.uuid4().hex[:6]}@medinexus.test",
        hashed_password=hash_password("SecurePass#2026"),
        full_name=name,
        role=role,
        is_active=True,
        email_verified=True,
    )
    db.add(u)
    await db.commit()
    await db.refresh(u)
    return u, create_access_token(u.id, extra_claims={"role": role.value})


async def _seed_consultation(
    db: AsyncSession,
    *,
    start_offset_minutes: int = 5,
    duration_minutes: int = 30,
    session_status: str = "SCHEDULED",
    appt_status: AppointmentStatus = AppointmentStatus.CONFIRMED,
):
    pat1, pat1_tok = await _seed_user(db, Role.PATIENT, "pat1_ice", "Patient One")
    pat2, pat2_tok = await _seed_user(db, Role.PATIENT, "pat2_ice", "Patient Two")
    doc1_u, doc1_tok = await _seed_user(db, Role.DOCTOR, "doc1_ice", "Dr. Authorized")
    doc2_u, doc2_tok = await _seed_user(db, Role.DOCTOR, "doc2_ice", "Dr. Intruder")
    hosp_u, hosp_tok = await _seed_user(db, Role.HOSPITAL_ADMIN, "hosp_ice", "Hosp Admin")

    db.add(PatientProfile(id=uuid.uuid4(), user_id=pat1.id, blood_group="O+"))
    db.add(PatientProfile(id=uuid.uuid4(), user_id=pat2.id, blood_group="A+"))

    doc1 = DoctorProfile(
        id=uuid.uuid4(),
        user_id=doc1_u.id,
        specialty="Cardiology",
        verification=VerificationStatus.VERIFIED,
        consultation_modes="Video",
    )
    doc2 = DoctorProfile(
        id=uuid.uuid4(),
        user_id=doc2_u.id,
        specialty="Dermatology",
        verification=VerificationStatus.VERIFIED,
        consultation_modes="Video",
    )
    db.add_all([doc1, doc2])
    await db.flush()

    now = _now_utc()
    appt = Appointment(
        id=uuid.uuid4(),
        patient_user_id=pat1.id,
        doctor_id=doc1.id,
        start_time=now + timedelta(minutes=start_offset_minutes),
        end_time=now + timedelta(minutes=start_offset_minutes + duration_minutes),
        status=appt_status,
        appointment_type="TELEMEDICINE",
        reason="Task 25 Video Consult",
        created_at=now,
        updated_at=now,
    )
    db.add(appt)
    await db.flush()

    sess = TelemedicineSession(
        id=uuid.uuid4(),
        appointment_id=appt.id,
        patient_user_id=pat1.id,
        doctor_id=doc1.id,
        status=session_status,
        provider="WEBRTC",
        provider_session_id=f"medinexus-{uuid.uuid4().hex[:8]}",
        scheduled_start=appt.start_time,
        scheduled_end=appt.end_time,
        created_at=now,
        updated_at=now,
    )
    db.add(sess)
    await db.commit()
    await db.refresh(sess)

    return {
        "session": sess,
        "pat1": pat1,
        "pat1_tok": pat1_tok,
        "pat2": pat2,
        "pat2_tok": pat2_tok,
        "doc1_u": doc1_u,
        "doc1_tok": doc1_tok,
        "doc2_u": doc2_u,
        "doc2_tok": doc2_tok,
        "hosp_u": hosp_u,
        "hosp_tok": hosp_tok,
    }


@pytest.mark.asyncio
async def test_ice_config_authorization_and_lifecycle_boundaries(
    client: AsyncClient,
    db_session: AsyncSession,
):
    """ICE config enforces authentication, cross-patient/cross-doctor IDOR, hospital admin exclusion,
    waiting-room window enforcement, and expiry blocking."""
    ctx = await _seed_consultation(db_session, start_offset_minutes=5)
    sid = ctx["session"].id

    # 1. Unauthenticated -> 401
    assert (await client.get(f"/api/v1/telemedicine/sessions/{sid}/ice-config")).status_code == 401

    # 2. Cross-patient, cross-doctor, and hospital admin -> 404 anti-enumeration
    for bad_tok in (ctx["pat2_tok"], ctx["doc2_tok"], ctx["hosp_tok"]):
        r = await client.get(
            f"/api/v1/telemedicine/sessions/{sid}/ice-config",
            headers={"Authorization": f"Bearer {bad_tok}"},
        )
        assert r.status_code == 404

    # 3. Authorized patient & doctor succeed (default STUN-only, TURN NOT CONNECTED)
    for ok_tok in (ctx["pat1_tok"], ctx["doc1_tok"]):
        r = await client.get(
            f"/api/v1/telemedicine/sessions/{sid}/ice-config",
            headers={"Authorization": f"Bearer {ok_tok}"},
        )
        assert r.status_code == 200
        body = r.json()
        assert body["session_id"] == str(sid)
        assert body["stun_configured"] is True
        assert body["stun_status"] == "CONFIGURED"
        assert body["turn_configured"] is False
        assert body["turn_status"] == "NOT CONNECTED"
        assert body["credential_type"] == "none"

    # 4. Future session (>15 min out) -> 409
    future_ctx = await _seed_consultation(db_session, start_offset_minutes=60)
    r_future = await client.get(
        f"/api/v1/telemedicine/sessions/{future_ctx['session'].id}/ice-config",
        headers={"Authorization": f"Bearer {future_ctx['pat1_tok']}"},
    )
    assert r_future.status_code == 409

    # 5. Expired session -> 410 Gone
    exp_ctx = await _seed_consultation(db_session, start_offset_minutes=-60, duration_minutes=30)
    r_exp = await client.get(
        f"/api/v1/telemedicine/sessions/{exp_ctx['session'].id}/ice-config",
        headers={"Authorization": f"Bearer {exp_ctx['pat1_tok']}"},
    )
    assert r_exp.status_code == 410


@pytest.mark.asyncio
async def test_ephemeral_turn_hmac_credentials_and_secret_redaction(
    client: AsyncClient,
    db_session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
):
    """When TURN shared secret is configured, authorized participants receive short-lived HMAC-SHA1
    TURN credentials while raw secrets never leak into responses, provider-status, or audit logs."""
    test_secret = "unit-test-ephemeral-coturn-secret-do-not-leak"
    monkeypatch.setenv("WEBRTC_STUN_URLS", '["stun:stun.l.google.com:19302"]')
    monkeypatch.setenv("WEBRTC_TURN_URLS", '["turns:turn.medinexus.test:5349"]')
    monkeypatch.setenv("WEBRTC_TURN_SHARED_SECRET", test_secret)
    monkeypatch.setenv("WEBRTC_TURN_CREDENTIAL_TTL_SECONDS", "180")
    monkeypatch.setenv("WEBRTC_TURN_VERIFIED", "false")
    get_settings.cache_clear()

    try:
        ctx = await _seed_consultation(db_session, start_offset_minutes=5)
        sid = ctx["session"].id

        # 1. /provider-status never emits TURN credentials or secrets
        r_prov = await client.get(
            "/api/v1/telemedicine/provider-status",
            headers={"Authorization": f"Bearer {ctx['pat1_tok']}"},
        )
        assert r_prov.status_code == 200
        prov = r_prov.json()
        assert prov["turn_configured"] is True
        assert prov["turn_status"] == "CONFIGURED_UNVERIFIED"
        assert prov["recording_status"] == "NOT CONNECTED"
        assert prov["transcription_status"] == "NOT CONNECTED"
        assert test_secret not in str(prov)
        assert all("credential" not in srv for srv in prov["ice_servers"])

        # 2. Authorized participant gets valid short-lived HMAC-SHA1 credential
        r_ice = await client.get(
            f"/api/v1/telemedicine/sessions/{sid}/ice-config",
            headers={"Authorization": f"Bearer {ctx['doc1_tok']}"},
        )
        assert r_ice.status_code == 200
        data = r_ice.json()
        assert data["turn_configured"] is True
        assert data["turn_status"] == "CONFIGURED_UNVERIFIED"
        assert data["credential_type"] == "ephemeral_hmac"
        assert data["ttl_seconds"] == 180
        assert test_secret not in str(data)

        turn_entry = next(s for s in data["ice_servers"] if any("turn" in u for u in s["urls"]))
        expected_digest = hmac.new(
            test_secret.encode("utf-8"),
            turn_entry["username"].encode("utf-8"),
            hashlib.sha1,
        ).digest()
        assert turn_entry["credential"] == base64.b64encode(expected_digest).decode("ascii")
        assert str(ctx["doc1_u"].id) in turn_entry["username"]

        # 3. Audit log does NOT contain shared secret, TURN username, or TURN credential
        logs = (
            await db_session.execute(
                select(AuditLog).where(
                    AuditLog.entity_id == str(sid),
                    AuditLog.action == "TELEMEDICINE_ICE_CONFIG_ISSUED",
                )
            )
        ).scalars().all()
        assert len(logs) == 1
        meta_str = str(logs[0].log_metadata)
        assert test_secret not in meta_str
        assert turn_entry["credential"] not in meta_str
        assert turn_entry["username"] not in meta_str
    finally:
        get_settings.cache_clear()


@pytest.mark.asyncio
async def test_websocket_sec_websocket_protocol_bearer_handshake_without_url_token(
    db_session: AsyncSession,
):
    """WebSocket signaling accepts Sec-WebSocket-Protocol `bearer, <token>` and echoes subprotocol
    so tokens are never exposed in query strings."""
    ctx = await _seed_consultation(db_session, start_offset_minutes=5)
    sid = ctx["session"].id
    pat_sig_token = create_signaling_token(ctx["pat1"].id, sid, "patient")

    client_queue: asyncio.Queue = asyncio.Queue()
    server_queue: asyncio.Queue = asyncio.Queue()

    scope = {
        "type": "websocket",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "scheme": "ws",
        "path": f"/ws/telemedicine/{sid}",
        "raw_path": f"/ws/telemedicine/{sid}".encode("utf-8"),
        "query_string": b"",  # NO token in URL!
        "headers": [(b"sec-websocket-protocol", f"bearer, {pat_sig_token}".encode("utf-8"))],
        "subprotocols": ["bearer", pat_sig_token],
    }

    async def receive():
        return await client_queue.get()

    async def send(message):
        await server_queue.put(message)

    task = asyncio.create_task(app(scope, receive, send))
    await client_queue.put({"type": "websocket.connect"})

    accept_msg = await asyncio.wait_for(server_queue.get(), timeout=3.0)
    assert accept_msg["type"] == "websocket.accept"
    assert accept_msg.get("subprotocol") == "bearer"

    room_info = await asyncio.wait_for(server_queue.get(), timeout=3.0)
    import json
    assert room_info["type"] == "websocket.send"
    assert json.loads(room_info["text"])["type"] == "room-info"

    await client_queue.put({"type": "websocket.disconnect", "code": 1000})
    await asyncio.wait_for(task, timeout=2.0)
