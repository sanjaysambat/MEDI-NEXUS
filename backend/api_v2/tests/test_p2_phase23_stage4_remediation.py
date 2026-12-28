"""Phase 23 Stage 4 — Targeted Security & Data Integrity Remediation Tests.

Covers the four confirmed defects from PHASE23_SOURCE_REVIEW.txt plus
Emergency Handover SBAR validation:
1. ProcurementService._resolve_hospital_id rejects unaffiliated staff roles
   with empty hospital ID lists (no arbitrary client-supplied hospital_id).
2. ProcurementService.create_purchase_return rejects missing medicine inventory
   source (HTTP 409) and insufficient HospitalStoreStock (HTTP 409) without
   clamping to zero.
3. AnalyticsService.get_prescription_analytics scopes PHARMACY_ADMIN to
   affiliated hospital doctors and returns empty when unaffiliated.
4. AnalyticsService.get_audit_logs uses DoctorProfile.user_id rather than
   DoctorProfile.id when scoping hospital/HR/quality admin audit logs.
5. HandoverCreateIn & HandoverRejectIn enforce min_length=5 on SBAR fields
   and rejection_reason without weakening Pydantic validation.
"""

from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock
import uuid

import pytest
from fastapi import HTTPException
from pydantic import ValidationError

from app.models.ops_clinical import HospitalStoreStock, PurchaseOrder, PurchaseOrderLineItem
from app.models.user import Role, User
from app.schemas.emergency_field import HandoverCreateIn, HandoverRejectIn
from app.schemas.procurement import (
    ProcurementItemType,
    PurchaseReturnCreateIn,
    PurchaseReturnLineIn,
)
from app.services.analytics import AnalyticsService
from app.services.procurement import ProcurementService


def _make_user(role: Role, user_id: uuid.UUID | None = None) -> User:
    u = MagicMock(spec=User)
    u.id = user_id or uuid.uuid4()
    u.effective_role = role
    u.roles_list = [role.value]
    return u


def _scalar_result(value):
    res = MagicMock()
    res.scalar_one_or_none.return_value = value
    res.scalar.return_value = value
    return res


def _scalars_all_result(values: list):
    res = MagicMock()
    scalars = MagicMock()
    scalars.all.return_value = values
    res.scalars.return_value = scalars
    res.all.return_value = values
    return res


# ---------------------------------------------------------------------------
# 1. Procurement Hospital Isolation
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "role",
    [Role.PHARMACY_ADMIN, Role.HR_ADMIN, Role.DOCTOR, Role.NURSE],
)
async def test_procurement_rejects_unaffiliated_staff_with_arbitrary_hospital_id(role: Role):
    db = AsyncMock()
    svc = ProcurementService(db)
    svc.access = MagicMock()
    svc.access.get_staff_hospital_ids = AsyncMock(return_value=[])
    actor = _make_user(role)

    with pytest.raises(HTTPException) as exc:
        await svc._resolve_hospital_id(actor, uuid.uuid4())
    assert exc.value.status_code == 403
    assert "no valid hospital assignment" in exc.value.detail.lower()


@pytest.mark.asyncio
async def test_procurement_allows_affiliated_and_denies_cross_hospital():
    hid_a = uuid.uuid4()
    hid_b = uuid.uuid4()
    db = AsyncMock()
    svc = ProcurementService(db)
    svc.access = MagicMock()
    svc.access.get_staff_hospital_ids = AsyncMock(return_value=[hid_a])
    actor = _make_user(Role.PHARMACY_ADMIN)

    assert await svc._resolve_hospital_id(actor, hid_a) == hid_a
    assert await svc._resolve_hospital_id(actor, None) == hid_a

    with pytest.raises(HTTPException) as exc:
        await svc._resolve_hospital_id(actor, hid_b)
    assert exc.value.status_code == 403


# ---------------------------------------------------------------------------
# 2. Purchase Return Stock Integrity
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_purchase_return_rejects_medicine_without_grn_or_store_stock():
    hid = uuid.uuid4()
    po_id = uuid.uuid4()
    li_id = uuid.uuid4()
    med_id = uuid.uuid4()

    li = PurchaseOrderLineItem(
        id=li_id,
        purchase_order_id=po_id,
        item_name="Amoxicillin 500mg",
        item_type=ProcurementItemType.MEDICINE.value,
        medicine_id=med_id,
        ordered_qty=10,
        received_qty=10,
        returned_qty=0,
        unit_price=Decimal("5.00"),
    )
    po = PurchaseOrder(
        id=po_id,
        hospital_id=hid,
        vendor_id=uuid.uuid4(),
        po_number="PO-TEST-1",
        currency="INR",
        status="RECEIVED",
        total_amount=Decimal("50.00"),
        issued_by_user_id=uuid.uuid4(),
        version=1,
    )
    po.line_items = [li]

    db = AsyncMock()
    db.execute = AsyncMock(side_effect=[_scalar_result(po), _scalar_result(None)])
    svc = ProcurementService(db)
    svc.access = MagicMock()
    svc.access.get_owned_hospital_ids = AsyncMock(return_value={hid})

    actor = _make_user(Role.HOSPITAL_ADMIN)
    payload = PurchaseReturnCreateIn(
        purchase_order_id=po_id,
        grn_id=None,
        reason="Damaged medicine batch",
        items=[PurchaseReturnLineIn(po_item_id=li_id, return_qty=2)],
    )

    with pytest.raises(HTTPException) as exc:
        await svc.create_purchase_return(actor, payload)
    assert exc.value.status_code == 409
    assert "grn_id" in exc.value.detail.lower()


