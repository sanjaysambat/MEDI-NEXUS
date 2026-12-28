"""Phase 2 Tests: Pharmacy Inventory Write APIs, Negative Stock Guard, & Ownership Isolation.

Verifies:
1. POST /api/v1/pharmacy/{pharmacy_id}/inventory creates new stock line and increments stock on restock.
2. PATCH /api/v1/pharmacy/{pharmacy_id}/inventory/{inventory_id} applies signed deltas or target quantity.
3. Negative inventory attempts return HTTP 422 NEGATIVE_INVENTORY_FORBIDDEN without mutating DB.
4. Invalid negative/zero quantities on add are rejected with HTTP 422.
5. GET /api/v1/pharmacy/{pharmacy_id}/inventory/transactions returns immutable ledger of ADD, RESTOCK, ADJUSTMENT, and DISPENSE events.
6. Cross-pharmacy ownership isolation: Pharmacy Admin A cannot modify or audit Pharmacy B inventory (403).
"""

from datetime import date, datetime, timezone
import uuid

from httpx import AsyncClient
import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import create_access_token, hash_password
from app.models.doctor import DoctorProfile, VerificationStatus
from app.models.patient import PatientProfile
from app.models.pharmacy import Medicine, Pharmacy
from app.models.prescription import Prescription, PrescriptionItem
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
async def test_pharmacy_inventory_add_restock_adjust_negative_guard_and_ledger(
    client: AsyncClient, db_session: AsyncSession
):
    """Verify atomic stock addition, restocking, signed adjustment, negative-stock rejection, and ledger."""
    pharm_admin_a = await _mk_user(db_session, Role.PHARMACY_ADMIN, "pharma_a@medinexus.org", "Pharmacist A")
    pharm_admin_b = await _mk_user(db_session, Role.PHARMACY_ADMIN, "pharma_b@medinexus.org", "Pharmacist B")
    patient_user = await _mk_user(db_session, Role.PATIENT, "pat_rx_inv@medinexus.org", "Rx Patient")

    # Register Pharmacy A as pharm_admin_a (auto-records PHARMACY_OWNER_ASSIGNED)
    create_a = await client.post(
        "/api/v1/pharmacy",
        headers=_hdr(pharm_admin_a),
        json={
            "name": "Alpha Specialty Pharmacy",
            "registration_number": f"PH-A-{uuid.uuid4().hex[:6]}",
            "city": "Chennai",
        },
    )
    assert create_a.status_code == 201, create_a.text
    pharmacy_a_id = create_a.json()["id"]

    # Register Pharmacy B as pharm_admin_b
    create_b = await client.post(
        "/api/v1/pharmacy",
        headers=_hdr(pharm_admin_b),
        json={
            "name": "Beta Dispensary",
            "registration_number": f"PH-B-{uuid.uuid4().hex[:6]}",
            "city": "Madurai",
        },
    )
    assert create_b.status_code == 201, create_b.text
    pharmacy_b_id = create_b.json()["id"]

    med = Medicine(
        id=uuid.uuid4(),
        name="Amoxicillin 500mg",
        generic_name="Amoxicillin",
        strength="500mg",
        dosage_form="Capsule",
        prescription_required=True,
    )
    db_session.add(med)
    await db_session.commit()

    # Patient cannot mutate pharmacy inventory (403)
    pat_res = await client.post(
        f"/api/v1/pharmacy/{pharmacy_a_id}/inventory",
        headers=_hdr(patient_user),
        json={"medicine_id": str(med.id), "quantity": 10},
    )
    assert pat_res.status_code == 403

    # Invalid zero quantity rejected (422)
    zero_res = await client.post(
        f"/api/v1/pharmacy/{pharmacy_a_id}/inventory",
        headers=_hdr(pharm_admin_a),
        json={"medicine_id": str(med.id), "quantity": 0},
    )
    assert zero_res.status_code == 422

    # 1. Add initial stock (25 units)
    add_res = await client.post(
        f"/api/v1/pharmacy/{pharmacy_a_id}/inventory",
        headers=_hdr(pharm_admin_a),
        json={
            "medicine_id": str(med.id),
            "quantity": 25,
            "price": 12.50,
            "batch_number": "BATCH-AMX-01",
            "expiry_date": "2028-06-30",
            "reason": "Opening stock receipt",
        },
    )
    assert add_res.status_code == 201, add_res.text
    inv_item = add_res.json()
    inv_id = inv_item["id"]
    assert inv_item["stock_quantity"] == 25
    assert inv_item["batch_number"] == "BATCH-AMX-01"

    # 2. Restock same SKU (+15 units -> 40 units)
    restock_res = await client.post(
        f"/api/v1/pharmacy/{pharmacy_a_id}/inventory",
        headers=_hdr(pharm_admin_a),
        json={
            "medicine_id": str(med.id),
            "quantity": 15,
            "batch_number": "BATCH-AMX-02",
            "reason": "Weekly wholesaler delivery",
        },
    )
    assert restock_res.status_code == 201, restock_res.text
    assert restock_res.json()["id"] == inv_id
    assert restock_res.json()["stock_quantity"] == 40

    # 3. Signed adjustment (-5 units -> 35 units)
    adj_res = await client.patch(
        f"/api/v1/pharmacy/{pharmacy_a_id}/inventory/{inv_id}",
        headers=_hdr(pharm_admin_a),
        json={
            "quantity_delta": -5,
            "transaction_type": "DAMAGE_WRITE_OFF",
            "reason": "Damaged blister pack write-off",
        },
    )
    assert adj_res.status_code == 200, adj_res.text
    assert adj_res.json()["stock_quantity"] == 35

    # 4. Prevent negative inventory (-40 units from 35 -> 422)
    neg_res = await client.patch(
        f"/api/v1/pharmacy/{pharmacy_a_id}/inventory/{inv_id}",
        headers=_hdr(pharm_admin_a),
        json={
            "quantity_delta": -40,
            "transaction_type": "CORRECTION",
            "reason": "Erroneous deduction test",
        },
    )
    assert neg_res.status_code == 422
    assert "NEGATIVE_INVENTORY_FORBIDDEN" in neg_res.text

    # Confirm quantity unchanged at 35
    inv_list = await client.get(f"/api/v1/pharmacy/{pharmacy_a_id}/inventory", headers=_hdr(pharm_admin_a))
    assert inv_list.status_code == 200
    assert inv_list.json()[0]["stock_quantity"] == 35

    # 5. Cross-pharmacy isolation: Pharmacist B blocked from Pharmacy A writes & transaction ledger
    cross_add = await client.post(
        f"/api/v1/pharmacy/{pharmacy_a_id}/inventory",
        headers=_hdr(pharm_admin_b),
        json={"medicine_id": str(med.id), "quantity": 10},
    )
    assert cross_add.status_code == 403

    cross_adj = await client.patch(
        f"/api/v1/pharmacy/{pharmacy_a_id}/inventory/{inv_id}",
        headers=_hdr(pharm_admin_b),
        json={"quantity_delta": 5, "reason": "Unauthorized add"},
    )
    assert cross_adj.status_code == 403

    cross_tx = await client.get(
        f"/api/v1/pharmacy/{pharmacy_a_id}/inventory/transactions",
        headers=_hdr(pharm_admin_b),
    )
    assert cross_tx.status_code == 403

    # 6. Dispense prescription deducts stock (35 -> 34) and logs DISPENSE transaction
    doc_user = await _mk_user(db_session, Role.DOCTOR, "doc_inv@medinexus.org", "Dr. Inv")
    doc_prof = DoctorProfile(
        id=uuid.uuid4(),
        user_id=doc_user.id,
        specialty="General Medicine",
        registration_number=f"DOC-{uuid.uuid4().hex[:6]}",
        experience_years=7,
        verification=VerificationStatus.VERIFIED,
    )
    pat_prof = PatientProfile(
        id=uuid.uuid4(),
        user_id=patient_user.id,
        date_of_birth=date(1995, 2, 14),
        gender="MALE",
    )
    db_session.add_all([doc_prof, pat_prof])
    await db_session.flush()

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
            dosage="500mg",
            frequency="TID",
            duration="5 days",
        )
    )
    await db_session.commit()

    disp_res = await client.post(
        f"/api/v1/pharmacy/prescriptions/{rx.id}/dispense",
        headers=_hdr(pharm_admin_a),
        json={"pharmacy_id": pharmacy_a_id},
    )
    assert disp_res.status_code == 200, disp_res.text

    # 7. Transaction ledger includes ADD, RESTOCK, DAMAGE_WRITE_OFF, DISPENSE
    tx_res = await client.get(
        f"/api/v1/pharmacy/{pharmacy_a_id}/inventory/transactions",
        headers=_hdr(pharm_admin_a),
    )
    assert tx_res.status_code == 200, tx_res.text
    tx_data = tx_res.json()
    tx_types = {t["transaction_type"] for t in tx_data["items"]}
    assert {"ADDITION", "RESTOCK", "DAMAGE_WRITE_OFF", "DISPENSE"}.issubset(tx_types)

    inv_after = await client.get(f"/api/v1/pharmacy/{pharmacy_a_id}/inventory", headers=_hdr(pharm_admin_a))
    assert inv_after.json()[0]["stock_quantity"] == 34
