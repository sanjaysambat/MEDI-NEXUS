"""P2 Phase 9 Security Tests - SEC-C1: Hospital & Facility Tenant Isolation.

Verifies:
1. Unbound doctors, radiologists, and nurses fail closed (403) across
   hospital-scoped imaging studies, pending reviews, and inpatient operations.
2. Unbound LAB_ADMIN fails closed (403) on diagnostic order/report reads & writes.
3. Doctors cannot self-assign or reassign hospital_id via PATCH /doctors/profile.
4. Only SYSTEM_ADMIN can bind/reassign doctor & clinician hospital affiliations.
5. Legitimate standalone doctors with verified clinical relationships/consent retain access.
"""

from datetime import datetime, timedelta, timezone
import uuid

from httpx import AsyncClient
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import create_access_token, hash_password
from app.models.appointment import Appointment, AppointmentStatus
from app.models.diagnostic_order import LabOrder, LabOrderStatus
from app.models.diagnostic_report import LabResult, LabResultStatus
from app.models.doctor import DoctorProfile, VerificationStatus
from app.models.hospital import Hospital, HospitalType
from app.models.hr_quality import HrStaffMember
from app.models.imaging import MedicalDocument, MedicalImageStudy
from app.models.inpatient import Bed, BedStatus, BedType, InpatientAdmission, Ward, WardType
from app.models.lab_test import LabTest
from app.models.laboratory import Laboratory
from app.models.medical_record import MedicalRecord
from app.models.patient import PatientProfile
from app.models.user import Role, User


PNG_BYTES = (
    b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
    b"\x08\x02\x00\x00\x00\x90wS\xde\x00\x00\x00\x0cIDATx\x9cc```\x00\x00"
    b"\x00\x04\x00\x01\xf6\x178U\x00\x00\x00\x00IEND\xaeB`\x82"
)


async def _mk_user(db: AsyncSession, role: Role, prefix: str, name: str) -> User:
    u = User(
        id=uuid.uuid4(),
        email=f"{prefix}_{uuid.uuid4().hex[:6]}@medinexus.org",
        full_name=name,
        hashed_password=hash_password("Phase9Sec!99"),
        role=role,
        is_active=True,
        email_verified=True,
    )
    db.add(u)
    await db.flush()
    return u


def _hdr(u: User) -> dict[str, str]:
    return {"Authorization": f"Bearer {create_access_token(u.id)}"}


@pytest.mark.asyncio
async def test_sec_c1_unbound_clinicians_and_doctors_blocked_cross_tenant(
    client: AsyncClient, db_session: AsyncSession
):
    """Unbound doctor/radiologist/nurse cannot bypass hospital authorization."""
    ha_a = await _mk_user(db_session, Role.HOSPITAL_ADMIN, "c1_ha", "Hospital Admin A")
    hosp_a = Hospital(
        id=uuid.uuid4(),
        name="Tenant Isolation Medical Center",
        type=HospitalType.PRIVATE,
        admin_user_id=ha_a.id,
        emergency=True,
        verification="VERIFIED",
    )
    db_session.add(hosp_a)
    await db_session.flush()

    ward_a = Ward(
        id=uuid.uuid4(),
        hospital_id=hosp_a.id,
        name="Ward Alpha",
        ward_type=WardType.GENERAL,
        capacity=4,
        is_active=True,
    )
    db_session.add(ward_a)
    await db_session.flush()

    bed_a = Bed(
        id=uuid.uuid4(),
        ward_id=ward_a.id,
        hospital_id=hosp_a.id,
        bed_number="A-101",
        bed_type=BedType.STANDARD,
        status=BedStatus.AVAILABLE,
        is_active=True,
    )
    db_session.add(bed_a)

    pat_u = await _mk_user(db_session, Role.PATIENT, "c1_pat", "Hospitalized Patient")
    pat = PatientProfile(id=uuid.uuid4(), user_id=pat_u.id)
    db_session.add(pat)
    await db_session.flush()

    mr_a = MedicalRecord(
        id=uuid.uuid4(),
        patient_id=pat.id,
        hospital_id=hosp_a.id,
        record_type="IMAGING_STUDY",
        title="Hospital A Scan",
    )
    db_session.add(mr_a)

    unbound_doc_u = await _mk_user(db_session, Role.DOCTOR, "c1_udoc", "Unbound Doctor")
    unbound_doc = DoctorProfile(
        id=uuid.uuid4(),
        user_id=unbound_doc_u.id,
        hospital_id=None,
        specialty="Radiology",
        registration_number=f"UDOC-{uuid.uuid4().hex[:6]}",
        verification=VerificationStatus.VERIFIED,
    )
    unbound_rad_u = await _mk_user(db_session, Role.RADIOLOGIST, "c1_urad", "Unbound Radiologist")
    unbound_nurse_u = await _mk_user(db_session, Role.NURSE, "c1_unurse", "Unbound Nurse")
    db_session.add(unbound_doc)
    await db_session.commit()

    # Patient uploads hospital-scoped imaging study
    up = await client.post(
        "/api/v1/imaging/studies",
        headers=_hdr(pat_u),
        files={"file": ("hosp_a_scan.png", PNG_BYTES, "image/png")},
        data={"modality": "X_RAY", "body_site": "CHEST", "medical_record_id": str(mr_a.id)},
    )
    assert up.status_code == 201
    study_id = up.json()["id"]
    doc_id = up.json()["documentId"]

    # Unbound doctor/radiologist blocked from hospital-scoped imaging study + download + review
    for clinician in (unbound_doc_u, unbound_rad_u):
        assert (await client.get(f"/api/v1/imaging/studies/{study_id}", headers=_hdr(clinician))).status_code == 403
        assert (
            await client.get(f"/api/v1/medical-ai/documents/{doc_id}/download", headers=_hdr(clinician))
        ).status_code == 403
        assert (
            await client.post(
                f"/api/v1/imaging/studies/{study_id}/review",
                headers=_hdr(clinician),
                json={"decision": "ACCEPTED", "notes": "Unauthorized review attempt"},
            )
        ).status_code == 403

    # Unbound doctor/nurse blocked from hospital-scoped inpatient operations
    for staff in (unbound_doc_u, unbound_nurse_u):
        assert (
            await client.get(f"/api/v1/inpatient/occupancy?hospital_id={hosp_a.id}", headers=_hdr(staff))
        ).status_code == 403
        assert (await client.get("/api/v1/inpatient/beds", headers=_hdr(staff))).status_code == 403
        assert (await client.get("/api/v1/inpatient/admissions", headers=_hdr(staff))).status_code == 403


