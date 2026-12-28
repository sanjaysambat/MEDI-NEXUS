"""MediNexus AI P2 Phase 2 - Transaction Safety, Concurrency, Rollback & Constraint Tests.

Note: In-memory SQLite (StaticPool) shares a single connection without row-level FOR UPDATE
locks, so asyncio.gather across sessions on StaticPool raises loop/mutex contention. This
pytest suite tests atomic SQL mutations, negative-stock guards, duplicate dispense & slot
prevention, constraint rollbacks, and audit persistence cleanly on SQLite; true parallel
asyncio.gather multi-connection row locking is separately verified against PostgreSQL 18.6
in an isolated disposable database.
"""

from datetime import date, datetime, timedelta, timezone
import uuid

from httpx import AsyncClient
import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import create_access_token, hash_password
from app.models.appointment import Appointment
from app.models.audit import AuditLog
from app.models.doctor import DoctorProfile, VerificationStatus
from app.models.patient import PatientProfile
from app.models.pharmacy import Medicine, PharmacyInventory
from app.models.prescription import Prescription
from app.models.prescription_item import PrescriptionItem
from app.models.user import Role, User


def _hdr(user: User) -> dict[str, str]:
    return {"Authorization": f"Bearer {create_access_token(user.id)}"}


async def _mk_user(db: AsyncSession, role: Role, email: str, name: str) -> User:
    u = User(
        id=uuid.uuid4(),
        email=email,
        hashed_password=hash_password("StrongTestPass!99"),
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
async def test_atomic_pharmacy_stock_updates_and_negative_guard(
    client: AsyncClient, db_session: AsyncSession
):
    """Atomic stock additions, signed adjustments, and negative-stock rejection keep balances exact."""
    pharm_admin = await _mk_user(db_session, Role.PHARMACY_ADMIN, "p2_ph_conc@medinexus.org", "Conc Pharm")
    create_ph = await client.post(
        "/api/v1/pharmacy",
        headers=_hdr(pharm_admin),
        json={"name": "Conc Pharmacy", "registration_number": f"CPH-{uuid.uuid4().hex[:6]}", "city": "Chennai"},
    )
    assert create_ph.status_code == 201
    pharmacy_id = create_ph.json()["id"]

    med = Medicine(
        id=uuid.uuid4(),
        name="Metformin 500mg",
        generic_name="Metformin",
        strength="500mg",
        dosage_form="Tablet",
        prescription_required=True,
    )
    db_session.add(med)
    await db_session.commit()

    init_res = await client.post(
        f"/api/v1/pharmacy/{pharmacy_id}/inventory",
        headers=_hdr(pharm_admin),
        json={"medicine_id": str(med.id), "quantity": 10, "reason": "Initial seed"},
    )
    assert init_res.status_code == 201
    inv_id = init_res.json()["id"]

    for qty in (5, 7, 8):
        r = await client.post(
            f"/api/v1/pharmacy/{pharmacy_id}/inventory",
            headers=_hdr(pharm_admin),
            json={"medicine_id": str(med.id), "quantity": qty},
        )
        assert r.status_code == 201

    inv_after = await client.get(f"/api/v1/pharmacy/{pharmacy_id}/inventory", headers=_hdr(pharm_admin))
    assert inv_after.json()[0]["stock_quantity"] == 30

    d1 = await client.patch(
        f"/api/v1/pharmacy/{pharmacy_id}/inventory/{inv_id}",
        headers=_hdr(pharm_admin),
        json={"quantity_delta": -20, "reason": "Deduction 1"},
    )
    assert d1.status_code == 200
    d2 = await client.patch(
        f"/api/v1/pharmacy/{pharmacy_id}/inventory/{inv_id}",
        headers=_hdr(pharm_admin),
        json={"quantity_delta": -20, "reason": "Deduction 2 (would go negative)"},
    )
    assert d2.status_code == 422

    inv_final = await client.get(f"/api/v1/pharmacy/{pharmacy_id}/inventory", headers=_hdr(pharm_admin))
    assert inv_final.json()[0]["stock_quantity"] == 10


@pytest.mark.asyncio
async def test_atomic_prescription_dispensing_and_duplicate_prevention(
    client: AsyncClient, db_session: AsyncSession
):
    """Atomic dispense succeeds once, deducts inventory once, and rejects duplicate dispense."""
    pharm_admin = await _mk_user(db_session, Role.PHARMACY_ADMIN, "p2_disp_conc@medinexus.org", "Disp Pharm")
    doc_user = await _mk_user(db_session, Role.DOCTOR, "p2_doc_disp@medinexus.org", "Dr. Disp")
    pat_user = await _mk_user(db_session, Role.PATIENT, "p2_pat_disp@medinexus.org", "Pat Disp")

    doc_prof = DoctorProfile(
        id=uuid.uuid4(),
        user_id=doc_user.id,
        specialty="General Medicine",
        registration_number=f"DD-{uuid.uuid4().hex[:6]}",
        verification=VerificationStatus.VERIFIED,
    )
    pat_prof = PatientProfile(
        id=uuid.uuid4(),
        user_id=pat_user.id,
        date_of_birth=date(1990, 1, 1),
        gender="MALE",
    )
    med = Medicine(
        id=uuid.uuid4(),
        name="Atorvastatin 20mg",
        generic_name="Atorvastatin",
        strength="20mg",
        dosage_form="Tablet",
        prescription_required=True,
    )
    db_session.add_all([doc_prof, pat_prof, med])
    await db_session.commit()

    ph_res = await client.post(
        "/api/v1/pharmacy",
        headers=_hdr(pharm_admin),
        json={"name": "Disp Pharmacy", "registration_number": f"DPH-{uuid.uuid4().hex[:6]}", "city": "Chennai"},
    )
    pharmacy_id = ph_res.json()["id"]
    await client.post(
        f"/api/v1/pharmacy/{pharmacy_id}/inventory",
        headers=_hdr(pharm_admin),
        json={"medicine_id": str(med.id), "quantity": 5},
    )

    rx = Prescription(
        id=uuid.uuid4(),
        patient_id=pat_prof.id,
        doctor_id=doc_prof.id,
        status="active",
        issued_at=datetime.now(timezone.utc).replace(tzinfo=None),
    )
    db_session.add(rx)
    await db_session.flush()
    db_session.add(
        PrescriptionItem(
            id=uuid.uuid4(),
            prescription_id=rx.id,
            medicine_id=med.id,
            dosage="20mg",
            frequency="OD",
            duration="30 days",
        )
    )
    await db_session.commit()

    c1 = await client.post(
        f"/api/v1/pharmacy/prescriptions/{rx.id}/dispense",
        headers=_hdr(pharm_admin),
        json={"pharmacy_id": pharmacy_id},
    )
    assert c1.status_code == 200
    c2 = await client.post(
        f"/api/v1/pharmacy/prescriptions/{rx.id}/dispense",
        headers=_hdr(pharm_admin),
        json={"pharmacy_id": pharmacy_id},
    )
    assert c2.status_code == 400
    assert "ALREADY_DISPENSED" in c2.text

    inv_after = await client.get(f"/api/v1/pharmacy/{pharmacy_id}/inventory", headers=_hdr(pharm_admin))
    assert inv_after.json()[0]["stock_quantity"] == 4


@pytest.mark.asyncio
async def test_appointment_booking_prevents_double_booking_overlap(
    client: AsyncClient, db_session: AsyncSession
):
    """Overlapping booking attempts for the same doctor and time slot allow only one confirmation."""
    doc_user = await _mk_user(db_session, Role.DOCTOR, "p2_doc_appt@medinexus.org", "Dr. Slot")
    p1_user = await _mk_user(db_session, Role.PATIENT, "p2_p1_appt@medinexus.org", "Pat One")
    p2_user = await _mk_user(db_session, Role.PATIENT, "p2_p2_appt@medinexus.org", "Pat Two")

    doc_prof = DoctorProfile(
        id=uuid.uuid4(),
        user_id=doc_user.id,
        specialty="Cardiology",
        registration_number=f"DA-{uuid.uuid4().hex[:6]}",
        verification=VerificationStatus.VERIFIED,
        work_start_hour=8,
        work_end_hour=20,
        slot_minutes=30,
    )
    p1_prof = PatientProfile(id=uuid.uuid4(), user_id=p1_user.id, date_of_birth=date(1991, 4, 4), gender="FEMALE")
    p2_prof = PatientProfile(id=uuid.uuid4(), user_id=p2_user.id, date_of_birth=date(1992, 6, 6), gender="MALE")
    db_session.add_all([doc_prof, p1_prof, p2_prof])
    await db_session.commit()

    future_day = (datetime.now(timezone.utc) + timedelta(days=3)).replace(hour=10, minute=0, second=0, microsecond=0, tzinfo=None)
    payload = {"doctor_id": str(doc_prof.id), "start_time": future_day.isoformat(), "reason": "Follow-up consult"}

    a1 = await client.post("/api/v1/appointments", headers=_hdr(p1_user), json=payload)
    assert a1.status_code == 201
    a2 = await client.post("/api/v1/appointments", headers=_hdr(p2_user), json=payload)
    assert a2.status_code == 409

    booked_count = len((await db_session.execute(select(Appointment).where(Appointment.doctor_id == doc_prof.id))).scalars().all())
    assert booked_count == 1


@pytest.mark.asyncio
async def test_failed_transaction_rollback_and_audit_persistence(
    client: AsyncClient, db_session: AsyncSession
):
    """Failed DB transaction rolls back cleanly while intentional audit logs persist cleanly."""
    pharm_admin = await _mk_user(db_session, Role.PHARMACY_ADMIN, "p2_rb@medinexus.org", "Rollback Pharm")
    ph_res = await client.post(
        "/api/v1/pharmacy",
        headers=_hdr(pharm_admin),
        json={"name": "Rollback Pharmacy", "registration_number": f"RPH-{uuid.uuid4().hex[:6]}", "city": "Chennai"},
    )
    assert ph_res.status_code == 201
    pharmacy_id = uuid.UUID(ph_res.json()["id"])

    med = Medicine(id=uuid.uuid4(), name="Cetirizine 10mg", generic_name="Cetirizine", prescription_required=False)
    db_session.add(med)
    await db_session.commit()

    ok_inv = PharmacyInventory(
        id=uuid.uuid4(),
        pharmacy_id=pharmacy_id,
        medicine_id=med.id,
        stock_quantity=12,
    )
    db_session.add(ok_inv)
    await db_session.commit()

    # Invalid duplicate (pharmacy_id, medicine_id) alongside stock mutation in same transaction -> must rollback completely
    try:
        ok_inv.stock_quantity = 99
        dup_inv = PharmacyInventory(
            id=uuid.uuid4(),
            pharmacy_id=pharmacy_id,
            medicine_id=med.id,
            stock_quantity=5,
        )
        db_session.add(dup_inv)
        await db_session.commit()
    except IntegrityError:
        await db_session.rollback()

    await db_session.refresh(ok_inv)
    assert ok_inv.stock_quantity == 12

    pat_user = await _mk_user(db_session, Role.PATIENT, "p2_rb_pat@medinexus.org", "RB Patient")
    forb = await client.post(
        f"/api/v1/pharmacy/{pharmacy_id}/inventory",
        headers=_hdr(pat_user),
        json={"medicine_id": str(med.id), "quantity": 5},
    )
    assert forb.status_code == 403

    audits = (await db_session.execute(select(AuditLog.action))).scalars().all()
    assert "PHARMACY_OWNER_ASSIGNED" in audits
