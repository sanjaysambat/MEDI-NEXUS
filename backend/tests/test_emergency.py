import uuid
from datetime import timedelta

from sqlalchemy import select

from app.core.database import SessionLocal
from app.core.security import create_access_token
from app.models.audit import AuditLog
from app.models.emergency import (
    AmbulanceService,
    BloodAvailability,
    BloodBank,
    EmergencyAccessGrant,
    EmergencyPatientInfo,
)
from app.models.profiles import DoctorProfile, Hospital, HospitalType, Verification
from app.models.user import Role, User
from app.models.base import utcnow
from tests.conftest import auth, signup


async def _admin_headers():
    async with SessionLocal() as db:
        admin = User(
            id=uuid.uuid4(),
            email=f"emergency-admin-{uuid.uuid4()}@example.com",
            hashed_password="not-used-by-this-test",
            full_name="Emergency Directory Admin",
            role=Role.SYSTEM_ADMIN,
        )
        db.add(admin)
        await db.commit()
    return {"Authorization": f"Bearer {create_access_token(admin.id)}"}


async def _verified_doctor_headers():
    async with SessionLocal() as db:
        doctor_user = User(
            id=uuid.uuid4(),
            email=f"verified-doctor-{uuid.uuid4()}@example.com",
            hashed_password="not-used-by-this-test",
            full_name="Verified Emergency Doctor",
            role=Role.DOCTOR,
        )
        db.add(doctor_user)
        await db.flush()
        doctor = DoctorProfile(
            user_id=doctor_user.id,
            specialty="Emergency Medicine",
            verification=Verification.VERIFIED,
        )
        db.add(doctor)
        doctor_id = doctor.id
        await db.commit()
    return doctor_id, {"Authorization": f"Bearer {create_access_token(doctor_user.id)}"}


async def test_emergency_hospital_finder_only_uses_verified_emergency_hospitals(client):
    async with SessionLocal() as db:
        verified = Hospital(
            name="Verified Emergency Centre",
            type=HospitalType.GOVERNMENT,
            city="North City",
            state="North",
            latitude=40.0,
            longitude=-73.0,
            departments="Emergency,Trauma",
            emergency=True,
            phone="+15551234567",
            verification=Verification.VERIFIED,
        )
        outside_radius = Hospital(
            name="Verified Nearby Bounding-Box Centre",
            type=HospitalType.PRIVATE,
            city="North City",
            state="North",
            latitude=40.17,
            longitude=-72.82,
            emergency=True,
            verification=Verification.VERIFIED,
        )
        no_emergency = Hospital(
            name="Verified No Emergency Centre",
            type=HospitalType.PRIVATE,
            city="North City",
            emergency=False,
            verification=Verification.VERIFIED,
        )
        unverified = Hospital(
            name="Unverified Emergency Centre",
            type=HospitalType.PRIVATE,
            city="North City",
            emergency=True,
            verification=Verification.PENDING,
        )
        db.add_all([verified, outside_radius, no_emergency, unverified])
        await db.flush()
        verified_id = str(verified.id)
        await db.commit()

    response = await client.get(
        "/api/v1/emergency/hospitals?latitude=40&longitude=-73&radius_km=20"
    )
    assert response.status_code == 200, response.text
    data = response.json()["data"]
    assert len(data) == 1
    assert data[0]["id"] == verified_id
    assert data[0]["emergencyAvailable"] is True
    assert data[0]["distanceKm"] == 0
    assert data[0]["phone"] == "+15551234567"

    incomplete = await client.get("/api/v1/emergency/hospitals?latitude=40")
    assert incomplete.status_code == 400


async def test_patient_emergency_profile_and_contact_data_are_scoped(client):
    patient_token = await signup(client, "emergency-profile-owner@example.com")
    other_patient = await signup(client, "emergency-profile-other@example.com")
    denied = await client.get("/api/v1/emergency/profile")
    assert denied.status_code == 401

    response = await client.patch(
        "/api/v1/emergency/profile",
        headers=auth(patient_token),
        json={
            "bloodGroup": "O+",
            "allergies": "Patient-provided allergy",
            "currentMedications": "Patient-provided medication",
            "majorConditions": "Patient-provided condition",
            "emergencyNotes": "Patient-provided note",
            "contacts": [
                {
                    "name": "Emergency Contact",
                    "relationship": "Family",
                    "phone": "+1 (555) 123-4567",
                    "priority": 1,
                }
            ],
        },
    )
    assert response.status_code == 200, response.text
    profile = response.json()["data"]
    assert profile["bloodGroup"] == "O+"
    assert profile["source"] == "PATIENT_PROVIDED"
    assert profile["contacts"][0]["phone"] == "+1 (555) 123-4567"

    duplicate_priorities = await client.patch(
        "/api/v1/emergency/profile",
        headers=auth(patient_token),
        json={
            "contacts": [
                {"name": "First Person", "phone": "5551111111", "priority": 1},
                {"name": "Second Person", "phone": "5552222222", "priority": 1},
            ]
        },
    )
    assert duplicate_priorities.status_code == 400

    cross_access = await client.get(
        "/api/v1/emergency/profile",
        headers=auth(other_patient),
    )
    assert cross_access.status_code == 200
    assert cross_access.json()["data"]["allergies"] is None


