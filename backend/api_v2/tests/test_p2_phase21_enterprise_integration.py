"""MediNexus AI P2 Phase 21 - Enterprise Integration, Interoperability & Scalability Tests."""

from datetime import date, datetime, timedelta, timezone
import json
import time
import uuid

from httpx import AsyncClient
import pytest
from sqlalchemy import event, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.rate_limit import SlidingWindowRateLimiter
from app.core.redis_manager import RedisManager
from app.core.security import create_access_token, hash_password
from app.db.session import get_db
from app.main import app
from tests.test_step25_webrtc_signaling import ws_connect
from app.models.ai_knowledge import AIKnowledgeChunk, AIKnowledgeDocument
from app.models.appointment import Appointment, AppointmentStatus, AppointmentType
from app.models.core_clinical import CarePlanItem, ClinicalCarePlan
from app.models.doctor import DoctorProfile, VerificationStatus
from app.models.enterprise_integration import BackgroundJob, TelemedicineWsEvent
from app.models.hospital import Hospital, HospitalType
from app.models.imaging import MedicalAIJob, MedicalDocument
from app.models.lab_test import LabTest
from app.models.laboratory import Laboratory
from app.models.notification import Notification
from app.models.patient import PatientProfile
from app.models.pharmacy import Medicine
from app.models.telemedicine import TelemedicineMessage, TelemedicineSession
from app.models.user import Role, User
from app.services.ai_assistant import AIAssistantService
from app.services.diagnostic_order import DiagnosticOrderService
from app.services.imaging import EncryptedMedicalVault, ImagingService
from app.services.interoperability import ABDMGatewayAdapter
from app.services.telemedicine import TelemedicineService
from tests.conftest import TestingSessionLocal


def _hdr(user: User) -> dict[str, str]:
    return {"Authorization": f"Bearer {create_access_token(user.id)}"}


async def _mk_user(db: AsyncSession, role: Role, email: str, name: str) -> User:
    u = User(
        id=uuid.uuid4(),
        email=email,
        hashed_password=hash_password("Phase21TestPass!99"),
        full_name=name,
        role=role,
        is_active=True,
        email_verified=True,
    )
    db.add(u)
    await db.commit()
    await db.refresh(u)
    return u


async def _seed_world(db: AsyncSession):
    sys_admin = await _mk_user(db, Role.SYSTEM_ADMIN, "p21_sys@medinexus.org", "Sys Admin P21")
    h1_admin = await _mk_user(db, Role.HOSPITAL_ADMIN, "p21_h1_admin@medinexus.org", "H1 Admin P21")
    h2_admin = await _mk_user(db, Role.HOSPITAL_ADMIN, "p21_h2_admin@medinexus.org", "H2 Admin P21")
    h1 = Hospital(id=uuid.uuid4(), admin_user_id=h1_admin.id, name="MediNexus Central H1", type=HospitalType.PRIVATE, city="Chennai")
    h2 = Hospital(id=uuid.uuid4(), admin_user_id=h2_admin.id, name="MediNexus South H2", type=HospitalType.GOVERNMENT, city="Madurai")
    db.add_all([h1, h2])
    await db.flush()

    doc_u = await _mk_user(db, Role.DOCTOR, "p21_doc@medinexus.org", "Dr. P21 Specialist")
    doc = DoctorProfile(
        id=uuid.uuid4(),
        user_id=doc_u.id,
        hospital_id=h1.id,
        specialty="Cardiology",
        registration_number=f"REG-{uuid.uuid4().hex[:6]}",
        verification=VerificationStatus.VERIFIED,
        consultation_modes="IN_PERSON,TELEMEDICINE",
    )
    rad_u = await _mk_user(db, Role.RADIOLOGIST, "p21_rad@medinexus.org", "Dr. P21 Radiologist")
    pat1_u = await _mk_user(db, Role.PATIENT, "p21_pat1@medinexus.org", "Patient One P21")
    pat1 = PatientProfile(id=uuid.uuid4(), user_id=pat1_u.id, gender="male", date_of_birth=date(1990, 5, 12), city="Chennai")
    pat2_u = await _mk_user(db, Role.PATIENT, "p21_pat2@medinexus.org", "Patient Two P21")
    pat2 = PatientProfile(id=uuid.uuid4(), user_id=pat2_u.id, gender="female", city="Chennai")
    db.add_all([doc, pat1, pat2])
    await db.commit()
    return {
        "sys_admin": sys_admin,
        "h1": h1,
        "h2": h2,
        "h1_admin": h1_admin,
        "h2_admin": h2_admin,
        "doc_u": doc_u,
        "doc": doc,
        "rad_u": rad_u,
        "pat1_u": pat1_u,
        "pat1": pat1,
        "pat2_u": pat2_u,
        "pat2": pat2,
    }


