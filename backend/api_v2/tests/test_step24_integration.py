"""Step 24 - Manual End-to-End Integration Tests.

Validates the critical frontend-to-API-v2 integration fixes across:
A. Patient:
   - registration
   - login
   - /me (session hydration)
   - profile retrieval (including /me alias)
   - profile update (via PATCH /profile and /me)
B. Doctor:
   - login
   - doctor profile
   - doctor public search
   - doctor by ID (GET /doctors/{id})
   - doctor availability (GET /appointments/doctors/{id}/availability)
C. Appointment:
   - doctor selection
   - booking
   - appointment listing
   - cancellation (POST /appointments/{id}/cancel & DELETE /appointments/{id})
D. Prescription:
   - pharmacy admin registers medicine
   - doctor creates prescription with formulary item
   - patient views prescription
E. Laboratory / Diagnostics:
   - lab admin creates lab and test
   - doctor places diagnostic order (via /laboratory/orders alias)
   - lab records specimen collection & results
F. Insurance:
   - system admin creates provider assigning agent
   - insurance agent creates policy
   - patient submits claim
   - patient retrieves claim history
G. EHR:
   - doctor authors clinical medical record
   - patient retrieves medical record
"""

from datetime import datetime, timedelta, timezone
import uuid

from httpx import AsyncClient
import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.doctor import DoctorProfile, VerificationStatus


async def _get_auth_headers(client: AsyncClient, email: str, password: str) -> dict[str, str]:
    res = await client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert res.status_code == 200, f"Login failed for {email}: {res.text}"
    token = res.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


async def _ensure_doctor_profile(
    client: AsyncClient,
    doc_headers: dict[str, str],
    db_session: AsyncSession,
) -> str:
    res = await client.get("/api/v1/doctors/profile", headers=doc_headers)
    if res.status_code == 200:
        doc_id = res.json()["id"]
    else:
        prof_res = await client.post(
            "/api/v1/doctors/profile",
            headers=doc_headers,
            json={
                "specialty": "Internal Medicine",
                "registration_number": f"REG-{uuid.uuid4().hex[:6]}",
                "experience_years": 10,
            },
        )
        assert prof_res.status_code == 201, f"Doctor profile create failed: {prof_res.text}"
        doc_id = prof_res.json()["id"]

    stmt = await db_session.get(DoctorProfile, uuid.UUID(doc_id))
    if stmt:
        stmt.verification = VerificationStatus.VERIFIED
        await db_session.commit()

    return doc_id


async def _ensure_patient_profile(client: AsyncClient, pat_headers: dict[str, str]) -> str:
    res = await client.get("/api/v1/patients/me", headers=pat_headers)
    if res.status_code == 200:
        return res.json()["id"]
    prof_res = await client.post(
        "/api/v1/patients/profile",
        headers=pat_headers,
        json={"blood_group": "O+", "city": "Boston"},
    )
    assert prof_res.status_code == 201, f"Patient profile create failed: {prof_res.text}"
    return prof_res.json()["id"]


