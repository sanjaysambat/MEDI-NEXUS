import uuid
from datetime import datetime

from sqlalchemy import select

from app.core.security import create_access_token
from app.core.database import SessionLocal
from app.models.audit import AuditLog
from app.models.hospital_ext import HospitalService
from app.models.production import GovernmentSchemeRevision
from app.models.profiles import Hospital, HospitalType, Verification
from app.models.user import Role, User
from tests.conftest import auth, signup


async def _admin_headers():
    async with SessionLocal() as db:
        admin = User(
            id=uuid.uuid4(),
            email=f"gov-admin-{uuid.uuid4()}@example.com",
            hashed_password="not-used-by-this-test",
            full_name="Government Catalog Admin",
            role=Role.SYSTEM_ADMIN,
        )
        db.add(admin)
        await db.commit()
    return {"Authorization": f"Bearer {create_access_token(admin.id)}"}


def _scheme_payload(**overrides):
    payload = {
        "name": "Configured public care program",
        "description": "Administrator-entered description",
        "eligibility": "See the official source for authoritative requirements.",
        "benefits": "Benefits have not been independently verified.",
        "category": "preventive care",
        "targetGroup": "Configured target group",
        "stateOrRegion": "Configured region",
        "officialReferenceUrl": "https://example.gov/health/program",
        "verificationStatus": "VERIFIED",
        "lastVerifiedAt": datetime.now().isoformat(),
        "effectiveDate": "2026-01-01",
        "eligibilityRules": {
            "age": {
                "label": "Age",
                "inputType": "number",
                "minimum": 18,
                "maximum": 65,
            },
            "region": {
                "label": "Region",
                "inputType": "text",
                "allowedValues": ["Configured region"],
            },
        },
        "requiredDocuments": [
            {
                "name": "Identity document",
                "officiallyRequired": True,
                "sourceReference": "https://example.gov/health/documents",
            }
        ],
        "applicationGuidance": "Follow the official instructions.",
        "schemeStatus": "ACTIVE",
    }
    payload.update(overrides)
    return payload


async def test_scheme_catalog_search_admin_guard_and_version_history(client):
    patient = await signup(client, "government-catalog-patient@example.com")
    admin_headers = await _admin_headers()

    forbidden = await client.post(
        "/api/v1/government/admin/schemes",
        headers=auth(patient),
        json=_scheme_payload(),
    )
    assert forbidden.status_code == 403

    created = await client.post(
        "/api/v1/government/admin/schemes",
        headers=admin_headers,
        json=_scheme_payload(),
    )
    assert created.status_code == 201, created.text
    scheme = created.json()["data"]
    assert scheme["verificationStatus"] == "VERIFIED"
    assert scheme["version"] == 1
    assert scheme["requiredDocuments"][0]["officiallyRequired"] is True

    filtered = await client.get(
        "/api/v1/government/schemes?search=public&category=preventive%20care&region=configured",
        headers=auth(patient),
    )
    assert filtered.status_code == 200
    assert [item["id"] for item in filtered.json()["data"]] == [scheme["id"]]
    assert filtered.json()["meta"]["total"] == 1

    updated = await client.put(
        f"/api/v1/government/admin/schemes/{scheme['id']}",
        headers=admin_headers,
        json=_scheme_payload(description="Updated sourced description"),
    )
    assert updated.status_code == 200, updated.text
    assert updated.json()["data"]["version"] == 2
    history = await client.get(
        f"/api/v1/government/schemes/{scheme['id']}/revisions",
        headers=auth(patient),
    )
    assert history.status_code == 200
    assert [item["version"] for item in history.json()["data"]] == [2, 1]

    async with SessionLocal() as db:
        revisions = list(
            (
                await db.execute(
                    select(GovernmentSchemeRevision).where(
                        GovernmentSchemeRevision.scheme_id == uuid.UUID(scheme["id"])
                    )
                )
            ).scalars()
        )
        actions = list(
            (
                await db.execute(
                    select(AuditLog.action).where(AuditLog.entity_id == scheme["id"])
                )
            ).scalars()
        )
    assert len(revisions) == 2
    assert "SCHEME_CREATED" in actions
    assert "SCHEME_VERIFIED" in actions
    assert "SCHEME_UPDATED" in actions


async def test_eligibility_estimate_is_non_definitive_and_does_not_store_answers(client):
    patient = await signup(client, "government-eligibility@example.com")
    admin_headers = await _admin_headers()
    created = await client.post(
        "/api/v1/government/admin/schemes",
        headers=admin_headers,
        json=_scheme_payload(),
    )
    scheme_id = created.json()["data"]["id"]

    missing = await client.post(
        f"/api/v1/government/schemes/{scheme_id}/eligibility-check",
        headers=auth(patient),
        json={"inputs": {"age": 30}},
    )
    assert missing.status_code == 200
    assert missing.json()["data"]["result"] == "MORE_INFORMATION_NEEDED"
    assert missing.json()["data"]["officialVerificationRequired"] is True
    assert missing.json()["data"]["inputsStored"] is False

    matched = await client.post(
        f"/api/v1/government/schemes/{scheme_id}/eligibility-check",
        headers=auth(patient),
        json={"inputs": {"age": 30, "region": "Configured region"}},
    )
    assert matched.json()["data"]["result"] == "POTENTIALLY_ELIGIBLE"

    unmatched = await client.post(
        f"/api/v1/government/schemes/{scheme_id}/eligibility-check",
        headers=auth(patient),
        json={"inputs": {"age": 17, "region": "Configured region"}},
    )
    assert unmatched.json()["data"]["result"] == "NOT_MATCHED"

    async with SessionLocal() as db:
        eligibility_event = (
            await db.execute(
                select(AuditLog)
                .where(
                    AuditLog.action == "ELIGIBILITY_CHECKED",
                    AuditLog.entity_id == scheme_id,
                )
                .order_by(AuditLog.created_at.desc())
                .limit(1)
            )
        ).scalar_one()
    assert eligibility_event.log_metadata == {"result": "NOT_MATCHED"}
    assert "region" not in str(eligibility_event.log_metadata)


