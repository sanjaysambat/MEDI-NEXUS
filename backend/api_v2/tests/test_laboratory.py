"""MediNexus AI API v2 - Laboratory and Diagnostics Integration Tests.

Comprehensive test suite verifying:
- Laboratory discovery and diagnostic test catalogues
- Clinician diagnostic order placement and appointment ownership validation
- Patient, Doctor, and Laboratory-staff scoped order access
- Strict IDOR prevention across Patient, Doctor, and Laboratory facilities
- Specimen collection intake and state transitions
- Test findings entry, range validation, and terminal state protection
- Diagnostic report verification and EHR publication
- Privacy, mass-assignment protection, and PHI isolation
"""

from datetime import datetime, timezone
import uuid

from httpx import AsyncClient
import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import decode_token
from app.models.appointment import Appointment, AppointmentStatus
from app.models.diagnostic_order import LabOrder, LabOrderStatus
from app.models.diagnostic_report import LabResult, LabResultStatus, MedicalRecord, MedicalReport
from app.models.doctor import DoctorProfile, VerificationStatus
from app.models.lab_test import LabTest
from app.models.laboratory import Laboratory
from app.models.patient import PatientProfile
from app.models.user import Role, User


async def _get_token(client: AsyncClient, email: str, password: str) -> str:
    """Helper to authenticate and retrieve access token."""
    response = await client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": password},
    )
    assert response.status_code == 200, f"Login failed for {email}: {response.text}"
    return response.json()["access_token"]


async def _seed_patient_profile(db_session: AsyncSession, user_id: uuid.UUID) -> PatientProfile:
    """Helper to seed a patient profile."""
    profile = PatientProfile(
        id=uuid.uuid4(),
        user_id=user_id,
        blood_group="O+",
        city="Metropolis",
    )
    db_session.add(profile)
    await db_session.commit()
    await db_session.refresh(profile)
    return profile


async def _seed_doctor_profile(
    db_session: AsyncSession,
    user_id: uuid.UUID,
    verified: bool = True,
) -> DoctorProfile:
    """Helper to seed a doctor profile."""
    profile = DoctorProfile(
        id=uuid.uuid4(),
        user_id=user_id,
        specialty="Internal Medicine",
        registration_number=f"DOC-REG-{uuid.uuid4().hex[:6]}",
        experience_years=12,
        consultation_fee=150.0,
        verification=VerificationStatus.VERIFIED if verified else VerificationStatus.PENDING,
    )
    db_session.add(profile)
    await db_session.commit()
    await db_session.refresh(profile)
    return profile


async def _seed_laboratory(
    db_session: AsyncSession,
    name: str = "Central City Diagnostics",
    email: str = "labadmin@medinexus.org",
    city: str = "Metropolis",
) -> Laboratory:
    """Helper to seed a registered diagnostic laboratory."""
    lab = Laboratory(
        id=uuid.uuid4(),
        name=name,
        registration_number=f"LAB-REG-{uuid.uuid4().hex[:6]}",
        address="100 Science Parkway",
        city=city,
        state="NY",
        phone="+15557771234",
        email=email,
        verification_status="VERIFIED",
    )
    db_session.add(lab)
    await db_session.commit()
    await db_session.refresh(lab)
    return lab


async def _seed_lab_test(
    db_session: AsyncSession,
    lab_id: uuid.UUID,
    name: str = "Complete Blood Count (CBC)",
    code: str = "CBC-001",
    price: float = 45.0,
) -> LabTest:
    """Helper to seed a laboratory test formulary item."""
    test = LabTest(
        id=uuid.uuid4(),
        laboratory_id=lab_id,
        name=name,
        code=code,
        description="Standard panel measuring RBC, WBC, platelets, and hemoglobin",
        price=price,
    )
    db_session.add(test)
    await db_session.commit()
    await db_session.refresh(test)
    return test


async def _seed_appointment(
    db_session: AsyncSession,
    patient_user_id: uuid.UUID,
    doctor_id: uuid.UUID,
) -> Appointment:
    """Helper to seed a consultation appointment."""
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    appt = Appointment(
        id=uuid.uuid4(),
        patient_user_id=patient_user_id,
        doctor_id=doctor_id,
        start_time=now,
        end_time=now,
        status=AppointmentStatus.CONFIRMED,
    )
    db_session.add(appt)
    await db_session.commit()
    await db_session.refresh(appt)
    return appt


# ============================================================================
# 1. LABORATORY DIRECTORY & TEST CATALOGUE TESTS
# ============================================================================


@pytest.mark.asyncio
async def test_01_public_can_list_and_filter_laboratories(
    client: AsyncClient,
    db_session: AsyncSession,
):
    """1. Public/unauthenticated discovery can list laboratories and filter by city."""
    await _seed_laboratory(db_session, "Metropolis Diagnostics", email="metro@lab.org", city="Metropolis")
    await _seed_laboratory(db_session, "Gotham Clinical Labs", email="gotham@lab.org", city="Gotham")

    response = await client.get("/api/v1/laboratories?city=Metropolis")
    assert response.status_code == 200
    data = response.json()
    assert len(data) >= 1
    assert any(lab["name"] == "Metropolis Diagnostics" for lab in data)
    assert not any(lab["name"] == "Gotham Clinical Labs" for lab in data)


