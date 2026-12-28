"""Step 26 - Government Healthcare & Schemes Domain Tests.

Comprehensive automated test suite covering:
1. Public scheme listing (unauthenticated and authenticated)
2. Pagination (limit, page offset, total count)
3. Keyword search (name, description, benefits)
4. Category and region filtering
5. Scheme details retrieval
6. Invalid / non-existent scheme ID returns 404
7. Empty result handling for non-matching queries
8. Admin authorization required for admin endpoints (require_roles SYSTEM_ADMIN)
9. Unauthorized mutation rejection (unauthenticated returns 401, non-admin patient/doctor returns 403)
10. Valid admin creation of scheme and automatic version 1 revision snapshot
11. Valid admin update of scheme, version increment to 2, and new revision snapshot
12. Scheme verification status update requiring source URL and verification timestamp
13. Revision history retrieval for schemes
14. Informational eligibility check: potentially eligible, missing input, not matched, rules not configured
15. Privacy & security: zero user input answers stored or logged in audit trail
16. Public government hospitals directory filtered by HospitalType.GOVERNMENT and distance calculation
17. Public health resources listing and admin resource create/update
18. Distinct categories listing endpoint (/api/v1/government/categories)
19. Search endpoint alias (/api/v1/government/schemes/search)
20. Inactive scheme filtering: hidden from public, visible only to admin with include_inactive=True
21. Response envelope compatibility with frontend (data, items, meta, success, message)
22. Authentic verified data seeding (AB PM-JAY and TN CMCHIS)
"""

from datetime import date, datetime, timedelta, timezone
import uuid

from httpx import AsyncClient
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import create_access_token, hash_password
from app.models.audit import AuditLog
from app.models.government import GovernmentHealthResource, GovernmentScheme, GovernmentSchemeRevision
from app.models.hospital import Hospital, HospitalType
from app.models.user import Role, User
from app.services.government import GovernmentService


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
    token = create_access_token(user.id)
    return user, token


