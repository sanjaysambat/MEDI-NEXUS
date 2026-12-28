"""MediNexus AI API v2 - Phase 22 Predictive AI, Forecasting, Document Verification & Governance Tests."""

from datetime import date, datetime, timezone
import io
import uuid

from httpx import AsyncClient
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import hash_password
from app.models.ai_knowledge import AIKnowledgeChunk, AIKnowledgeDocument
from app.models.appointment import Appointment, AppointmentStatus
from app.models.ai_predictive import AiGovernanceApproval, AiModelEvaluation
from app.models.analytics import AnalyticsModelRegistry, PatientRiskScore
from app.models.audit import AuditLog
from app.models.doctor import DoctorProfile, VerificationStatus
from app.models.hospital import Hospital, HospitalType
from app.models.imaging import MedicalAIEntity, MedicalAIResult, MedicalOCRResult
from app.models.medical_record import MedicalRecord
from app.models.patient import PatientProfile
from app.models.pharmacy import Medicine, Pharmacy, PharmacyInventory
from app.models.user import Role, User


def _auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _make_clinical_pdf(text_lines: list[str]) -> bytes:
    """Construct a minimal spec-compliant PDF 1.4 with an uncompressed Helvetica text stream."""
    stream_cmds = ["BT", "/F1 12 Tf"]
    y = 740
    for line in text_lines:
        esc = line.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
        stream_cmds.append(f"1 0 0 1 72 {y} Tm ({esc}) Tj")
        y -= 20
    stream_cmds.append("ET")
    stream_bytes = "\n".join(stream_cmds).encode("latin-1")

    objects = [
        b"1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n",
        b"2 0 obj\n<< /Type /Pages /Kids [3 0 R] /Count 1 >>\nendobj\n",
        b"3 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>\nendobj\n",
        b"4 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>\nendobj\n",
        b"5 0 obj\n<< /Length " + str(len(stream_bytes)).encode() + b" >>\nstream\n" + stream_bytes + b"\nendstream\nendobj\n",
    ]
    out = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for obj in objects:
        offsets.append(len(out))
        out.extend(obj)
    xref_pos = len(out)
    out.extend(f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode())
    for off in offsets[1:]:
        out.extend(f"{off:010d} 00000 n \n".encode())
    out.extend(f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode())
    return bytes(out)


def _make_valid_png(width: int = 256, height: int = 256) -> bytes:
    from PIL import Image

    buf = io.BytesIO()
    img = Image.new("L", (width, height), color=120)
    img.putpixel((0, 0), 255)
    img.putpixel((1, 1), 0)
    img.save(buf, format="PNG")
    return buf.getvalue()


async def _create_user_and_login(
    client: AsyncClient,
    db: AsyncSession,
    *,
    role: Role,
    prefix: str,
    full_name: str,
) -> tuple[User, str]:
    email = f"{prefix}_{uuid.uuid4().hex[:8]}@medinexus.example.com"
    user = User(
        id=uuid.uuid4(),
        email=email,
        hashed_password=hash_password("Phase22Pass!123"),
        full_name=full_name,
        phone="+15550192000",
        role=role,
        is_active=True,
        email_verified=True,
    )
    db.add(user)
    await db.commit()
    await db.refresh(user)
    resp = await client.post("/api/v1/auth/login", json={"email": email, "password": "Phase22Pass!123"})
    assert resp.status_code == 200, resp.text
    return user, resp.json()["access_token"]