async def test_break_glass_requires_verified_role_reason_expires_and_audits(client):
    patient_token = await signup(client, "break-glass-patient@example.com")
    await client.patch(
        "/api/v1/emergency/profile",
        headers=auth(patient_token),
        json={
            "bloodGroup": "AB-",
            "allergies": "Patient allergy",
            "emergencyNotes": "Do not include this in staff break-glass profile",
            "contacts": [{"name": "Contact", "phone": "5551234567", "priority": 1}],
        },
    )
    async with SessionLocal() as db:
        patient_id = (await db.scalar(select(EmergencyPatientInfo.patient_id)))
        profile = await db.execute(
            select(User.id).where(User.email == "break-glass-patient@example.com")
        )
        patient_user_id = profile.scalar_one()
        from app.models.profiles import PatientProfile

        patient = await db.scalar(
            select(PatientProfile).where(PatientProfile.user_id == patient_user_id)
        )
        patient_id = patient.id

    _, doctor_headers = await _verified_doctor_headers()
    invalid_role = await client.post(
        "/api/v1/emergency/access",
        headers=auth(patient_token),
        json={"patientId": str(patient_id), "reason": "Patient cannot grant staff access"},
    )
    assert invalid_role.status_code == 403

    too_short = await client.post(
        "/api/v1/emergency/access",
        headers=doctor_headers,
        json={"patientId": str(patient_id), "reason": "urgent"},
    )
    assert too_short.status_code == 422

    grant_response = await client.post(
        "/api/v1/emergency/access",
        headers=doctor_headers,
        json={
            "patientId": str(patient_id),
            "reason": "Immediate emergency treatment needs allergy information",
        },
    )
    assert grant_response.status_code == 201, grant_response.text
    grant_id = grant_response.json()["data"]["id"]

    duplicate = await client.post(
        "/api/v1/emergency/access",
        headers=doctor_headers,
        json={
            "patientId": str(patient_id),
            "reason": "Duplicate emergency request should be blocked",
        },
    )
    assert duplicate.status_code == 409

    access = await client.get(
        f"/api/v1/emergency/access/{grant_id}/profile",
        headers=doctor_headers,
    )
    assert access.status_code == 200, access.text
    profile = access.json()["data"]["profile"]
    assert profile["bloodGroup"] == "AB-"
    assert profile["allergies"] == "Patient allergy"
    assert profile["emergencyNotes"] is None
    assert len(profile["contacts"]) == 1

    async with SessionLocal() as db:
        grant_event = (
            await db.execute(
                select(AuditLog).where(
                    AuditLog.action == "EMERGENCY_ACCESS_GRANTED",
                    AuditLog.entity_id == grant_id,
                )
            )
        ).scalar_one()
        used_event = (
            await db.execute(
                select(AuditLog).where(
                    AuditLog.action == "EMERGENCY_ACCESS_USED",
                    AuditLog.entity_id == grant_id,
                )
            )
        ).scalar_one()
        grant = await db.get(EmergencyAccessGrant, uuid.UUID(grant_id))
        assert grant is not None
        grant.expires_at = utcnow() - timedelta(seconds=1)
        await db.commit()
    assert grant_event.log_metadata["reason"].startswith("Immediate emergency")
    assert used_event.log_metadata == {"scope": "MINIMAL_EMERGENCY_PROFILE"}

    expired = await client.get(
        f"/api/v1/emergency/access/{grant_id}/profile",
        headers=doctor_headers,
    )
    assert expired.status_code == 410
    async with SessionLocal() as db:
        expired_event = (
            await db.execute(
                select(AuditLog).where(
                    AuditLog.action == "EMERGENCY_ACCESS_EXPIRED",
                    AuditLog.entity_id == grant_id,
                )
            )
        ).scalar_one()
    assert expired_event.log_metadata == {"scope": "MINIMAL_EMERGENCY_PROFILE"}