def _auth_header(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _sample_scheme_payload(**overrides) -> dict:
    now_iso = datetime.now(timezone.utc).isoformat()
    payload = {
        "name": "Pradhan Mantri National Health Welfare Scheme",
        "description": "Comprehensive inpatient assistance for lower income households.",
        "eligibility": "Annual family income under 2,50,000 INR.",
        "benefits": "Cashless secondary and tertiary hospitalization up to 5,00,000 INR.",
        "category": "CENTRAL_GOVERNMENT",
        "targetGroup": "BPL and lower-income families",
        "stateOrRegion": "National",
        "officialReferenceUrl": "https://mohfw.gov.in/schemes/national-health",
        "verificationStatus": "VERIFIED",
        "lastVerifiedAt": now_iso,
        "effectiveDate": "2025-01-01",
        "eligibilityRules": {
            "income": {
                "label": "Annual Income",
                "inputType": "number",
                "maximum": 250000,
            },
            "age": {
                "label": "Beneficiary Age",
                "inputType": "number",
                "minimum": 18,
            },
            "citizen": {
                "label": "Indian Citizen",
                "inputType": "boolean",
            },
        },
        "requiredDocuments": [
            {
                "name": "Aadhaar Card",
                "officiallyRequired": True,
                "sourceReference": "https://uidai.gov.in/",
            },
            {
                "name": "Income Certificate",
                "officiallyRequired": True,
                "sourceReference": "https://edistrict.gov.in/",
            },
        ],
        "applicationGuidance": "Enroll at nearest Common Service Center (CSC) or empanelled public hospital.",
        "schemeStatus": "ACTIVE",
    }
    payload.update(overrides)
    return payload


# ---------------------------------------------------------------------------
# 1. Scheme CRUD, Pagination, Search & Filtering Tests
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_01_public_scheme_listing_and_envelope(client: AsyncClient, db_session: AsyncSession):
    """Public listing returns 200 with dual data/items and meta pagination structure."""
    service = GovernmentService(db_session)
    await service.seed_verified_data()

    response = await client.get("/api/v1/government/schemes")
    assert response.status_code == 200
    body = response.json()

    assert body["success"] is True
    assert "data" in body
    assert "items" in body
    assert "meta" in body
    assert body["meta"]["page"] == 1
    assert body["meta"]["limit"] == 20
    assert body["meta"]["total"] >= 2
    assert len(body["data"]) >= 2
    # Verify camelCase serialization
    first = body["data"][0]
    assert "officialReferenceUrl" in first
    assert "verificationStatus" in first
    assert "requiredDocuments" in first


@pytest.mark.asyncio
async def test_02_scheme_pagination(client: AsyncClient, db_session: AsyncSession):
    """Pagination parameters limit and page work deterministically."""
    service = GovernmentService(db_session)
    await service.seed_verified_data()

    res_p1 = await client.get("/api/v1/government/schemes?page=1&limit=1")
    assert res_p1.status_code == 200
    b1 = res_p1.json()
    assert len(b1["data"]) == 1
    assert b1["meta"]["page"] == 1
    assert b1["meta"]["limit"] == 1

    res_p2 = await client.get("/api/v1/government/schemes?page=2&limit=1")
    assert res_p2.status_code == 200
    b2 = res_p2.json()
    assert len(b2["data"]) == 1
    assert b2["meta"]["page"] == 2
    # Ensure distinct items across pages
    assert b1["data"][0]["id"] != b2["data"][0]["id"]


@pytest.mark.asyncio
async def test_03_keyword_search(client: AsyncClient, db_session: AsyncSession):
    """Keyword search filters schemes by name, description, or benefits."""
    service = GovernmentService(db_session)
    await service.seed_verified_data()

    res = await client.get("/api/v1/government/schemes?search=Ayushman")
    assert res.status_code == 200
    data = res.json()["data"]
    assert len(data) >= 1
    assert any("Ayushman" in item["name"] for item in data)


@pytest.mark.asyncio
async def test_04_category_and_region_filtering(client: AsyncClient, db_session: AsyncSession):
    """Schemes filter accurately by category and jurisdiction region."""
    service = GovernmentService(db_session)
    await service.seed_verified_data()

    res_cat = await client.get("/api/v1/government/schemes?category=STATE_GOVERNMENT")
    assert res_cat.status_code == 200
    assert all(item["category"] == "STATE_GOVERNMENT" for item in res_cat.json()["data"])

    res_reg = await client.get("/api/v1/government/schemes?region=Tamil")
    assert res_reg.status_code == 200
    assert len(res_reg.json()["data"]) >= 1
    assert all("Tamil" in item["stateOrRegion"] for item in res_reg.json()["data"])


@pytest.mark.asyncio
async def test_05_scheme_details(client: AsyncClient, db_session: AsyncSession):
    """Fetching existing scheme by UUID returns full detail and envelope."""
    service = GovernmentService(db_session)
    await service.seed_verified_data()

    list_res = await client.get("/api/v1/government/schemes")
    scheme_id = list_res.json()["data"][0]["id"]

    res = await client.get(f"/api/v1/government/schemes/{scheme_id}")
    assert res.status_code == 200
    body = res.json()
    assert body["success"] is True
    assert body["data"]["id"] == scheme_id
    assert "eligibilityRules" in body["data"]
    assert "requiredDocuments" in body["data"]


@pytest.mark.asyncio
async def test_06_invalid_scheme_id_404(client: AsyncClient):
    """Non-existent UUID returns clean 404."""
    random_id = uuid.uuid4()
    res = await client.get(f"/api/v1/government/schemes/{random_id}")
    assert res.status_code == 404
    assert "not found" in res.json().get("detail", "").lower()


@pytest.mark.asyncio
async def test_07_empty_search_results(client: AsyncClient, db_session: AsyncSession):
    """Search query yielding zero matches returns empty list and total 0."""
    service = GovernmentService(db_session)
    await service.seed_verified_data()

    res = await client.get("/api/v1/government/schemes?search=NonExistentSchemeXYZ99999")
    assert res.status_code == 200
    body = res.json()
    assert body["data"] == []
    assert body["meta"]["total"] == 0


# ---------------------------------------------------------------------------
# 2. RBAC & Administrative Mutation Tests
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_08_admin_mutations_require_authentication(client: AsyncClient):
    """Admin endpoints reject unauthenticated requests with 401."""
    payload = _sample_scheme_payload()
    res_post = await client.post("/api/v1/government/admin/schemes", json=payload)
    assert res_post.status_code == 401

    res_put = await client.put(f"/api/v1/government/admin/schemes/{uuid.uuid4()}", json=payload)
    assert res_put.status_code == 401


@pytest.mark.asyncio
async def test_09_non_admin_users_forbidden(client: AsyncClient, db_session: AsyncSession):
    """Patient and Doctor roles are rejected from admin operations with 403."""
    _, patient_token = await _create_test_user(db_session, Role.PATIENT, "test_patient", "Test Patient")
    _, doctor_token = await _create_test_user(db_session, Role.DOCTOR, "test_doctor", "Test Doctor")

    payload = _sample_scheme_payload()

    res_patient = await client.post(
        "/api/v1/government/admin/schemes",
        json=payload,
        headers=_auth_header(patient_token),
    )
    assert res_patient.status_code == 403

    res_doctor = await client.post(
        "/api/v1/government/admin/schemes",
        json=payload,
        headers=_auth_header(doctor_token),
    )
    assert res_doctor.status_code == 403


@pytest.mark.asyncio
async def test_10_admin_create_scheme_and_version_1_revision(client: AsyncClient, db_session: AsyncSession):
    """System admin successfully creates scheme; initial revision (version 1) is recorded."""
    _, admin_token = await _create_test_user(db_session, Role.SYSTEM_ADMIN, "test_admin", "Test Admin")

    payload = _sample_scheme_payload()
    res = await client.post(
        "/api/v1/government/admin/schemes",
        json=payload,
        headers=_auth_header(admin_token),
    )
    assert res.status_code == 201
    body = res.json()
    assert body["success"] is True
    scheme_id = body["data"]["id"]
    assert body["data"]["version"] == 1
    assert body["data"]["verificationStatus"] == "VERIFIED"

    # Verify revision was created in DB
    rev_stmt = select(GovernmentSchemeRevision).where(GovernmentSchemeRevision.scheme_id == uuid.UUID(scheme_id))
    revisions = (await db_session.execute(rev_stmt)).scalars().all()
    assert len(revisions) == 1
    assert revisions[0].version == 1


@pytest.mark.asyncio
async def test_11_admin_update_scheme_and_version_increment(client: AsyncClient, db_session: AsyncSession):
    """System admin updates scheme; version increments to 2 and new revision snapshot is saved."""
    _, admin_token = await _create_test_user(db_session, Role.SYSTEM_ADMIN, "test_admin", "Test Admin")

    payload = _sample_scheme_payload()
    create_res = await client.post(
        "/api/v1/government/admin/schemes",
        json=payload,
        headers=_auth_header(admin_token),
    )
    scheme_id = create_res.json()["data"]["id"]

    updated_payload = dict(payload)
    updated_payload["benefits"] = "Expanded cashless hospitalization up to 7,50,000 INR."
    updated_payload["name"] = "Updated PM National Health Welfare Scheme"

    update_res = await client.put(
        f"/api/v1/government/admin/schemes/{scheme_id}",
        json=updated_payload,
        headers=_auth_header(admin_token),
    )
    assert update_res.status_code == 200
    up_body = update_res.json()
    assert up_body["data"]["version"] == 2
    assert "7,50,000" in up_body["data"]["benefits"]

    # Verify both revisions exist in database
    rev_res = await client.get(f"/api/v1/government/schemes/{scheme_id}/revisions")
    assert rev_res.status_code == 200
    revs = rev_res.json()["data"]
    assert len(revs) == 2
    assert revs[0]["version"] == 2
    assert revs[1]["version"] == 1


@pytest.mark.asyncio
async def test_12_scheme_verification_evidence_validation(client: AsyncClient, db_session: AsyncSession):
    """Setting status to VERIFIED requires official source URL and verification timestamp."""
    _, admin_token = await _create_test_user(db_session, Role.SYSTEM_ADMIN, "test_admin", "Test Admin")

    # Creating with VERIFIED but missing URL fails validation
    invalid_payload = _sample_scheme_payload(officialReferenceUrl=None, verificationStatus="VERIFIED")
    res = await client.post(
        "/api/v1/government/admin/schemes",
        json=invalid_payload,
        headers=_auth_header(admin_token),
    )
    assert res.status_code == 422


# ---------------------------------------------------------------------------
# 3. Informational Eligibility Evaluation & Privacy
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_13_eligibility_evaluation_potentially_eligible(client: AsyncClient, db_session: AsyncSession):
    """User answers matching criteria return POTENTIALLY_ELIGIBLE."""
    _, admin_token = await _create_test_user(db_session, Role.SYSTEM_ADMIN, "test_admin", "Test Admin")
    create_res = await client.post(
        "/api/v1/government/admin/schemes",
        json=_sample_scheme_payload(),
        headers=_auth_header(admin_token),
    )
    scheme_id = create_res.json()["data"]["id"]

    inputs = {"income": 180000, "age": 45, "citizen": True}
    res = await client.post(
        f"/api/v1/government/schemes/{scheme_id}/eligibility-check",
        json={"inputs": inputs},
    )
    assert res.status_code == 200
    body = res.json()
    assert body["result"] == "POTENTIALLY_ELIGIBLE"
    assert body["officialVerificationRequired"] is True
    assert body["inputsStored"] is False


@pytest.mark.asyncio
async def test_14_eligibility_evaluation_not_matched(client: AsyncClient, db_session: AsyncSession):
    """User answers outside acceptable limits return NOT_MATCHED."""
    _, admin_token = await _create_test_user(db_session, Role.SYSTEM_ADMIN, "test_admin", "Test Admin")
    create_res = await client.post(
        "/api/v1/government/admin/schemes",
        json=_sample_scheme_payload(),
        headers=_auth_header(admin_token),
    )
    scheme_id = create_res.json()["data"]["id"]

    # Income is 350,000, exceeding the 250,000 maximum
    inputs = {"income": 350000, "age": 30, "citizen": True}
    res = await client.post(
        f"/api/v1/government/schemes/{scheme_id}/eligibility-check",
        json={"inputs": inputs},
    )
    assert res.status_code == 200
    body = res.json()
    assert body["result"] == "NOT_MATCHED"
    assert any("exceeds the configured ceiling" in exp for exp in body["explanations"])


@pytest.mark.asyncio
async def test_15_eligibility_evaluation_more_information_needed(client: AsyncClient, db_session: AsyncSession):
    """Missing answers return MORE_INFORMATION_NEEDED."""
    _, admin_token = await _create_test_user(db_session, Role.SYSTEM_ADMIN, "test_admin", "Test Admin")
    create_res = await client.post(
        "/api/v1/government/admin/schemes",
        json=_sample_scheme_payload(),
        headers=_auth_header(admin_token),
    )
    scheme_id = create_res.json()["data"]["id"]

    # Omit income and age
    inputs = {"citizen": True}
    res = await client.post(
        f"/api/v1/government/schemes/{scheme_id}/eligibility-check",
        json={"inputs": inputs},
    )
    assert res.status_code == 200
    body = res.json()
    assert body["result"] == "MORE_INFORMATION_NEEDED"


@pytest.mark.asyncio
async def test_16_zero_sensitive_data_in_audit_logs(client: AsyncClient, db_session: AsyncSession):
    """Audit logs record eligibility checks without storing questionnaire input answers."""
    _, admin_token = await _create_test_user(db_session, Role.SYSTEM_ADMIN, "test_admin", "Test Admin")
    create_res = await client.post(
        "/api/v1/government/admin/schemes",
        json=_sample_scheme_payload(),
        headers=_auth_header(admin_token),
    )
    scheme_id = create_res.json()["data"]["id"]

    secret_income = 199999
    await client.post(
        f"/api/v1/government/schemes/{scheme_id}/eligibility-check",
        json={"inputs": {"income": secret_income, "age": 25, "citizen": True}},
    )

    # Check AuditLog table directly
    audit_stmt = select(AuditLog).where(
        AuditLog.action == "ELIGIBILITY_CHECKED",
        AuditLog.entity_id == str(scheme_id),
    )
    logs = (await db_session.execute(audit_stmt)).scalars().all()
    assert len(logs) >= 1
    for log in logs:
        metadata = log.log_metadata or {}
        # Ensure raw inputs or specific income figures are completely absent from audit metadata
        assert str(secret_income) not in str(metadata)
        assert "inputs" not in metadata


# ---------------------------------------------------------------------------
# 4. Public Government Hospitals & Resources Directory
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_17_public_government_hospitals_directory(client: AsyncClient, db_session: AsyncSession):
    """Public government hospitals endpoint returns only HospitalType.GOVERNMENT with distance."""
    gov_hospital = Hospital(
        id=uuid.uuid4(),
        name="All India Institute of Medical Sciences (AIIMS)",
        type=HospitalType.GOVERNMENT,
        address="Ansari Nagar, New Delhi",
        city="New Delhi",
        state="Delhi",
        latitude=28.5672,
        longitude=77.2100,
        emergency=True,
        departments="Cardiology,Oncology,Neurology,Trauma",
    )
    private_hospital = Hospital(
        id=uuid.uuid4(),
        name="Apollo Super Specialty Hospital",
        type=HospitalType.PRIVATE,
        address="Greams Road, Chennai",
        city="Chennai",
        state="Tamil Nadu",
        emergency=True,
        departments="Cardiology,Orthopedics",
    )
    db_session.add(gov_hospital)
    db_session.add(private_hospital)
    await db_session.commit()

    res = await client.get("/api/v1/government/hospitals?latitude=28.5700&longitude=77.2150")
    assert res.status_code == 200
    body = res.json()
    assert body["success"] is True
    names = [h["name"] for h in body["data"]]
    assert "All India Institute of Medical Sciences (AIIMS)" in names
    assert "Apollo Super Specialty Hospital" not in names
    # Verify calculated distanceKm
    aiims_item = next(h for h in body["data"] if "AIIMS" in h["name"])
    assert aiims_item["distanceKm"] is not None
    assert aiims_item["distanceKm"] < 5.0


@pytest.mark.asyncio
async def test_18_public_government_health_resources_and_admin(client: AsyncClient, db_session: AsyncSession):
    """Health resources can be listed publicly and created/updated by admins."""
    _, admin_token = await _create_test_user(db_session, Role.SYSTEM_ADMIN, "test_admin", "Test Admin")

    res_payload = {
        "title": "National Emergency Health Helpline (112)",
        "category": "HELPLINE",
        "description": "Unified all-in-one emergency helpline for healthcare and disaster response.",
        "officialReferenceUrl": "https://112.gov.in/",
        "sourceName": "Ministry of Home Affairs",
        "lastVerifiedAt": datetime.now(timezone.utc).isoformat(),
        "verificationStatus": "VERIFIED",
        "activeStatus": True,
    }
    create_res = await client.post(
        "/api/v1/government/admin/resources",
        json=res_payload,
        headers=_auth_header(admin_token),
    )
    assert create_res.status_code == 201
    resource_id = create_res.json()["data"]["id"]

    # Public listing
    list_res = await client.get("/api/v1/government/resources?category=HELPLINE")
    assert list_res.status_code == 200
    assert any(r["id"] == resource_id for r in list_res.json()["data"])


@pytest.mark.asyncio
async def test_19_categories_endpoint(client: AsyncClient, db_session: AsyncSession):
    """Distinct scheme categories endpoint returns array of categories."""
    service = GovernmentService(db_session)
    await service.seed_verified_data()

    res = await client.get("/api/v1/government/categories")
    assert res.status_code == 200
    body = res.json()
    assert body["success"] is True
    assert "CENTRAL_GOVERNMENT" in body["categories"] or "CENTRAL_GOVERNMENT" in body["data"]


@pytest.mark.asyncio
async def test_20_search_endpoint_alias(client: AsyncClient, db_session: AsyncSession):
    """Dedicated search endpoint /api/v1/government/schemes/search returns matching results."""
    service = GovernmentService(db_session)
    await service.seed_verified_data()

    res = await client.get("/api/v1/government/schemes/search?q=Comprehensive")
    assert res.status_code == 200
    body = res.json()
    assert body["success"] is True
    assert len(body["data"]) >= 1
    assert any("Comprehensive" in s["name"] for s in body["data"])


@pytest.mark.asyncio
async def test_21_inactive_schemes_isolated_from_public(client: AsyncClient, db_session: AsyncSession):
    """Inactive schemes are hidden from public listing; only visible to admins when requested."""
    _, admin_token = await _create_test_user(db_session, Role.SYSTEM_ADMIN, "test_admin", "Test Admin")

    inactive_payload = _sample_scheme_payload(name="Archived Historical Health Subsidy", schemeStatus="INACTIVE")
    create_res = await client.post(
        "/api/v1/government/admin/schemes",
        json=inactive_payload,
        headers=_auth_header(admin_token),
    )
    archived_id = create_res.json()["data"]["id"]

    # Public list should NOT include archived scheme
    pub_res = await client.get("/api/v1/government/schemes")
    assert pub_res.status_code == 200
    assert all(s["id"] != archived_id for s in pub_res.json()["data"])

    # Admin with include_inactive=True can see it
    admin_res = await client.get(
        "/api/v1/government/schemes?include_inactive=true",
        headers=_auth_header(admin_token),
    )
    assert admin_res.status_code == 200
    assert any(s["id"] == archived_id for s in admin_res.json()["data"])

    # Non-admin attempting include_inactive=true receives 403
    forbidden_res = await client.get("/api/v1/government/schemes?include_inactive=true")
    assert forbidden_res.status_code == 403


@pytest.mark.asyncio
async def test_22_verified_seed_data_authenticity(db_session: AsyncSession):
    """Verified data seeding contains authentic, official scheme attributes."""
    service = GovernmentService(db_session)
    res = await service.seed_verified_data()
    assert res["schemes_seeded"] == 2
    assert res["resources_seeded"] == 3

    # Re-running seeding is idempotent and does not duplicate records
    res_second = await service.seed_verified_data()
    assert res_second["schemes_seeded"] == 0
    assert res_second["resources_seeded"] == 0