@pytest.mark.asyncio
async def test_ml_pipeline_training_eval_prediction_drift_and_governance(
    client: AsyncClient, db_session: AsyncSession
):
    """Train clinical models, compute real metrics & CIs, run prediction, check drift, promote & rollback."""
    admin_user, admin_tok = await _create_user_and_login(
        client, db_session, role=Role.SYSTEM_ADMIN, prefix="p22_admin", full_name="Phase22 Admin"
    )
    pat_user, pat_tok = await _create_user_and_login(
        client, db_session, role=Role.PATIENT, prefix="p22_pat", full_name="Phase22 Patient"
    )
    patient = PatientProfile(
        id=uuid.uuid4(),
        user_id=pat_user.id,
        date_of_birth=date(1962, 4, 15),
        gender="FEMALE",
        emergency_notes="Hypertension, Diabetes",
    )
    db_session.add(patient)
    await db_session.commit()

    # Patient forbidden from training ML models
    denied = await client.post(
        "/api/v1/predictive-ai/models/train",
        headers=_auth(pat_tok),
        json={"model_name": "deterioration_risk", "model_version": "1.0.0", "sample_size": 200},
    )
    assert denied.status_code == 403

    # Train 4 distinct models
    reg_ids: dict[str, str] = {}
    for m_name in (
        "deterioration_risk",
        "readmission_risk",
        "length_of_stay_days",
        "clinical_risk_stratification",
    ):
        res = await client.post(
            "/api/v1/predictive-ai/models/train",
            headers=_auth(admin_tok),
            json={"model_name": m_name, "model_version": "1.0.0", "sample_size": 240, "seed": 42},
        )
        assert res.status_code == 201, res.text
        body = res.json()["data"]
        reg_ids[m_name] = body["registry_id"]
        ev = body["evaluation"]
        if m_name == "length_of_stay_days":
            assert ev["mae"] is not None and ev["mae"] >= 0.0
            assert ev["rmse"] is not None and ev["rmse"] >= ev["mae"]
        else:
            assert ev["auroc"] is not None and 0.5 < ev["auroc"] <= 1.0
            assert ev["auprc"] is not None and 0.0 < ev["auprc"] <= 1.0
            assert ev["brier_score"] is not None
            assert ev["ece_score"] is not None
            assert ev["confidence_intervals"]["auroc_95_ci"] is not None
            assert "age_gte_65" in ev["subgroup_metrics"]

    # Lifecycle governance: PROTOTYPE -> STAGING -> PRODUCTION
    det_v1 = reg_ids["deterioration_risk"]
    for st in ("STAGING", "PRODUCTION"):
        tr = await client.post(
            f"/api/v1/predictive-ai/models/{det_v1}/transition",
            headers=_auth(admin_tok),
            json={"target_status": st, "rationale": f"Verified evaluation metrics for {st}."},
        )
        assert tr.status_code == 200, tr.text
        assert tr.json()["data"]["to_status"] == st

    # Train v2.0.0, promote to PRODUCTION, then rollback to v1.0.0
    v2_res = await client.post(
        "/api/v1/predictive-ai/models/train",
        headers=_auth(admin_tok),
        json={"model_name": "deterioration_risk", "model_version": "2.0.0", "sample_size": 240, "seed": 77},
    )
    assert v2_res.status_code == 201
    det_v2 = v2_res.json()["data"]["registry_id"]
    for st in ("STAGING", "PRODUCTION"):
        assert (
            await client.post(
                f"/api/v1/predictive-ai/models/{det_v2}/transition",
                headers=_auth(admin_tok),
                json={"target_status": st, "rationale": f"Canary promote {st}"},
            )
        ).status_code == 200

    rb = await client.post(
        "/api/v1/predictive-ai/models/deterioration_risk/rollback",
        headers=_auth(admin_tok),
        json={"target_version": "1.0.0", "rationale": "Roll back to baseline v1.0.0"},
    )
    assert rb.status_code == 200, rb.text
    assert rb.json()["data"]["restored_version"] == "1.0.0"

    # Generate advisory risk predictions & verify non-diagnostic constraints
    pred_res = await client.post(
        "/api/v1/predictive-ai/models/predict",
        headers=_auth(admin_tok),
        json={"patient_id": str(patient.id), "model_name": "deterioration_risk"},
    )
    assert pred_res.status_code == 200, pred_res.text
    pred_data = pred_res.json()["data"]
    assert pred_data["review_status"] == "PENDING_REVIEW"
    assert pred_data["clinician_review_required"] is True
    assert pred_data["is_autonomous_diagnosis"] is False
    assert len(pred_data["top_contributing_factors"]) == 5

    # Run drift detection with severely shifted cohort -> expects DRIFT_DETECTED
    shifted_samples = [
        {
            "age_years": 84.0,
            "biological_sex_female": 1,
            "systolic_bp": 82.0,
            "heart_rate": 136.0,
            "spo2_pct": 85.0,
            "respiratory_rate": 32.0,
            "temperature_c": 39.4,
            "prior_admissions_90d": 5,
            "charlson_comorbidity_index": 8,
            "creatinine_mg_dl": 3.8,
            "hemoglobin_g_dl": 8.4,
            "icu_flag": 1,
        }
        for _ in range(25)
    ]
    drift_res = await client.post(
        "/api/v1/predictive-ai/models/drift-check",
        headers=_auth(admin_tok),
        json={"model_registry_id": det_v1, "samples": shifted_samples},
    )
    assert drift_res.status_code == 200, drift_res.text
    drift_data = drift_res.json()["data"]
    assert drift_data["drift_status"] == "DRIFT_DETECTED"
    assert drift_data["psi_max"] >= 0.25

    gov_res = await client.get("/api/v1/predictive-ai/models/governance", headers=_auth(admin_tok))
    assert gov_res.status_code == 200
    assert len(gov_res.json()["data"]["models"]) >= 5


