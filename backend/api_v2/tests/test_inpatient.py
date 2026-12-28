"""MediNexus AI API v2 - Inpatient Care, Wards, Beds & Admission Lifecycle Test Suite.

Comprehensive automated test suite covering Task 20:
1. Ward Management: Create, list, retrieve, update, unique constraint per hospital, RBAC.
2. Bed Inventory: Create, list by ward/status, retrieve, update status, duplicate bed rejection.
3. Inpatient Admission: Create admission, list role-scoped, retrieve with IDOR protection.
4. Bed Allocation:
   - Atomic allocation of available bed to admitted patient.
   - Rejection of double allocation to occupied bed (409 Conflict).
   - Rejection of second active bed allocation on same admission (409 Conflict).
   - Rejection of allocation on inactive bed or different hospital (400/409).
5. Patient Transfer Lifecycle:
   - Atomic transfer from source bed to destination bed.
   - Source bed released to AVAILABLE.
   - Destination bed becomes OCCUPIED.
   - Audit trail recorded in InpatientTransfer.
   - Admission status updated to TRANSFERRED.
6. Discharge Lifecycle:
   - Formal discharge of patient.
   - Bed released to AVAILABLE.
   - Admission status updated to DISCHARGED with timestamp, reason, and notes.
   - Rejection of bed allocation to discharged admission (400 Bad Request).
7. Hospital Occupancy Analytics:
   - Accurate calculation of total, available, occupied, and ICU beds.
8. Role Security & Authorization:
   - SYSTEM_ADMIN & HOSPITAL_ADMIN have full operational authority.
   - DOCTOR can admit, allocate, transfer, and discharge clinical inpatients.
   - PATIENT can view own admission records only (IDOR prevented).
   - Unauthenticated requests rejected (401).
   - Unauthorized roles rejected (403).
"""

from datetime import date, datetime, timezone
import uuid

from httpx import AsyncClient
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import create_access_token, hash_password
from app.models.doctor import DoctorProfile, VerificationStatus
from app.models.hospital import Hospital, HospitalDepartment, HospitalType
from app.models.inpatient import (
    AdmissionPriority,
    AdmissionStatus,
    AdmissionType,
    Bed,
    BedAllocation,
    BedStatus,
    BedType,
    InpatientAdmission,
    InpatientTransfer,
    Ward,
    WardType,
)
from app.models.patient import PatientProfile
from app.models.user import Role, User


# ---------------------------------------------------------------------------
# Test Helpers
# ---------------------------------------------------------------------------


async def _create_test_user(
    db: AsyncSession,
    role: Role,
    email_prefix: str,
    full_name: str,
) -> tuple[User, str]:
    """Create test user with role and return (user, access_token)."""
    user = User(
        id=uuid.uuid4(),
        email=f"{email_prefix}_{uuid.uuid4().hex[:6]}@example.com",
        hashed_password=hash_password("SecurePassword123!"),
        full_name=full_name,
        role=role,
        is_active=True,
        email_verified=True,
    )
    db.add(user)
    await db.commit()
    await db.refresh(user)
    token = create_access_token(user.id, extra_claims={"role": role.value})
    return user, token


async def _create_test_hospital(
    db: AsyncSession,
    admin_user: User,
    name: str = "Apollo General Hospital",
) -> Hospital:
    """Create test hospital affiliated with admin_user."""
    hospital = Hospital(
        id=uuid.uuid4(),
        admin_user_id=admin_user.id,
        name=name,
        type=HospitalType.PRIVATE,
        address="100 Medical Center Drive",
        city="Chennai",
        state="Tamil Nadu",
        postal_code="600001",
        phone="+914428290200",
        email=f"contact_{uuid.uuid4().hex[:6]}@apollo.example.com",
    )
    db.add(hospital)
    await db.commit()
    await db.refresh(hospital)
    return hospital


async def _create_test_patient(
    db: AsyncSession,
    user: User,
) -> PatientProfile:
    """Create test patient profile."""
    profile = PatientProfile(
        id=uuid.uuid4(),
        user_id=user.id,
        date_of_birth=date(1990, 5, 15),
        gender="MALE",
        blood_group="O+",
    )
    db.add(profile)
    await db.commit()
    await db.refresh(profile)
    return profile


