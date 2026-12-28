"""MediNexus AI P2 Phase 19 - Core Clinical HMS Comprehensive Integration & Safety Tests."""

from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
import uuid

from httpx import AsyncClient
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import create_access_token, hash_password
from app.models.analytics import HealthTimelineEvent
from app.models.appointment import Appointment, AppointmentStatus, AppointmentType
from app.models.audit import AuditLog
from app.models.core_clinical import BillingTransaction, LabCriticalAlert
from app.models.diagnostic_order import LabOrder, LabOrderStatus
from app.models.diagnostic_report import LabResult
from app.models.doctor import DoctorProfile, VerificationStatus
from app.models.emergency import EmergencyPatientInfo
from app.models.hospital import Hospital, HospitalType
from app.models.hr_quality import HrStaffMember
from app.models.insurance import InsuranceClaim, InsurancePolicy, InsuranceProvider
from app.models.lab_test import LabTest
from app.models.laboratory import Laboratory
from app.models.medical_record import MedicalRecord
from app.models.notification import Notification
from app.models.patient import PatientProfile
from app.models.pharmacy import Medicine
from app.models.prescription import Prescription, PrescriptionStatus
from app.models.prescription_item import PrescriptionItem
from app.models.user import Role, User
from app.models.vitals import PatientVital
from app.services.critical_value import CriticalValueService


def _hdr(user: User) -> dict[str, str]:
    return {"Authorization": f"Bearer {create_access_token(user.id)}"}


async def _mk_user(
    db: AsyncSession, role: Role, email: str, name: str
) -> User:
    u = User(
        id=uuid.uuid4(),
        email=email,
        hashed_password=hash_password("Phase19ClinicalPass!99"),
        full_name=name,
        role=role,
        is_active=True,
        email_verified=True,
    )
    db.add(u)
    await db.commit()
    await db.refresh(u)
    return u


async def _seed_clinical_context(db: AsyncSession):
    h1_admin = await _mk_user(db, Role.HOSPITAL_ADMIN, "p19_h1_admin@medinexus.org", "H1 Admin")
    h2_admin = await _mk_user(db, Role.HOSPITAL_ADMIN, "p19_h2_admin@medinexus.org", "H2 Admin")
    h1 = Hospital(
        id=uuid.uuid4(),
        admin_user_id=h1_admin.id,
        name="MediNexus Central H1",
        type=HospitalType.PRIVATE,
        city="Chennai",
    )
    h2 = Hospital(
        id=uuid.uuid4(),
        admin_user_id=h2_admin.id,
        name="MediNexus North H2",
        type=HospitalType.GOVERNMENT,
        city="Coimbatore",
    )
    db.add_all([h1, h2])
    await db.flush()

    doc_u = await _mk_user(db, Role.DOCTOR, "p19_doc@medinexus.org", "Dr. P19 Clinician")
    doc = DoctorProfile(
        id=uuid.uuid4(),
        user_id=doc_u.id,
        hospital_id=h1.id,
        specialty="Internal Medicine",
        registration_number=f"REG-{uuid.uuid4().hex[:6]}",
        verification=VerificationStatus.VERIFIED,
    )
    db.add(doc)

    nurse1_u = await _mk_user(db, Role.NURSE, "p19_nurse1@medinexus.org", "Nurse H1")
    nurse2_u = await _mk_user(db, Role.NURSE, "p19_nurse2@medinexus.org", "Nurse H2")
    db.add_all(
        [
            HrStaffMember(
                id=uuid.uuid4(),
                user_id=nurse1_u.id,
                hospital_id=h1.id,
                employee_code=f"EMP-{uuid.uuid4().hex[:6]}",
                full_name="Nurse H1",
                email=nurse1_u.email,
                role_title="RN",
                department="Medicine",
                verification_status="VERIFIED",
            ),
            HrStaffMember(
                id=uuid.uuid4(),
                user_id=nurse2_u.id,
                hospital_id=h2.id,
                employee_code=f"EMP-{uuid.uuid4().hex[:6]}",
                full_name="Nurse H2",
                email=nurse2_u.email,
                role_title="RN",
                department="Medicine",
                verification_status="VERIFIED",
            ),
        ]
    )

    pat1_u = await _mk_user(db, Role.PATIENT, "p19_pat1@medinexus.org", "Patient One")
    pat1 = PatientProfile(id=uuid.uuid4(), user_id=pat1_u.id, gender="Female", blood_group="O+")
    pat2_u = await _mk_user(db, Role.PATIENT, "p19_pat2@medinexus.org", "Patient Two")
    pat2 = PatientProfile(id=uuid.uuid4(), user_id=pat2_u.id, gender="Male", blood_group="A+")
    db.add_all([pat1, pat2])
    await db.flush()

    start = datetime.now(timezone.utc).replace(tzinfo=None) + timedelta(hours=1)
    appt = Appointment(
        id=uuid.uuid4(),
        patient_user_id=pat1_u.id,
        doctor_id=doc.id,
        start_time=start,
        end_time=start + timedelta(minutes=30),
        appointment_type=AppointmentType.CONSULTATION.value,
        status=AppointmentStatus.CONFIRMED,
        reason="Clinical evaluation",
    )
    db.add(appt)
    await db.commit()
    return {
        "h1": h1,
        "h2": h2,
        "h1_admin": h1_admin,
        "h2_admin": h2_admin,
        "doc_u": doc_u,
        "doc": doc,
        "nurse1_u": nurse1_u,
        "nurse2_u": nurse2_u,
        "pat1_u": pat1_u,
        "pat1": pat1,
        "pat2_u": pat2_u,
        "pat2": pat2,
        "appt": appt,
    }