@pytest.mark.asyncio
async def test_bed_and_pharmacy_forecasting_safety_and_metrics(
    client: AsyncClient, db_session: AsyncSession
):
    """Forecast bed occupancy and pharmacy demand with MAE/RMSE/sMAPE and zero auto-PO creation."""
    _, pharm_tok = await _create_user_and_login(
        client, db_session, role=Role.PHARMACY_ADMIN, prefix="p22_pharm", full_name="Phase22 Pharmacist"
    )
    hosp_user, hosp_tok = await _create_user_and_login(
        client, db_session, role=Role.HOSPITAL_ADMIN, prefix="p22_hosp", full_name="Phase22 Hospital Admin"
    )
    hosp = Hospital(
        id=uuid.uuid4(),
        name="Phase22 Forecast Medical Center",
        type=HospitalType.PRIVATE,
        admin_user_id=hosp_user.id,
        departments="ICU,Medicine",
    )
    med = Medicine(id=uuid.uuid4(), name="Ceftriaxone 1g", generic_name="Ceftriaxone", prescription_required=True)
    pharm = Pharmacy(id=uuid.uuid4(), name="Phase22 Central Pharmacy", verification_status="VERIFIED")
    db_session.add_all([hosp, med, pharm])
    await db_session.flush()
    db_session.add(
        PharmacyInventory(pharmacy_id=pharm.id, medicine_id=med.id, stock_quantity=12, price=15.0)
    )
    await db_session.commit()

    bed_res = await client.post(
        "/api/v1/predictive-ai/forecast/beds",
        headers=_auth(hosp_tok),
        json={"hospital_id": str(hosp.id), "department": "ICU", "horizon_days": 7, "history_days": 30},
    )
    assert bed_res.status_code == 200, bed_res.text
    b_data = bed_res.json()["data"]
    assert b_data["advisory_only"] is True
    assert len(b_data["forecast"]) == 7
    assert all(pt["is_prediction"] is True for pt in b_data["forecast"])
    assert all(pt["is_prediction"] is False for pt in b_data["actual_history"])
    assert b_data["evaluation_metrics"]["mae"] >= 0.0

    ph_res = await client.post(
        "/api/v1/predictive-ai/forecast/pharmacy",
        headers=_auth(pharm_tok),
        json={"medicine_id": str(med.id), "horizon_days": 14, "history_days": 30},
    )
    assert ph_res.status_code == 200, ph_res.text
    p_data = ph_res.json()["data"]
    assert p_data["stock_status"] == "SHORTAGE_RISK"
    assert p_data["auto_order_created"] is False
    assert p_data["advisory_only"] is True
    assert len(p_data["forecast"]) == 14


