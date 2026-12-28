from datetime import date, timedelta
from decimal import Decimal
import uuid

from app.core.security import create_access_token
from app.models.base import utcnow
from app.models.insurance import InsuranceProvider
from app.models.profiles import Hospital, HospitalType
from app.models.user import Role, User
from app.core.database import SessionLocal
from tests.conftest import auth, signup


async def _provider_and_agent():
    async with SessionLocal() as db:
        agent = User(
            id=uuid.uuid4(),
            email=f"agent-{uuid.uuid4()}@example.com",
            hashed_password="not-used-by-this-test",
            full_name="Insurance Agent",
            role=Role.INSURANCE_AGENT,
        )
        db.add(agent)
        await db.flush()
        provider = InsuranceProvider(
            owner_user_id=agent.id,
            name="Configured Test Insurer",
            verification_status="VERIFIED",
        )
        db.add(provider)
        await db.flush()
        provider_id, agent_id = provider.id, agent.id
        await db.commit()
    return provider_id, create_access_token(agent_id)


async def _policy(client, patient_token, provider_id):
    response = await client.post(
        "/api/v1/insurance/policies",
        headers=auth(patient_token),
        json={
            "providerId": str(provider_id),
            "policyNumber": "POLICY-12345678",
            "policyType": "Family",
            "startDate": date.today().isoformat(),
            "coverageSummary": "Patient-entered coverage summary",
            "coverageDetails": {"hospitalization": True, "pharmacy": False},
        },
    )
    assert response.status_code == 201, response.text
    return response.json()["data"]


async def test_policy_reference_is_masked_and_access_is_patient_scoped(client):
    patient_token = await signup(client, "insurance-owner@example.com")
    other_patient_token = await signup(client, "insurance-other@example.com")
    provider_id, _ = await _provider_and_agent()

    policy = await _policy(client, patient_token, provider_id)
    assert policy["policyNumberReference"] == "****5678"
    assert "POLICY-12345678" not in str(policy)
    assert policy["eligibilityStatus"] == "ACTIVE"
    assert policy["eligibilitySource"] == "PLATFORM_DATES_AND_RECORDED_PROVIDER_STATUS"

    async with SessionLocal() as db:
        stored = await db.get(InsuranceProvider, provider_id)
        assert stored is not None

    denied = await client.get(
        f"/api/v1/insurance/policies/{policy['id']}",
        headers=auth(other_patient_token),
    )
    assert denied.status_code == 404


async def test_claim_submission_agent_transition_and_timeline(client):
    patient_token = await signup(client, "claim-owner@example.com")
    other_patient_token = await signup(client, "claim-other@example.com")
    provider_id, agent_token = await _provider_and_agent()
    policy = await _policy(client, patient_token, provider_id)

    response = await client.post(
        "/api/v1/insurance/claims",
        headers=auth(patient_token),
        json={
            "policyId": policy["id"],
            "claimType": "REIMBURSEMENT",
            "serviceDate": (date.today() - timedelta(days=1)).isoformat(),
            "amount": "125.50",
            "description": "Test claim",
        },
    )
    assert response.status_code == 201, response.text
    claim = response.json()["data"]
    assert claim["status"] == "DRAFT"
    assert claim["decisionSource"] == "PLATFORM_RECORDED"
    assert claim["documentAttachmentAvailable"] is False
    assert claim["documentChecklist"][0]["platformSuggested"] is True

    submitted = await client.post(
        f"/api/v1/insurance/claims/{claim['id']}/submit",
        headers=auth(patient_token),
    )
    assert submitted.status_code == 200
    assert submitted.json()["data"]["status"] == "SUBMITTED"

    forbidden_transition = await client.patch(
        f"/api/v1/insurance/claims/{claim['id']}/status",
        headers=auth(patient_token),
        json={"status": "APPROVED"},
    )
    assert forbidden_transition.status_code == 404

    cross_user = await client.get(
        f"/api/v1/insurance/claims/{claim['id']}",
        headers=auth(other_patient_token),
    )
    assert cross_user.status_code == 404

    reviewed = await client.patch(
        f"/api/v1/insurance/claims/{claim['id']}/status",
        headers={"Authorization": f"Bearer {agent_token}"},
        json={"status": "UNDER_REVIEW"},
    )
    assert reviewed.status_code == 200, reviewed.text
    assert reviewed.json()["data"]["status"] == "UNDER_REVIEW"

    timeline = await client.get(
        f"/api/v1/insurance/claims/{claim['id']}/timeline",
        headers=auth(patient_token),
    )
    assert timeline.status_code == 200
    assert [event["eventType"] for event in timeline.json()["data"]] == [
        "CLAIM_CREATED",
        "CLAIM_SUBMITTED",
        "CLAIM_STATUS_CHANGED",
    ]