@pytest.mark.asyncio
async def test_02_laboratory_detail_and_test_catalogue(
    client: AsyncClient,
    db_session: AsyncSession,
):
    """2. Public can inspect laboratory details and available test catalogue."""
    lab = await _seed_laboratory(db_session, "Metro Diagnostic Core")
    test1 = await _seed_lab_test(db_session, lab.id, "Lipid Panel", "LIP-01", 60.0)
    test2 = await _seed_lab_test(db_session, lab.id, "Thyroid Panel (TSH)", "THY-01", 50.0)

    res = await client.get(f"/api/v1/laboratories/{lab.id}")
    assert res.status_code == 200
    data = res.json()
    assert data["id"] == str(lab.id)
    assert data["name"] == "Metro Diagnostic Core"
    assert len(data["tests"]) == 2
    test_names = [t["name"] for t in data["tests"]]
    assert "Lipid Panel" in test_names
    assert "Thyroid Panel (TSH)" in test_names


@pytest.mark.asyncio
async def test_03_admin_can_register_laboratory_and_add_tests(
    client: AsyncClient,
    seed_admin: dict,
    db_session: AsyncSession,
):
    """3. System Administrator can register a new diagnostic laboratory and add formulary tests."""
    admin_token = await _get_token(client, seed_admin["email"], seed_admin["password"])

    lab_res = await client.post(
        "/api/v1/laboratories",
        headers={"Authorization": f"Bearer {admin_token}"},
        json={
            "name": "St. Jude Diagnostic Institute",
            "registration_number": f"LAB-STJUDE-{uuid.uuid4().hex[:4]}",
            "city": "Memphis",
            "state": "TN",
            "email": "stjude@lab.org",
        },
    )
    assert lab_res.status_code == 201
    lab_id = lab_res.json()["id"]

    test_res = await client.post(
        f"/api/v1/laboratories/{lab_id}/tests",
        headers={"Authorization": f"Bearer {admin_token}"},
        json={
            "name": "Basic Metabolic Panel (BMP)",
            "code": "BMP-01",
            "description": "Electrolytes, glucose, and renal function",
            "price": 38.0,
        },
    )
    assert test_res.status_code == 201
    assert test_res.json()["name"] == "Basic Metabolic Panel (BMP)"


@pytest.mark.asyncio
async def test_04_patient_cannot_register_laboratory(
    client: AsyncClient,
    seed_patient: dict,
):
    """4. Patient role is denied laboratory registration (403 Forbidden)."""
    pat_token = await _get_token(client, seed_patient["email"], seed_patient["password"])
    res = await client.post(
        "/api/v1/laboratories",
        headers={"Authorization": f"Bearer {pat_token}"},
        json={"name": "Unauthorized Patient Lab", "city": "Dallas"},
    )
    assert res.status_code == 403


# ============================================================================
# 2. DIAGNOSTIC ORDER CREATION TESTS
# ============================================================================


@pytest.mark.asyncio
async def test_05_doctor_can_create_diagnostic_order(
    client: AsyncClient,
    seed_doctor: dict,
    seed_patient: dict,
    db_session: AsyncSession,
):
    """5. Verified clinician can create a diagnostic order for a patient."""
    doc_prof = await _seed_doctor_profile(db_session, seed_doctor["id"])
    pat_prof = await _seed_patient_profile(db_session, seed_patient["id"])
    lab = await _seed_laboratory(db_session)
    test1 = await _seed_lab_test(db_session, lab.id, "CBC", "CBC-100")
    test2 = await _seed_lab_test(db_session, lab.id, "Urinalysis", "URI-100")

    doc_token = await _get_token(client, seed_doctor["email"], seed_doctor["password"])

    payload = {
        "laboratory_id": str(lab.id),
        "patient_id": str(pat_prof.id),
        "test_ids": [str(test1.id), str(test2.id)],
        "order_notes": "Rule out acute infection and hematuria.",
    }
    res = await client.post(
        "/api/v1/diagnostics/orders",
        headers={"Authorization": f"Bearer {doc_token}"},
        json=payload,
    )
    assert res.status_code == 201
    data = res.json()
    assert data["patient_id"] == str(pat_prof.id)
    assert data["doctor_id"] == str(doc_prof.id)
    assert data["laboratory_id"] == str(lab.id)
    assert data["status"] == "ordered"
    assert len(data["results"]) == 2
    assert all(r["status"] == "pending" for r in data["results"])


@pytest.mark.asyncio
async def test_06_unauthenticated_order_creation_rejected(
    client: AsyncClient,
    db_session: AsyncSession,
):
    """6. Anonymous visitor cannot place diagnostic orders (401 Unauthorized)."""
    res = await client.post(
        "/api/v1/diagnostics/orders",
        json={"laboratory_id": str(uuid.uuid4()), "test_ids": [str(uuid.uuid4())]},
    )
    assert res.status_code == 401