async def test_scheme_verification_requires_source_and_requirement_source(client):
    admin_headers = await _admin_headers()
    no_source = _scheme_payload(
        officialReferenceUrl=None,
        verificationStatus="UNVERIFIED",
        lastVerifiedAt=None,
        requiredDocuments=[
            {"name": "Proof of identity", "officiallyRequired": True}
        ],
    )
    invalid = await client.post(
        "/api/v1/government/admin/schemes",
        headers=admin_headers,
        json=no_source,
    )
    assert invalid.status_code == 422

    valid_payload = _scheme_payload(
        officialReferenceUrl=None,
        verificationStatus="UNVERIFIED",
        lastVerifiedAt=None,
    )
    created = await client.post(
        "/api/v1/government/admin/schemes",
        headers=admin_headers,
        json=valid_payload,
    )
    scheme_id = created.json()["data"]["id"]
    verification = await client.patch(
        f"/api/v1/government/admin/schemes/{scheme_id}/verification",
        headers=admin_headers,
        json={"verificationStatus": "VERIFIED", "lastVerifiedAt": datetime.now().isoformat()},
    )
    assert verification.status_code == 400


async def test_government_hospitals_use_verified_existing_hospital_profiles(client):
    patient = await signup(client, "government-hospitals@example.com")
    async with SessionLocal() as db:
        government = Hospital(
            name="Verified Public Hospital",
            type=HospitalType.GOVERNMENT,
            city="Example City",
            state="Example State",
            departments="Cardiology",
            emergency=True,
            verification=Verification.VERIFIED,
        )
        private = Hospital(
            name="Private Hospital",
            type=HospitalType.PRIVATE,
            city="Example City",
            state="Example State",
            departments="Cardiology",
            emergency=True,
            verification=Verification.VERIFIED,
        )
        unverified = Hospital(
            name="Unverified Public Hospital",
            type=HospitalType.GOVERNMENT,
            city="Example City",
            state="Example State",
            departments="Cardiology",
            emergency=True,
            verification=Verification.PENDING,
        )
        db.add_all([government, private, unverified])
        await db.flush()
        service = HospitalService(
            hospital_id=government.id,
            service_type="clinic",
            name="Cardiology clinic",
            description="Configured hospital service",
            is_active=True,
        )
        db.add(service)
        government_id = str(government.id)
        await db.commit()

    response = await client.get(
        "/api/v1/government/hospitals?city=Example&department_or_service=Cardiology&emergency=true",
        headers=auth(patient),
    )
    assert response.status_code == 200, response.text
    results = response.json()["data"]
    assert [item["id"] for item in results] == [government_id]
    assert results[0]["type"] == "GOVERNMENT"
    assert results[0]["emergency"] is True

    general_hospitals = await client.get(
        "/api/v1/hospitals?type=GOVERNMENT&city=Example",
    )
    assert general_hospitals.status_code == 200
    assert all(item["type"] == "GOVERNMENT" for item in general_hospitals.json()["data"])


async def test_government_schemes_list_statutory_and_custom_serialization(client):
    patient = await signup(client, "gov-serialization-patient@example.com")
    admin_headers = await _admin_headers()

    # 1. Test listing existing schemes (including seeded statutory schemes)
    response = await client.get(
        "/api/v1/government/schemes",
        headers=auth(patient),
    )
    assert response.status_code == 200, response.text
    schemes = response.json()["data"]
    assert isinstance(schemes, list)

    # If seeded schemes exist, verify eligibility_rules are preserved without losing information
    pmjay = next((s for s in schemes if "PM-JAY" in s["name"]), None)
    if pmjay is not None:
        rules = pmjay.get("eligibilityRules")
        assert rules is not None
        assert "requiresAadhaar" in rules
        assert rules["requiresAadhaar"] is True
        assert "universalSeniorCitizenAge" in rules
        assert rules["universalSeniorCitizenAge"] == 70

    # 2. Test creating and listing a scheme with custom criteria and ensure both structured and scalar rules serialize
    custom_payload = _scheme_payload(
        name="Statutory Hybrid Welfare Scheme",
        eligibilityRules={
            "age": {
                "label": "Age",
                "inputType": "number",
                "minimum": 21,
                "maximum": 60,
            },
            "requiresAadhaar": True,
            "statutoryOrder": "G.O. 123",
        },
    )
    create_resp = await client.post(
        "/api/v1/government/admin/schemes",
        headers=admin_headers,
        json=custom_payload,
    )
    assert create_resp.status_code == 201, create_resp.text
    created_scheme = create_resp.json()["data"]
    assert created_scheme["name"] == "Statutory Hybrid Welfare Scheme"
    assert created_scheme["eligibilityRules"]["requiresAadhaar"] is True
    assert created_scheme["eligibilityRules"]["statutoryOrder"] == "G.O. 123"
    assert created_scheme["eligibilityRules"]["age"]["label"] == "Age"

    # Verify fetching it individually
    get_resp = await client.get(
        f"/api/v1/government/schemes/{created_scheme['id']}",
        headers=auth(patient),
    )
    assert get_resp.status_code == 200
    assert get_resp.json()["data"]["eligibilityRules"]["requiresAadhaar"] is True