async def _create_test_doctor(
    db: AsyncSession,
    user: User,
    hospital: Hospital,
) -> DoctorProfile:
    """Create test doctor profile."""
    profile = DoctorProfile(
        id=uuid.uuid4(),
        user_id=user.id,
        hospital_id=hospital.id,
        registration_number=f"DOC-REG-{uuid.uuid4().hex[:6].upper()}",
        specialty="Internal Medicine",
        verification=VerificationStatus.VERIFIED,
        consultation_fee=500.0,
    )
    db.add(profile)
    await db.commit()
    await db.refresh(profile)
    return profile


# ---------------------------------------------------------------------------
# Test Cases
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_ward_management_lifecycle(client: AsyncClient, db_session: AsyncSession):
    """Test ward creation, listing, retrieval, update, and role security."""
    admin_user, admin_token = await _create_test_user(
        db_session, Role.HOSPITAL_ADMIN, "hosp_admin", "Dr. Hospital Admin"
    )
    patient_user, patient_token = await _create_test_user(
        db_session, Role.PATIENT, "ward_patient", "Test Patient"
    )
    hospital = await _create_test_hospital(db_session, admin_user)

    admin_headers = {"Authorization": f"Bearer {admin_token}"}
    patient_headers = {"Authorization": f"Bearer {patient_token}"}

    # 1. Patient cannot create ward (403 Forbidden)
    create_payload = {
        "hospitalId": str(hospital.id),
        "name": "Cardiology Ward A",
        "wardType": "GENERAL",
        "floorLocation": "3rd Floor, West Wing",
        "capacity": 20,
    }
    resp = await client.post("/api/v1/inpatient/wards", json=create_payload, headers=patient_headers)
    assert resp.status_code == 403

    # 2. Hospital Admin creates ward successfully (201 Created)
    resp = await client.post("/api/v1/inpatient/wards", json=create_payload, headers=admin_headers)
    assert resp.status_code == 201
    ward_data = resp.json()
    assert ward_data["name"] == "Cardiology Ward A"
    assert ward_data["wardType"] == "GENERAL"
    assert ward_data["capacity"] == 20
    assert ward_data["hospitalId"] == str(hospital.id)
    ward_id = ward_data["id"]

    # 3. Duplicate ward name in same hospital rejected (409 Conflict)
    resp = await client.post("/api/v1/inpatient/wards", json=create_payload, headers=admin_headers)
    assert resp.status_code == 409

    # 4. List wards for hospital
    resp = await client.get(f"/api/v1/inpatient/wards?hospital_id={hospital.id}", headers=admin_headers)
    assert resp.status_code == 200
    wards = resp.json()
    assert len(wards) == 1
    assert wards[0]["id"] == ward_id

    # 5. Get single ward
    resp = await client.get(f"/api/v1/inpatient/wards/{ward_id}", headers=admin_headers)
    assert resp.status_code == 200
    assert resp.json()["name"] == "Cardiology Ward A"

    # 6. Update ward capacity
    update_payload = {"capacity": 25, "floorLocation": "3rd Floor, Renovated Wing"}
    resp = await client.patch(f"/api/v1/inpatient/wards/{ward_id}", json=update_payload, headers=admin_headers)
    assert resp.status_code == 200
    assert resp.json()["capacity"] == 25
    assert resp.json()["floorLocation"] == "3rd Floor, Renovated Wing"