@pytest.mark.asyncio
async def test_07_unverified_doctor_cannot_create_diagnostic_order(
    client: AsyncClient,
    seed_doctor: dict,
    seed_patient: dict,
    db_session: AsyncSession,
):
    """7. Unverified clinician profile cannot place diagnostic orders (403 Forbidden)."""
    await _seed_doctor_profile(db_session, seed_doctor["id"], verified=False)
    pat_prof = await _seed_patient_profile(db_session, seed_patient["id"])
    lab = await _seed_laboratory(db_session)
    test = await _seed_lab_test(db_session, lab.id)
    doc_token = await _get_token(client, seed_doctor["email"], seed_doctor["password"])

    res = await client.post(
        "/api/v1/diagnostics/orders",
        headers={"Authorization": f"Bearer {doc_token}"},
        json={
            "laboratory_id": str(lab.id),
            "patient_id": str(pat_prof.id),
            "test_ids": [str(test.id)],
        },
    )
    assert res.status_code == 403
    assert "verified" in res.json()["detail"].lower()


@pytest.mark.asyncio
async def test_08_invalid_patient_id_rejected(
    client: AsyncClient,
    seed_doctor: dict,
    db_session: AsyncSession,
):
    """8. Doctor referencing non-existent patient profile is rejected with 404."""
    await _seed_doctor_profile(db_session, seed_doctor["id"])
    lab = await _seed_laboratory(db_session)
    test = await _seed_lab_test(db_session, lab.id)
    doc_token = await _get_token(client, seed_doctor["email"], seed_doctor["password"])

    res = await client.post(
        "/api/v1/diagnostics/orders",
        headers={"Authorization": f"Bearer {doc_token}"},
        json={
            "laboratory_id": str(lab.id),
            "patient_id": str(uuid.uuid4()),
            "test_ids": [str(test.id)],
        },
    )
    assert res.status_code == 404
    assert "patient" in res.json()["detail"].lower()


@pytest.mark.asyncio
async def test_09_test_belonging_to_another_laboratory_rejected(
    client: AsyncClient,
    seed_doctor: dict,
    seed_patient: dict,
    db_session: AsyncSession,
):
    """9. Order fails if requested test belongs to a different laboratory facility (404)."""
    await _seed_doctor_profile(db_session, seed_doctor["id"])
    pat = await _seed_patient_profile(db_session, seed_patient["id"])
    lab1 = await _seed_laboratory(db_session, "Lab Alpha", email="alpha@lab.org")
    lab2 = await _seed_laboratory(db_session, "Lab Beta", email="beta@lab.org")
    test_beta = await _seed_lab_test(db_session, lab2.id, "MRI Scan", "MRI-01")

    doc_token = await _get_token(client, seed_doctor["email"], seed_doctor["password"])
    res = await client.post(
        "/api/v1/diagnostics/orders",
        headers={"Authorization": f"Bearer {doc_token}"},
        json={
            "laboratory_id": str(lab1.id),
            "patient_id": str(pat.id),
            "test_ids": [str(test_beta.id)],
        },
    )
    assert res.status_code == 404


@pytest.mark.asyncio
async def test_10_order_with_valid_appointment_association(
    client: AsyncClient,
    seed_doctor: dict,
    seed_patient: dict,
    db_session: AsyncSession,
):
    """10. Order linked to a valid mutual appointment succeeds."""
    doc = await _seed_doctor_profile(db_session, seed_doctor["id"])
    pat = await _seed_patient_profile(db_session, seed_patient["id"])
    appt = await _seed_appointment(db_session, pat.user_id, doc.id)
    lab = await _seed_laboratory(db_session)
    test = await _seed_lab_test(db_session, lab.id)
    doc_token = await _get_token(client, seed_doctor["email"], seed_doctor["password"])

    res = await client.post(
        "/api/v1/diagnostics/orders",
        headers={"Authorization": f"Bearer {doc_token}"},
        json={
            "laboratory_id": str(lab.id),
            "patient_id": str(pat.id),
            "appointment_id": str(appt.id),
            "test_ids": [str(test.id)],
        },
    )
    assert res.status_code == 201


@pytest.mark.asyncio
async def test_11_order_with_unrelated_appointment_rejected(
    client: AsyncClient,
    seed_doctor: dict,
    seed_doctor_two: dict,
    seed_patient: dict,
    db_session: AsyncSession,
):
    """11. Referencing appointment belonging to another doctor is rejected (400 Bad Request)."""
    doc1 = await _seed_doctor_profile(db_session, seed_doctor["id"])
    doc2 = await _seed_doctor_profile(db_session, seed_doctor_two["id"])
    pat = await _seed_patient_profile(db_session, seed_patient["id"])
    appt_other_doc = await _seed_appointment(db_session, pat.user_id, doc2.id)

    lab = await _seed_laboratory(db_session)
    test = await _seed_lab_test(db_session, lab.id)
    doc1_token = await _get_token(client, seed_doctor["email"], seed_doctor["password"])

    res = await client.post(
        "/api/v1/diagnostics/orders",
        headers={"Authorization": f"Bearer {doc1_token}"},
        json={
            "laboratory_id": str(lab.id),
            "patient_id": str(pat.id),
            "appointment_id": str(appt_other_doc.id),
            "test_ids": [str(test.id)],
        },
    )
    assert res.status_code == 400