@pytest.mark.asyncio
async def test_document_ocr_clinician_verification_and_modular_imaging_screen(
    client: AsyncClient, db_session: AsyncSession
):
    """Verify PDF OCR extraction, unverified entity queue, clinician commit to EHR, and PNG quality screen."""
    pat_user, pat_tok = await _create_user_and_login(
        client, db_session, role=Role.PATIENT, prefix="p22_doc_pat", full_name="OCR Patient"
    )
    doc_user, doc_tok = await _create_user_and_login(
        client, db_session, role=Role.DOCTOR, prefix="p22_doc_dr", full_name="OCR Doctor"
    )
    patient = PatientProfile(id=uuid.uuid4(), user_id=pat_user.id, date_of_birth=date(1985, 8, 20), gender="MALE")
    hosp = Hospital(id=uuid.uuid4(), name="OCR Care Hospital", type=HospitalType.PRIVATE, departments="Cardiology")
    db_session.add_all([patient, hosp])
    await db_session.flush()
    doctor = DoctorProfile(
        id=uuid.uuid4(),
        user_id=doc_user.id,
        hospital_id=hosp.id,
        specialty="Cardiology",
        registration_number=f"LIC-{uuid.uuid4().hex[:6]}",
        verification=VerificationStatus.VERIFIED,
    )
    db_session.add(doctor)
    await db_session.flush()
    appt = Appointment(
        id=uuid.uuid4(),
        patient_user_id=pat_user.id,
        doctor_id=doctor.id,
        start_time=datetime.now(timezone.utc).replace(tzinfo=None),
        end_time=datetime.now(timezone.utc).replace(tzinfo=None),
        status=AppointmentStatus.CONFIRMED,
        reason="Diagnostic review",
    )
    db_session.add(appt)
    await db_session.commit()

    pdf_bytes = _make_clinical_pdf(
        [
            "Discharge Vitals Summary",
            "BP: 164/96 mmHg",
            "HR: 102 bpm",
            "SpO2: 92%",
            "Hemoglobin: 10.4 g/dL",
        ]
    )
    up_pdf = await client.post(
        "/api/v1/medical-ai/documents",
        headers=_auth(pat_tok),
        files={"document": ("vitals_summary.pdf", pdf_bytes, "application/pdf")},
    )
    assert up_pdf.status_code == 201, up_pdf.text
    pdf_doc_id = up_pdf.json()["data"]["id"]

    proc_res = await client.post(
        f"/api/v1/medical-ai/documents/{pdf_doc_id}/process",
        headers=_auth(doc_tok),
    )
    assert proc_res.status_code == 200, proc_res.text
    assert proc_res.json()["data"]["status"] == "COMPLETED"

    ocr_res = await client.get(f"/api/v1/medical-ai/documents/{pdf_doc_id}/ocr", headers=_auth(doc_tok))
    assert ocr_res.status_code == 200, ocr_res.text
    ocr_data = ocr_res.json()["data"]
    assert ocr_data["engine"] == "pypdf_text_extractor"
    assert "164/96" in ocr_data["extractedText"]
    entities = ocr_data["entities"]
    assert len(entities) >= 3
    assert all(e["verificationStatus"] == "UNVERIFIED" for e in entities)

    # Patient cannot verify clinical OCR entities into EHR
    pat_ver = await client.post(
        f"/api/v1/predictive-ai/documents/{pdf_doc_id}/entities/verify",
        headers=_auth(pat_tok),
        json={"decisions": [{"entity_id": entities[0]["id"], "decision": "VERIFIED"}]},
    )
    assert pat_ver.status_code == 403

    # Doctor verifies entities and commits structured note to MedicalRecord
    doc_ver = await client.post(
        f"/api/v1/predictive-ai/documents/{pdf_doc_id}/entities/verify",
        headers=_auth(doc_tok),
        json={
            "decisions": [{"entity_id": e["id"], "decision": "VERIFIED"} for e in entities],
            "commit_to_medical_record": True,
            "clinical_notes": "Confirmed elevated triage blood pressure.",
        },
    )
    assert doc_ver.status_code == 200, doc_ver.text
    assert doc_ver.json()["data"]["medical_record_id"] is not None

    # Modular PNG quality screening (no fake pathology diagnosis)
    png_bytes = _make_valid_png(256, 256)
    up_png = await client.post(
        "/api/v1/medical-ai/documents",
        headers=_auth(pat_tok),
        files={"document": ("chest_study.png", png_bytes, "image/png")},
    )
    assert up_png.status_code == 201
    png_doc_id = up_png.json()["data"]["id"]

    scr_res = await client.post(
        f"/api/v1/predictive-ai/imaging/{png_doc_id}/screen",
        headers=_auth(doc_tok),
    )
    assert scr_res.status_code == 200, scr_res.text
    scr_data = scr_res.json()["data"]
    assert scr_data["classification"] == "QUALITY_SCREEN_COMPLETE_RADIOLOGIST_REQUIRED"
    assert scr_data["status"] == "PENDING_REVIEW"
    assert scr_data["provenance"]["pathology_model_status"] == "MODEL_WEIGHTS_UNCONFIGURED_FOR_PATHOLOGY"