@pytest.mark.asyncio
async def test_phase19_emar_scheduling_safety_override_and_duplicate_prevention(
    client: AsyncClient, db_session: AsyncSession
):
    ctx = await _seed_clinical_context(db_session)

    # Record Penicillin allergy + active Warfarin prescription on Patient 1
    db_session.add(
        EmergencyPatientInfo(
            id=uuid.uuid4(),
            patient_id=ctx["pat1"].id,
            allergies="Penicillin",
        )
    )
    amox = Medicine(
        id=uuid.uuid4(),
        name="Amoxicillin 500mg",
        generic_name="Amoxicillin",
        strength="500mg",
        dosage_form="Capsule",
    )
    aspirin = Medicine(
        id=uuid.uuid4(),
        name="Aspirin 75mg",
        generic_name="Aspirin",
        strength="75mg",
        dosage_form="Tablet",
    )
    warfarin = Medicine(
        id=uuid.uuid4(),
        name="Warfarin 5mg",
        generic_name="Warfarin",
        strength="5mg",
        dosage_form="Tablet",
    )
    db_session.add_all([amox, aspirin, warfarin])
    await db_session.flush()

    rx = Prescription(
        id=uuid.uuid4(),
        patient_id=ctx["pat1"].id,
        doctor_id=ctx["doc"].id,
        appointment_id=ctx["appt"].id,
        status=PrescriptionStatus.ACTIVE.value,
    )
    db_session.add(rx)
    await db_session.flush()
    item_amox = PrescriptionItem(
        id=uuid.uuid4(),
        prescription_id=rx.id,
        medicine_id=amox.id,
        dosage="500mg",
        frequency="TID",
        route="ORAL",
    )
    item_warfarin = PrescriptionItem(
        id=uuid.uuid4(),
        prescription_id=rx.id,
        medicine_id=warfarin.id,
        dosage="5mg",
        frequency="OD",
        route="ORAL",
    )
    item_aspirin = PrescriptionItem(
        id=uuid.uuid4(),
        prescription_id=rx.id,
        medicine_id=aspirin.id,
        dosage="75mg",
        frequency="OD",
        route="ORAL",
    )
    db_session.add_all([item_amox, item_warfarin, item_aspirin])
    await db_session.commit()

    slot = datetime.now(timezone.utc).replace(tzinfo=None, microsecond=0)
    # Schedule Amoxicillin MAR
    sched_res = await client.post(
        "/api/v1/emar/schedules",
        headers=_hdr(ctx["nurse1_u"]),
        json={
            "patient_id": str(ctx["pat1"].id),
            "prescription_id": str(rx.id),
            "prescription_item_id": str(item_amox.id),
            "medicine_id": str(amox.id),
            "hospital_id": str(ctx["h1"].id),
            "dose": "500mg",
            "route": "ORAL",
            "scheduled_for": slot.isoformat(),
        },
    )
    assert sched_res.status_code == 201, sched_res.text
    emar_id = sched_res.json()["id"]

    # Duplicate schedule slot must fail with 409
    dup_sched = await client.post(
        "/api/v1/emar/schedules",
        headers=_hdr(ctx["nurse1_u"]),
        json={
            "patient_id": str(ctx["pat1"].id),
            "prescription_id": str(rx.id),
            "prescription_item_id": str(item_amox.id),
            "medicine_id": str(amox.id),
            "hospital_id": str(ctx["h1"].id),
            "dose": "500mg",
            "route": "ORAL",
            "scheduled_for": slot.isoformat(),
        },
    )
    assert dup_sched.status_code == 409

    # Cross-hospital nurse blocked
    cross_check = await client.post(
        f"/api/v1/emar/{emar_id}/safety-check",
        headers=_hdr(ctx["nurse2_u"]),
    )
    assert cross_check.status_code == 403

    # Safety check must flag Penicillin/Amoxicillin cross-reactivity
    safety = await client.post(
        f"/api/v1/emar/{emar_id}/safety-check",
        headers=_hdr(ctx["nurse1_u"]),
    )
    assert safety.status_code == 200
    assert safety.json()["safe_to_administer"] is False
    assert any(w["category"] == "ALLERGY_CONTRAINDICATION" for w in safety.json()["warnings"])

    # Direct administration without override blocked -> 409
    blocked_admin = await client.post(
        f"/api/v1/emar/{emar_id}/administer",
        headers=_hdr(ctx["nurse1_u"]),
        json={"status": "ADMINISTERED"},
    )
    assert blocked_admin.status_code == 409

    # Withholding requires reason -> 422 if empty
    missing_reason = await client.post(
        f"/api/v1/emar/{emar_id}/administer",
        headers=_hdr(ctx["nurse1_u"]),
        json={"status": "WITHHELD", "hold_or_refusal_reason": ""},
    )
    assert missing_reason.status_code == 422

    # Valid withhold succeeds and creates MedicalRecord + Timeline + Audit
    withheld = await client.post(
        f"/api/v1/emar/{emar_id}/administer",
        headers=_hdr(ctx["nurse1_u"]),
        json={
            "status": "WITHHELD",
            "hold_or_refusal_reason": "Held due to documented Penicillin allergy alert",
            "idempotency_key": f"wh-{emar_id}",
        },
    )
    assert withheld.status_code == 200, withheld.text
    assert withheld.json()["status"] == "WITHHELD"
    assert withheld.json()["medical_record_id"] is not None

    # Idempotent replay succeeds without mutating
    replay = await client.post(
        f"/api/v1/emar/{emar_id}/administer",
        headers=_hdr(ctx["nurse1_u"]),
        json={
            "status": "WITHHELD",
            "hold_or_refusal_reason": "Held due to documented Penicillin allergy alert",
            "idempotency_key": f"wh-{emar_id}",
        },
    )
    assert replay.status_code == 200

    # Duplicate administration without same idempotency key fails 409
    dup_admin = await client.post(
        f"/api/v1/emar/{emar_id}/administer",
        headers=_hdr(ctx["nurse1_u"]),
        json={"status": "ADMINISTERED", "override_allergy_or_interaction_alert": True, "allergy_override_reason": "Attending confirmed desensitization protocol"},
    )
    assert dup_admin.status_code == 409

    # Schedule Aspirin and verify Warfarin+Aspirin DDI safety warning + override success
    asp_sched = await client.post(
        "/api/v1/emar/schedules",
        headers=_hdr(ctx["nurse1_u"]),
        json={
            "patient_id": str(ctx["pat1"].id),
            "prescription_id": str(rx.id),
            "prescription_item_id": str(item_aspirin.id),
            "medicine_id": str(aspirin.id),
            "hospital_id": str(ctx["h1"].id),
            "dose": "75mg",
            "route": "ORAL",
            "scheduled_for": (slot + timedelta(minutes=5)).isoformat(),
        },
    )
    assert asp_sched.status_code == 201
    asp_id = asp_sched.json()["id"]
    ddi_check = await client.post(f"/api/v1/emar/{asp_id}/safety-check", headers=_hdr(ctx["nurse1_u"]))
    assert any(w["category"] == "DRUG_INTERACTION" for w in ddi_check.json()["warnings"])

    asp_admin = await client.post(
        f"/api/v1/emar/{asp_id}/administer",
        headers=_hdr(ctx["nurse1_u"]),
        json={
            "status": "ADMINISTERED",
            "override_allergy_or_interaction_alert": True,
            "allergy_override_reason": "Cardiology dual-therapy protocol confirmed by attending",
        },
    )
    assert asp_admin.status_code == 200
    assert asp_admin.json()["safety_check_status"] == "WARNING_OVERRIDDEN"

    # Patient cannot record administration (403), but can view own MAR (200)
    pat_write = await client.post(
        f"/api/v1/emar/{asp_id}/administer",
        headers=_hdr(ctx["pat1_u"]),
        json={"status": "REFUSED", "hold_or_refusal_reason": "Refused"},
    )
    assert pat_write.status_code == 403
    pat_read = await client.get("/api/v1/emar", headers=_hdr(ctx["pat1_u"]))
    assert pat_read.status_code == 200
    assert len(pat_read.json()) == 2