# ============================================================================
# 3. ACCESS SCOPE & IDOR TESTS (PATIENT / DOCTOR / LAB)
# ============================================================================


@pytest.mark.asyncio
async def test_12_patient_can_list_own_diagnostic_orders(
    client: AsyncClient,
    seed_doctor: dict,
    seed_patient: dict,
    db_session: AsyncSession,
):
    """12. Patient can query their own diagnostic orders."""
    await _seed_doctor_profile(db_session, seed_doctor["id"])
    pat = await _seed_patient_profile(db_session, seed_patient["id"])
    lab = await _seed_laboratory(db_session)
    test = await _seed_lab_test(db_session, lab.id)

    doc_token = await _get_token(client, seed_doctor["email"], seed_doctor["password"])
    pat_token = await _get_token(client, seed_patient["email"], seed_patient["password"])

    await client.post(
        "/api/v1/diagnostics/orders",
        headers={"Authorization": f"Bearer {doc_token}"},
        json={"laboratory_id": str(lab.id), "patient_id": str(pat.id), "test_ids": [str(test.id)]},
    )

    list_res = await client.get(
        "/api/v1/diagnostics/orders",
        headers={"Authorization": f"Bearer {pat_token}"},
    )
    assert list_res.status_code == 200
    data = list_res.json()
    assert data["total"] == 1
    assert data["items"][0]["patient_id"] == str(pat.id)


@pytest.mark.asyncio
async def test_13_idor_patient_a_cannot_access_patient_b_order(
    client: AsyncClient,
    seed_doctor: dict,
    seed_patient: dict,
    seed_patient_two: dict,
    db_session: AsyncSession,
):
    """13. IDOR: Patient A cannot access Patient B's diagnostic order (404 Not Found)."""
    await _seed_doctor_profile(db_session, seed_doctor["id"])
    pat_a = await _seed_patient_profile(db_session, seed_patient["id"])
    pat_b = await _seed_patient_profile(db_session, seed_patient_two["id"])
    lab = await _seed_laboratory(db_session)
    test = await _seed_lab_test(db_session, lab.id)

    doc_token = await _get_token(client, seed_doctor["email"], seed_doctor["password"])
    pat_b_token = await _get_token(client, seed_patient_two["email"], seed_patient_two["password"])

    create_res = await client.post(
        "/api/v1/diagnostics/orders",
        headers={"Authorization": f"Bearer {doc_token}"},
        json={"laboratory_id": str(lab.id), "patient_id": str(pat_a.id), "test_ids": [str(test.id)]},
    )
    order_a_id = create_res.json()["id"]

    # Patient B attempts to retrieve Patient A's order
    idor_res = await client.get(
        f"/api/v1/diagnostics/orders/{order_a_id}",
        headers={"Authorization": f"Bearer {pat_b_token}"},
    )
    assert idor_res.status_code == 404


@pytest.mark.asyncio
async def test_14_idor_patient_a_cannot_filter_by_patient_b_id(
    client: AsyncClient,
    seed_patient: dict,
    seed_patient_two: dict,
    db_session: AsyncSession,
):
    """14. IDOR: Patient supplying another patient's ID in filter is blocked (403 Forbidden)."""
    await _seed_patient_profile(db_session, seed_patient["id"])
    pat_b = await _seed_patient_profile(db_session, seed_patient_two["id"])
    pat_a_token = await _get_token(client, seed_patient["email"], seed_patient["password"])

    res = await client.get(
        f"/api/v1/diagnostics/orders?patient_id={pat_b.id}",
        headers={"Authorization": f"Bearer {pat_a_token}"},
    )
    assert res.status_code == 403


@pytest.mark.asyncio
async def test_15_doctor_can_list_own_authored_orders(
    client: AsyncClient,
    seed_doctor: dict,
    seed_patient: dict,
    db_session: AsyncSession,
):
    """15. Doctor can retrieve orders they authored."""
    doc = await _seed_doctor_profile(db_session, seed_doctor["id"])
    pat = await _seed_patient_profile(db_session, seed_patient["id"])
    lab = await _seed_laboratory(db_session)
    test = await _seed_lab_test(db_session, lab.id)
    doc_token = await _get_token(client, seed_doctor["email"], seed_doctor["password"])

    await client.post(
        "/api/v1/diagnostics/orders",
        headers={"Authorization": f"Bearer {doc_token}"},
        json={"laboratory_id": str(lab.id), "patient_id": str(pat.id), "test_ids": [str(test.id)]},
    )

    doc_orders_res = await client.get(
        "/api/v1/diagnostics/orders/doctor",
        headers={"Authorization": f"Bearer {doc_token}"},
    )
    assert doc_orders_res.status_code == 200
    assert doc_orders_res.json()["total"] == 1
    assert doc_orders_res.json()["items"][0]["doctor_id"] == str(doc.id)