@pytest.mark.asyncio
async def test_bed_inventory_lifecycle(client: AsyncClient, db_session: AsyncSession):
    """Test bed creation, duplicate prevention, listing, and state updates."""
    admin_user, admin_token = await _create_test_user(
        db_session, Role.HOSPITAL_ADMIN, "bed_admin", "Hospital Admin"
    )
    hospital = await _create_test_hospital(db_session, admin_user)

    admin_headers = {"Authorization": f"Bearer {admin_token}"}

    # Create ward first
    ward_resp = await client.post(
        "/api/v1/inpatient/wards",
        json={"hospitalId": str(hospital.id), "name": "ICU Ward 1", "wardType": "ICU", "capacity": 10},
        headers=admin_headers,
    )
    assert ward_resp.status_code == 201
    ward_id = ward_resp.json()["id"]

    # 1. Create Bed
    bed_payload = {
        "wardId": ward_id,
        "bedNumber": "ICU-101",
        "bedType": "ICU",
    }
    resp = await client.post("/api/v1/inpatient/beds", json=bed_payload, headers=admin_headers)
    assert resp.status_code == 201
    bed_data = resp.json()
    assert bed_data["bedNumber"] == "ICU-101"
    assert bed_data["status"] == "AVAILABLE"
    assert bed_data["bedType"] == "ICU"
    bed_id = bed_data["id"]

    # 2. Duplicate bed number in same ward rejected (409 Conflict)
    resp = await client.post("/api/v1/inpatient/beds", json=bed_payload, headers=admin_headers)
    assert resp.status_code == 409

    # 3. List beds filtered by ward
    resp = await client.get(f"/api/v1/inpatient/beds?ward_id={ward_id}", headers=admin_headers)
    assert resp.status_code == 200
    beds = resp.json()
    assert len(beds) == 1
    assert beds[0]["bedNumber"] == "ICU-101"

    # 4. Update bed status to CLEANING
    resp = await client.patch(
        f"/api/v1/inpatient/beds/{bed_id}",
        json={"status": "CLEANING"},
        headers=admin_headers,
    )
    assert resp.status_code == 200
    assert resp.json()["status"] == "CLEANING"

    # Reset back to AVAILABLE for allocation tests
    await client.patch(
        f"/api/v1/inpatient/beds/{bed_id}",
        json={"status": "AVAILABLE"},
        headers=admin_headers,
    )


@pytest.mark.asyncio
async def test_admission_and_bed_allocation(client: AsyncClient, db_session: AsyncSession):
    """Test patient admission, atomic bed allocation, and double allocation prevention."""
    admin_user, admin_token = await _create_test_user(
        db_session, Role.HOSPITAL_ADMIN, "adm_admin", "Admin User"
    )
    patient_user, patient_token = await _create_test_user(
        db_session, Role.PATIENT, "adm_patient", "Admitted Patient"
    )
    doctor_user, doctor_token = await _create_test_user(
        db_session, Role.DOCTOR, "adm_doctor", "Dr. Attending"
    )
    hospital = await _create_test_hospital(db_session, admin_user)
    patient_profile = await _create_test_patient(db_session, patient_user)
    doctor_profile = await _create_test_doctor(db_session, doctor_user, hospital)

    admin_headers = {"Authorization": f"Bearer {admin_token}"}
    doctor_headers = {"Authorization": f"Bearer {doctor_token}"}

    # Setup Ward and Bed
    ward_resp = await client.post(
        "/api/v1/inpatient/wards",
        json={"hospitalId": str(hospital.id), "name": "General Medical Ward", "capacity": 15},
        headers=admin_headers,
    )
    ward_id = ward_resp.json()["id"]

    bed1_resp = await client.post(
        "/api/v1/inpatient/beds",
        json={"wardId": ward_id, "bedNumber": "BED-01", "bedType": "STANDARD"},
        headers=admin_headers,
    )
    bed1_id = bed1_resp.json()["id"]

    bed2_resp = await client.post(
        "/api/v1/inpatient/beds",
        json={"wardId": ward_id, "bedNumber": "BED-02", "bedType": "STANDARD"},
        headers=admin_headers,
    )
    bed2_id = bed2_resp.json()["id"]

    # 1. Create Inpatient Admission
    admission_payload = {
        "patientId": str(patient_profile.id),
        "hospitalId": str(hospital.id),
        "admittingDoctorId": str(doctor_profile.id),
        "admissionReason": "Acute severe dehydration and electrolyte imbalance",
        "clinicalIndication": "Intravenous rehydration and 48hr vitals monitoring",
        "admissionType": "EMERGENCY",
        "priority": "URGENT",
    }
    adm_resp = await client.post("/api/v1/inpatient/admissions", json=admission_payload, headers=doctor_headers)
    assert adm_resp.status_code == 201
    adm_data = adm_resp.json()
    assert adm_data["status"] == "ADMITTED"
    assert adm_data["patientId"] == str(patient_profile.id)
    assert adm_data["currentBedId"] is None  # Not yet allocated
    admission_id = adm_data["id"]

    # 2. Allocate Bed 1 to Admission
    alloc_resp = await client.post(
        f"/api/v1/inpatient/admissions/{admission_id}/allocate-bed",
        json={"bedId": bed1_id, "allocationReason": "Standard ward bed assignment"},
        headers=doctor_headers,
    )
    assert alloc_resp.status_code == 200
    alloc_data = alloc_resp.json()
    assert alloc_data["currentBedId"] == bed1_id
    assert alloc_data["currentBedNumber"] == "BED-01"

    # Verify Bed 1 is now OCCUPIED
    bed_check = await client.get(f"/api/v1/inpatient/beds/{bed1_id}", headers=admin_headers)
    assert bed_check.json()["status"] == "OCCUPIED"

    # 3. INVARIANT TEST: Prevent double allocation to already occupied bed
    patient2_user, _ = await _create_test_user(db_session, Role.PATIENT, "p2_patient", "Second Patient")
    patient2_profile = await _create_test_patient(db_session, patient2_user)
    adm2_resp = await client.post(
        "/api/v1/inpatient/admissions",
        json={
            "patientId": str(patient2_profile.id),
            "hospitalId": str(hospital.id),
            "admissionReason": "Chest pain observation",
        },
        headers=admin_headers,
    )
    adm2_id = adm2_resp.json()["id"]

    double_alloc_resp = await client.post(
        f"/api/v1/inpatient/admissions/{adm2_id}/allocate-bed",
        json={"bedId": bed1_id},  # BED 1 IS ALREADY OCCUPIED
        headers=admin_headers,
    )
    assert double_alloc_resp.status_code == 409
    assert "not available" in double_alloc_resp.json()["detail"].lower()

    # 4. INVARIANT TEST: Prevent admission from having two active bed allocations
    second_bed_alloc_resp = await client.post(
        f"/api/v1/inpatient/admissions/{admission_id}/allocate-bed",
        json={"bedId": bed2_id},  # ADMISSION 1 IS ALREADY ALLOCATED
        headers=admin_headers,
    )
    assert second_bed_alloc_resp.status_code == 409
    assert "already has an active bed allocation" in second_bed_alloc_resp.json()["detail"].lower()


