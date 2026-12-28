"""P2 Phase 9 Security Tests - SEC-C4: Imaging Confidentiality & Inpatient Concurrency.

Verifies:
1. Clinician study upload with patient_id binds owner_user_id = patient.user_id so patient sees study in GET /imaging/studies.
2. POST /imaging/studies/{study_id}/upload attaches scan binary onto THAT study_id (enforcing authorization).
3. Review notes/modifications are AES-256-GCM encrypted in MedicalAIReview.notes_encrypted ('mnx1:' envelope) and decrypted cleanly in API responses.
4. Inpatient bed allocation prevents double-booking of the same bed (2nd attempt -> 409) and transfer/discharge updates occupancy consistently.
"""

from datetime import datetime, timezone
import uuid

from httpx import AsyncClient
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import create_access_token, hash_password
from app.models.doctor import DoctorProfile, VerificationStatus
from app.models.hospital import Hospital, HospitalType
from app.models.imaging import MedicalAIReview, MedicalDocument
from app.models.inpatient import Bed, BedStatus, BedType, InpatientAdmission, Ward, WardType
from app.models.patient import PatientProfile
from app.models.user import Role, User


PNG_BYTES_1 = (
    b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
    b"\x08\x02\x00\x00\x00\x90wS\xde\x00\x00\x00\x0cIDATx\x9cc```\x00\x00"
    b"\x00\x04\x00\x01\xf6\x178U\x00\x00\x00\x00IEND\xaeB`\x82"
)
PNG_BYTES_2 = PNG_BYTES_1 + b"\x00" * 32


