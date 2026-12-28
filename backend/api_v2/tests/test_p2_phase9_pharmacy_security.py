"""P2 Phase 9 Security Tests - SEC-C3: Pharmacy Dispensing & Inventory Integrity.

Verifies:
1. Cross-pharmacy dispensing blocked (Pharmacy B admin cannot dispense using Pharmacy A inventory).
2. Prescription quantity > 1 (via PrescriptionItem.quantity or [QTY:N]) deducts EXACT units.
3. Insufficient stock when stock < prescribed quantity rolls back prescription status (stays 'active').
4. Duplicate dispense attempts rejected without double-deduction.
5. Audit log records exact negative delta and before/after quantities.
"""

from datetime import datetime, timezone
import uuid

from httpx import AsyncClient
import pytest
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import create_access_token, hash_password
from app.models.audit import AuditLog
from app.models.doctor import DoctorProfile, VerificationStatus
from app.models.patient import PatientProfile
from app.models.pharmacy import Medicine, Pharmacy, PharmacyInventory
from app.models.user import Role, User


async def _mk_user(db: AsyncSession, role: Role, prefix: str, name: str) -> User:
    u = User(
        id=uuid.uuid4(),
        email=f"{prefix}_{uuid.uuid4().hex[:6]}@medinexus.org",
        full_name=name,
        hashed_password=hash_password("Phase9Rx!99"),
        role=role,
        is_active=True,
        email_verified=True,
    )
    db.add(u)
    await db.flush()
    return u


def _hdr(u: User) -> dict[str, str]:
    return {"Authorization": f"Bearer {create_access_token(u.id)}"}


@pytest.mark.asyncio
async def test_sec_c3_cross_pharmacy_dispense_blocked_and_exact_quantity_deducted(
    client: AsyncClient, db_session: AsyncSession
):
    """Cross-pharmacy dispense fails 403; owned pharmacy deducts exact prescribed quantity atomically."""
    doc_u = await _mk_user(db_session, Role.DOCTOR, "c3_doc", "Dr. Rx")
    doc = DoctorProfile(
        id=uuid.uuid4(),
        user_id=doc_u.id,
        specialty="Internal Medicine",
        registration_number=f"C3DOC-{uuid.uuid4().hex[:6]}",
        verification=VerificationStatus.VERIFIED,
    )
    pat_u = await _mk_user(db_session, Role.PATIENT, "c3_pat", "Rx Patient")
    pat = PatientProfile(id=uuid.uuid4(), user_id=pat_u.id)
    pharm_a_u = await _mk_user(db_session, Role.PHARMACY_ADMIN, "c3_pha", "Pharm Admin A")
    pharm_b_u = await _mk_user(db_session, Role.PHARMACY_ADMIN, "c3_phb", "Pharm Admin B")

    med = Medicine(
        id=uuid.uuid4(),
        name="Metformin 500mg",
        generic_name="Metformin",
        strength="500mg",
        prescription_required=True,
    )
    pharm_a = Pharmacy(
        id=uuid.uuid4(),
        name="Alpha Pharmacy",
        registration_number=f"PHA-{uuid.uuid4().hex[:6]}",
        email=pharm_a_u.email,
        verification_status="VERIFIED",
    )
    pharm_b = Pharmacy(
        id=uuid.uuid4(),
        name="Beta Pharmacy",
        registration_number=f"PHB-{uuid.uuid4().hex[:6]}",
        email=pharm_b_u.email,
        verification_status="VERIFIED",
    )
    db_session.add_all([doc, pat, med, pharm_a, pharm_b])
    await db_session.flush()

    inv_a = PharmacyInventory(
        id=uuid.uuid4(),
        pharmacy_id=pharm_a.id,
        medicine_id=med.id,
        stock_quantity=25,
        price=10.0,
        batch_number="B-2026",
    )
    db_session.add(inv_a)
    await db_session.commit()

    # Doctor prescribes quantity=10 tablets
    rx_res = await client.post(
        "/api/v1/prescriptions",
        headers=_hdr(doc_u),
        json={
            "patient_id": str(pat.id),
            "items": [
                {
                    "medicine_id": str(med.id),
                    "dosage": "500mg",
                    "frequency": "BID",
                    "duration": "5 days",
                    "quantity": 10,
                }
            ],
        },
    )
    assert rx_res.status_code == 201, rx_res.text
    rx = rx_res.json()
    rx_id = rx["id"]
    assert rx["items"][0]["quantity"] == 10

    # Pharmacy B admin cannot dispense from Pharmacy A -> 403
    forb = await client.post(
        f"/api/v1/pharmacy/prescriptions/{rx_id}/dispense",
        headers=_hdr(pharm_b_u),
        json={"pharmacy_id": str(pharm_a.id)},
    )
    assert forb.status_code == 403
    await db_session.refresh(inv_a)
    assert inv_a.stock_quantity == 25

    # Pharmacy A admin dispenses -> deducts exact 10 units (25 -> 15)
    disp = await client.post(
        f"/api/v1/pharmacy/prescriptions/{rx_id}/dispense",
        headers=_hdr(pharm_a_u),
        json={"pharmacy_id": str(pharm_a.id)},
    )
    assert disp.status_code == 200, disp.text
    assert disp.json()["status"] == "dispensed"
    await db_session.refresh(inv_a)
    assert inv_a.stock_quantity == 15

    # Audit ledger shows exact -10 delta
    tx_log = await db_session.scalar(
        select(AuditLog)
        .where(
            AuditLog.action == "PHARMACY_INVENTORY_TRANSACTION",
            AuditLog.entity_id == str(pharm_a.id),
        )
        .order_by(desc(AuditLog.created_at))
        .limit(1)
    )
    assert tx_log is not None
    assert tx_log.log_metadata["delta_quantity"] == -10
    assert tx_log.log_metadata["previous_quantity"] == 25
    assert tx_log.log_metadata["new_quantity"] == 15

    # Duplicate dispense rejected without touching stock
    dup = await client.post(
        f"/api/v1/prescriptions/{rx_id}/dispense",
        headers=_hdr(pharm_a_u),
        json={"pharmacy_id": str(pharm_a.id)},
    )
    assert dup.status_code == 400
    await db_session.refresh(inv_a)
    assert inv_a.stock_quantity == 15