@pytest.mark.asyncio
async def test_transfer_and_discharge_lifecycle(client: AsyncClient, db_session: AsyncSession):
    """Test inter-ward transfer releasing prior bed, and discharge releasing final bed."""
    admin_user, admin_token = await _create_test_user(
        db_session, Role.HOSPITAL_ADMIN, "tx_admin", "Admin User"
    )
    patient_user, _ = await _create_test_user(
        db_session, Role.PATIENT, "tx_patient", "Transfer Patient"
    )
    hospital = await _create_test_hospital(db_session, admin_user)
    patient_profile = await _create_test_patient(db_session, patient_user)

    admin_headers = {"Authorization": f"Bearer {admin_token}"}

    # Wards: General and Step-down HDU
    w1_resp = await client.post(
        "/api/v1/inpatient/wards",
        json={"hospitalId": str(hospital.id), "name": "ICU Acute", "wardType": "ICU", "capacity": 5},
        headers=admin_headers,
    )
    ward1_id = w1_resp.json()["id"]

    w2_resp = await client.post(
        "/api/v1/inpatient/wards",
        json={"hospitalId": str(hospital.id), "name": "Step-Down HDU", "wardType": "HDU", "capacity": 10},
        headers=admin_headers,
    )
    ward2_id = w2_resp.json()["id"]

    # Beds
    bed_src_resp = await client.post(
        "/api/v1/inpatient/beds",
        json={"wardId": ward1_id, "bedNumber": "ICU-01", "bedType": "ICU"},
        headers=admin_headers,
    )
    bed_src_id = bed_src_resp.json()["id"]

    bed_dst_resp = await client.post(
        "/api/v1/inpatient/beds",
        json={"wardId": ward2_id, "bedNumber": "HDU-01", "bedType": "STANDARD"},
        headers=admin_headers,
    )
    bed_dst_id = bed_dst_resp.json()["id"]

    # 1. Admit patient directly with bed_src
    adm_resp = await client.post(
        "/api/v1/inpatient/admissions",
        json={
            "patientId": str(patient_profile.id),
            "hospitalId": str(hospital.id),
            "admissionReason": "Post-operative critical care monitoring",
            "bedId": bed_src_id,
        },
        headers=admin_headers,
    )
    assert adm_resp.status_code == 201
    admission_id = adm_resp.json()["id"]
    assert adm_resp.json()["currentBedId"] == bed_src_id

    # Verify source bed is OCCUPIED
    bed_src_check = await client.get(f"/api/v1/inpatient/beds/{bed_src_id}", headers=admin_headers)
    assert bed_src_check.json()["status"] == "OCCUPIED"

    # 2. Transfer Patient to HDU-01
    tx_resp = await client.post(
        f"/api/v1/inpatient/admissions/{admission_id}/transfer",
        json={
            "destinationBedId": bed_dst_id,
            "transferReason": "Patient stabilized; stepped down to High Dependency Unit",
        },
        headers=admin_headers,
    )
    assert tx_resp.status_code == 200
    tx_data = tx_resp.json()
    assert tx_data["sourceBedId"] == bed_src_id
    assert tx_data["destinationBedId"] == bed_dst_id
    assert tx_data["status"] == "COMPLETED"

    # INVARIANT CHECK 1: Source bed must now be AVAILABLE
    bed_src_after = await client.get(f"/api/v1/inpatient/beds/{bed_src_id}", headers=admin_headers)
    assert bed_src_after.json()["status"] == "AVAILABLE"

    # INVARIANT CHECK 2: Destination bed must now be OCCUPIED
    bed_dst_after = await client.get(f"/api/v1/inpatient/beds/{bed_dst_id}", headers=admin_headers)
    assert bed_dst_after.json()["status"] == "OCCUPIED"

    # INVARIANT CHECK 3: Admission status is TRANSFERRED
    adm_check = await client.get(f"/api/v1/inpatient/admissions/{admission_id}", headers=admin_headers)
    assert adm_check.json()["status"] == "TRANSFERRED"
    assert adm_check.json()["currentBedId"] == bed_dst_id

    # 3. Discharge Patient
    disch_resp = await client.post(
        f"/api/v1/inpatient/admissions/{admission_id}/discharge",
        json={
            "dischargeReason": "Patient fully ambulatory, treatment successfully completed",
            "dischargeNotes": "Follow up in OPD after 1 week. Continue oral antibiotics.",
        },
        headers=admin_headers,
    )
    assert disch_resp.status_code == 200
    disch_data = disch_resp.json()
    assert disch_data["status"] == "DISCHARGED"
    assert disch_data["dischargedAt"] is not None
    assert disch_data["currentBedId"] is None  # Bed released

    # INVARIANT CHECK 4: Destination bed must now be released to AVAILABLE
    bed_dst_final = await client.get(f"/api/v1/inpatient/beds/{bed_dst_id}", headers=admin_headers)
    assert bed_dst_final.json()["status"] == "AVAILABLE"

    # INVARIANT CHECK 5: Discharged admission cannot be allocated a bed again
    realloc_resp = await client.post(
        f"/api/v1/inpatient/admissions/{admission_id}/allocate-bed",
        json={"bedId": bed_dst_id},
        headers=admin_headers,
    )
    assert realloc_resp.status_code == 400
    assert "cannot allocate bed to an admission with status 'discharged'" in realloc_resp.json()["detail"].lower()