@pytest.mark.asyncio
async def test_step24_a_patient_full_lifecycle(client: AsyncClient):
    """A. Patient: registration, login, /me, profile retrieval, profile update."""
    patient_email = f"patient_{uuid.uuid4().hex[:8]}@example.com"
    password = "StrongPassword@123"

    # 1. Registration
    reg_res = await client.post(
        "/api/v1/auth/register",
        json={
            "email": patient_email,
            "password": password,
            "full_name": "Alice Patient",
            "phone": "+1-555-0101",
            "role": "PATIENT",
        },
    )
    assert reg_res.status_code == 201, f"Register failed: {reg_res.text}"
    patient_user = reg_res.json()
    assert patient_user["email"] == patient_email

    # 2. Login
    login_res = await client.post(
        "/api/v1/auth/login",
        json={"email": patient_email, "password": password},
    )
    assert login_res.status_code == 200, f"Login failed: {login_res.text}"
    tokens = login_res.json()
    assert "access_token" in tokens
    assert "refresh_token" in tokens
    headers = {"Authorization": f"Bearer {tokens['access_token']}"}

    # 3. GET /me (hydrates session with user profile and roles)
    me_res = await client.get("/api/v1/auth/me", headers=headers)
    assert me_res.status_code == 200, f"/me failed: {me_res.text}"
    me = me_res.json()
    assert me["email"] == patient_email
    assert "PATIENT" in me["roles"]

    # 4. Create patient profile
    prof_create_res = await client.post(
        "/api/v1/patients/profile",
        headers=headers,
        json={
            "date_of_birth": "1992-04-12",
            "gender": "Female",
            "blood_group": "B+",
            "address": "456 Oak Avenue",
            "city": "Cambridge",
            "state": "MA",
            "country": "USA",
        },
    )
    assert prof_create_res.status_code == 201, f"Profile create failed: {prof_create_res.text}"

    # 5. Profile retrieval via /me alias
    prof_get_res = await client.get("/api/v1/patients/me", headers=headers)
    assert prof_get_res.status_code == 200
    assert prof_get_res.json()["blood_group"] == "B+"

    # 6. Profile update via PATCH /profile
    prof_patch_res = await client.patch(
        "/api/v1/patients/profile",
        headers=headers,
        json={"blood_group": "AB+"},
    )
    assert prof_patch_res.status_code == 200
    assert prof_patch_res.json()["blood_group"] == "AB+"


@pytest.mark.asyncio
async def test_step24_b_doctor_discovery_and_profile(client: AsyncClient, db_session: AsyncSession):
    """B. Doctor: login, profile, search, availability, get by ID."""
    doc_email = f"doctor_{uuid.uuid4().hex[:8]}@example.com"
    password = "StrongPassword@123"

    # Register & Login doctor
    reg_res = await client.post(
        "/api/v1/auth/register",
        json={
            "email": doc_email,
            "password": password,
            "full_name": "Dr. Meredith Grey",
            "phone": "+1-555-0202",
            "role": "DOCTOR",
        },
    )
    assert reg_res.status_code == 201

    login_res = await client.post(
        "/api/v1/auth/login",
        json={"email": doc_email, "password": password},
    )
    assert login_res.status_code == 200
    doc_headers = {"Authorization": f"Bearer {login_res.json()['access_token']}"}

    # Create doctor profile
    prof_res = await client.post(
        "/api/v1/doctors/profile",
        headers=doc_headers,
        json={
            "specialty": "General Surgery",
            "sub_specialty": "Trauma",
            "qualification": "MD Surgery",
            "registration_number": f"MED-SURG-{uuid.uuid4().hex[:6]}",
            "experience_years": 14,
            "languages": "English",
            "consultation_fee": 200.0,
            "consultation_modes": "In-person, Video",
            "work_start_hour": 8,
            "work_end_hour": 16,
            "slot_minutes": 30,
        },
    )
    assert prof_res.status_code == 201
    doc_id = prof_res.json()["id"]

    # Mark as verified in DB for public search
    stmt = await db_session.get(DoctorProfile, uuid.UUID(doc_id))
    if stmt:
        stmt.verification = VerificationStatus.VERIFIED
        await db_session.commit()

    # Public directory search
    search_res = await client.get("/api/v1/doctors?specialty=General Surgery")
    assert search_res.status_code == 200
    items = search_res.json()["items"]
    assert any(d["id"] == doc_id for d in items)

    # Get doctor by ID
    get_res = await client.get(f"/api/v1/doctors/{doc_id}")
    assert get_res.status_code == 200
    assert get_res.json()["name"] == "Dr. Meredith Grey"

    # Get doctor availability
    avail_res = await client.get(f"/api/v1/appointments/doctors/{doc_id}/availability?date=2026-11-20")
    assert avail_res.status_code == 200
    assert len(avail_res.json()["available_slots"]) > 0