@pytest.mark.asyncio
async def test_rag_document_level_acl_isolation(client: AsyncClient, db_session: AsyncSession):
    """Ensure RAG document ACL prevents Patients from seeing CLINICAL_STAFF_ONLY docs while Doctors see hospital-scoped docs."""
    from app.services.ai_assistant import AIAssistantService
    from app.models.ai_knowledge import AIConversation

    admin_user, admin_tok = await _create_user_and_login(
        client, db_session, role=Role.SYSTEM_ADMIN, prefix="p22_rag_adm", full_name="RAG Admin"
    )
    pat_user, _ = await _create_user_and_login(
        client, db_session, role=Role.PATIENT, prefix="p22_rag_pat", full_name="RAG Patient"
    )
    dr_user, _ = await _create_user_and_login(
        client, db_session, role=Role.DOCTOR, prefix="p22_rag_dr", full_name="RAG Doctor"
    )

    hosp = Hospital(id=uuid.uuid4(), name="RAG Clinical Center", type=HospitalType.PRIVATE, departments="Internal")
    db_session.add(hosp)
    await db_session.flush()
    doctor = DoctorProfile(
        id=uuid.uuid4(),
        user_id=dr_user.id,
        hospital_id=hosp.id,
        specialty="Internal Medicine",
        registration_number=f"RAGLIC-{uuid.uuid4().hex[:6]}",
        verification=VerificationStatus.VERIFIED,
    )
    db_session.add(doctor)

    restricted_doc = AIKnowledgeDocument(
        id=uuid.uuid4(),
        title="Internal ICU Sepsis Vasopressor Protocol",
        source_url="https://intranet.medinexus.local/icu-sepsis",
        source_type="PEER_REVIEWED",
        publisher="MediNexus Clinical Governance",
        version="2026.1",
        language="en",
        category="CRITICAL_CARE",
        trust_level="APPROVED",
        content_hash="abc123sepsis",
        source_text="Norepinephrine first line septic shock protocol guidelines.",
        status="VERIFIED",
        submitted_by_user_id=admin_user.id,
        verified_by_user_id=admin_user.id,
    )
    db_session.add(restricted_doc)
    await db_session.flush()
    db_session.add(
        AIKnowledgeChunk(
            id=uuid.uuid4(),
            document_id=restricted_doc.id,
            chunk_index=0,
            content="Norepinephrine titration guidelines for adult ICU septic shock vasopressor management.",
            embedding=[0.01] * 768,
            embedding_model="nomic-embed-text",
            embedding_dimensions=768,
        )
    )
    await db_session.commit()

    acl_res = await client.put(
        f"/api/v1/predictive-ai/rag/documents/{restricted_doc.id}/acl",
        headers=_auth(admin_tok),
        json={
            "hospital_id": str(hosp.id),
            "allowed_roles": ["DOCTOR", "NURSE"],
            "sensitivity_tier": "CLINICAL_STAFF_ONLY",
        },
    )
    assert acl_res.status_code == 200, acl_res.text

    svc = AIAssistantService(db_session, provider=None)
    conv_pat = AIConversation(id=uuid.uuid4(), user_id=pat_user.id, mode="PATIENT_EDUCATION", topic="Sepsis Q")
    pat_citations, _, pat_status = await svc._retrieve_knowledge(
        user=pat_user, query_text="norepinephrine septic shock guidelines", conv=conv_pat
    )
    assert pat_citations == []
    assert pat_status == "no_relevant_context"

    conv_dr = AIConversation(id=uuid.uuid4(), user_id=dr_user.id, mode="DOCTOR_CLINICAL_DRAFT", topic="ICU Protocol")
    dr_citations, _, dr_status = await svc._retrieve_knowledge(
        user=dr_user, query_text="norepinephrine septic shock guidelines", conv=conv_dr
    )
    assert dr_status == "grounded_rag"
    assert len(dr_citations) == 1
    assert dr_citations[0]["document_id"] == str(restricted_doc.id)
    assert dr_citations[0]["acl_enforced"] is True