async def _mk_user(db: AsyncSession, role: Role, prefix: str, name: str) -> User:
    u = User(
        id=uuid.uuid4(),
        email=f"{prefix}_{uuid.uuid4().hex[:6]}@medinexus.org",
        full_name=name,
        hashed_password=hash_password("Phase9C4!99"),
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
async def test_sec_c4_imaging_patient_binding_study_upload_and_encrypted_review_notes(
    client: AsyncClient, db_session: AsyncSession
):
    """Clinician upload binds patient ownership; upload-to-study reuses study_id; review notes stored encrypted."""
    ha = await _mk_user(db_session, Role.HOSPITAL_ADMIN, "c4_ha", "Img Admin")
    hosp = Hospital(
        id=uuid.uuid4(),
        name="Imaging Security Hospital",
        type=HospitalType.PRIVATE,
        admin_user_id=ha.id,
        verification="VERIFIED",
    )
    db_session.add(hosp)
    await db_session.flush()

    doc_u = await _mk_user(db_session, Role.DOCTOR, "c4_doc", "Dr. Imaging")
    doc = DoctorProfile(
        id=uuid.uuid4(),
        user_id=doc_u.id,
        hospital_id=hosp.id,
        specialty="Radiology",
        registration_number=f"C4DOC-{uuid.uuid4().hex[:6]}",
        verification=VerificationStatus.VERIFIED,
    )
    pat_u = await _mk_user(db_session, Role.PATIENT, "c4_pat", "Scan Patient")
    pat = PatientProfile(id=uuid.uuid4(), user_id=pat_u.id)
    other_u = await _mk_user(db_session, Role.PATIENT, "c4_oth", "Other Patient")
    other_pat = PatientProfile(id=uuid.uuid4(), user_id=other_u.id)
    db_session.add_all([doc, pat, other_pat])
    await db_session.commit()

    # 1. Doctor uploads study with patient_id -> bound to patient
    up = await client.post(
        "/api/v1/imaging/studies",
        headers=_hdr(doc_u),
        files={"file": ("initial.png", PNG_BYTES_1, "image/png")},
        data={"modality": "CT", "body_site": "CHEST", "patient_id": str(pat.id)},
    )
    assert up.status_code == 201, up.text
    study_id = up.json()["id"]
    doc_id = up.json()["documentId"]
    assert up.json()["patientId"] == str(pat.id)

    doc_row = await db_session.get(MedicalDocument, uuid.UUID(doc_id))
    assert doc_row is not None
    assert doc_row.owner_user_id == pat_u.id
    assert doc_row.uploaded_by == doc_u.id

    # Patient sees study in list_imaging_studies and can view it
    pat_list = await client.get("/api/v1/imaging/studies", headers=_hdr(pat_u))
    assert pat_list.status_code == 200
    assert any(s["id"] == study_id for s in pat_list.json()["data"])

    # 2. Upload replacement binary onto existing {study_id} preserves study_id
    reup = await client.post(
        f"/api/v1/imaging/studies/{study_id}/upload",
        headers=_hdr(doc_u),
        files={"file": ("replacement.png", PNG_BYTES_2, "image/png")},
    )
    assert reup.status_code == 200, reup.text
    assert reup.json()["id"] == study_id
    assert reup.json()["fileName"] == "replacement.png"
    assert reup.json()["fileSize"] == len(PNG_BYTES_2)

    # Unauthorized patient cannot overwrite study file -> 403
    forb_reup = await client.post(
        f"/api/v1/imaging/studies/{study_id}/upload",
        headers=_hdr(other_u),
        files={"file": ("evil.png", PNG_BYTES_1, "image/png")},
    )
    assert forb_reup.status_code == 403

    # 3. Review notes stored encrypted in DB ('mnx1:') and returned decrypted in report/result
    secret_note = "Sensitive finding: 3mm calcified granuloma right lower lobe."
    rev = await client.post(
        f"/api/v1/imaging/studies/{study_id}/review",
        headers=_hdr(doc_u),
        json={"decision": "ACCEPTED", "notes": secret_note},
    )
    assert rev.status_code == 200

    review_row = await db_session.scalar(select(MedicalAIReview).order_by(MedicalAIReview.created_at.desc()).limit(1))
    assert review_row is not None
    assert review_row.notes_encrypted is not None
    assert review_row.notes_encrypted.startswith("mnx1:")
    assert secret_note not in review_row.notes_encrypted

    report = await client.get(f"/api/v1/imaging/studies/{study_id}/report", headers=_hdr(pat_u))
    assert report.status_code == 200
    assert report.json()["clinicianNotes"] == secret_note
    assert any(secret_note in f for f in report.json()["findings"])


@pytest.mark.asyncio
async def test_sec_c4_inpatient_double_bed_booking_rejected_and_occupancy_consistent(
    client: AsyncClient, db_session: AsyncSession
):
    """Two admissions cannot allocate the same bed; transfer and discharge update occupancy cleanly."""
    ha = await _mk_user(db_session, Role.HOSPITAL_ADMIN, "c4_iha", "Inpatient Admin")
    hosp = Hospital(
        id=uuid.uuid4(),
        name="Bed Lock Medical Center",
        type=HospitalType.PRIVATE,
        admin_user_id=ha.id,
        verification="VERIFIED",
    )
    db_session.add(hosp)
    await db_session.flush()

    ward = Ward(
        id=uuid.uuid4(),
        hospital_id=hosp.id,
        name="Cardiac Care",
        ward_type=WardType.ICU,
        capacity=2,
        is_active=True,
    )
    db_session.add(ward)
    await db_session.flush()

    bed1 = Bed(id=uuid.uuid4(), ward_id=ward.id, hospital_id=hosp.id, bed_number="ICU-1", bed_type=BedType.ICU, status=BedStatus.AVAILABLE, is_active=True)
    bed2 = Bed(id=uuid.uuid4(), ward_id=ward.id, hospital_id=hosp.id, bed_number="ICU-2", bed_type=BedType.ICU, status=BedStatus.AVAILABLE, is_active=True)
    pat1_u = await _mk_user(db_session, Role.PATIENT, "c4_ip1", "Admit Pat 1")
    pat2_u = await _mk_user(db_session, Role.PATIENT, "c4_ip2", "Admit Pat 2")
    pat1 = PatientProfile(id=uuid.uuid4(), user_id=pat1_u.id)
    pat2 = PatientProfile(id=uuid.uuid4(), user_id=pat2_u.id)
    db_session.add_all([bed1, bed2, pat1, pat2])
    await db_session.commit()

    # Admit both without initial beds
    adm1 = (
        await client.post(
            "/api/v1/inpatient/admissions",
            headers=_hdr(ha),
            json={"patientId": str(pat1.id), "hospitalId": str(hosp.id), "admissionReason": "Monitoring"},
        )
    ).json()["id"]
    adm2 = (
        await client.post(
            "/api/v1/inpatient/admissions",
            headers=_hdr(ha),
            json={"patientId": str(pat2.id), "hospitalId": str(hosp.id), "admissionReason": "Post-op"},
        )
    ).json()["id"]

    # Allocate bed1 to adm1 -> 200; double-booking bed1 for adm2 -> 409
    assert (
        await client.post(
            f"/api/v1/inpatient/admissions/{adm1}/allocate-bed",
            headers=_hdr(ha),
            json={"bedId": str(bed1.id), "allocationReason": "Initial ICU"},
        )
    ).status_code == 200
    assert (
        await client.post(
            f"/api/v1/inpatient/admissions/{adm2}/allocate-bed",
            headers=_hdr(ha),
            json={"bedId": str(bed1.id), "allocationReason": "Conflict attempt"},
        )
    ).status_code == 409

    # Transfer adm1 -> bed2 releases bed1 and occupies bed2
    assert (
        await client.post(
            f"/api/v1/inpatient/admissions/{adm1}/transfer",
            headers=_hdr(ha),
            json={"destinationBedId": str(bed2.id), "transferReason": "Equipment upgrade"},
        )
    ).status_code == 200

    occ = (await client.get(f"/api/v1/inpatient/occupancy?hospital_id={hosp.id}", headers=_hdr(ha))).json()
    assert occ["occupiedBeds"] == 1
    assert occ["availableBeds"] == 1

    # Discharge adm1 -> all beds available
    assert (
        await client.post(
            f"/api/v1/inpatient/admissions/{adm1}/discharge",
            headers=_hdr(ha),
            json={"dischargeReason": "Recovered"},
        )
    ).status_code == 200
    occ2 = (await client.get(f"/api/v1/inpatient/occupancy?hospital_id={hosp.id}", headers=_hdr(ha))).json()
    assert occ2["occupiedBeds"] == 0
    assert occ2["availableBeds"] == 2