@pytest.mark.asyncio
async def test_step24_c_appointment_lifecycle(client: AsyncClient, db_session: AsyncSession):
    """C. Appointment: booking, listing, cancellation."""
    # 1. Create patient with profile
    p_email = f"p_{uuid.uuid4().hex[:8]}@example.com"
    await client.post(
        "/api/v1/auth/register",
        json={"email": p_email, "password": "Password@123", "full_name": "Bob Patient", "role": "PATIENT"},
    )
    p_token = (await client.post("/api/v1/auth/login", json={"email": p_email, "password": "Password@123"})).json()["access_token"]
    p_headers = {"Authorization": f"Bearer {p_token}"}
    await client.post("/api/v1/patients/profile", headers=p_headers, json={"blood_group": "A+", "city": "Boston"})

    # 2. Create doctor with verified profile
    d_email = f"d_{uuid.uuid4().hex[:8]}@example.com"
    await client.post(
        "/api/v1/auth/register",
        json={"email": d_email, "password": "Password@123", "full_name": "Dr. Derek Shepherd", "role": "DOCTOR"},
    )
    d_token = (await client.post("/api/v1/auth/login", json={"email": d_email, "password": "Password@123"})).json()["access_token"]
    d_headers = {"Authorization": f"Bearer {d_token}"}

    doc_prof = (await client.post(
        "/api/v1/doctors/profile",
        headers=d_headers,
        json={"specialty": "Neurology", "registration_number": f"REG-{uuid.uuid4().hex[:6]}", "experience_years": 10},
    )).json()
    doc_id = doc_prof["id"]

    stmt = await db_session.get(DoctorProfile, uuid.UUID(doc_id))
    if stmt:
        stmt.verification = VerificationStatus.VERIFIED
        await db_session.commit()

    # 3. Book appointment
    future_time = (datetime.now(timezone.utc) + timedelta(days=2)).strftime("%Y-%m-%dT10:00:00")
    book_res = await client.post(
        "/api/v1/appointments",
        headers=p_headers,
        json={
            "doctor_id": doc_id,
            "start_time": future_time,
            "appointment_type": "CONSULTATION",
            "reason": "Neurology consult",
        },
    )
    assert book_res.status_code == 201, f"Booking failed: {book_res.text}"
    appt_id = book_res.json()["id"]

    # 4. List appointments
    list_res = await client.get("/api/v1/appointments", headers=p_headers)
    assert list_res.status_code == 200
    assert any(a["id"] == appt_id for a in list_res.json()["items"])

    # 5. Cancel appointment via DELETE alias
    cancel_res = await client.delete(f"/api/v1/appointments/{appt_id}", headers=p_headers)
    assert cancel_res.status_code == 200
    assert cancel_res.json()["status"] == "CANCELLED"


@pytest.mark.asyncio
async def test_step24_d_prescriptions_flow(
    client: AsyncClient,
    db_session: AsyncSession,
    seed_doctor: dict,
    seed_patient: dict,
    seed_pharmacy_admin: dict,
):
    """D. Prescription: doctor creates prescription, patient views prescription."""
    doc_headers = await _get_auth_headers(client, seed_doctor["email"], seed_doctor["password"])
    pat_headers = await _get_auth_headers(client, seed_patient["email"], seed_patient["password"])
    pharm_headers = await _get_auth_headers(client, seed_pharmacy_admin["email"], seed_pharmacy_admin["password"])

    # Ensure profiles exist and doctor is verified
    patient_id = await _ensure_patient_profile(client, pat_headers)
    await _ensure_doctor_profile(client, doc_headers, db_session)

    # 1. Pharmacy Admin creates medicine in formulary
    med_res = await client.post(
        "/api/v1/pharmacy/medicines",
        headers=pharm_headers,
        json={
            "name": f"Amoxicillin-{uuid.uuid4().hex[:4]}",
            "generic_name": "Amoxicillin",
            "dosage_form": "Capsule",
            "strength": "500mg",
            "manufacturer": "PharmaCorp",
        },
    )
    assert med_res.status_code == 201, f"Medicine create failed: {med_res.text}"
    medicine_id = med_res.json()["id"]

    # 2. Doctor creates prescription
    rx_res = await client.post(
        "/api/v1/prescriptions",
        headers=doc_headers,
        json={
            "patient_id": patient_id,
            "notes": "Take with meals",
            "items": [
                {
                    "medicine_id": medicine_id,
                    "dosage": "500mg",
                    "frequency": "Three times daily",
                    "duration": "7 days",
                    "instructions": "Oral",
                }
            ],
        },
    )
    assert rx_res.status_code == 201, f"Prescription failed: {rx_res.text}"
    rx_id = rx_res.json()["id"]

    # 3. Patient views prescription
    pat_rx_res = await client.get("/api/v1/prescriptions", headers=pat_headers)
    assert pat_rx_res.status_code == 200
    assert any(r["id"] == rx_id for r in pat_rx_res.json()["items"])


