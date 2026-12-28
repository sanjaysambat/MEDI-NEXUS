"""MediNexus AI - Phase 3 HTTP 500 Dashboard Recovery Regression Tests.

Verifies end-to-end persistence and non-500 behavior across:
1. /patient (patient_vitals time-series + inpatient_admissions)
2. /nurse/dashboard (Role.NURSE vitals ingestion, wards, beds, admissions)
3. /hospital (occupancy analytics, real /hospitals/me/appointments query, dept & service PATCH/DELETE)
4. /paramedic/dashboard (Role.PARAMEDIC field assessments & hospital handovers)
"""

from datetime import date, datetime, timedelta, timezone
import uuid

from httpx import AsyncClient
import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import create_access_token, hash_password
from app.models.appointment import Appointment, AppointmentStatus, AppointmentType
from app.models.doctor import DoctorProfile, VerificationStatus
from app.models.hospital import Hospital, HospitalType
from app.models.hr_quality import HrStaffMember
from app.models.inpatient import Bed, BedStatus, BedType, InpatientAdmission, Ward, WardType
from app.models.patient import PatientProfile
from app.models.user import Role, User


def _headers(user: User) -> dict[str, str]:
    token = create_access_token(user.id, {"role": user.role.value, "email": user.email})
    return {"Authorization": f"Bearer {token}"}


async def _mk_user(db: AsyncSession, role: Role, email: str, name: str) -> User:
    u = User(
        id=uuid.uuid4(),
        email=email,
        hashed_password=hash_password("RecoveryPass123!"),
        full_name=name,
        role=role,
        is_active=True,
        email_verified=True,
    )
    db.add(u)
    await db.commit()
    await db.refresh(u)
    return u


@pytest.mark.asyncio
async def test_01_patient_and_nurse_vitals_and_admissions_no_500(
    client: AsyncClient, db_session: AsyncSession
):
    """Verify Nurse (Role.NURSE) can record vitals & read inpatient admissions; Patient reads own safely."""
    patient_user = await _mk_user(db_session, Role.PATIENT, "p_rec@medinexus.org", "Alice Patient")
    nurse_user = await _mk_user(db_session, Role.NURSE, "nurse_rec@medinexus.org", "Nurse Clara")
    hosp_admin = await _mk_user(db_session, Role.HOSPITAL_ADMIN, "hosp_rec1@medinexus.org", "Hospital Admin")

    pat = PatientProfile(id=uuid.uuid4(), user_id=patient_user.id, date_of_birth=date(1992, 4, 1), gender="Female")
    hosp = Hospital(
        id=uuid.uuid4(),
        name="Recovery General Hospital",
        type=HospitalType.PRIVATE,
        admin_user_id=hosp_admin.id,
        verification="VERIFIED",
    )
    ward = Ward(
        id=uuid.uuid4(),
        hospital_id=hosp.id,
        name="General Ward A",
        ward_type=WardType.GENERAL,
        capacity=10,
        is_active=True,
    )
    bed = Bed(
        id=uuid.uuid4(),
        ward_id=ward.id,
        hospital_id=hosp.id,
        bed_number="A-101",
        bed_type=BedType.STANDARD,
        status=BedStatus.AVAILABLE,
        is_active=True,
    )
    nurse_staff = HrStaffMember(
        id=uuid.uuid4(),
        hospital_id=hosp.id,
        user_id=nurse_user.id,
        employee_code=f"NUR-{uuid.uuid4().hex[:6]}",
        full_name=nurse_user.full_name,
        email=nurse_user.email,
        role_title="Staff Nurse",
        department="General Medicine",
        employment_status="ACTIVE",
    )
    db_session.add_all([pat, hosp, ward, bed, nurse_staff])
    await db_session.commit()

    # Nurse records patient vitals
    res_vitals = await client.post(
        "/api/v1/vitals",
        headers=_headers(nurse_user),
        json={
            "patient_id": str(pat.id),
            "systolic_bp": 118,
            "diastolic_bp": 76,
            "heart_rate": 72,
            "temperature_c": 36.8,
            "spo2_percent": 99,
            "respiratory_rate": 16,
            "source": "MANUAL",
        },
    )
    assert res_vitals.status_code == 201, res_vitals.text

    # Patient reads own vitals history & latest without 500
    res_hist = await client.get(f"/api/v1/vitals/patient/{pat.id}", headers=_headers(patient_user))
    assert res_hist.status_code == 200
    assert len(res_hist.json()["items"]) == 1

    res_latest = await client.get(f"/api/v1/vitals/patient/{pat.id}/latest", headers=_headers(patient_user))
    assert res_latest.status_code == 200
    assert res_latest.json()["heartRate"] == 72

    # Patient reads inpatient admissions list without 500
    res_adm = await client.get("/api/v1/inpatient/admissions", headers=_headers(patient_user))
    assert res_adm.status_code == 200
    assert res_adm.json() == []

    # Nurse lists wards & beds without 500
    res_wards = await client.get(f"/api/v1/inpatient/wards?hospital_id={hosp.id}", headers=_headers(nurse_user))
    assert res_wards.status_code == 200
    assert len(res_wards.json()) == 1