async def test_ambulance_and_blood_bank_listing_marks_stale_availability(client):
    admin_headers = await _admin_headers()
    patient = await signup(client, "emergency-resource-viewer@example.com")
    now = utcnow()

    ambulance_response = await client.post(
        "/api/v1/emergency/admin/ambulances",
        headers=admin_headers,
        json={
            "providerName": "Configured Ambulance Provider",
            "serviceType": "Provider-configured type",
            "contactPhone": "+15551234567",
            "officialReferenceUrl": "https://example.gov/emergency/ambulance",
            "city": "North City",
            "latitude": 40,
            "longitude": -73,
            "availabilityStatus": "AVAILABLE",
            "availabilityUpdatedAt": (now - timedelta(hours=2)).isoformat(),
            "verificationStatus": "VERIFIED",
        },
    )
    assert ambulance_response.status_code == 201, ambulance_response.text
    ambulance = ambulance_response.json()["data"]
    assert ambulance["availabilityStatus"] == "STALE"
    assert ambulance["dispatchIntegrationAvailable"] is False
    assert ambulance["activeStatus"] is True

    ambulance_admin_list = await client.get(
        "/api/v1/emergency/admin/ambulances",
        headers=admin_headers,
    )
    assert ambulance_admin_list.status_code == 200
    assert ambulance_admin_list.json()["data"][0]["id"] == ambulance["id"]

    bank_response = await client.post(
        "/api/v1/emergency/admin/blood-banks",
        headers=admin_headers,
        json={
            "name": "Configured Blood Bank",
            "city": "North City",
            "phone": "+15557654321",
            "officialReferenceUrl": "https://example.gov/health/blood",
            "verificationStatus": "VERIFIED",
        },
    )
    assert bank_response.status_code == 201, bank_response.text
    bank_id = bank_response.json()["data"]["id"]
    bank_admin_list = await client.get(
        "/api/v1/emergency/admin/blood-banks",
        headers=admin_headers,
    )
    assert bank_admin_list.status_code == 200
    assert bank_admin_list.json()["data"][0]["id"] == bank_id

    availability = await client.post(
        f"/api/v1/emergency/admin/blood-banks/{bank_id}/availability",
        headers=admin_headers,
        json={
            "bloodGroup": "O+",
            "componentType": "Packed RBC",
            "availabilityStatus": "AVAILABLE",
            "availabilityUpdatedAt": (now - timedelta(hours=2)).isoformat(),
            "verificationStatus": "VERIFIED",
        },
    )
    assert availability.status_code == 200, availability.text
    assert availability.json()["data"]["availabilityStatus"] == "STALE"

    listing = await client.get(
        "/api/v1/emergency/blood-banks?blood_group=O%2B&component_type=Packed",
    )
    assert listing.status_code == 200, listing.text
    assert len(listing.json()["data"]) == 1
    result = listing.json()["data"][0]
    assert result["bank"]["id"] == bank_id
    assert result["availability"][0]["availabilityStatus"] == "STALE"
    assert "stock" not in str(result).lower()

    ambulance_listing = await client.get("/api/v1/emergency/ambulances?city=North")
    assert ambulance_listing.status_code == 200
    assert ambulance_listing.json()["data"][0]["availabilityStatus"] == "STALE"

    forbidden = await client.post(
        "/api/v1/emergency/admin/blood-banks",
        headers=auth(patient),
        json={"name": "Should not create", "verificationStatus": "UNVERIFIED"},
    )
    assert forbidden.status_code == 403
    forbidden_list = await client.get(
        "/api/v1/emergency/admin/blood-banks",
        headers=auth(patient),
    )
    assert forbidden_list.status_code == 403


async def test_unverified_and_unknown_emergency_inventory_is_not_exposed(client):
    async with SessionLocal() as db:
        bank = BloodBank(
            name="Unverified bank",
            verification_status="UNVERIFIED",
            active_status=True,
        )
        db.add(bank)
        await db.flush()
        item = BloodAvailability(
            blood_bank_id=bank.id,
            blood_group="O+",
            component_type="Plasma",
            availability_status="AVAILABLE",
            availability_updated_at=utcnow(),
            verification_status="VERIFIED",
        )
        db.add(item)
        ambulance = AmbulanceService(
            provider_name="Unverified ambulance",
            service_type="Unconfigured",
            availability_status="AVAILABLE",
            availability_updated_at=utcnow(),
            verification_status="UNVERIFIED",
            active_status=True,
        )
        db.add(ambulance)
        await db.commit()

    banks = await client.get("/api/v1/emergency/blood-banks")
    ambulances = await client.get("/api/v1/emergency/ambulances")
    assert banks.status_code == 200 and banks.json()["data"] == []
    assert ambulances.status_code == 200 and ambulances.json()["data"] == []