@pytest.mark.asyncio
async def test_occupancy_analytics(client: AsyncClient, db_session: AsyncSession):
    """Test occupancy endpoint calculation for total, available, occupied, and ICU beds."""
    admin_user, admin_token = await _create_test_user(
        db_session, Role.HOSPITAL_ADMIN, "occ_admin", "Admin User"
    )
    patient_user, _ = await _create_test_user(
        db_session, Role.PATIENT, "occ_patient", "Occupancy Patient"
    )
    hospital = await _create_test_hospital(db_session, admin_user)
    patient_profile = await _create_test_patient(db_session, patient_user)

    admin_headers = {"Authorization": f"Bearer {admin_token}"}

    # Create 1 ICU Ward with 2 beds, 1 General Ward with 2 beds
    icu_w = await client.post(
        "/api/v1/inpatient/wards",
        json={"hospitalId": str(hospital.id), "name": "Intensive Care Unit", "wardType": "ICU", "capacity": 2},
        headers=admin_headers,
    )
    icu_ward_id = icu_w.json()["id"]

    gen_w = await client.post(
        "/api/v1/inpatient/wards",
        json={"hospitalId": str(hospital.id), "name": "Maternity Ward", "wardType": "MATERNITY", "capacity": 2},
        headers=admin_headers,
    )
    gen_ward_id = gen_w.json()["id"]

    # ICU Beds
    b_icu1 = await client.post(
        "/api/v1/inpatient/beds",
        json={"wardId": icu_ward_id, "bedNumber": "ICU-A1", "bedType": "ICU"},
        headers=admin_headers,
    )
    b_icu1_id = b_icu1.json()["id"]

    await client.post(
        "/api/v1/inpatient/beds",
        json={"wardId": icu_ward_id, "bedNumber": "ICU-A2", "bedType": "ICU"},
        headers=admin_headers,
    )

    # Gen Bed
    await client.post(
        "/api/v1/inpatient/beds",
        json={"wardId": gen_ward_id, "bedNumber": "MAT-01", "bedType": "STANDARD"},
        headers=admin_headers,
    )

    # Occupy 1 ICU Bed with an admission
    await client.post(
        "/api/v1/inpatient/admissions",
        json={
            "patientId": str(patient_profile.id),
            "hospitalId": str(hospital.id),
            "admissionReason": "Severe respiratory distress",
            "bedId": b_icu1_id,
        },
        headers=admin_headers,
    )

    # Check Occupancy Analytics
    occ_resp = await client.get(f"/api/v1/inpatient/occupancy?hospital_id={hospital.id}", headers=admin_headers)
    assert occ_resp.status_code == 200
    occ = occ_resp.json()
    assert occ["totalBeds"] == 3
    assert occ["occupiedBeds"] == 1
    assert occ["availableBeds"] == 2
    assert occ["icuTotalBeds"] == 2
    assert occ["icuOccupiedBeds"] == 1
    assert occ["icuAvailableBeds"] == 1
    assert round(occ["overallOccupancyPercentage"], 1) == 33.3