@pytest.mark.asyncio
async def test_sec_c1_unbound_lab_admin_fails_closed(
    client: AsyncClient, db_session: AsyncSession
):
    """Unbound LAB_ADMIN fails closed (403) on orders and reports belonging to any lab."""
    pat_u = await _mk_user(db_session, Role.PATIENT, "c1_lpat", "Lab Patient")
    pat = PatientProfile(id=uuid.uuid4(), user_id=pat_u.id)
    doc_u = await _mk_user(db_session, Role.DOCTOR, "c1_ldoc", "Lab Ordering MD")
    doc = DoctorProfile(
        id=uuid.uuid4(),
        user_id=doc_u.id,
        specialty="Medicine",
        registration_number=f"LDOC-{uuid.uuid4().hex[:6]}",
        verification=VerificationStatus.VERIFIED,
    )
    lab = Laboratory(
        id=uuid.uuid4(),
        name="Bound Clinical Lab",
        registration_number=f"LAB-{uuid.uuid4().hex[:6]}",
        email=f"real_owner_{uuid.uuid4().hex[:6]}@medinexus.org",
        verification_status="VERIFIED",
    )
    unbound_lab_admin = await _mk_user(db_session, Role.LAB_ADMIN, "c1_ulab", "Unbound Lab Admin")
    db_session.add_all([pat, doc, lab])
    await db_session.flush()

    test_item = LabTest(
        id=uuid.uuid4(),
        laboratory_id=lab.id,
        name="BMP",
        code=f"BMP-{uuid.uuid4().hex[:4]}",
        price=25.0,
    )
    db_session.add(test_item)
    await db_session.flush()

    order = LabOrder(
        id=uuid.uuid4(),
        patient_id=pat.id,
        doctor_id=doc.id,
        laboratory_id=lab.id,
        status=LabOrderStatus.ORDERED.value,
    )
    db_session.add(order)
    await db_session.flush()
    db_session.add(
        LabResult(
            id=uuid.uuid4(),
            lab_order_id=order.id,
            lab_test_id=test_item.id,
            status=LabResultStatus.PENDING.value,
        )
    )
    await db_session.commit()

    # Unbound LAB_ADMIN must be rejected (403) across list/get/specimen/reports
    assert (await client.get("/api/v1/diagnostics/lab/orders", headers=_hdr(unbound_lab_admin))).status_code == 403
    assert (
        await client.get(f"/api/v1/diagnostics/orders/{order.id}", headers=_hdr(unbound_lab_admin))
    ).status_code == 403
    assert (
        await client.post(
            f"/api/v1/diagnostics/orders/{order.id}/specimen",
            headers=_hdr(unbound_lab_admin),
            json={"specimen_type": "Blood"},
        )
    ).status_code == 403
    assert (await client.get("/api/v1/diagnostics/reports", headers=_hdr(unbound_lab_admin))).status_code == 403