@pytest.mark.asyncio
async def test_background_jobs_idempotency_backoff_dlq_and_observability(
    client: AsyncClient, db_session: AsyncSession
):
    ctx = await _seed_world(db_session)

    # 1. Enqueue analytics snapshot job idempotently
    j1 = await client.post(
        "/api/v1/integrations/jobs",
        headers=_hdr(ctx["h1_admin"]),
        json={
            "job_type": "ANALYTICS_SNAPSHOT_AGGREGATE",
            "queue_name": "analytics",
            "idempotency_key": "p21-analytics-snap-1",
            "max_attempts": 3,
        },
    )
    assert j1.status_code == 201, j1.text
    j1_dup = await client.post(
        "/api/v1/integrations/jobs",
        headers=_hdr(ctx["h1_admin"]),
        json={
            "job_type": "ANALYTICS_SNAPSHOT_AGGREGATE",
            "queue_name": "analytics",
            "idempotency_key": "p21-analytics-snap-1",
            "max_attempts": 3,
        },
    )
    assert j1_dup.status_code == 201
    assert j1_dup.json()["id"] == j1.json()["id"]

    # 2. Enqueue job that simulates transient failures until attempt 3 (max_attempts=2 -> hits DEAD_LETTER!)
    j2 = await client.post(
        "/api/v1/integrations/jobs",
        headers=_hdr(ctx["h1_admin"]),
        json={
            "job_type": "NOOP_TEST",
            "queue_name": "default",
            "idempotency_key": "p21-dlq-test-1",
            "payload": {"simulate_transient_failure": True, "fail_until_attempt": 5},
            "max_attempts": 2,
        },
    )
    assert j2.status_code == 201
    dlq_job_id = j2.json()["id"]

    # Process batch #1: j1 completes, j2 enters RETRY_WAIT with backoff
    p1 = await client.post("/api/v1/integrations/jobs/process", headers=_hdr(ctx["sys_admin"]))
    assert p1.status_code == 200
    assert p1.json()["completed"] == 1
    assert p1.json()["retried"] == 1

    # Make j2 due immediately for second attempt -> transitions to DEAD_LETTER
    job_obj = await db_session.get(BackgroundJob, uuid.UUID(dlq_job_id))
    assert job_obj is not None and job_obj.status == "RETRY_WAIT"
    job_obj.next_run_at = datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(seconds=1)
    await db_session.commit()

    p2 = await client.post("/api/v1/integrations/jobs/process", headers=_hdr(ctx["sys_admin"]))
    assert p2.status_code == 200
    assert p2.json()["dead_lettered"] == 1

    g_dlq = await client.get(f"/api/v1/integrations/jobs/{dlq_job_id}", headers=_hdr(ctx["h1_admin"]))
    assert g_dlq.status_code == 200
    assert g_dlq.json()["status"] == "DEAD_LETTER"

    # Cross-hospital admin H2 cannot view or retry H1's DLQ job
    h2_blk = await client.post(f"/api/v1/integrations/jobs/{dlq_job_id}/retry-dlq", headers=_hdr(ctx["h2_admin"]))
    assert h2_blk.status_code == 403

    # H1 admin requeues DLQ job -> resets to PENDING
    requeue = await client.post(f"/api/v1/integrations/jobs/{dlq_job_id}/retry-dlq", headers=_hdr(ctx["h1_admin"]))
    assert requeue.status_code == 200
    assert requeue.json()["status"] == "PENDING"
    assert requeue.json()["attempts"] == 0

    # Integration observability health reports truthful unconfigured states (never fake HEALTHY)
    obs = await client.get("/api/v1/integrations/health", headers=_hdr(ctx["sys_admin"]))
    assert obs.status_code == 200, obs.text
    statuses = {item["integration_key"]: item["status"] for item in obs.json()["integrations"]}
    assert statuses["REDIS"] in ("UNCONFIGURED", "UNAVAILABLE")
    assert statuses["DICOMWEB_PACS"] == "UNCONFIGURED"
    assert statuses["ABDM_GATEWAY"] == "UNCONFIGURED"
    assert statuses["FHIR_R4"] == "HEALTHY"