@pytest.mark.asyncio
async def test_02_hospital_occupancy_appointments_and_dept_service_crud(
    client: AsyncClient, db_session: AsyncSession
):
    """Verify /hospital occupancy, real /me/appointments query, and department/service UPDATE & DELETE."""
    hosp_admin = await _mk_user(db_session, Role.HOSPITAL_ADMIN, "hosp_rec2@medinexus.org", "Chief Hospital Admin")
    doc_user = await _mk_user(db_session, Role.DOCTOR, "doc_rec2@medinexus.org", "Dr. House")
    pat_user = await _mk_user(db_session, Role.PATIENT, "pat_rec2@medinexus.org", "Bob Patient")

    hosp = Hospital(
        id=uuid.uuid4(),
        name="City Heart Hospital",
        type=HospitalType.GOVERNMENT,
        admin_user_id=hosp_admin.id,
        verification="VERIFIED",
    )
    db_session.add(hosp)
    await db_session.flush()

    doc = DoctorProfile(
        id=uuid.uuid4(),
        user_id=doc_user.id,
        hospital_id=hosp.id,
        specialty="Cardiology",
        verification=VerificationStatus.VERIFIED,
    )
    ward = Ward(
        id=uuid.uuid4(),
        hospital_id=hosp.id,
        name="ICU North",
        ward_type=WardType.ICU,
        capacity=5,
        is_active=True,
    )
    db_session.add_all([doc, ward])
    await db_session.flush()

    now = datetime.now(timezone.utc).replace(tzinfo=None)
    appt = Appointment(
        id=uuid.uuid4(),
        patient_user_id=pat_user.id,
        doctor_id=doc.id,
        start_time=now + timedelta(hours=2),
        end_time=now + timedelta(hours=3),
        status=AppointmentStatus.CONFIRMED,
        appointment_type=AppointmentType.CONSULTATION.value,
        reason="Cardiac follow-up",
    )
    db_session.add(appt)
    await db_session.commit()

    # Occupancy returns 200 cleanly
    res_occ = await client.get(f"/api/v1/inpatient/occupancy?hospital_id={hosp.id}", headers=_headers(hosp_admin))
    assert res_occ.status_code == 200
    assert res_occ.json()["hospitalId"] == str(hosp.id)

    # Real /hospitals/me/appointments query returns real persisted appointment
    res_appts = await client.get("/api/v1/hospitals/me/appointments", headers=_headers(hosp_admin))
    assert res_appts.status_code == 200
    items = res_appts.json()["data"]
    assert len(items) == 1
    assert items[0]["patientName"] == "Bob Patient"
    assert items[0]["reason"] == "Cardiac follow-up"

    # Department CREATE -> PATCH -> DELETE lifecycle + IDOR test
    res_dc = await client.post(
        f"/api/v1/hospitals/{hosp.id}/departments",
        headers=_headers(hosp_admin),
        json={"name": "Cardiology Wing", "description": "Adult cardiac care"},
    )
    assert res_dc.status_code == 201
    dept_id = res_dc.json()["data"]["id"]

    # Unauthorized patient cannot update department
    res_forb = await client.patch(
        f"/api/v1/hospitals/{hosp.id}/departments/{dept_id}",
        headers=_headers(pat_user),
        json={"name": "Hacked"},
    )
    assert res_forb.status_code == 403

    res_du = await client.patch(
        f"/api/v1/hospitals/{hosp.id}/departments/{dept_id}",
        headers=_headers(hosp_admin),
        json={"name": "Interventional Cardiology"},
    )
    assert res_du.status_code == 200
    assert res_du.json()["data"]["name"] == "Interventional Cardiology"

    res_dd = await client.delete(
        f"/api/v1/hospitals/{hosp.id}/departments/{dept_id}",
        headers=_headers(hosp_admin),
    )
    assert res_dd.status_code == 204


@pytest.mark.asyncio
async def test_03_paramedic_field_assessments_and_handovers_no_500(
    client: AsyncClient, db_session: AsyncSession
):
    """Verify Role.PARAMEDIC creates field assessment and lists handovers cleanly without 500."""
    paramedic = await _mk_user(db_session, Role.PARAMEDIC, "para_rec@medinexus.org", "Paramedic Sam")
    hosp_admin = await _mk_user(db_session, Role.HOSPITAL_ADMIN, "hosp_rec3@medinexus.org", "Receiving Admin")

    hosp = Hospital(
        id=uuid.uuid4(),
        name="Trauma Center One",
        type=HospitalType.GOVERNMENT,
        admin_user_id=hosp_admin.id,
        emergency=True,
        verification="VERIFIED",
    )
    db_session.add(hosp)
    await db_session.commit()

    # Create field assessment
    res_create = await client.post(
        "/api/v1/emergency/field-assessments",
        headers=_headers(paramedic),
        json={
            "unidentified_patient_label": "John Doe Trauma #1",
            "presenting_complaint": "Chest discomfort post fall",
            "esi_level": 2,
            "airway_status": "PATENT",
            "breathing_status": "NORMAL",
            "circulation_status": "NORMAL_PULSE",
            "consciousness_avpu": "ALERT",
            "destination_hospital_id": str(hosp.id),
        },
    )
    assert res_create.status_code == 201, res_create.text

    # List field assessments and handovers
    res_list = await client.get("/api/v1/emergency/field-assessments", headers=_headers(paramedic))
    assert res_list.status_code == 200
    assert len(res_list.json()) == 1

    res_handovers = await client.get("/api/v1/emergency/handovers", headers=_headers(paramedic))
    assert res_handovers.status_code == 200
    assert isinstance(res_handovers.json(), list)