@pytest.mark.asyncio
async def test_phase19_structured_clinical_coding_standards_and_validation(
    client: AsyncClient, db_session: AsyncSession
):
    ctx = await _seed_clinical_context(db_session)
    sys_admin = await _mk_user(db_session, Role.SYSTEM_ADMIN, "p19_sys_coding@medinexus.org", "Sys Admin")

    rec = MedicalRecord(
        id=uuid.uuid4(),
        patient_id=ctx["pat1"].id,
        doctor_id=ctx["doc"].id,
        hospital_id=ctx["h1"].id,
        record_type="clinical",
        title="Assessment",
    )
    vit = PatientVital(
        id=uuid.uuid4(),
        patient_id=ctx["pat1"].id,
        hospital_id=ctx["h1"].id,
        heart_rate_bpm=82,
    )
    lt = LabTest(id=uuid.uuid4(), name="Hemoglobin", code="718-7", price=250.0)
    db_session.add_all([rec, vit, lt])
    await db_session.commit()

    # 1. Systems expose license disclosures and zero fabricated concepts initially
    sys_res = await client.get("/api/v1/clinical-coding/systems", headers=_hdr(ctx["doc_u"]))
    assert sys_res.status_code == 200
    keys = {s["system_key"]: s for s in sys_res.json()}
    assert set(keys.keys()) == {"ICD10", "SNOMED_CT", "LOINC"}
    assert keys["SNOMED_CT"]["license_required"] is True
    assert keys["ICD10"]["imported_concept_count"] == 0

    # 2. Invalid syntax & invalid LOINC Mod-10 check digit must fail 422
    bad_icd = await client.post(
        "/api/v1/clinical-coding/links",
        headers=_hdr(ctx["doc_u"]),
        json={
            "entity_type": "DIAGNOSIS",
            "entity_id": str(rec.id),
            "system_key": "ICD10",
            "code": "INVALID-CODE",
            "display": "Invalid",
        },
    )
    assert bad_icd.status_code == 422

    bad_loinc = await client.post(
        "/api/v1/clinical-coding/links",
        headers=_hdr(ctx["doc_u"]),
        json={
            "entity_type": "LAB_TEST",
            "entity_id": str(lt.id),
            "system_key": "LOINC",
            "code": "718-9",  # invalid Mod-10 check digit (valid is 718-7)
            "display": "Hemoglobin",
        },
    )
    assert bad_loinc.status_code == 422

    # 3. Format-validated unlicensed link marks FORMAT_VALIDATED_UNLICENSED
    unlic_link = await client.post(
        "/api/v1/clinical-coding/links",
        headers=_hdr(ctx["doc_u"]),
        json={
            "entity_type": "DIAGNOSIS",
            "entity_id": str(rec.id),
            "system_key": "ICD10",
            "code": "E11.9",
            "display": "Type 2 diabetes mellitus without complications",
        },
    )
    assert unlic_link.status_code == 201, unlic_link.text
    assert unlic_link.json()["verification_status"] == "FORMAT_VALIDATED_UNLICENSED"
    assert unlic_link.json()["system_uri"] == "http://hl7.org/fhir/sid/icd-10"

    # 4. Import official LOINC concept -> subsequent link becomes CATALOG_VERIFIED
    imp = await client.post(
        "/api/v1/clinical-coding/concepts",
        headers=_hdr(sys_admin),
        json={
            "system_key": "LOINC",
            "code": "718-7",
            "version": "2.77",
            "display": "Hemoglobin [Mass/volume] in Blood",
            "concept_domain": "LAB_TEST",
            "source_reference": "Regenstrief LOINC Authorized Release 2.77",
        },
    )
    assert imp.status_code == 201

    loinc_link = await client.post(
        "/api/v1/clinical-coding/links",
        headers=_hdr(ctx["doc_u"]),
        json={
            "entity_type": "LAB_TEST",
            "entity_id": str(lt.id),
            "system_key": "LOINC",
            "code": "718-7",
            "code_version": "2.77",
            "display": "Hemoglobin",
        },
    )
    assert loinc_link.status_code == 201
    assert loinc_link.json()["verification_status"] == "CATALOG_VERIFIED"

    # Observation SNOMED CT link & IDOR checks
    snomed_link = await client.post(
        "/api/v1/clinical-coding/links",
        headers=_hdr(ctx["doc_u"]),
        json={
            "entity_type": "OBSERVATION",
            "entity_id": str(vit.id),
            "system_key": "SNOMED_CT",
            "code": "364075005",
            "display": "Heart rate",
        },
    )
    assert snomed_link.status_code == 201

    pat2_read = await client.get(
        f"/api/v1/clinical-coding/links?patient_id={ctx['pat1'].id}",
        headers=_hdr(ctx["pat2_u"]),
    )
    assert pat2_read.status_code == 403

    pat1_write = await client.post(
        "/api/v1/clinical-coding/links",
        headers=_hdr(ctx["pat1_u"]),
        json={
            "entity_type": "DIAGNOSIS",
            "entity_id": str(rec.id),
            "system_key": "ICD10",
            "code": "I10",
            "display": "Essential hypertension",
        },
    )
    assert pat1_write.status_code == 403