@pytest.mark.asyncio
async def test_16_idor_doctor_a_cannot_access_doctor_b_order(
    client: AsyncClient,
    seed_doctor: dict,
    seed_doctor_two: dict,
    seed_patient: dict,
    db_session: AsyncSession,
):
    """16. IDOR: Doctor A cannot inspect Doctor B's unrelated diagnostic order (404 Not Found)."""
    await _seed_doctor_profile(db_session, seed_doctor["id"])
    await _seed_doctor_profile(db_session, seed_doctor_two["id"])
    pat = await _seed_patient_profile(db_session, seed_patient["id"])
    lab = await _seed_laboratory(db_session)
    test = await _seed_lab_test(db_session, lab.id)

    doc1_token = await _get_token(client, seed_doctor["email"], seed_doctor["password"])
    doc2_token = await _get_token(client, seed_doctor_two["email"], seed_doctor_two["password"])

    create_res = await client.post(
        "/api/v1/diagnostics/orders",
        headers={"Authorization": f"Bearer {doc1_token}"},
        json={"laboratory_id": str(lab.id), "patient_id": str(pat.id), "test_ids": [str(test.id)]},
    )
    order_id = create_res.json()["id"]

    # Doctor 2 attempts access
    idor_res = await client.get(
        f"/api/v1/diagnostics/orders/{order_id}",
        headers={"Authorization": f"Bearer {doc2_token}"},
    )
    assert idor_res.status_code == 404


@pytest.mark.asyncio
async def test_17_lab_admin_can_access_assigned_orders(
    client: AsyncClient,
    seed_doctor: dict,
    seed_patient: dict,
    seed_lab_admin: dict,
    db_session: AsyncSession,
):
    """17. Laboratory staff can query orders assigned to their facility."""
    await _seed_doctor_profile(db_session, seed_doctor["id"])
    pat = await _seed_patient_profile(db_session, seed_patient["id"])
    lab = await _seed_laboratory(db_session, email=seed_lab_admin["email"])
    test = await _seed_lab_test(db_session, lab.id)

    doc_token = await _get_token(client, seed_doctor["email"], seed_doctor["password"])
    lab_token = await _get_token(client, seed_lab_admin["email"], seed_lab_admin["password"])

    await client.post(
        "/api/v1/diagnostics/orders",
        headers={"Authorization": f"Bearer {doc_token}"},
        json={"laboratory_id": str(lab.id), "patient_id": str(pat.id), "test_ids": [str(test.id)]},
    )

    lab_res = await client.get(
        "/api/v1/diagnostics/lab/orders",
        headers={"Authorization": f"Bearer {lab_token}"},
    )
    assert lab_res.status_code == 200
    assert lab_res.json()["total"] == 1


@pytest.mark.asyncio
async def test_18_idor_lab_a_cannot_access_lab_b_order(
    client: AsyncClient,
    seed_doctor: dict,
    seed_patient: dict,
    seed_lab_admin: dict,
    seed_lab_admin_two: dict,
    db_session: AsyncSession,
):
    """18. IDOR: Laboratory A cannot inspect or retrieve Laboratory B's order (404 Not Found)."""
    await _seed_doctor_profile(db_session, seed_doctor["id"])
    pat = await _seed_patient_profile(db_session, seed_patient["id"])
    lab1 = await _seed_laboratory(db_session, "Lab Alpha", email=seed_lab_admin["email"])
    await _seed_laboratory(db_session, "Lab Beta", email=seed_lab_admin_two["email"])
    test = await _seed_lab_test(db_session, lab1.id)

    doc_token = await _get_token(client, seed_doctor["email"], seed_doctor["password"])
    lab2_token = await _get_token(client, seed_lab_admin_two["email"], seed_lab_admin_two["password"])

    create_res = await client.post(
        "/api/v1/diagnostics/orders",
        headers={"Authorization": f"Bearer {doc_token}"},
        json={"laboratory_id": str(lab1.id), "patient_id": str(pat.id), "test_ids": [str(test.id)]},
    )
    order_id = create_res.json()["id"]

    # Lab 2 staff attempts access to Lab 1 order
    idor_res = await client.get(
        f"/api/v1/diagnostics/orders/{order_id}",
        headers={"Authorization": f"Bearer {lab2_token}"},
    )
    assert idor_res.status_code == 404


# ============================================================================
# 4. SPECIMEN INTAKE & STATE TRANSITION TESTS
# ============================================================================