@pytest.mark.asyncio
async def test_sec_c1_doctor_cannot_self_reassign_hospital_and_admin_binding_works(
    client: AsyncClient, db_session: AsyncSession
):
    """Doctor cannot update hospital_id via PATCH /doctors/profile; only SYSTEM_ADMIN can assign hospital."""
    sys_admin = await _mk_user(db_session, Role.SYSTEM_ADMIN, "c1_sys", "System Admin")
    ha_a = await _mk_user(db_session, Role.HOSPITAL_ADMIN, "c1_ha2", "Admin 2")
    hosp_target = Hospital(
        id=uuid.uuid4(),
        name="Restricted Target Hospital",
        type=HospitalType.PRIVATE,
        admin_user_id=ha_a.id,
        verification="VERIFIED",
    )
    doc_u = await _mk_user(db_session, Role.DOCTOR, "c1_selfdoc", "Dr. SelfAssign")
    doc_prof = DoctorProfile(
        id=uuid.uuid4(),
        user_id=doc_u.id,
        specialty="Cardiology",
        registration_number=f"SELF-{uuid.uuid4().hex[:6]}",
        verification=VerificationStatus.VERIFIED,
        hospital_id=None,
    )
    db_session.add_all([hosp_target, doc_prof])
    await db_session.commit()

    # Doctor attempts to assign hospital_id via self-profile PATCH -> rejected 422
    patch_res = await client.patch(
        "/api/v1/doctors/profile",
        headers=_hdr(doc_u),
        json={"hospital_id": str(hosp_target.id), "bio": "Legit bio update"},
    )
    assert patch_res.status_code == 422
    await db_session.refresh(doc_prof)
    assert doc_prof.hospital_id is None

    # Legitimate admin assignment binds both HrStaffMember and DoctorProfile.hospital_id
    assign_res = await client.post(
        f"/api/v1/admin/users/{doc_u.id}/assignments",
        headers=_hdr(sys_admin),
        json={"hospitalId": str(hosp_target.id), "department": "Cardiology"},
    )
    assert assign_res.status_code == 200
    await db_session.refresh(doc_prof)
    assert doc_prof.hospital_id == hosp_target.id


@pytest.mark.asyncio
async def test_sec_c1_standalone_doctor_with_appointment_retains_patient_scan_access(
    client: AsyncClient, db_session: AsyncSession
):
    """Standalone doctor (no hospital) with explicit care relationship accesses standalone scan, while unrelated doc fails 403."""
    pat_u = await _mk_user(db_session, Role.PATIENT, "c1_sp", "Standalone Patient")
    pat = PatientProfile(id=uuid.uuid4(), user_id=pat_u.id)

    doc_rel_u = await _mk_user(db_session, Role.DOCTOR, "c1_reldoc", "Dr. Treating")
    doc_rel = DoctorProfile(
        id=uuid.uuid4(),
        user_id=doc_rel_u.id,
        hospital_id=None,
        specialty="Orthopedics",
        registration_number=f"REL-{uuid.uuid4().hex[:6]}",
        verification=VerificationStatus.VERIFIED,
    )
    doc_other_u = await _mk_user(db_session, Role.DOCTOR, "c1_othdoc", "Dr. Unrelated")
    doc_other = DoctorProfile(
        id=uuid.uuid4(),
        user_id=doc_other_u.id,
        hospital_id=None,
        specialty="Orthopedics",
        registration_number=f"OTH-{uuid.uuid4().hex[:6]}",
        verification=VerificationStatus.VERIFIED,
    )
    db_session.add_all([pat, doc_rel, doc_other])
    await db_session.flush()

    now = datetime.now(timezone.utc).replace(tzinfo=None)
    db_session.add(
        Appointment(
            patient_user_id=pat_u.id,
            doctor_id=doc_rel.id,
            start_time=now,
            end_time=now + timedelta(minutes=30),
            status=AppointmentStatus.CONFIRMED,
            reason="Follow-up imaging",
        )
    )
    await db_session.commit()

    up = await client.post(
        "/api/v1/imaging/studies",
        headers=_hdr(pat_u),
        files={"file": ("standalone.png", PNG_BYTES, "image/png")},
        data={"modality": "X_RAY", "body_site": "KNEE"},
    )
    assert up.status_code == 201
    study_id = up.json()["id"]

    assert (await client.get(f"/api/v1/imaging/studies/{study_id}", headers=_hdr(doc_rel_u))).status_code == 200
    assert (await client.get(f"/api/v1/imaging/studies/{study_id}", headers=_hdr(doc_other_u))).status_code == 403