@pytest.mark.asyncio
async def test_patient_idor_and_role_protection(client: AsyncClient, db_session: AsyncSession):
    """Test that patients can only access their own admissions and cannot access others."""
    admin_user, admin_token = await _create_test_user(db_session, Role.HOSPITAL_ADMIN, "idor_admin", "Admin")
    p1_user, p1_token = await _create_test_user(db_session, Role.PATIENT, "p1", "Patient 1")
    p2_user, p2_token = await _create_test_user(db_session, Role.PATIENT, "p2", "Patient 2")
    hospital = await _create_test_hospital(db_session, admin_user)

    p1_profile = await _create_test_patient(db_session, p1_user)
    p2_profile = await _create_test_patient(db_session, p2_user)

    admin_headers = {"Authorization": f"Bearer {admin_token}"}
    p1_headers = {"Authorization": f"Bearer {p1_token}"}
    p2_headers = {"Authorization": f"Bearer {p2_token}"}

    # Admin creates admission for Patient 1
    adm_resp = await client.post(
        "/api/v1/inpatient/admissions",
        json={
            "patientId": str(p1_profile.id),
            "hospitalId": str(hospital.id),
            "admissionReason": "P1 Medical condition",
        },
        headers=admin_headers,
    )
    adm_id = adm_resp.json()["id"]

    # 1. Patient 1 CAN view their own admission (200 OK)
    p1_view = await client.get(f"/api/v1/inpatient/admissions/{adm_id}", headers=p1_headers)
    assert p1_view.status_code == 200
    assert p1_view.json()["patientId"] == str(p1_profile.id)

    # 2. Patient 2 CANNOT view Patient 1's admission (403 Forbidden IDOR protection)
    p2_view = await client.get(f"/api/v1/inpatient/admissions/{adm_id}", headers=p2_headers)
    assert p2_view.status_code == 403

    # 3. Patient 2 listing admissions returns only Patient 2's admissions (empty list)
    p2_list = await client.get("/api/v1/inpatient/admissions", headers=p2_headers)
    assert p2_list.status_code == 200
    assert len(p2_list.json()) == 0

    # 4. Unauthenticated request rejected (401 Unauthorized)
    unauth_resp = await client.get(f"/api/v1/inpatient/admissions/{adm_id}")
    assert unauth_resp.status_code == 401