@pytest.mark.asyncio
async def test_19_lab_can_record_specimen_collection(
    client: AsyncClient,
    seed_doctor: dict,
    seed_patient: dict,
    seed_lab_admin: dict,
    db_session: AsyncSession,
):
    """19. Laboratory records specimen intake and order transitions to IN_PROGRESS."""
    await _seed_doctor_profile(db_session, seed_doctor["id"])
    pat = await _seed_patient_profile(db_session, seed_patient["id"])
    lab = await _seed_laboratory(db_session, email=seed_lab_admin["email"])
    test = await _seed_lab_test(db_session, lab.id)

    doc_token = await _get_token(client, seed_doctor["email"], seed_doctor["password"])
    lab_token = await _get_token(client, seed_lab_admin["email"], seed_lab_admin["password"])

    create_res = await client.post(
        "/api/v1/diagnostics/orders",
        headers={"Authorization": f"Bearer {doc_token}"},
        json={"laboratory_id": str(lab.id), "patient_id": str(pat.id), "test_ids": [str(test.id)]},
    )
    order_id = create_res.json()["id"]

    spec_res = await client.post(
        f"/api/v1/diagnostics/orders/{order_id}/specimen",
        headers={"Authorization": f"Bearer {lab_token}"},
        json={"specimen_type": "Venous Whole Blood", "collection_notes": "EDTA lavender tube"},
    )
    assert spec_res.status_code == 200
    spec_data = spec_res.json()
    assert spec_data["specimen_type"] == "Venous Whole Blood"
    assert spec_data["status"] == "in_progress"


@pytest.mark.asyncio
async def test_20_patient_cannot_record_specimen_collection(
    client: AsyncClient,
    seed_doctor: dict,
    seed_patient: dict,
    db_session: AsyncSession,
):
    """20. Patient role is denied recording specimen collection (403 Forbidden)."""
    await _seed_doctor_profile(db_session, seed_doctor["id"])
    pat = await _seed_patient_profile(db_session, seed_patient["id"])
    lab = await _seed_laboratory(db_session)
    test = await _seed_lab_test(db_session, lab.id)

    doc_token = await _get_token(client, seed_doctor["email"], seed_doctor["password"])
    pat_token = await _get_token(client, seed_patient["email"], seed_patient["password"])

    create_res = await client.post(
        "/api/v1/diagnostics/orders",
        headers={"Authorization": f"Bearer {doc_token}"},
        json={"laboratory_id": str(lab.id), "patient_id": str(pat.id), "test_ids": [str(test.id)]},
    )
    order_id = create_res.json()["id"]

    res = await client.post(
        f"/api/v1/diagnostics/orders/{order_id}/specimen",
        headers={"Authorization": f"Bearer {pat_token}"},
        json={"specimen_type": "Blood"},
    )
    assert res.status_code == 403


@pytest.mark.asyncio
async def test_21_invalid_status_transition_rejected(
    client: AsyncClient,
    seed_doctor: dict,
    seed_patient: dict,
    seed_lab_admin: dict,
    db_session: AsyncSession,
):
    """21. Backward transition from in_progress back to ordered is rejected (400 Bad Request)."""
    await _seed_doctor_profile(db_session, seed_doctor["id"])
    pat = await _seed_patient_profile(db_session, seed_patient["id"])
    lab = await _seed_laboratory(db_session, email=seed_lab_admin["email"])
    test = await _seed_lab_test(db_session, lab.id)

    doc_token = await _get_token(client, seed_doctor["email"], seed_doctor["password"])
    lab_token = await _get_token(client, seed_lab_admin["email"], seed_lab_admin["password"])

    create_res = await client.post(
        "/api/v1/diagnostics/orders",
        headers={"Authorization": f"Bearer {doc_token}"},
        json={"laboratory_id": str(lab.id), "patient_id": str(pat.id), "test_ids": [str(test.id)]},
    )
    order_id = create_res.json()["id"]

    # Advance to in_progress
    await client.patch(
        f"/api/v1/diagnostics/orders/{order_id}/status",
        headers={"Authorization": f"Bearer {lab_token}"},
        json={"status": "in_progress"},
    )

    # Attempt illegal transition back to ordered
    bad_res = await client.patch(
        f"/api/v1/diagnostics/orders/{order_id}/status",
        headers={"Authorization": f"Bearer {lab_token}"},
        json={"status": "ordered"},
    )
    assert bad_res.status_code == 400


# ============================================================================
# 5. TEST FINDINGS ENTRY, VERIFICATION & EHR PUBLICATION
# ============================================================================


@pytest.mark.asyncio
async def test_22_lab_can_submit_test_findings(
    client: AsyncClient,
    seed_doctor: dict,
    seed_patient: dict,
    seed_lab_admin: dict,
    db_session: AsyncSession,
):
    """22. Laboratory enters diagnostic test results with units and reference ranges."""
    await _seed_doctor_profile(db_session, seed_doctor["id"])
    pat = await _seed_patient_profile(db_session, seed_patient["id"])
    lab = await _seed_laboratory(db_session, email=seed_lab_admin["email"])
    test = await _seed_lab_test(db_session, lab.id, "Serum Glucose", "GLU-01")

    doc_token = await _get_token(client, seed_doctor["email"], seed_doctor["password"])
    lab_token = await _get_token(client, seed_lab_admin["email"], seed_lab_admin["password"])

    create_res = await client.post(
        "/api/v1/diagnostics/orders",
        headers={"Authorization": f"Bearer {doc_token}"},
        json={"laboratory_id": str(lab.id), "patient_id": str(pat.id), "test_ids": [str(test.id)]},
    )
    order_data = create_res.json()
    order_id = order_data["id"]
    result_id = order_data["results"][0]["id"]

    # Enter results
    put_res = await client.put(
        f"/api/v1/diagnostics/orders/{order_id}/results",
        headers={"Authorization": f"Bearer {lab_token}"},
        json={
            "results": [
                {
                    "result_id": result_id,
                    "result_value": "95",
                    "unit": "mg/dL",
                    "reference_range": "70 - 99 mg/dL",
                    "status": "completed",
                }
            ]
        },
    )
    assert put_res.status_code == 200
    res_data = put_res.json()["results"][0]
    assert res_data["result_value"] == "95"
    assert res_data["unit"] == "mg/dL"