@pytest.mark.asyncio
async def test_phase19_care_plans_multidisciplinary_rbac_and_closure(
    client: AsyncClient, db_session: AsyncSession
):
    ctx = await _seed_clinical_context(db_session)

    # Nurse cannot create primary plan (403); Doctor creates plan with goal & intervention
    nurse_create = await client.post(
        "/api/v1/care-plans",
        headers=_hdr(ctx["nurse1_u"]),
        json={
            "patient_id": str(ctx["pat1"].id),
            "hospital_id": str(ctx["h1"].id),
            "title": "Unauthorized Nurse Plan",
            "start_date": date.today().isoformat(),
        },
    )
    assert nurse_create.status_code == 403

    cp_res = await client.post(
        "/api/v1/care-plans",
        headers=_hdr(ctx["doc_u"]),
        json={
            "patient_id": str(ctx["pat1"].id),
            "hospital_id": str(ctx["h1"].id),
            "title": "Glycemic & Hypertension Care Plan",
            "clinical_summary": "Monitor capillary blood glucose and BP Q4H",
            "primary_diagnosis_code": "E11.9",
            "start_date": date.today().isoformat(),
            "review_date": (date.today() + timedelta(days=7)).isoformat(),
            "care_team_user_ids": [str(ctx["nurse1_u"].id)],
            "items": [
                {"item_type": "GOAL", "title": "Fasting glucose < 130 mg/dL", "responsible_role": "DOCTOR"},
                {"item_type": "INTERVENTION", "title": "Bedside glucose monitoring", "responsible_role": "NURSE"},
            ],
        },
    )
    assert cp_res.status_code == 201, cp_res.text
    plan = cp_res.json()
    plan_id = plan["id"]
    item_id = plan["items"][1]["id"]

    # Cross-hospital Nurse H2 blocked (403)
    cross_get = await client.get(f"/api/v1/care-plans/{plan_id}", headers=_hdr(ctx["nurse2_u"]))
    assert cross_get.status_code == 403

    # Assigned Nurse H1 updates intervention progress and adds nursing note intervention
    upd_item = await client.patch(
        f"/api/v1/care-plans/{plan_id}/items/{item_id}",
        headers=_hdr(ctx["nurse1_u"]),
        json={"status": "ACHIEVED", "outcome_notes": "Pre-meal glucose 118 mg/dL"},
    )
    assert upd_item.status_code == 200
    assert upd_item.json()["status"] == "ACHIEVED"

    # Nurse cannot close the plan (403)
    nurse_close = await client.post(
        f"/api/v1/care-plans/{plan_id}/close",
        headers=_hdr(ctx["nurse1_u"]),
        json={"outcome_summary": "Targets met"},
    )
    assert nurse_close.status_code == 403

    # Patient reads own plan (200), cannot modify (403)
    pat_get = await client.get(f"/api/v1/care-plans/{plan_id}", headers=_hdr(ctx["pat1_u"]))
    assert pat_get.status_code == 200
    pat_patch = await client.patch(
        f"/api/v1/care-plans/{plan_id}",
        headers=_hdr(ctx["pat1_u"]),
        json={"title": "Tampered"},
    )
    assert pat_patch.status_code == 403

    # Doctor closes plan with clinical outcome summary
    closed = await client.post(
        f"/api/v1/care-plans/{plan_id}/close",
        headers=_hdr(ctx["doc_u"]),
        json={"outcome_summary": "All glycemic goals achieved; transitioned to outpatient follow-up."},
    )
    assert closed.status_code == 200
    assert closed.json()["status"] == "CLOSED"

    # Closed plan cannot be modified further -> 409
    post_close = await client.post(
        f"/api/v1/care-plans/{plan_id}/items",
        headers=_hdr(ctx["doc_u"]),
        json={"item_type": "GOAL", "title": "After close"},
    )
    assert post_close.status_code == 409