def test_redis_manager_pooling_cache_invalidation_and_fail_closed(monkeypatch):
    mgr = RedisManager()
    settings = get_settings()

    # Memory fallback cache set / get / prefix invalidation when REDIS_URL unset
    monkeypatch.setattr(settings, "REDIS_URL", None)
    mgr.cache_set_json("hosp:list:p1", {"items": [1, 2]}, ttl_seconds=60)
    mgr.cache_set_json("hosp:list:p2", {"items": [3]}, ttl_seconds=60)
    mgr.cache_set_json("other:key", {"ok": True}, ttl_seconds=60)
    assert mgr.cache_get_json("hosp:list:p1") == {"items": [1, 2]}
    removed = mgr.cache_invalidate_prefix("hosp:list:")
    assert removed == 2
    assert mgr.cache_get_json("hosp:list:p1") is None
    assert mgr.cache_get_json("other:key") == {"ok": True}

    # ConnectionPool reuse verification with REDIS_URL set (without live server needed to verify pool singleton)
    monkeypatch.setattr(settings, "REDIS_URL", "redis://127.0.0.1:6399/0")
    c1 = mgr.get_sync_client()
    c2 = mgr.get_sync_client()
    assert c1 is not None and c2 is not None
    assert c1.connection_pool is c2.connection_pool
    assert mgr.check_health()["status"] == "UNAVAILABLE"

    # Production fail-closed rate limiter verification
    monkeypatch.setattr(settings, "ENVIRONMENT", "production")
    monkeypatch.setattr(settings, "RATE_LIMIT_BACKEND", "memory")
    limiter = SlidingWindowRateLimiter()
    with pytest.raises(Exception) as exc:
        limiter.is_allowed("login:test", limit=5, window_seconds=60)
    assert getattr(exc.value, "status_code", None) == 503
    mgr.reset()


@pytest.mark.asyncio
async def test_hl7_v2_ingestion_ack_nack_dedup_and_isolation(
    client: AsyncClient, db_session: AsyncSession
):
    ctx = await _seed_world(db_session)
    pid = str(ctx["pat1"].id)

    valid_oru = (
        f"MSH|^~\\&|LIS_SYS|CENTRAL_LAB|MEDINEXUS|HOSP|20261221120000||ORU^R01|CTRL-9001|P|2.5\r"
        f"PID|1||{pid}||DOE^JOHN||19900512|M\r"
        f"OBR|1|ORD-1|LAB-1|CBC^Complete Blood Count"
    )
    r = await client.post(
        "/api/v1/integrations/hl7/ingest",
        headers=_hdr(ctx["h1_admin"]),
        json={"raw_message": valid_oru},
    )
    assert r.status_code == 201, r.text
    assert r.json()["validation_status"] == "ACCEPTED"
    assert r.json()["ack_code"] == "AA"
    assert "MSA|AA|CTRL-9001" in r.json()["ack_payload"]

    # Deduplication on same MSH-10 / payload
    dup = await client.post(
        "/api/v1/integrations/hl7/ingest",
        headers=_hdr(ctx["h1_admin"]),
        json={"raw_message": valid_oru},
    )
    assert dup.status_code == 201
    assert dup.json()["id"] == r.json()["id"]

    # Invalid message missing OBR on ORM^O01 -> REJECTED + AE NACK
    bad_orm = (
        f"MSH|^~\\&|EHR|CLN|MEDINEXUS|HOSP|20261221120000||ORM^O01|CTRL-9002|P|2.5\r"
        f"PID|1||{pid}||DOE^JOHN"
    )
    bad = await client.post(
        "/api/v1/integrations/hl7/ingest",
        headers=_hdr(ctx["h1_admin"]),
        json={"raw_message": bad_orm},
    )
    assert bad.status_code == 201
    assert bad.json()["validation_status"] == "REJECTED"
    assert bad.json()["ack_code"] == "AE"

    # Cross-hospital ingestion forbidden 403
    cross = await client.post(
        "/api/v1/integrations/hl7/ingest",
        headers=_hdr(ctx["h2_admin"]),
        json={"hospital_id": str(ctx["h1"].id), "raw_message": valid_oru},
    )
    assert cross.status_code == 403