@pytest.mark.asyncio
async def test_23_cannot_complete_order_without_recorded_results(
    client: AsyncClient,
    seed_doctor: dict,
    seed_patient: dict,
    seed_lab_admin: dict,
    db_session: AsyncSession,
):
    """23. Order completion is rejected if results are unrecorded (400 Bad Request)."""
    await _seed_doctor_profile(db_session, seed_doctor["id"])
    pat = await _seed_patient_profile(db_session, seed_patient["id"])
    lab = await _seed_laboratory(db_session, email=seed_lab_admin["email"])
    test = await _seed_lab_test(db_session, lab.id)

    doc_token = await _get_token(client, seed_doctor["email"], seed_doctor["password"])
    lab_token = await _get_token(client, seed_lab_admin["email"], seed_lab_admin["password"])

    create_res = await client.post(
        "/api/v1/diagnostics/orders",
        headers={"Authorization": f"Bearer {doc_token}"},
        json={"laboratory_id": str(lab.id), "patient_id": str(pat.id), "test_ids": [str(test.id)]},
    )
    order_id = create_res.json()["id"]

    # Attempt to jump straight to completed without entering values
    await client.patch(
        f"/api/v1/diagnostics/orders/{order_id}/status",
        headers={"Authorization": f"Bearer {lab_token}"},
        json={"status": "in_progress"},
    )
    comp_res = await client.patch(
        f"/api/v1/diagnostics/orders/{order_id}/status",
        headers={"Authorization": f"Bearer {lab_token}"},
        json={"status": "completed"},
    )
    assert comp_res.status_code == 400
    assert "unrecorded" in comp_res.json()["detail"].lower()


@pytest.mark.asyncio
async def test_24_full_verification_and_ehr_publication_lifecycle(
    client: AsyncClient,
    seed_doctor: dict,
    seed_patient: dict,
    seed_lab_admin: dict,
    db_session: AsyncSession,
):
    """24. Complete workflow: order -> specimen -> enter findings -> publish -> EHR record created."""
    await _seed_doctor_profile(db_session, seed_doctor["id"])
    pat = await _seed_patient_profile(db_session, seed_patient["id"])
    lab = await _seed_laboratory(db_session, email=seed_lab_admin["email"])
    test = await _seed_lab_test(db_session, lab.id, "Hemoglobin A1c", "HBA1C")

    doc_token = await _get_token(client, seed_doctor["email"], seed_doctor["password"])
    lab_token = await _get_token(client, seed_lab_admin["email"], seed_lab_admin["password"])
    pat_token = await _get_token(client, seed_patient["email"], seed_patient["password"])

    # 1. Place order
    order_res = await client.post(
        "/api/v1/diagnostics/orders",
        headers={"Authorization": f"Bearer {doc_token}"},
        json={"laboratory_id": str(lab.id), "patient_id": str(pat.id), "test_ids": [str(test.id)]},
    )
    order_id = order_res.json()["id"]
    result_id = order_res.json()["results"][0]["id"]

    # 2. Record specimen
    await client.post(
        f"/api/v1/diagnostics/orders/{order_id}/specimen",
        headers={"Authorization": f"Bearer {lab_token}"},
        json={"specimen_type": "Whole Blood"},
    )

    # 3. Enter results
    await client.put(
        f"/api/v1/diagnostics/orders/{order_id}/results",
        headers={"Authorization": f"Bearer {lab_token}"},
        json={
            "results": [
                {
                    "result_id": result_id,
                    "result_value": "5.6",
                    "unit": "%",
                    "reference_range": "< 5.7 %",
                    "status": "completed",
                }
            ]
        },
    )

    # 4. Verify & Publish
    pub_res = await client.post(
        f"/api/v1/diagnostics/orders/{order_id}/publish",
        headers={"Authorization": f"Bearer {lab_token}"},
    )
    assert pub_res.status_code == 200
    assert pub_res.json()["status"] == "completed"
    assert pub_res.json()["results"][0]["status"] == "verified"

    # 5. Patient can inspect verified report
    rep_res = await client.get(
        "/api/v1/diagnostics/reports",
        headers={"Authorization": f"Bearer {pat_token}"},
    )
    assert rep_res.status_code == 200
    reports = rep_res.json()
    assert len(reports) >= 1
    assert "Hemoglobin A1c" in reports[0]["report_text"]