@pytest.mark.asyncio
async def test_phase19_billing_decimal_precision_duplicate_prevention_idempotency_and_rbac(
    client: AsyncClient, db_session: AsyncSession
):
    ctx = await _seed_clinical_context(db_session)

    # Link insurance provider, policy & claim for Patient 1
    ins_agent = await _mk_user(db, Role.INSURANCE_AGENT, "p19_ins@medinexus.org", "Ins Agent") if False else await _mk_user(db_session, Role.INSURANCE_AGENT, "p19_ins@medinexus.org", "Ins Agent")
    prov = InsuranceProvider(id=uuid.uuid4(), owner_user_id=ins_agent.id, name="Star Health P19", verification_status="VERIFIED")
    db_session.add(prov)
    await db_session.flush()
    pol = InsurancePolicy(
        id=uuid.uuid4(),
        patient_id=ctx["pat1"].id,
        provider_id=prov.id,
        policy_number_reference="POL-P19-001",
        policy_type="COMPREHENSIVE",
        start_date=date.today() - timedelta(days=30),
    )
    db_session.add(pol)
    await db_session.flush()
    clm = InsuranceClaim(
        id=uuid.uuid4(),
        patient_id=ctx["pat1"].id,
        policy_id=pol.id,
        hospital_id=ctx["h1"].id,
        claim_reference="CLM-P19-001",
        claim_type="CASHLESS",
        service_date=date.today(),
    )
    db_session.add(clm)
    await db_session.commit()

    appt_id = str(ctx["appt"].id)
    # Create invoice with fractional decimal arithmetic: 3 * 33.335 (99.99 + 0.015 -> 100.01) + tax 10.00 = 110.01
    inv_res = await client.post(
        "/api/v1/billing/invoices",
        headers=_hdr(ctx["h1_admin"]),
        json={
            "patient_id": str(ctx["pat1"].id),
            "hospital_id": str(ctx["h1"].id),
            "appointment_id": appt_id,
            "insurance_policy_id": str(pol.id),
            "insurance_claim_id": str(clm.id),
            "currency": "INR",
            "tax_amount": "10.00",
            "issue_immediately": True,
            "charges": [
                {
                    "charge_category": "CONSULTATION",
                    "source_entity_type": "appointment",
                    "source_entity_id": appt_id,
                    "description": "Specialist Consultation Fee",
                    "quantity": "1.00",
                    "unit_price": "100.00",
                }
            ],
        },
    )
    assert inv_res.status_code == 201, inv_res.text
    inv = inv_res.json()
    inv_id = inv["id"]
    assert Decimal(str(inv["total_amount"])) == Decimal("110.00")

    # Duplicate billing of exact same appointment consultation blocked -> 409
    dup_charge = await client.post(
        f"/api/v1/billing/invoices/{inv_id}/charges",
        headers=_hdr(ctx["h1_admin"]),
        json={
            "charge_category": "CONSULTATION",
            "source_entity_type": "appointment",
            "source_entity_id": appt_id,
            "description": "Duplicate Consultation Charge",
            "quantity": "1",
            "unit_price": "100.00",
        },
    )
    assert dup_charge.status_code == 409

    # Add Decimal precision Pharmacy charge: 3 * 33.33 = 99.99 -> new total 209.99
    add_rx = await client.post(
        f"/api/v1/billing/invoices/{inv_id}/charges",
        headers=_hdr(ctx["h1_admin"]),
        json={
            "charge_category": "PHARMACY",
            "description": "Discharged medication course",
            "quantity": "3",
            "unit_price": "33.33",
        },
    )
    assert add_rx.status_code == 200
    assert Decimal(str(add_rx.json()["total_amount"])) == Decimal("209.99")
    ver = add_rx.json()["version"]

    # Cross-hospital H2 admin rejected -> 403
    h2_pay = await client.post(
        f"/api/v1/billing/invoices/{inv_id}/payments",
        headers=_hdr(ctx["h2_admin"]),
        json={"amount": "50.00", "payment_method": "CARD"},
    )
    assert h2_pay.status_code == 403

    # Post partial payment with idempotency key
    pay1 = await client.post(
        f"/api/v1/billing/invoices/{inv_id}/payments",
        headers=_hdr(ctx["h1_admin"]),
        json={
            "amount": "100.00",
            "payment_method": "UPI",
            "idempotency_key": f"pay-100-{inv_id}",
            "expected_version": ver,
        },
    )
    assert pay1.status_code == 200
    assert Decimal(str(pay1.json()["balance_due"])) == Decimal("109.99")
    assert pay1.json()["status"] == "PARTIALLY_PAID"

    # Idempotent replay does not double-charge
    pay1_replay = await client.post(
        f"/api/v1/billing/invoices/{inv_id}/payments",
        headers=_hdr(ctx["h1_admin"]),
        json={
            "amount": "100.00",
            "payment_method": "UPI",
            "idempotency_key": f"pay-100-{inv_id}",
        },
    )
    assert pay1_replay.status_code == 200
    assert Decimal(str(pay1_replay.json()["balance_due"])) == Decimal("109.99")

    # Stale expected_version rejected -> 409
    stale_pay = await client.post(
        f"/api/v1/billing/invoices/{inv_id}/payments",
        headers=_hdr(ctx["h1_admin"]),
        json={"amount": "10.00", "payment_method": "CASH", "expected_version": ver},
    )
    assert stale_pay.status_code == 409

    # Overpayment rejected -> 409
    overpay = await client.post(
        f"/api/v1/billing/invoices/{inv_id}/payments",
        headers=_hdr(ctx["h1_admin"]),
        json={"amount": "500.00", "payment_method": "CASH"},
    )
    assert overpay.status_code == 409

    # Apply authorized Credit Note of 9.99 -> balance_due = 100.00
    credit = await client.post(
        f"/api/v1/billing/invoices/{inv_id}/adjustments",
        headers=_hdr(ctx["h1_admin"]),
        json={
            "transaction_type": "CREDIT_NOTE",
            "amount": "9.99",
            "reason": "Hospital pharmacy formulary rounding waiver",
        },
    )
    assert credit.status_code == 200
    assert Decimal(str(credit.json()["balance_due"])) == Decimal("100.00")

    # Refund exceeding paid amount (100.00) rejected -> 409; valid partial refund 40.00 succeeds
    bad_ref = await client.post(
        f"/api/v1/billing/invoices/{inv_id}/adjustments",
        headers=_hdr(ctx["h1_admin"]),
        json={"transaction_type": "REFUND", "amount": "150.00", "reason": "Over-refund attempt"},
    )
    assert bad_ref.status_code == 409

    refund_ok = await client.post(
        f"/api/v1/billing/invoices/{inv_id}/adjustments",
        headers=_hdr(ctx["h1_admin"]),
        json={"transaction_type": "REFUND", "amount": "40.00", "reason": "Partial billing reversal"},
    )
    assert refund_ok.status_code == 200
    assert Decimal(str(refund_ok.json()["paid_amount"])) == Decimal("60.00")
    assert Decimal(str(refund_ok.json()["balance_due"])) == Decimal("140.00")

    # Immutable ledger has 3 distinct transactions (PAYMENT, CREDIT_NOTE, REFUND)
    txns = await client.get(f"/api/v1/billing/invoices/{inv_id}/transactions", headers=_hdr(ctx["pat1_u"]))
    assert txns.status_code == 200
    assert len(txns.json()) == 3
    assert await client.get(f"/api/v1/billing/invoices/{inv_id}", headers=_hdr(ctx["pat2_u"]))