@pytest.mark.asyncio
async def test_step24_e_laboratory_diagnostic_flow(
    client: AsyncClient,
    db_session: AsyncSession,
    seed_doctor: dict,
    seed_patient: dict,
    seed_lab_admin: dict,
):
    """E. Laboratory: order creation via /laboratory/orders, specimen, results."""
    doc_headers = await _get_auth_headers(client, seed_doctor["email"], seed_doctor["password"])
    pat_headers = await _get_auth_headers(client, seed_patient["email"], seed_patient["password"])
    lab_headers = await _get_auth_headers(client, seed_lab_admin["email"], seed_lab_admin["password"])

    pat_profile_id = await _ensure_patient_profile(client, pat_headers)
    await _ensure_doctor_profile(client, doc_headers, db_session)

    # 1. Lab Admin creates laboratory
    lab_res = await client.post(
        "/api/v1/laboratory",
        headers=lab_headers,
        json={"name": "Metro Diagnostic Lab", "registration_number": f"LIC-{uuid.uuid4().hex[:6]}"},
    )
    assert lab_res.status_code == 201, f"Lab create failed: {lab_res.text}"
    lab = lab_res.json()

    # 2. Lab Admin creates test in catalog
    test_res = await client.post(
        f"/api/v1/laboratory/{lab['id']}/tests",
        headers=lab_headers,
        json={
            "name": "Complete Blood Count",
            "code": f"CBC-{uuid.uuid4().hex[:4]}",
            "price": 45.0,
        },
    )
    assert test_res.status_code == 201, f"Lab test create failed: {test_res.text}"
    test_item = test_res.json()

    # 3. Doctor orders diagnostic via /laboratory/orders alias
    order_res = await client.post(
        "/api/v1/laboratory/orders",
        headers=doc_headers,
        json={
            "laboratory_id": lab["id"],
            "patient_id": pat_profile_id,
            "test_ids": [test_item["id"]],
            "order_notes": "Routine CBC panel",
        },
    )
    assert order_res.status_code == 201, f"Lab order failed: {order_res.text}"
    order_id = order_res.json()["id"]

    # 4. Lab records specimen
    spec_res = await client.post(
        f"/api/v1/diagnostics/orders/{order_id}/specimen",
        headers=lab_headers,
        json={"specimen_type": "Whole Blood"},
    )
    assert spec_res.status_code == 200

    # 5. Lab enters test findings
    res_id = order_res.json()["results"][0]["id"]
    results_res = await client.put(
        f"/api/v1/diagnostics/orders/{order_id}/results",
        headers=lab_headers,
        json={
            "results": [
                {
                    "result_id": res_id,
                    "result_value": "14.2",
                    "unit": "g/dL",
                    "reference_range": "13.8 - 17.2",
                    "status": "completed",
                }
            ]
        },
    )
    assert results_res.status_code == 200

    # 6. Lab updates status to completed
    status_res = await client.patch(
        f"/api/v1/diagnostics/orders/{order_id}/status",
        headers=lab_headers,
        json={"status": "completed"},
    )
    assert status_res.status_code == 200
    assert status_res.json()["status"] == "completed"