async def test_preauthorization_uses_hospital_profile_and_provider_scope(client):
    patient_token = await signup(client, "preauth-owner@example.com")
    provider_id, _ = await _provider_and_agent()
    policy = await _policy(client, patient_token, provider_id)
    async with SessionLocal() as db:
        hospital_admin = User(
            id=uuid.uuid4(),
            email=f"hospital-admin-{uuid.uuid4()}@example.com",
            hashed_password="not-used-by-this-test",
            full_name="Hospital Admin",
            role=Role.HOSPITAL_ADMIN,
        )
        db.add(hospital_admin)
        await db.flush()
        hospital = Hospital(
            name="Configured Test Hospital",
            type=HospitalType.PRIVATE,
            emergency=False,
            departments="",
            admin_user_id=hospital_admin.id,
        )
        db.add(hospital)
        await db.flush()
        hospital_id, hospital_admin_id = hospital.id, hospital_admin.id
        await db.commit()
    hospital_admin_token = create_access_token(hospital_admin_id)

    response = await client.post(
        "/api/v1/insurance/preauthorizations",
        headers=auth(patient_token),
        json={
            "policyId": policy["id"],
            "hospitalId": str(hospital_id),
            "serviceDate": (date.today() + timedelta(days=10)).isoformat(),
            "amount": "500",
        },
    )
    assert response.status_code == 201, response.text
    request = response.json()["data"]
    assert request["hospitalId"] == str(hospital_id)
    assert request["documentAttachmentAvailable"] is False

    submitted = await client.post(
        f"/api/v1/insurance/preauthorizations/{request['id']}/submit",
        headers=auth(patient_token),
    )
    assert submitted.status_code == 200
    decision = await client.patch(
        f"/api/v1/insurance/preauthorizations/{request['id']}/status",
        headers={"Authorization": f"Bearer {hospital_admin_token}"},
        json={"status": "UNDER_REVIEW"},
    )
    assert decision.status_code == 200, decision.text
    assert decision.json()["data"]["status"] == "UNDER_REVIEW"
    hospital_decision = await client.patch(
        f"/api/v1/insurance/preauthorizations/{request['id']}/status",
        headers={"Authorization": f"Bearer {hospital_admin_token}"},
        json={"status": "APPROVED"},
    )
    assert hospital_decision.status_code == 403


async def test_insurance_agent_is_limited_to_assigned_provider(client):
    patient_token = await signup(client, "scope-owner@example.com")
    provider_id, agent_token = await _provider_and_agent()
    policy = await _policy(client, patient_token, provider_id)
    claim_response = await client.post(
        "/api/v1/insurance/claims",
        headers=auth(patient_token),
        json={
            "policyId": policy["id"],
            "claimType": "PHARMACY",
            "serviceDate": date.today().isoformat(),
            "amount": str(Decimal("22.00")),
        },
    )
    claim_id = claim_response.json()["data"]["id"]

    list_response = await client.get(
        "/api/v1/insurance/claims?page=1&limit=1",
        headers={"Authorization": f"Bearer {agent_token}"},
    )
    assert list_response.status_code == 200
    assert [item["id"] for item in list_response.json()["data"]] == [claim_id]
    assert list_response.json()["meta"] == {"page": 1, "limit": 1, "total": 1}
    next_page = await client.get(
        "/api/v1/insurance/claims?page=2&limit=1",
        headers={"Authorization": f"Bearer {agent_token}"},
    )
    assert next_page.status_code == 200
    assert next_page.json()["data"] == []
    assert next_page.json()["meta"]["total"] == 1


async def test_insurance_summary_metrics_and_repository_query(client):
    patient_token = await signup(client, "summary-owner@example.com")
    provider_id, _ = await _provider_and_agent()

    # Initial summary should be empty/zero
    initial_summary = await client.get(
        "/api/v1/insurance/summary",
        headers=auth(patient_token),
    )
    assert initial_summary.status_code == 200
    assert initial_summary.json()["data"] == {
        "activePolicies": 0,
        "totalClaims": 0,
        "pendingClaims": 0,
        "pendingPreauthorizations": 0,
        "expiringPolicies": 0,
    }

    # Add an active policy
    policy = await _policy(client, patient_token, provider_id)

    # Add a claim and submit it
    claim_resp = await client.post(
        "/api/v1/insurance/claims",
        headers=auth(patient_token),
        json={
            "policyId": policy["id"],
            "claimType": "REIMBURSEMENT",
            "serviceDate": (date.today() - timedelta(days=2)).isoformat(),
            "amount": "250.00",
            "description": "Summary test claim",
        },
    )
    assert claim_resp.status_code == 201
    claim = claim_resp.json()["data"]
    submitted_claim = await client.post(
        f"/api/v1/insurance/claims/{claim['id']}/submit",
        headers=auth(patient_token),
    )
    assert submitted_claim.status_code == 200

    # Add a hospital and preauthorization
    async with SessionLocal() as db:
        h_admin = User(
            id=uuid.uuid4(),
            email=f"hosp-admin-{uuid.uuid4()}@example.com",
            hashed_password="not-used-by-this-test",
            full_name="Hospital Admin",
            role=Role.HOSPITAL_ADMIN,
        )
        db.add(h_admin)
        await db.flush()
        hospital = Hospital(
            name="Summary Verification Hospital",
            type=HospitalType.PRIVATE,
            emergency=False,
            departments="",
            admin_user_id=h_admin.id,
        )
        db.add(hospital)
        await db.flush()
        hosp_id = hospital.id
        await db.commit()

    preauth_resp = await client.post(
        "/api/v1/insurance/preauthorizations",
        headers=auth(patient_token),
        json={
            "policyId": policy["id"],
            "hospitalId": str(hosp_id),
            "serviceDate": (date.today() + timedelta(days=5)).isoformat(),
            "amount": "800",
        },
    )
    assert preauth_resp.status_code == 201
    preauth = preauth_resp.json()["data"]
    submitted_preauth = await client.post(
        f"/api/v1/insurance/preauthorizations/{preauth['id']}/submit",
        headers=auth(patient_token),
    )
    assert submitted_preauth.status_code == 200

    # Verify updated summary accurately counts active policies, total & pending claims, pending preauths
    updated_summary = await client.get(
        "/api/v1/insurance/summary",
        headers=auth(patient_token),
    )
    assert updated_summary.status_code == 200
    summary_data = updated_summary.json()["data"]
    assert summary_data["activePolicies"] == 1
    assert summary_data["totalClaims"] == 1
    assert summary_data["pendingClaims"] == 1
    assert summary_data["pendingPreauthorizations"] == 1
    assert summary_data["expiringPolicies"] == 0