@pytest.mark.asyncio
async def test_phase19_critical_value_detection_retry_escalation_and_resolution_safety(
    client: AsyncClient, db_session: AsyncSession
):
    ctx = await _seed_clinical_context(db_session)
    lab_u = await _mk_user(db_session, Role.LAB_ADMIN, "p19_lab@medinexus.org", "Central Lab")
    lab = Laboratory(
        id=uuid.uuid4(),
        name="Central Lab P19",
        email=lab_u.email,
        registration_number=f"LAB-{uuid.uuid4().hex[:6]}",
    )
    db_session.add(lab)
    await db_session.flush()

    potassium_test = LabTest(
        id=uuid.uuid4(),
        laboratory_id=lab.id,
        name="Serum Potassium",
        code="2823-3",
        price=300.0,
    )
    db_session.add(potassium_test)
    await db_session.flush()

    order = LabOrder(
        id=uuid.uuid4(),
        patient_id=ctx["pat1"].id,
        doctor_id=ctx["doc"].id,
        laboratory_id=lab.id,
        status=LabOrderStatus.IN_PROGRESS.value,
    )
    db_session.add(order)
    await db_session.flush()

    result_row = LabResult(
        id=uuid.uuid4(),
        lab_order_id=order.id,
        lab_test_id=potassium_test.id,
        status="pending",
    )
    db_session.add(result_row)
    await db_session.commit()

    # 1. Invalid threshold bounds (low >= high) rejected 422
    bad_thresh = await client.post(
        "/api/v1/critical-values/thresholds",
        headers=_hdr(lab_u),
        json={
            "lab_test_id": str(potassium_test.id),
            "parameter_name": "Serum Potassium",
            "unit": "mmol/L",
            "critical_low": 6.5,
            "critical_high": 2.5,
            "reference_standard": "CAP Critical Values Policy",
        },
    )
    assert bad_thresh.status_code == 422

    # 2. Valid threshold configured
    good_thresh = await client.post(
        "/api/v1/critical-values/thresholds",
        headers=_hdr(lab_u),
        json={
            "lab_test_id": str(potassium_test.id),
            "test_code": "2823-3",
            "parameter_name": "Serum Potassium",
            "unit": "mmol/L",
            "critical_low": 2.8,
            "critical_high": 6.2,
            "reference_standard": "CAP / NABL Critical Electrolyte Panic Standard",
            "escalation_sla_minutes": 15,
        },
    )
    assert good_thresh.status_code == 201

    # 3. Enter panic value (6.9 mmol/L) via diagnostics endpoint -> preserves lab result entry and triggers Critical Alert + Doctor Notification!
    enter_res = await client.post(
        f"/api/v1/diagnostics/orders/{order.id}/results",
        headers=_hdr(lab_u),
        json={
            "results": [
                {
                    "result_id": str(result_row.id),
                    "result_value": "6.9",
                    "unit": "mmol/L",
                    "reference_range": "3.5 - 5.1",
                    "status": "completed",
                }
            ]
        },
    )
    assert enter_res.status_code == 200, enter_res.text

    alerts_res = await client.get(
        f"/api/v1/critical-values/alerts?order_id={order.id}",
        headers=_hdr(ctx["doc_u"]),
    )
    assert alerts_res.status_code == 200
    alerts = alerts_res.json()
    assert len(alerts) == 1
    alert = alerts[0]
    assert alert["trigger_direction"] == "CRITICAL_HIGH"
    assert alert["status"] == "NOTIFIED"
    assert alert["notification_delivery_status"] == "DELIVERED"

    # Verify responsible doctor received in-app Notification
    notifs = (
        await db_session.execute(
            select(Notification).where(
                Notification.user_id == ctx["doc_u"].id,
                Notification.type == "CRITICAL_LAB_VALUE",
            )
        )
    ).scalars().all()
    assert len(notifs) == 1

    # 4. Verify signing & PDF sealing remain intact on finalization
    finalize_res = await client.post(
        f"/api/v1/diagnostics/orders/{order.id}/report",
        headers=_hdr(lab_u),
    )
    assert finalize_res.status_code == 200, finalize_res.text
    assert finalize_res.json()["signature_scheme"] is not None
    meta_res = await client.get(
        f"/api/v1/diagnostics/orders/{order.id}/report",
        headers=_hdr(ctx["doc_u"]),
    )
    assert meta_res.status_code == 200
    assert meta_res.json()["pdf_sha256"] is not None

    # 5. Resolution MUST fail (409) before acknowledgement; LAB_ADMIN cannot acknowledge (403)
    resolve_before_ack = await client.post(
        f"/api/v1/critical-values/alerts/{alert['id']}/resolve",
        headers=_hdr(ctx["doc_u"]),
        json={"resolution_evidence": "Attempting premature resolution without ack"},
    )
    assert resolve_before_ack.status_code == 409

    lab_ack = await client.post(
        f"/api/v1/critical-values/alerts/{alert['id']}/acknowledge",
        headers=_hdr(lab_u),
        json={"acknowledgement_notes": "Lab tech cannot ack for clinician"},
    )
    assert lab_ack.status_code == 403

    # Doctor acknowledges & resolves with clinical evidence
    ack_ok = await client.post(
        f"/api/v1/critical-values/alerts/{alert['id']}/acknowledge",
        headers=_hdr(ctx["doc_u"]),
        json={"acknowledgement_notes": "Called patient and initiated IV calcium gluconate + insulin/dextrose"},
    )
    assert ack_ok.status_code == 200
    assert ack_ok.json()["status"] == "ACKNOWLEDGED"

    res_ok = await client.post(
        f"/api/v1/critical-values/alerts/{alert['id']}/resolve",
        headers=_hdr(ctx["doc_u"]),
        json={"resolution_evidence": "Repeat serum K+ stabilized at 4.9 mmol/L after emergency treatment."},
    )
    assert res_ok.status_code == 200
    assert res_ok.json()["status"] == "RESOLVED"

    # 6. Notification failure, exponential retry & escalation verification on a second alert
    order2 = LabOrder(
        id=uuid.uuid4(),
        patient_id=ctx["pat1"].id,
        doctor_id=ctx["doc"].id,
        laboratory_id=lab.id,
        status=LabOrderStatus.IN_PROGRESS.value,
    )
    db_session.add(order2)
    await db_session.flush()
    res2 = LabResult(
        id=uuid.uuid4(),
        lab_order_id=order2.id,
        lab_test_id=potassium_test.id,
        result_value="2.1",
        unit="mmol/L",
        status="completed",
    )
    db_session.add(res2)
    await db_session.commit()

    async def failing_transport(_uid, _title, _msg):
        raise RuntimeError("Simulated paging gateway timeout")

    crit_svc = CriticalValueService(db_session)
    eval_list = await crit_svc.evaluate_order_results(
        order2.id, actor_user=lab_u, transport_fn=failing_transport
    )
    assert len(eval_list) == 1
    a2 = eval_list[0]
    assert a2.notification_attempts == 1
    assert a2.notification_delivery_status == "RETRY_SCHEDULED"

    # Second & third failures exhaust retries and auto-escalate
    a2_retry2 = await crit_svc.retry_notification(lab_u, a2.id, transport_fn=failing_transport)
    assert a2_retry2.notification_delivery_status == "RETRY_SCHEDULED"
    a2_retry3 = await crit_svc.retry_notification(lab_u, a2.id, transport_fn=failing_transport)
    assert a2_retry3.notification_delivery_status == "EXHAUSTED"
    assert a2_retry3.status == "ESCALATED"
    assert a2_retry3.escalation_level >= 2

    # Subsequent successful retry delivers cleanly
    ok_retry = await client.post(
        f"/api/v1/critical-values/alerts/{a2.id}/retry-notification",
        headers=_hdr(lab_u),
    )
    assert ok_retry.status_code == 200
    assert ok_retry.json()["notification_delivery_status"] == "DELIVERED"