@pytest.mark.asyncio
async def test_sec_c3_insufficient_stock_for_multi_unit_prescription_rolls_back(
    client: AsyncClient, db_session: AsyncSession
):
    """If stock (3) < prescribed quantity (8), dispense fails 400 and prescription stays active."""
    doc_u = await _mk_user(db_session, Role.DOCTOR, "c3_doc2", "Dr. Stock")
    doc = DoctorProfile(
        id=uuid.uuid4(),
        user_id=doc_u.id,
        specialty="General",
        registration_number=f"C3ST-{uuid.uuid4().hex[:6]}",
        verification=VerificationStatus.VERIFIED,
    )
    pat_u = await _mk_user(db_session, Role.PATIENT, "c3_pat2", "Stock Pat")
    pat = PatientProfile(id=uuid.uuid4(), user_id=pat_u.id)
    pharm_u = await _mk_user(db_session, Role.PHARMACY_ADMIN, "c3_ph2", "Pharm Owner")
    med = Medicine(id=uuid.uuid4(), name="Azithromycin", generic_name="Azithromycin", strength="250mg")
    pharm = Pharmacy(
        id=uuid.uuid4(),
        name="Low Stock Pharm",
        registration_number=f"LSP-{uuid.uuid4().hex[:6]}",
        email=pharm_u.email,
        verification_status="VERIFIED",
    )
    db_session.add_all([doc, pat, med, pharm])
    await db_session.flush()
    inv = PharmacyInventory(id=uuid.uuid4(), pharmacy_id=pharm.id, medicine_id=med.id, stock_quantity=3, price=5.0)
    db_session.add(inv)
    await db_session.commit()

    rx_res = await client.post(
        "/api/v1/prescriptions",
        headers=_hdr(doc_u),
        json={"patient_id": str(pat.id), "items": [{"medicine_id": str(med.id), "quantity": 8}]},
    )
    assert rx_res.status_code == 201
    rx_id = rx_res.json()["id"]

    fail_disp = await client.post(
        f"/api/v1/prescriptions/{rx_id}/dispense",
        headers=_hdr(pharm_u),
        json={"pharmacy_id": str(pharm.id)},
    )
    assert fail_disp.status_code == 400
    assert "INSUFFICIENT_STOCK" in fail_disp.text

    # Stock unchanged and prescription rolled back to 'active'
    await db_session.refresh(inv)
    assert inv.stock_quantity == 3
    rx_get = await client.get(f"/api/v1/prescriptions/{rx_id}", headers=_hdr(pharm_u))
    assert rx_get.status_code == 200
    assert rx_get.json()["status"] == "active"