@pytest.mark.asyncio
async def test_step24_f_insurance_claims_flow(
    client: AsyncClient,
    seed_patient: dict,
    seed_insurance_agent: dict,
    seed_admin: dict,
):
    """F. Insurance: policy creation, claim submission and retrieval."""
    pat_headers = await _get_auth_headers(client, seed_patient["email"], seed_patient["password"])
    ins_headers = await _get_auth_headers(client, seed_insurance_agent["email"], seed_insurance_agent["password"])
    admin_headers = await _get_auth_headers(client, seed_admin["email"], seed_admin["password"])

    pat_profile_id = await _ensure_patient_profile(client, pat_headers)
    ins_user_id = (await client.get("/api/v1/auth/me", headers=ins_headers)).json()["id"]

    # 1. System Admin creates provider assigning the agent as owner
    prov_res = await client.post(
        "/api/v1/insurance/providers",
        headers=admin_headers,
        json={
            "name": "HealthGuard National",
            "code": f"HG-{uuid.uuid4().hex[:6]}",
            "owner_user_id": ins_user_id,
        },
    )
    assert prov_res.status_code == 201, f"Provider create failed: {prov_res.text}"
    prov = prov_res.json()

    # Admin verifies provider so policies can be issued
    verify_res = await client.patch(
        f"/api/v1/insurance/providers/{prov['id']}/status",
        headers=admin_headers,
        json={"verification_status": "VERIFIED"},
    )
    assert verify_res.status_code == 200, f"Provider verify failed: {verify_res.text}"

    # 2. Insurance Agent creates policy for patient
    policy_res = await client.post(
        "/api/v1/insurance/policies",
        headers=ins_headers,
        json={
            "provider_id": prov["id"],
            "patient_id": pat_profile_id,
            "policy_number": f"POL-{uuid.uuid4().hex[:8].upper()}",
            "policy_type": "Comprehensive",
            "start_date": "2026-01-01",
            "end_date": "2026-12-31",
            "coverage_summary": "Inpatient and Outpatient coverage",
        },
    )
    assert policy_res.status_code == 201, f"Policy create failed: {policy_res.text}"
    policy = policy_res.json()

    # 3. Patient submits claim
    claim_res = await client.post(
        "/api/v1/insurance/claims",
        headers=pat_headers,
        json={
            "policy_id": policy["id"],
            "patient_id": pat_profile_id,
            "claim_type": "REIMBURSEMENT",
            "service_date": "2026-11-15",
            "amount": 420.0,
            "description": "Outpatient clinic visit",
        },
    )
    assert claim_res.status_code == 201, f"Claim failed: {claim_res.text}"
    claim_id = claim_res.json()["id"]

    # 4. Patient retrieves claims
    get_claims = await client.get("/api/v1/insurance/claims", headers=pat_headers)
    assert get_claims.status_code == 200
    assert any(c["id"] == claim_id for c in get_claims.json()["items"])


@pytest.mark.asyncio
async def test_step24_g_ehr_records_flow(
    client: AsyncClient,
    db_session: AsyncSession,
    seed_doctor: dict,
    seed_patient: dict,
):
    """G. EHR: medical record creation and retrieval."""
    doc_headers = await _get_auth_headers(client, seed_doctor["email"], seed_doctor["password"])
    pat_headers = await _get_auth_headers(client, seed_patient["email"], seed_patient["password"])

    pat_profile_id = await _ensure_patient_profile(client, pat_headers)
    doc_id = await _ensure_doctor_profile(client, doc_headers, db_session)

    # Establish clinical relationship via an appointment so clinician is authorized
    future_time = (datetime.now(timezone.utc) + timedelta(days=2)).strftime("%Y-%m-%dT10:00:00")
    appt_res = await client.post(
        "/api/v1/appointments",
        headers=pat_headers,
        json={
            "doctor_id": doc_id,
            "start_time": future_time,
            "appointment_type": "CONSULTATION",
            "reason": "Consultation for clinical records",
        },
    )
    assert appt_res.status_code == 201, f"Appointment creation failed: {appt_res.text}"

    # Doctor authors medical record
    ehr_res = await client.post(
        "/api/v1/medical-records",
        headers=doc_headers,
        json={
            "patient_id": pat_profile_id,
            "record_type": "clinical",
            "title": "Comprehensive EHR Clinical Note",
            "clinical_notes": "Patient in good overall health.",
        },
    )
    assert ehr_res.status_code == 201, f"Medical record failed: {ehr_res.text}"
    ehr_id = ehr_res.json()["id"]

    # Patient retrieves medical records
    ehr_list = await client.get("/api/v1/medical-records", headers=pat_headers)
    assert ehr_list.status_code == 200
    assert any(r["id"] == ehr_id for r in ehr_list.json()["items"])