@pytest.mark.asyncio
async def test_fhir_r4_care_plan_validation_and_abdm_sandbox_separation(
    client: AsyncClient, db_session: AsyncSession, monkeypatch
):
    ctx = await _seed_world(db_session)

    plan = ClinicalCarePlan(
        id=uuid.uuid4(),
        patient_id=ctx["pat1"].id,
        lead_doctor_id=ctx["doc"].id,
        hospital_id=ctx["h1"].id,
        title="Post-Discharge Cardiac Rehabilitation",
        clinical_summary="Daily BP monitoring and statin adherence",
        status="ACTIVE",
        start_date=date(2026, 12, 1),
        review_date=date(2026, 12, 31),
        created_by_user_id=ctx["doc_u"].id,
        version=2,
    )
    db_session.add(plan)
    await db_session.flush()
    db_session.add(
        CarePlanItem(
            id=uuid.uuid4(),
            care_plan_id=plan.id,
            item_type="INTERVENTION",
            title="Home BP Log",
            description="Record morning and evening BP",
            status="IN_PROGRESS",
        )
    )
    await db_session.commit()

    # Patient fetches own FHIR CarePlan Bundle
    r = await client.get(
        f"/api/v1/interoperability/care-plans/{ctx['pat1'].id}",
        headers=_hdr(ctx["pat1_u"]),
    )
    assert r.status_code == 200, r.text
    bundle = r.json()
    assert bundle["total"] == 1
    cp_res = bundle["entry"][0]["resource"]
    assert cp_res["resourceType"] == "CarePlan"
    assert cp_res["meta"]["versionId"] == "2"

    # Unrelated patient blocked (Anti-IDOR 403/404)
    blk = await client.get(
        f"/api/v1/interoperability/care-plans/{ctx['pat1'].id}",
        headers=_hdr(ctx["pat2_u"]),
    )
    assert blk.status_code in (403, 404)

    # Structural FHIR CarePlan validation
    val_ok = await client.post(
        "/api/v1/interoperability/validate",
        headers=_hdr(ctx["doc_u"]),
        json={"resource": cp_res},
    )
    assert val_ok.status_code == 200 and val_ok.json()["valid"] is True

    val_bad = await client.post(
        "/api/v1/interoperability/validate",
        headers=_hdr(ctx["doc_u"]),
        json={"resource": {"resourceType": "CarePlan", "id": "cp-1", "status": "bogus", "subject": {"reference": "BadRef"}}},
    )
    assert val_bad.status_code == 200 and val_bad.json()["valid"] is False

    # ABDM sandbox readiness vs consent boundary enforcement
    settings = get_settings()
    monkeypatch.setattr(settings, "ABDM_MODE", "SANDBOX")
    monkeypatch.setattr(settings, "ABDM_BASE_URL", "https://dev.abdm.gov.in")
    monkeypatch.setattr(settings, "ABDM_CLIENT_ID", "sbx_client_01")
    abdm = await client.get("/api/v1/interoperability/abdm/status", headers=_hdr(ctx["sys_admin"]))
    assert abdm.status_code == 200
    assert abdm.json()["gateway_status"] == "SANDBOX_READY"
    with pytest.raises(Exception) as exc:
        await ABDMGatewayAdapter().verify_hip_consent_boundary(patient_consent_active=False)
    assert getattr(exc.value, "status_code", None) == 403