@pytest.mark.asyncio
async def test_purchase_return_rejects_insufficient_store_stock_without_clamping():
    hid = uuid.uuid4()
    po_id = uuid.uuid4()
    li_id = uuid.uuid4()

    li = PurchaseOrderLineItem(
        id=li_id,
        purchase_order_id=po_id,
        item_name="Surgical Gloves",
        item_type=ProcurementItemType.CONSUMABLE.value,
        medicine_id=None,
        ordered_qty=10,
        received_qty=10,
        returned_qty=0,
        unit_price=Decimal("2.00"),
    )
    po = PurchaseOrder(
        id=po_id,
        hospital_id=hid,
        vendor_id=uuid.uuid4(),
        po_number="PO-TEST-2",
        currency="INR",
        status="RECEIVED",
        total_amount=Decimal("20.00"),
        issued_by_user_id=uuid.uuid4(),
        version=1,
    )
    po.line_items = [li]

    store_row = HospitalStoreStock(
        id=uuid.uuid4(),
        hospital_id=hid,
        item_name="Surgical Gloves",
        item_type=ProcurementItemType.CONSUMABLE.value,
        quantity_on_hand=3,
        last_unit_cost=Decimal("2.00"),
    )

    db = AsyncMock()
    db.execute = AsyncMock(side_effect=[_scalar_result(po), _scalar_result(store_row)])
    svc = ProcurementService(db)
    svc.access = MagicMock()
    svc.access.get_owned_hospital_ids = AsyncMock(return_value={hid})

    actor = _make_user(Role.HOSPITAL_ADMIN)
    payload = PurchaseReturnCreateIn(
        purchase_order_id=po_id,
        grn_id=None,
        reason="Excess consumable return",
        items=[PurchaseReturnLineIn(po_item_id=li_id, return_qty=5)],
    )

    with pytest.raises(HTTPException) as exc:
        await svc.create_purchase_return(actor, payload)
    assert exc.value.status_code == 409
    assert "insufficient hospital store stock" in exc.value.detail.lower()
    assert store_row.quantity_on_hand == 3


# ---------------------------------------------------------------------------
# 3. Analytics Pharmacy Data Isolation
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_prescription_analytics_unaffiliated_pharmacy_admin_returns_empty():
    db = AsyncMock()
    db.execute = AsyncMock(return_value=_scalars_all_result([]))
    svc = AnalyticsService(db)
    actor = _make_user(Role.PHARMACY_ADMIN)

    out = await svc.get_prescription_analytics(actor, None, None)
    assert out.total_prescriptions == 0
    assert out.by_status == {}


@pytest.mark.asyncio
async def test_prescription_analytics_affiliated_pharmacy_admin_scopes_to_hospital_doctors():
    hid = uuid.uuid4()
    doc_id = uuid.uuid4()
    db = AsyncMock()
    db.execute = AsyncMock(
        side_effect=[
            _scalars_all_result([hid]),       # HrStaffMember.hospital_id
            _scalars_all_result([doc_id]),    # DoctorProfile.id
            _scalars_all_result([("active", 4)]),
        ]
    )
    svc = AnalyticsService(db)
    actor = _make_user(Role.PHARMACY_ADMIN)

    out = await svc.get_prescription_analytics(actor, None, None)
    assert out.total_prescriptions == 4
    assert out.active == 4
    # Verify the aggregation query included a WHERE filter for doctor_id
    agg_stmt = db.execute.call_args_list[2].args[0]
    assert "doctor_id" in str(agg_stmt).lower()


# ---------------------------------------------------------------------------
# 4. Audit Log Actor ID Correction
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_audit_logs_queries_doctor_user_id_not_profile_id():
    hosp = MagicMock()
    hosp.id = uuid.uuid4()
    doc_user_id = uuid.uuid4()
    staff_user_id = uuid.uuid4()

    db = AsyncMock()
    db.execute = AsyncMock(
        side_effect=[
            _scalars_all_result([doc_user_id]),    # DoctorProfile.user_id
            _scalars_all_result([staff_user_id]),  # HrStaffMember.user_id
            _scalar_result(0),                     # count query
            _scalars_all_result([]),               # rows query
        ]
    )
    svc = AnalyticsService(db)
    svc._get_hospital_profile = AsyncMock(return_value=hosp)
    svc._get_hospital_doctor_ids = AsyncMock(side_effect=AssertionError("Must not use DoctorProfile.id"))

    actor = _make_user(Role.HOSPITAL_ADMIN)
    resp = await svc.get_audit_logs(actor, None, None, None, None, 20, 0)
    assert resp.total == 0
    # First execute must select doctor_profiles.user_id
    first_stmt = str(db.execute.call_args_list[0].args[0]).lower()
    assert "doctor_profiles.user_id" in first_stmt


# ---------------------------------------------------------------------------
# 5. Emergency Handover SBAR Validation (Preserved)
# ---------------------------------------------------------------------------


def test_handover_sbar_validation_rejects_short_background_and_accepts_valid():
    with pytest.raises(ValidationError):
        HandoverCreateIn(
            field_assessment_id=uuid.uuid4(),
            receiving_hospital_id=uuid.uuid4(),
            situation="Acute chest pain onset 30 minutes ago",
            background="HTN",
            assessment="Suspected acute coronary syndrome, ESI-2",
            recommendation="Immediate ECG and cardiology ED review",
        )

    valid = HandoverCreateIn(
        field_assessment_id=uuid.uuid4(),
        receiving_hospital_id=uuid.uuid4(),
        situation="Acute chest pain onset 30 minutes ago",
        background="Hypertension, type 2 diabetes",
        assessment="Suspected acute coronary syndrome, ESI-2",
        recommendation="Immediate ECG and cardiology ED review",
    )
    assert valid.background == "Hypertension, type 2 diabetes"

    with pytest.raises(ValidationError):
        HandoverRejectIn(rejection_reason="no")