@pytest.mark.asyncio
async def test_25_terminal_completed_order_cannot_be_modified(
    client: AsyncClient,
    seed_doctor: dict,
    seed_patient: dict,
    seed_lab_admin: dict,
    db_session: AsyncSession,
):
    """25. Completed diagnostic orders cannot be altered or set back to pending/in_progress."""
    await _seed_doctor_profile(db_session, seed_doctor["id"])
    pat = await _seed_patient_profile(db_session, seed_patient["id"])
    lab = await _seed_laboratory(db_session, email=seed_lab_admin["email"])
    test = await _seed_lab_test(db_session, lab.id)

    doc_token = await _get_token(client, seed_doctor["email"], seed_doctor["password"])
    lab_token = await _get_token(client, seed_lab_admin["email"], seed_lab_admin["password"])

    order_res = await client.post(
        "/api/v1/diagnostics/orders",
        headers={"Authorization": f"Bearer {doc_token}"},
        json={"laboratory_id": str(lab.id), "patient_id": str(pat.id), "test_ids": [str(test.id)]},
    )
    order_id = order_res.json()["id"]
    result_id = order_res.json()["results"][0]["id"]

    await client.put(
        f"/api/v1/diagnostics/orders/{order_id}/results",
        headers={"Authorization": f"Bearer {lab_token}"},
        json={"results": [{"result_id": result_id, "result_value": "Normal", "status": "completed"}]},
    )
    await client.post(
        f"/api/v1/diagnostics/orders/{order_id}/publish",
        headers={"Authorization": f"Bearer {lab_token}"},
    )

    # Attempt to modify status
    mod_res = await client.patch(
        f"/api/v1/diagnostics/orders/{order_id}/status",
        headers={"Authorization": f"Bearer {lab_token}"},
        json={"status": "cancelled"},
    )
    assert mod_res.status_code == 400

    # Attempt to overwrite results
    res_mod = await client.put(
        f"/api/v1/diagnostics/orders/{order_id}/results",
        headers={"Authorization": f"Bearer {lab_token}"},
        json={"results": [{"result_id": result_id, "result_value": "Tampered"}]},
    )
    assert res_mod.status_code == 400


# ============================================================================
# 6. SECURITY, MASS-ASSIGNMENT & PHI AUDIT TESTS
# ============================================================================


@pytest.mark.asyncio
async def test_26_mass_assignment_protection(
    client: AsyncClient,
    seed_doctor: dict,
    seed_patient: dict,
    db_session: AsyncSession,
):
    """26. Client cannot inject status, doctor_id, or server-controlled fields in order payload."""
    await _seed_doctor_profile(db_session, seed_doctor["id"])
    pat = await _seed_patient_profile(db_session, seed_patient["id"])
    lab = await _seed_laboratory(db_session)
    test = await _seed_lab_test(db_session, lab.id)
    doc_token = await _get_token(client, seed_doctor["email"], seed_doctor["password"])

    res = await client.post(
        "/api/v1/diagnostics/orders",
        headers={"Authorization": f"Bearer {doc_token}"},
        json={
            "laboratory_id": str(lab.id),
            "patient_id": str(pat.id),
            "test_ids": [str(test.id)],
            "status": "completed",            # Injected
            "doctor_id": str(uuid.uuid4()),    # Injected
            "created_at": "2026-01-01T00:00:00",  # Injected
        },
    )
    assert res.status_code == 422


@pytest.mark.asyncio
async def test_27_responses_do_not_expose_secrets_or_hashes(
    client: AsyncClient,
    seed_doctor: dict,
    seed_patient: dict,
    db_session: AsyncSession,
):
    """27. Diagnostic responses never contain password hashes or security credentials."""
    await _seed_doctor_profile(db_session, seed_doctor["id"])
    pat = await _seed_patient_profile(db_session, seed_patient["id"])
    lab = await _seed_laboratory(db_session)
    test = await _seed_lab_test(db_session, lab.id)
    doc_token = await _get_token(client, seed_doctor["email"], seed_doctor["password"])

    res = await client.post(
        "/api/v1/diagnostics/orders",
        headers={"Authorization": f"Bearer {doc_token}"},
        json={"laboratory_id": str(lab.id), "patient_id": str(pat.id), "test_ids": [str(test.id)]},
    )
    assert res.status_code == 201
    text = res.text.lower()
    assert "password" not in text
    assert "argon2" not in text
    assert "hashed_password" not in text


@pytest.mark.asyncio
async def test_28_jwt_remains_free_of_phi(
    client: AsyncClient,
    seed_doctor: dict,
):
    """28. Authentication JWT tokens contain zero clinical or diagnostic data."""
    token = await _get_token(client, seed_doctor["email"], seed_doctor["password"])
    payload = decode_token(token)

    allowed_keys = {"sub", "type", "jti", "iat", "exp"}
    assert set(payload.keys()) == allowed_keys
    for forbidden in ["diagnostic", "lab", "order", "result", "specimen", "phi"]:
        assert forbidden not in payload