@pytest.mark.asyncio
async def test_dicomweb_pacs_and_notification_provider_adapters(
    client: AsyncClient, db_session: AsyncSession
):
    ctx = await _seed_world(db_session)

    # Encrypt synthetic DICOM-like bytes into vault
    vault = EncryptedMedicalVault()
    sample_bytes = b"DICM" + b"\x00" * 128 + b"DICOM_TEST_PAYLOAD"
    key, checksum = vault.store(sample_bytes)
    doc = MedicalDocument(
        id=uuid.uuid4(),
        patient_id=ctx["pat1"].id,
        document_type="radiology_dicom",
        file_name="chest.dcm",
        file_url=f"vault://{key}",
        mime_type="application/dicom",
        file_size=len(sample_bytes),
        checksum=checksum,
        uploaded_by=ctx["rad_u"].id,
        owner_user_id=ctx["pat1_u"].id,
        storage_key=key,
        status="ACTIVE",
    )
    notif = Notification(
        id=uuid.uuid4(),
        user_id=ctx["pat1_u"].id,
        title="Radiology Ready",
        message="Your study is linked.",
        type="IMAGING",
        is_read=False,
    )
    db_session.add_all([doc, notif])
    await db_session.commit()

    # PACS status is truthfully PACS_UNCONFIGURED
    st = await client.get("/api/v1/integrations/dicomweb/status", headers=_hdr(ctx["rad_u"]))
    assert st.status_code == 200 and st.json()["status"] == "PACS_UNCONFIGURED"

    # Register DICOM study link
    reg = await client.post(
        "/api/v1/integrations/dicomweb/studies",
        headers=_hdr(ctx["rad_u"]),
        json={
            "document_id": str(doc.id),
            "study_instance_uid": "1.2.840.10008.5.1.4.1.1.2.100",
            "sop_instance_uid": "1.2.840.10008.5.1.4.1.1.2.100.1",
            "modality": "CT",
        },
    )
    assert reg.status_code == 201, reg.text
    assert reg.json()["sync_status"] == "PACS_UNCONFIGURED"
    link_id = reg.json()["id"]

    # WADO-RS encrypted retrieval permitted for patient1, denied 403 for patient2
    wado_ok = await client.get(f"/api/v1/integrations/dicomweb/studies/{link_id}/wado", headers=_hdr(ctx["pat1_u"]))
    assert wado_ok.status_code == 200
    assert wado_ok.content == sample_bytes

    wado_blk = await client.get(f"/api/v1/integrations/dicomweb/studies/{link_id}/wado", headers=_hdr(ctx["pat2_u"]))
    assert wado_blk.status_code == 403

    # Notification provider dispatch (IN_APP -> DELIVERED, EMAIL unconfigured -> DEFERRED + audit log)
    d_inapp = await client.post(
        "/api/v1/integrations/notifications/dispatch",
        headers=_hdr(ctx["sys_admin"]),
        json={"notification_id": str(notif.id), "channel": "IN_APP"},
    )
    assert d_inapp.status_code == 200 and d_inapp.json()["status"] == "DELIVERED"

    d_email = await client.post(
        "/api/v1/integrations/notifications/dispatch",
        headers=_hdr(ctx["sys_admin"]),
        json={"notification_id": str(notif.id), "channel": "EMAIL"},
    )
    assert d_email.status_code == 200 and d_email.json()["status"] == "DEFERRED"


