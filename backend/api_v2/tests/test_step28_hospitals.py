"""Step 28 - Hospital & Healthcare Facility Domain Test Suite.

Comprehensive automated test suite covering:
1. Public hospital listing (unauthenticated and authenticated)
2. Pagination (limit, page, total count, meta structure)
3. Hospital search (name, department, and city keyword matching)
4. Active / verified filtering (type, emergency, verification)
5. Hospital detail retrieval
6. Safe public response fields (no private audit or sensitive credentials exposed)
7. Unauthenticated public access
8. Authenticated patient access
9. Unauthorized hospital mutation (unauthenticated -> 401, patient/doctor -> 403)
10. SYSTEM_ADMIN authorization for facility creation and updates
11. IDOR protection: HOSPITAL_ADMIN cannot mutate another hospital facility
12. Invalid hospital ID returns 404
13. Emergency integration (24/7 emergency filter, ambulance availability)
14. Distance / nearby behavior with Haversine formula (sorted proximity)
15. Truthful empty results (no fabricated / mock fallback at API level)
16. Audit trail for sensitive hospital mutations
17. Hospital departments endpoint (public list and admin creation)
18. Hospital services endpoint (public list and admin creation)
19. Hospital affiliated doctors endpoint
20. Hospital Administrator portal endpoints (/api/v1/hospitals/me and /me/stats)
"""

from datetime import datetime, timezone
import uuid

from httpx import AsyncClient
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import create_access_token, hash_password
from app.models.audit import AuditLog
from app.models.doctor import DoctorProfile, VerificationStatus
from app.models.hospital import Hospital, HospitalDepartment, HospitalService, HospitalType
from app.models.patient import PatientProfile
from app.models.user import Role, User


# ---------------------------------------------------------------------------
# Test Helpers & Fixtures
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

    if role == Role.PATIENT:
        patient = PatientProfile(
            id=uuid.uuid4(),
            user_id=user.id,
            date_of_birth=datetime(1990, 1, 1).date(),
            gender="MALE",
        )
        db.add(patient)
        await db.commit()
    elif role == Role.DOCTOR:
        doctor = DoctorProfile(
            id=uuid.uuid4(),
            user_id=user.id,
            specialty="Cardiology",
            registration_number=f"DOC-{uuid.uuid4().hex[:6]}",
            experience_years=8,
            verification=VerificationStatus.VERIFIED,
        )
        db.add(doctor)
        await db.commit()

    token = create_access_token(user.id)
    return user, token