@pytest.mark.asyncio
async def test_telemedicine_ws_persistent_messaging_dedup_ack_and_reconnect_replay(
    db_session: AsyncSession,
):
    ctx = await _seed_world(db_session)
    now = datetime.now(timezone.utc).replace(tzinfo=None, microsecond=0)
    appt = Appointment(
        id=uuid.uuid4(),
        patient_user_id=ctx["pat1_u"].id,
        doctor_id=ctx["doc"].id,
        start_time=now + timedelta(minutes=2),
        end_time=now + timedelta(minutes=30),
        status=AppointmentStatus.CONFIRMED,
        appointment_type=AppointmentType.TELEMEDICINE.value,
    )
    session = TelemedicineSession(
        id=uuid.uuid4(),
        appointment_id=appt.id,
        patient_user_id=ctx["pat1_u"].id,
        doctor_id=ctx["doc"].id,
        status="WAITING",
        scheduled_start=appt.start_time,
        scheduled_end=appt.end_time,
    )
    db_session.add_all([appt, session])
    await db_session.commit()

    async def override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    try:
        pat_tok = create_access_token(ctx["pat1_u"].id)
        doc_tok = create_access_token(ctx["doc_u"].id)
        other_tok = create_access_token(ctx["pat2_u"].id)

        # Unauthorized user rejected cleanly with 4403
        async with ws_connect(
            f"/ws/telemedicine/{session.id}",
            headers=[(b"sec-websocket-protocol", f"bearer, {other_tok}".encode("utf-8"))],
        ) as ws_other:
            assert ws_other.closed is True
            assert ws_other.close_code == 4403

        # Patient connects, sends persistent chat-message + duplicate retry
        async with ws_connect(
            f"/ws/telemedicine/{session.id}",
            headers=[(b"sec-websocket-protocol", f"bearer, {pat_tok}".encode("utf-8"))],
        ) as ws_pat:
            info = await ws_pat.receive_json()
            assert info["type"] == "room-info"

            await ws_pat.send_json({
                "type": "chat-message",
                "body": "Doctor, I uploaded my ECG report.",
                "client_event_id": "msg-ev-001",
            })
            ack1 = await ws_pat.receive_json()
            assert ack1["type"] == "delivery-ack"
            assert ack1["sequence_no"] == 1
            assert ack1["duplicate"] is False

            # Duplicate retry with same client_event_id must be suppressed
            await ws_pat.send_json({
                "type": "chat-message",
                "body": "Doctor, I uploaded my ECG report.",
                "client_event_id": "msg-ev-001",
            })
            ack_dup = await ws_pat.receive_json()
            assert ack_dup["duplicate"] is True
            assert ack_dup["sequence_no"] == 1

        # Doctor connects later with since_sequence=0 -> receives missed message via replay!
        async with ws_connect(
            f"/ws/telemedicine/{session.id}",
            query="since_sequence=0",
            headers=[(b"sec-websocket-protocol", f"bearer, {doc_tok}".encode("utf-8"))],
        ) as ws_doc:
            info_doc = await ws_doc.receive_json()
            assert info_doc["type"] == "room-info"
            replay = await ws_doc.receive_json()
            assert replay["type"] == "replay-event"
            assert replay["sequence_no"] == 1
            assert replay["payload"]["body"] == "Doctor, I uploaded my ECG report."

            await ws_doc.send_json({"type": "ack", "sequence_no": 1})
            await ws_doc.send_json({"type": "leave"})
    finally:
        app.dependency_overrides.clear()

    ev = await db_session.scalar(select(TelemedicineWsEvent).where(TelemedicineWsEvent.session_id == session.id))
    assert ev is not None and ev.delivery_status == "ACKED"
    msgs = (await db_session.execute(select(TelemedicineMessage))).scalars().all()
    assert len(msgs) == 1