def _auth_header(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


async def _seed_test_hospitals(db: AsyncSession) -> tuple[Hospital, Hospital, Hospital]:
    """Seed distinct hospital facilities for testing search, proximity, and filtering."""
    # Hospital A: Downtown City Hospital (Government, 24/7 Emergency, with coordinates)
    # Location: Central Manhattan (~40.7580, -73.9855)
    hosp_a = Hospital(
        id=uuid.uuid4(),
        name="Metropolitan City General Hospital",
        type=HospitalType.GOVERNMENT,
        address="100 First Avenue",
        city="New York",
        state="NY",
        postal_code="10001",
        phone="+1-212-555-0100",
        email="info@metrogovhealth.org",
        website="https://metrogovhealth.org",
        latitude=40.7580,
        longitude=-73.9855,
        emergency=True,
        ambulance_available=True,
        operating_hours="24/7 Open",
        verification="VERIFIED",
        departments="Emergency Medicine,Cardiology,Pediatrics",
        facilities_info="Trauma Center,ICU,NICU,Helipad",
        insurance_partners="Medicare,Medicaid,Blue Cross",
        description="Premier public university-affiliated hospital providing tertiary critical care.",
    )

    # Hospital B: Suburban Medical Center (Private, Emergency, slightly farther)
    # Location: Queens (~40.7282, -73.7949)
    hosp_b = Hospital(
        id=uuid.uuid4(),
        name="Queens Valley Private Hospital",
        type=HospitalType.PRIVATE,
        address="450 Queens Boulevard",
        city="Queens",
        state="NY",
        postal_code="11375",
        phone="+1-718-555-0200",
        email="contact@queensvalleyhealth.com",
        website="https://queensvalleyhealth.com",
        latitude=40.7282,
        longitude=-73.7949,
        emergency=True,
        ambulance_available=False,
        operating_hours="Mon-Sun: 24 Hours",
        verification="VERIFIED",
        departments="Cardiology,Oncology,Neurology",
        facilities_info="Private Suites,MRI 3T,Robotic Surgery",
        insurance_partners="Aetna,Cigna,UnitedHealthcare",
        description="Specialty private multi-specialty healthcare facility.",
    )

    # Hospital C: Coastal Specialized Clinic (Private, Non-Emergency, No Coordinates)
    hosp_c = Hospital(
        id=uuid.uuid4(),
        name="Harbor Wellness Specialty Clinic",
        type=HospitalType.PRIVATE,
        address="12 Ocean Avenue",
        city="Boston",
        state="MA",
        postal_code="02110",
        phone="+1-617-555-0300",
        email="desk@harborwellness.com",
        latitude=None,
        longitude=None,
        emergency=False,
        ambulance_available=False,
        operating_hours="Mon-Fri: 8am-5pm",
        verification="PENDING",
        departments="Dermatology,Orthopedics",
        facilities_info="Outpatient Lab,Physical Therapy",
        insurance_partners="Blue Cross,MassHealth",
        description="Outpatient specialty and rehabilitation center.",
    )

    db.add_all([hosp_a, hosp_b, hosp_c])
    await db.commit()
    await db.refresh(hosp_a)
    await db.refresh(hosp_b)
    await db.refresh(hosp_c)

    # Add department and service to Hospital A
    dept_a = HospitalDepartment(
        hospital_id=hosp_a.id,
        name="Emergency Medicine",
        description="Level 1 Trauma Center and Acute Care",
        is_active=True,
    )
    svc_a = HospitalService(
        hospital_id=hosp_a.id,
        service_type="EMERGENCY",
        name="24/7 Comprehensive Trauma Care",
        description="Immediate surgical and resuscitation intervention",
        is_active=True,
    )
    db.add_all([dept_a, svc_a])
    await db.commit()

    return hosp_a, hosp_b, hosp_c


# ---------------------------------------------------------------------------
# Test Cases
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_01_public_hospital_listing_and_envelope(client: AsyncClient, db_session: AsyncSession):
    """Public listing returns 200 with dual data/items and meta pagination structure."""
    await _seed_test_hospitals(db_session)

    response = await client.get("/api/v1/hospitals")
    assert response.status_code == 200
    body = response.json()

    assert body["success"] is True
    assert "data" in body
    assert "items" in body
    assert "meta" in body
    assert body["meta"]["page"] == 1
    assert body["meta"]["limit"] == 20
    assert body["meta"]["total"] >= 3
    assert len(body["data"]) >= 3

    # Check safe fields and camelCase serialization
    first = body["data"][0]
    assert "id" in first
    assert "name" in first
    assert "type" in first
    assert "emergency" in first
    assert "departments" in first
    assert isinstance(first["departments"], list)
    assert "adminUserId" not in first
    assert "admin_user_id" not in first


@pytest.mark.asyncio
async def test_02_pagination_controls(client: AsyncClient, db_session: AsyncSession):
    """Pagination parameters limit and page work deterministically."""
    await _seed_test_hospitals(db_session)

    # Page 1, limit 2
    res_p1 = await client.get("/api/v1/hospitals?page=1&limit=2")
    assert res_p1.status_code == 200
    b1 = res_p1.json()
    assert len(b1["data"]) == 2
    assert b1["meta"]["page"] == 1
    assert b1["meta"]["limit"] == 2
    assert b1["meta"]["total"] >= 3

    # Page 2, limit 2
    res_p2 = await client.get("/api/v1/hospitals?page=2&limit=2")
    assert res_p2.status_code == 200
    b2 = res_p2.json()
    assert len(b2["data"]) >= 1
    assert b2["meta"]["page"] == 2


@pytest.mark.asyncio
async def test_03_hospital_keyword_search(client: AsyncClient, db_session: AsyncSession):
    """Search matches hospital name, department, or city case-insensitively."""
    await _seed_test_hospitals(db_session)

    # Search by name
    res_name = await client.get("/api/v1/hospitals?search=Metropolitan")
    assert res_name.status_code == 200
    data_name = res_name.json()["data"]
    assert len(data_name) >= 1
    assert any("Metropolitan" in h["name"] for h in data_name)

    # Search by department
    res_dept = await client.get("/api/v1/hospitals?search=Pediatrics")
    assert res_dept.status_code == 200
    data_dept = res_dept.json()["data"]
    assert len(data_dept) >= 1
    assert any("Pediatrics" in h["departments"] for h in data_dept)

    # Search by city
    res_city = await client.get("/api/v1/hospitals?search=Boston")
    assert res_city.status_code == 200
    data_city = res_city.json()["data"]
    assert len(data_city) == 1
    assert data_city[0]["name"] == "Harbor Wellness Specialty Clinic"


@pytest.mark.asyncio
async def test_04_active_and_verified_filtering(client: AsyncClient, db_session: AsyncSession):
    """Filter by hospital type, emergency capability, and verification status."""
    await _seed_test_hospitals(db_session)

    # Filter government only
    res_gov = await client.get("/api/v1/hospitals?type=GOVERNMENT")
    assert res_gov.status_code == 200
    data_gov = res_gov.json()["data"]
    assert all(h["type"] == "GOVERNMENT" for h in data_gov)

    # Filter private only
    res_priv = await client.get("/api/v1/hospitals?type=PRIVATE")
    assert res_priv.status_code == 200
    data_priv = res_priv.json()["data"]
    assert all(h["type"] == "PRIVATE" for h in data_priv)

    # Filter verified only
    res_ver = await client.get("/api/v1/hospitals?verification=VERIFIED")
    assert res_ver.status_code == 200
    data_ver = res_ver.json()["data"]
    assert all(h["verification"] == "VERIFIED" for h in data_ver)


@pytest.mark.asyncio
async def test_05_hospital_detail_retrieval(client: AsyncClient, db_session: AsyncSession):
    """Hospital detail endpoint returns full operational profile and accurate counts."""
    hosp_a, _, _ = await _seed_test_hospitals(db_session)

    response = await client.get(f"/api/v1/hospitals/{hosp_a.id}")
    assert response.status_code == 200
    body = response.json()
    assert body["success"] is True
    detail = body["data"]

    assert detail["id"] == str(hosp_a.id)
    assert detail["name"] == hosp_a.name
    assert detail["emergency"] is True
    assert detail["ambulanceAvailable"] is True
    assert detail["operatingHours"] == "24/7 Open"
    assert detail["departmentCount"] >= 1
    assert detail["serviceCount"] >= 1
    assert "Trauma Center" in detail["facilities"]
    assert "Medicare" in detail["insurancePartners"]


@pytest.mark.asyncio
async def test_06_safe_public_response_fields(client: AsyncClient, db_session: AsyncSession):
    """Verify that public hospital responses never expose internal admin IDs or audit data."""
    hosp_a, _, _ = await _seed_test_hospitals(db_session)

    response = await client.get(f"/api/v1/hospitals/{hosp_a.id}")
    assert response.status_code == 200
    detail = response.json()["data"]

    sensitive_keys = ["admin_user_id", "adminUserId", "audit", "hashed_password", "internal_notes"]
    for k in sensitive_keys:
        assert k not in detail


@pytest.mark.asyncio
async def test_07_unauthenticated_public_access(client: AsyncClient, db_session: AsyncSession):
    """Unauthenticated users can freely search, list, and view hospital facilities."""
    hosp_a, _, _ = await _seed_test_hospitals(db_session)

    # List without auth
    res_list = await client.get("/api/v1/hospitals")
    assert res_list.status_code == 200

    # Detail without auth
    res_det = await client.get(f"/api/v1/hospitals/{hosp_a.id}")
    assert res_det.status_code == 200

    # Departments without auth
    res_depts = await client.get(f"/api/v1/hospitals/{hosp_a.id}/departments")
    assert res_depts.status_code == 200


@pytest.mark.asyncio
async def test_08_authenticated_patient_access(client: AsyncClient, db_session: AsyncSession):
    """Authenticated patients can browse facilities with valid bearer token."""
    hosp_a, _, _ = await _seed_test_hospitals(db_session)
    _, pat_token = await _create_test_user(db_session, Role.PATIENT, "hosp_pat1", "Patient User")

    res = await client.get("/api/v1/hospitals", headers=_auth_header(pat_token))
    assert res.status_code == 200
    assert len(res.json()["data"]) >= 3


@pytest.mark.asyncio
async def test_09_unauthorized_mutation_rejection(client: AsyncClient, db_session: AsyncSession):
    """Unauthenticated requests return 401; non-admin users (patient/doctor) return 403 on mutation."""
    hosp_a, _, _ = await _seed_test_hospitals(db_session)
    _, pat_token = await _create_test_user(db_session, Role.PATIENT, "hosp_pat2", "Patient Two")
    _, doc_token = await _create_test_user(db_session, Role.DOCTOR, "hosp_doc1", "Doctor One")

    payload = {"name": "Malicious Facility", "type": "PRIVATE"}

    # Unauthenticated create
    res1 = await client.post("/api/v1/hospitals", json=payload)
    assert res1.status_code == 401

    # Patient attempt to create
    res2 = await client.post("/api/v1/hospitals", headers=_auth_header(pat_token), json=payload)
    assert res2.status_code == 403

    # Doctor attempt to update
    res3 = await client.put(f"/api/v1/hospitals/{hosp_a.id}", headers=_auth_header(doc_token), json={"name": "Hacked Name"})
    assert res3.status_code == 403


@pytest.mark.asyncio
async def test_10_system_admin_creation_and_audit(client: AsyncClient, db_session: AsyncSession):
    """SYSTEM_ADMIN can register a new facility and mutation is recorded in AuditLog."""
    admin_user, admin_token = await _create_test_user(db_session, Role.SYSTEM_ADMIN, "hosp_adm1", "Sys Admin")

    payload = {
        "name": "Apollo Global Medical City",
        "type": "PRIVATE",
        "description": "Multi-organ transplant and quaternary healthcare institution.",
        "address": "77 Health Boulevard",
        "city": "Dallas",
        "state": "TX",
        "postalCode": "75001",
        "phone": "+1-214-555-0700",
        "email": "contact@apolloglobal.org",
        "website": "https://apolloglobal.org",
        "latitude": 32.7767,
        "longitude": -96.7970,
        "emergency": True,
        "ambulanceAvailable": True,
        "operatingHours": "24/7 Emergency Care",
        "departments": ["Cardiology", "Neurology", "Transplant Surgery"],
        "facilities": ["PET-CT", "Proton Therapy", "Helipad"],
        "insurancePartners": ["Aetna", "Blue Cross", "Medicare"],
    }

    response = await client.post("/api/v1/hospitals", headers=_auth_header(admin_token), json=payload)
    assert response.status_code == 201
    created = response.json()["data"]

    assert created["name"] == "Apollo Global Medical City"
    assert created["type"] == "PRIVATE"
    assert created["verification"] == "VERIFIED"
    assert created["emergency"] is True
    assert "PET-CT" in created["facilities"]

    # Verify AuditLog entry
    logs = (
        await db_session.execute(
            select(AuditLog).where(
                AuditLog.user_id == admin_user.id,
                AuditLog.action == "HOSPITAL_CREATED",
            )
        )
    ).scalars().all()
    assert len(logs) >= 1
    assert logs[0].entity_type == "hospital_profile"


@pytest.mark.asyncio
async def test_11_idor_protection_for_hospital_admins(client: AsyncClient, db_session: AsyncSession):
    """A HOSPITAL_ADMIN can update their own facility, but is rejected with 403 when modifying another."""
    admin_a, token_a = await _create_test_user(db_session, Role.HOSPITAL_ADMIN, "hosp_adm_a", "Admin A")
    admin_b, token_b = await _create_test_user(db_session, Role.HOSPITAL_ADMIN, "hosp_adm_b", "Admin B")

    # Facility A owned by Admin A
    hosp_a = Hospital(
        id=uuid.uuid4(),
        name="Facility A Alpha",
        type=HospitalType.PRIVATE,
        admin_user_id=admin_a.id,
        verification="VERIFIED",
    )
    # Facility B owned by Admin B
    hosp_b = Hospital(
        id=uuid.uuid4(),
        name="Facility B Beta",
        type=HospitalType.PRIVATE,
        admin_user_id=admin_b.id,
        verification="VERIFIED",
    )
    db_session.add_all([hosp_a, hosp_b])
    await db_session.commit()

    # Admin A successfully updates Facility A
    res_ok = await client.put(
        f"/api/v1/hospitals/{hosp_a.id}",
        headers=_auth_header(token_a),
        json={"name": "Facility A Renamed"},
    )
    assert res_ok.status_code == 200
    assert res_ok.json()["data"]["name"] == "Facility A Renamed"

    # Admin A attempts to update Facility B -> 403 Forbidden
    res_idor = await client.put(
        f"/api/v1/hospitals/{hosp_b.id}",
        headers=_auth_header(token_a),
        json={"name": "Malicious Hijack"},
    )
    assert res_idor.status_code == 403


@pytest.mark.asyncio
async def test_12_invalid_hospital_id_returns_404(client: AsyncClient):
    """Non-existent hospital UUID returns 404 Not Found."""
    random_id = uuid.uuid4()
    response = await client.get(f"/api/v1/hospitals/{random_id}")
    assert response.status_code == 404
    assert "not found" in response.json()["detail"].lower()


@pytest.mark.asyncio
async def test_13_emergency_integration_and_filtering(client: AsyncClient, db_session: AsyncSession):
    """Filter by emergency=true surfaces only 24/7 emergency-capable facilities."""
    await _seed_test_hospitals(db_session)

    response = await client.get("/api/v1/hospitals?emergency=true")
    assert response.status_code == 200
    items = response.json()["data"]

    assert len(items) >= 2
    assert all(h["emergency"] is True for h in items)
    # Non-emergency clinic (Harbor Wellness) must be absent
    assert not any(h["name"] == "Harbor Wellness Specialty Clinic" for h in items)


@pytest.mark.asyncio
async def test_14_haversine_distance_and_proximity_sorting(client: AsyncClient, db_session: AsyncSession):
    """When coordinates are provided, facilities calculate straight-line distance and sort by proximity."""
    await _seed_test_hospitals(db_session)

    # Coordinate: Times Square, NY (~40.7589, -73.9851)
    # Metropolitan Hospital (~40.7580, -73.9855) is ~0.1 km away
    # Queens Hospital (~40.7282, -73.7949) is ~16.5 km away
    # Harbor Wellness has no coordinates (distance is None, placed at end)
    response = await client.get("/api/v1/hospitals?lat=40.7589&lng=-73.9851")
    assert response.status_code == 200
    data = response.json()["data"]

    # Verify first item is closest
    assert data[0]["name"] == "Metropolitan City General Hospital"
    assert data[0]["distanceKm"] is not None
    assert data[0]["distanceKm"] < 1.0

    # Second item is farther
    assert data[1]["name"] == "Queens Valley Private Hospital"
    assert data[1]["distanceKm"] is not None
    assert data[1]["distanceKm"] > 10.0

    # Third item has no coordinates
    assert data[2]["name"] == "Harbor Wellness Specialty Clinic"
    assert data[2]["distanceKm"] is None


@pytest.mark.asyncio
async def test_15_truthful_empty_results_no_fabrication(client: AsyncClient, db_session: AsyncSession):
    """Non-matching query returns a clean, truthful empty array with total=0 and zero mock substitution."""
    await _seed_test_hospitals(db_session)

    response = await client.get("/api/v1/hospitals?search=NonExistentHospitalXYZ999")
    assert response.status_code == 200
    body = response.json()

    assert body["success"] is True
    assert body["data"] == []
    assert body["items"] == []
    assert body["meta"]["total"] == 0


@pytest.mark.asyncio
async def test_16_audit_trail_for_hospital_updates(client: AsyncClient, db_session: AsyncSession):
    """Updating a hospital logs an audit trail event with the modified field list."""
    admin_user, admin_token = await _create_test_user(db_session, Role.SYSTEM_ADMIN, "hosp_adm2", "Audit Admin")
    hosp_a, _, _ = await _seed_test_hospitals(db_session)

    res = await client.put(
        f"/api/v1/hospitals/{hosp_a.id}",
        headers=_auth_header(admin_token),
        json={"phone": "+1-212-555-9999", "ambulanceAvailable": True},
    )
    assert res.status_code == 200

    logs = (
        await db_session.execute(
            select(AuditLog).where(
                AuditLog.user_id == admin_user.id,
                AuditLog.action == "HOSPITAL_UPDATED",
            )
        )
    ).scalars().all()
    assert len(logs) >= 1
    assert "phone" in logs[0].log_metadata.get("updated_fields", [])


@pytest.mark.asyncio
async def test_17_departments_management(client: AsyncClient, db_session: AsyncSession):
    """Admin can add a department and public can list it."""
    admin_user, admin_token = await _create_test_user(db_session, Role.SYSTEM_ADMIN, "hosp_adm3", "Dept Admin")
    hosp_a, _, _ = await _seed_test_hospitals(db_session)

    # Add department
    res_add = await client.post(
        f"/api/v1/hospitals/{hosp_a.id}/departments",
        headers=_auth_header(admin_token),
        json={"name": "Cardiothoracic Surgery", "description": "Heart bypass and thoracic intervention"},
    )
    assert res_add.status_code == 201
    dept = res_add.json()["data"]
    assert dept["name"] == "Cardiothoracic Surgery"

    # Public list
    res_list = await client.get(f"/api/v1/hospitals/{hosp_a.id}/departments")
    assert res_list.status_code == 200
    depts = res_list.json()["data"]
    assert any(d["name"] == "Cardiothoracic Surgery" for d in depts)


@pytest.mark.asyncio
async def test_18_services_management(client: AsyncClient, db_session: AsyncSession):
    """Admin can add a service and public can list it."""
    admin_user, admin_token = await _create_test_user(db_session, Role.SYSTEM_ADMIN, "hosp_adm4", "Svc Admin")
    hosp_a, _, _ = await _seed_test_hospitals(db_session)

    # Add service
    res_add = await client.post(
        f"/api/v1/hospitals/{hosp_a.id}/services",
        headers=_auth_header(admin_token),
        json={
            "serviceType": "DIAGNOSTICS",
            "name": "Advanced 3T Cardiac MRI",
            "description": "High-resolution non-invasive myocardial perfusion scan",
        },
    )
    assert res_add.status_code == 201
    svc = res_add.json()["data"]
    assert svc["name"] == "Advanced 3T Cardiac MRI"

    # Public list
    res_list = await client.get(f"/api/v1/hospitals/{hosp_a.id}/services")
    assert res_list.status_code == 200
    svcs = res_list.json()["data"]
    assert any(s["name"] == "Advanced 3T Cardiac MRI" for s in svcs)


@pytest.mark.asyncio
async def test_19_hospital_affiliated_doctors(client: AsyncClient, db_session: AsyncSession):
    """Doctors associated with a hospital are safely listed without sensitive credentials."""
    hosp_a, _, _ = await _seed_test_hospitals(db_session)
    doctor, _ = await _create_test_user(db_session, Role.DOCTOR, "hosp_doc_aff", "Dr. Gregory House")

    # Affiliate doctor with Hospital A
    doc_profile = await db_session.scalar(select(DoctorProfile).where(DoctorProfile.user_id == doctor.id))
    doc_profile.hospital_id = hosp_a.id
    await db_session.commit()

    response = await client.get(f"/api/v1/hospitals/{hosp_a.id}/doctors")
    assert response.status_code == 200
    body = response.json()
    assert body["success"] is True
    doctors = body["data"]

    assert len(doctors) >= 1
    aff_doc = next(d for d in doctors if d["name"] == "Dr. Gregory House")
    assert aff_doc["specialty"] == "Cardiology"
    assert "email" not in aff_doc
    assert "phone" not in aff_doc
    assert "hashedPassword" not in aff_doc


@pytest.mark.asyncio
async def test_20_hospital_administrator_portal_endpoints(client: AsyncClient, db_session: AsyncSession):
    """Hospital Administrator can access /api/v1/hospitals/me and /me/stats."""
    admin_user, admin_token = await _create_test_user(db_session, Role.HOSPITAL_ADMIN, "hosp_portal", "Chief Admin")

    # Create hospital affiliated with admin
    hosp = Hospital(
        id=uuid.uuid4(),
        name="St. Jude Regional Hospital",
        type=HospitalType.PRIVATE,
        admin_user_id=admin_user.id,
        verification="VERIFIED",
        city="Houston",
        state="TX",
    )
    db_session.add(hosp)
    await db_session.commit()

    # GET /me
    res_me = await client.get("/api/v1/hospitals/me", headers=_auth_header(admin_token))
    assert res_me.status_code == 200
    assert res_me.json()["data"]["name"] == "St. Jude Regional Hospital"

    # GET /me/stats
    res_stats = await client.get("/api/v1/hospitals/me/stats", headers=_auth_header(admin_token))
    assert res_stats.status_code == 200
    stats = res_stats.json()["data"]
    assert "departmentCount" in stats
    assert "doctorCount" in stats
    assert "serviceCount" in stats
    assert "appointmentCount" in stats