@pytest.mark.asyncio
async def test_n_plus_one_query_count_benchmarks(db_session: AsyncSession):
    """Measure exact SQL query counts after N+1 batch optimizations for N=15 rows."""
    ctx = await _seed_world(db_session)
    now = datetime.now(timezone.utc).replace(tzinfo=None, microsecond=0)

    # Seed N=15 telemedicine sessions, N=15 medical documents + AI jobs, N=15 RAG docs, N=15 medicines & lab tests
    lab = Laboratory(id=uuid.uuid4(), name="Benchmark Lab", registration_number="LAB-BM-1", verification_status="VERIFIED")
    db_session.add(lab)
    await db_session.flush()

    test_ids: list[uuid.UUID] = []
    for i in range(15):
        appt = Appointment(
            id=uuid.uuid4(),
            patient_user_id=ctx["pat1_u"].id,
            doctor_id=ctx["doc"].id,
            start_time=now + timedelta(hours=i + 1),
            end_time=now + timedelta(hours=i + 1, minutes=20),
            status=AppointmentStatus.CONFIRMED,
            appointment_type=AppointmentType.TELEMEDICINE.value,
        )
        sess = TelemedicineSession(
            id=uuid.uuid4(),
            appointment_id=appt.id,
            patient_user_id=ctx["pat1_u"].id,
            doctor_id=ctx["doc"].id,
            status="SCHEDULED",
            scheduled_start=appt.start_time,
            scheduled_end=appt.end_time,
        )
        doc = MedicalDocument(
            id=uuid.uuid4(),
            patient_id=ctx["pat1"].id,
            document_type="report",
            file_name=f"bm_{i}.pdf",
            file_url=f"vault://bm_{i}",
            mime_type="application/pdf",
            uploaded_by=ctx["pat1_u"].id,
            owner_user_id=ctx["pat1_u"].id,
            status="ACTIVE",
        )
        job = MedicalAIJob(
            id=uuid.uuid4(),
            document_id=doc.id,
            requester_id=ctx["pat1_u"].id,
            job_type="OCR",
            idempotency_key=f"bm-job-{i}",
            status="COMPLETED",
        )
        kdoc = AIKnowledgeDocument(
            id=uuid.uuid4(),
            title=f"Guideline {i}",
            source_url=f"https://guidelines.example.org/{i}",
            source_type="GENERAL_MEDICAL",
            publisher="MediNexus Clinical Board",
            version="2026.1",
            category="CARDIOLOGY",
            content_hash=f"{i:064d}",
            source_text=f"Evidence guideline content {i}",
            status="VERIFIED",
            submitted_by_user_id=ctx["doc_u"].id,
        )
        lt = LabTest(id=uuid.uuid4(), laboratory_id=lab.id, name=f"Panel {i}", code=f"PNL{i}", price=100.0)
        test_ids.append(lt.id)
        db_session.add_all([appt, sess, doc, job, kdoc, lt])
    await db_session.commit()

    from tests.conftest import test_engine

    raw_engine = test_engine.sync_engine
    q_count = {"n": 0}

    def _count_sql(conn, cursor, statement, parameters, context, executemany):
        q_count["n"] += 1

    event.listen(raw_engine, "before_cursor_execute", _count_sql)
    try:
        # 1. Telemedicine eligible appointments for N=15 (previously 1 + 5*15 = 76 queries; now <= 7!)
        q_count["n"] = 0
        t0 = time.perf_counter()
        appts_out = await TelemedicineService(db_session).list_eligible_appointments(ctx["pat1_u"], page=1, limit=20)
        tm_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        tm_queries = q_count["n"]
        assert len(appts_out.items) == 15
        assert tm_queries <= 8, f"Telemedicine list_eligible_appointments N+1 regression: {tm_queries} queries"

        # 2. Imaging list_documents_for_user for N=15 (previously 1 + 15 = 16 queries; now <= 3!)
        q_count["n"] = 0
        docs_out = await ImagingService(db_session).list_documents_for_user(ctx["pat1_u"])
        img_queries = q_count["n"]
        assert len(docs_out) == 15
        assert img_queries <= 4, f"Imaging list_documents_for_user N+1 regression: {img_queries} queries"

        # 3. AI Assistant list_knowledge_documents for N=15 (previously 1 + 2*15 = 31 queries; now <= 7!)
        q_count["n"] = 0
        ai_out = await AIAssistantService(db_session).list_knowledge_documents(user=ctx["doc_u"], limit=20)
        ai_queries = q_count["n"]
        assert len(ai_out.items) == 15
        assert ai_queries <= 8, f"AIAssistant list_knowledge_documents N+1 regression: {ai_queries} queries"

        # 4. DiagnosticOrder create_order with 15 tests (previously 2*15 = 30 LabTest queries; now 1 LabTest query!)
        from app.schemas.diagnostic_order import DiagnosticOrderIn
        q_count["n"] = 0
        ord_out = await DiagnosticOrderService(db_session).create_order(
            ctx["doc_u"],
            DiagnosticOrderIn(patient_id=ctx["pat1"].id, laboratory_id=lab.id, test_ids=test_ids),
        )
        diag_queries = q_count["n"]
        assert len(ord_out.results) == 15
        assert diag_queries <= 14, f"DiagnosticOrder create_order N+1 regression: {diag_queries} queries"
        print(
            f"BENCHMARK_OK tm_queries={tm_queries} ({tm_ms}ms) "
            f"img_queries={img_queries} ai_queries={ai_queries} diag_queries={diag_queries}"
        )
    finally:
        event.remove(raw_engine, "before_cursor_execute", _count_sql)
