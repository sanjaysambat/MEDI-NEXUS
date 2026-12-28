"""MediNexus AI API v2 - Central Procurement, GRN & Inventory Posting Service."""

from decimal import Decimal, ROUND_HALF_UP
import secrets
import uuid

from fastapi import HTTPException, status
from sqlalchemy import desc, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.audit import AuditLog
from app.models.ops_clinical import (
    GoodsReceivedNote,
    HospitalStoreStock,
    ProcurementVendor,
    PurchaseOrder,
    PurchaseOrderLineItem,
    PurchaseRequisition,
    PurchaseReturn,
)
from app.models.pharmacy import Medicine, Pharmacy, PharmacyInventory
from app.models.user import Role, User
from app.schemas.procurement import (
    GoodsReceivedNoteOut,
    GrnCreateIn,
    HospitalStoreStockOut,
    ProcurementItemType,
    PurchaseOrderCreateIn,
    PurchaseOrderOut,
    PurchaseRequisitionOut,
    PurchaseReturnCreateIn,
    PurchaseReturnOut,
    RequisitionCreateIn,
    RequisitionRejectIn,
    VendorCreateIn,
    VendorOut,
)
from app.services.clinical_access import ClinicalAccessHelper, utcnow_naive
from app.services.pharmacy import PharmacyService

CENT = Decimal("0.01")


def _q2(v: Decimal | int | float | str) -> Decimal:
    return Decimal(str(v)).quantize(CENT, rounding=ROUND_HALF_UP)


class ProcurementService:
    """Service orchestrating vendors, purchase requisitions, POs, GRNs, returns, and inventory updates."""

    def __init__(self, db: AsyncSession) -> None:
        self.db = db
        self.access = ClinicalAccessHelper(db)

    async def _resolve_hospital_id(
        self, actor: User, requested_hospital_id: uuid.UUID | None
    ) -> uuid.UUID:
        role = actor.effective_role
        if role == Role.SYSTEM_ADMIN:
            if not requested_hospital_id:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                    detail="hospital_id is required",
                )
            return requested_hospital_id
        if role == Role.HOSPITAL_ADMIN:
            owned = await self.access.get_owned_hospital_ids(actor)
            if not owned:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Hospital administrator has no assigned hospital",
                )
            if requested_hospital_id is not None and requested_hospital_id not in owned:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Cross-hospital procurement access forbidden",
                )
            return requested_hospital_id or next(iter(owned))
        if role in (Role.PHARMACY_ADMIN, Role.HR_ADMIN, Role.DOCTOR, Role.NURSE):
            hids = await self.access.get_staff_hospital_ids(actor)
            if not hids:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="User has no valid hospital assignment for procurement",
                )
            if requested_hospital_id is not None and requested_hospital_id not in hids:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Cross-hospital procurement access forbidden",
                )
            return requested_hospital_id or next(iter(hids))
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Insufficient permissions or missing facility assignment for procurement",
        )

    async def create_vendor(self, actor: User, payload: VendorCreateIn) -> VendorOut:
        if actor.effective_role not in (Role.HOSPITAL_ADMIN, Role.SYSTEM_ADMIN):
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Only Hospital/System Admin can register vendors")
        hid = await self._resolve_hospital_id(actor, payload.hospital_id) if (payload.hospital_id or actor.effective_role != Role.SYSTEM_ADMIN) else None
        vendor = ProcurementVendor(
            id=uuid.uuid4(),
            hospital_id=hid,
            vendor_code=payload.vendor_code.strip().upper(),
            name=payload.name.strip(),
            contact_email=payload.contact_email.strip() if payload.contact_email else None,
            phone=payload.phone.strip() if payload.phone else None,
            tax_id=payload.tax_id.strip() if payload.tax_id else None,
            status="ACTIVE",
        )
        self.db.add(vendor)
        try:
            await self.db.flush()
        except IntegrityError as exc:
            await self.db.rollback()
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Vendor code already exists") from exc
        await self.access.log_audit(actor.id, "PROCUREMENT_VENDOR_CREATED", "procurement_vendor", str(vendor.id), {"vendor_code": vendor.vendor_code})
        await self.db.commit()
        await self.db.refresh(vendor)
        return VendorOut.model_validate(vendor)

    async def list_vendors(self, actor: User) -> list[VendorOut]:
        role = actor.effective_role
        stmt = select(ProcurementVendor)
        if role == Role.HOSPITAL_ADMIN:
            owned = await self.access.get_owned_hospital_ids(actor)
            stmt = stmt.where((ProcurementVendor.hospital_id.in_(owned)) | (ProcurementVendor.hospital_id.is_(None)))
        elif role not in (Role.SYSTEM_ADMIN, Role.PHARMACY_ADMIN):
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Unauthorized to view vendors")
        rows = (await self.db.execute(stmt.order_by(ProcurementVendor.name))).scalars().all()
        return [VendorOut.model_validate(r) for r in rows]

    async def create_requisition(self, actor: User, payload: RequisitionCreateIn) -> PurchaseRequisitionOut:
        if actor.effective_role not in (Role.HOSPITAL_ADMIN, Role.PHARMACY_ADMIN, Role.DOCTOR, Role.NURSE, Role.SYSTEM_ADMIN):
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Unauthorized to submit requisitions")
        hid = await self._resolve_hospital_id(actor, payload.hospital_id)
        est_total = Decimal("0.00")
        items_out: list[dict] = []
        for it in payload.items:
            if it.medicine_id is not None:
                med = await self.db.get(Medicine, it.medicine_id)
                if not med:
                    raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Medicine '{it.medicine_id}' not found")
            line_cost = _q2(Decimal(it.quantity) * _q2(it.estimated_unit_cost))
            est_total = _q2(est_total + line_cost)
            items_out.append(
                {
                    "item_name": it.item_name.strip(),
                    "item_type": it.item_type.value,
                    "medicine_id": str(it.medicine_id) if it.medicine_id else None,
                    "quantity": it.quantity,
                    "estimated_unit_cost": str(_q2(it.estimated_unit_cost)),
                }
            )
        req = PurchaseRequisition(
            id=uuid.uuid4(),
            hospital_id=hid,
            requisition_number=f"PR-{utcnow_naive().strftime('%Y%m%d')}-{secrets.token_hex(3).upper()}",
            department_name=payload.department_name.strip(),
            requested_by_user_id=actor.id,
            status="SUBMITTED",
            items_json=items_out,
            estimated_total=est_total,
            version=1,
        )
        self.db.add(req)
        await self.access.log_audit(actor.id, "PROCUREMENT_REQUISITION_CREATED", "purchase_requisition", str(req.id), {"estimated_total": str(est_total)})
        await self.db.commit()
        await self.db.refresh(req)
        return PurchaseRequisitionOut.model_validate(req)

    async def approve_requisition(self, actor: User, req_id: uuid.UUID) -> PurchaseRequisitionOut:
        if actor.effective_role not in (Role.HOSPITAL_ADMIN, Role.SYSTEM_ADMIN):
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Only Hospital or System Admin may approve requisitions")
        req = (await self.db.execute(select(PurchaseRequisition).where(PurchaseRequisition.id == req_id).with_for_update())).scalar_one_or_none()
        if not req:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Requisition not found")
        await self._resolve_hospital_id(actor, req.hospital_id)
        if req.status != "SUBMITTED":
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=f"Cannot approve requisition in status '{req.status}'")
        req.status = "APPROVED"
        req.approved_by_user_id = actor.id
        req.approved_at = utcnow_naive()
        req.version += 1
        await self.access.log_audit(actor.id, "PROCUREMENT_REQUISITION_APPROVED", "purchase_requisition", str(req.id))
        await self.db.commit()
        await self.db.refresh(req)
        return PurchaseRequisitionOut.model_validate(req)

    async def reject_requisition(self, actor: User, req_id: uuid.UUID, payload: RequisitionRejectIn) -> PurchaseRequisitionOut:
        if actor.effective_role not in (Role.HOSPITAL_ADMIN, Role.SYSTEM_ADMIN):
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Only Hospital or System Admin may reject requisitions")
        req = (await self.db.execute(select(PurchaseRequisition).where(PurchaseRequisition.id == req_id).with_for_update())).scalar_one_or_none()
        if not req:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Requisition not found")
        await self._resolve_hospital_id(actor, req.hospital_id)
        if req.status != "SUBMITTED":
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=f"Cannot reject requisition in status '{req.status}'")
        req.status = "REJECTED"
        req.approved_by_user_id = actor.id
        req.approved_at = utcnow_naive()
        req.rejection_reason = payload.reason.strip()
        req.version += 1
        await self.access.log_audit(actor.id, "PROCUREMENT_REQUISITION_REJECTED", "purchase_requisition", str(req.id))
        await self.db.commit()
        await self.db.refresh(req)
        return PurchaseRequisitionOut.model_validate(req)

    async def create_purchase_order(self, actor: User, payload: PurchaseOrderCreateIn) -> PurchaseOrderOut:
        if actor.effective_role not in (Role.HOSPITAL_ADMIN, Role.SYSTEM_ADMIN):
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Only Hospital or System Admin may issue Purchase Orders")
        hid = await self._resolve_hospital_id(actor, payload.hospital_id)
        vendor = await self.db.get(ProcurementVendor, payload.vendor_id)
        if not vendor or vendor.status != "ACTIVE":
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Active procurement vendor not found")
        if vendor.hospital_id and vendor.hospital_id != hid:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Vendor belongs to a different hospital")

        if payload.requisition_id is not None:
            req = (await self.db.execute(select(PurchaseRequisition).where(PurchaseRequisition.id == payload.requisition_id).with_for_update())).scalar_one_or_none()
            if not req or req.hospital_id != hid:
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Requisition not found")
            if req.status != "APPROVED":
                raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Purchase requisition must be APPROVED before issuing a Purchase Order")
            req.status = "ORDERED"

        total_amount = Decimal("0.00")
        po = PurchaseOrder(
            id=uuid.uuid4(),
            hospital_id=hid,
            requisition_id=payload.requisition_id,
            vendor_id=vendor.id,
            po_number=f"PO-{utcnow_naive().strftime('%Y%m%d')}-{secrets.token_hex(3).upper()}",
            currency=payload.currency.strip().upper(),
            status="ISSUED",
            total_amount=Decimal("0.00"),
            issued_by_user_id=actor.id,
            version=1,
        )
        self.db.add(po)
        await self.db.flush()

        for line in payload.items:
            unit_p = _q2(line.unit_price)
            total_amount = _q2(total_amount + Decimal(line.ordered_qty) * unit_p)
            self.db.add(
                PurchaseOrderLineItem(
                    id=uuid.uuid4(),
                    purchase_order_id=po.id,
                    item_name=line.item_name.strip(),
                    item_type=line.item_type.value,
                    medicine_id=line.medicine_id,
                    ordered_qty=line.ordered_qty,
                    received_qty=0,
                    returned_qty=0,
                    unit_price=unit_p,
                )
            )
        po.total_amount = total_amount
        await self.access.log_audit(actor.id, "PROCUREMENT_PO_ISSUED", "purchase_order", str(po.id), {"po_number": po.po_number, "total_amount": str(total_amount)})
        await self.db.commit()
        await self.db.refresh(po)
        return PurchaseOrderOut.model_validate(po)

    async def record_grn(
        self, actor: User, po_id: uuid.UUID, payload: GrnCreateIn
    ) -> GoodsReceivedNoteOut:
        """Record Goods Received Note (partial or complete) and update PharmacyInventory / HospitalStoreStock atomically."""
        if actor.effective_role not in (Role.HOSPITAL_ADMIN, Role.PHARMACY_ADMIN, Role.SYSTEM_ADMIN):
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Unauthorized to post Goods Received Notes")

        if payload.idempotency_key:
            existing_grn = await self.db.scalar(
                select(GoodsReceivedNote).where(GoodsReceivedNote.idempotency_key == payload.idempotency_key)
            )
            if existing_grn is not None:
                if existing_grn.purchase_order_id != po_id:
                    raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="GRN idempotency key bound to a different PO")
                return GoodsReceivedNoteOut.model_validate(existing_grn)

        po = (
            await self.db.execute(select(PurchaseOrder).where(PurchaseOrder.id == po_id).with_for_update())
        ).scalar_one_or_none()
        if not po:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Purchase order not found")
        await self._resolve_hospital_id(actor, po.hospital_id)

        if po.status in ("RECEIVED", "CANCELLED"):
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=f"Cannot record GRN for PO in status '{po.status}'")

        target_pharmacy: Pharmacy | None = None
        if payload.pharmacy_id is not None:
            target_pharmacy = await self.db.get(Pharmacy, payload.pharmacy_id)
            if not target_pharmacy:
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Target pharmacy not found")
            if actor.effective_role != Role.SYSTEM_ADMIN:
                await PharmacyService(self.db).verify_pharmacy_ownership(actor, target_pharmacy)

        line_map = {li.id: li for li in po.line_items}
        has_discrepancy = bool(payload.discrepancy_notes and payload.discrepancy_notes.strip())
        received_summary: list[dict] = []

        for rx_line in payload.items:
            li = line_map.get(rx_line.po_item_id)
            if not li:
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"PO line item '{rx_line.po_item_id}' not found")
            remaining = li.ordered_qty - li.received_qty
            if rx_line.received_qty > remaining:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail=f"Received quantity ({rx_line.received_qty}) exceeds remaining ordered quantity ({remaining}) for '{li.item_name}'",
                )
            if rx_line.damaged_or_short_qty > 0:
                has_discrepancy = True

            li.received_qty += rx_line.received_qty
            received_summary.append(
                {
                    "po_item_id": str(li.id),
                    "item_name": li.item_name,
                    "received_qty": rx_line.received_qty,
                    "damaged_or_short_qty": rx_line.damaged_or_short_qty,
                }
            )

            if rx_line.received_qty > 0:
                if li.item_type == ProcurementItemType.MEDICINE.value and li.medicine_id and target_pharmacy:
                    inv = (
                        await self.db.execute(
                            select(PharmacyInventory)
                            .where(
                                PharmacyInventory.pharmacy_id == target_pharmacy.id,
                                PharmacyInventory.medicine_id == li.medicine_id,
                            )
                            .with_for_update()
                        )
                    ).scalar_one_or_none()
                    if inv:
                        prev_q = inv.stock_quantity
                        await self.db.execute(
                            update(PharmacyInventory)
                            .where(PharmacyInventory.id == inv.id)
                            .values(stock_quantity=PharmacyInventory.stock_quantity + rx_line.received_qty)
                        )
                        await self.db.flush()
                        await self.db.refresh(inv)
                    else:
                        prev_q = 0
                        inv = PharmacyInventory(
                            id=uuid.uuid4(),
                            pharmacy_id=target_pharmacy.id,
                            medicine_id=li.medicine_id,
                            stock_quantity=rx_line.received_qty,
                            price=float(li.unit_price),
                            batch_number=rx_line.batch_number,
                            expiry_date=rx_line.expiry_date,
                        )
                        self.db.add(inv)
                        await self.db.flush()

                    self.db.add(
                        AuditLog(
                            id=uuid.uuid4(),
                            user_id=actor.id,
                            action="PHARMACY_INVENTORY_TRANSACTION",
                            entity_type="pharmacy_inventory",
                            entity_id=str(target_pharmacy.id),
                            log_metadata={
                                "inventory_id": str(inv.id),
                                "medicine_id": str(li.medicine_id),
                                "transaction_type": "PROCUREMENT_GRN",
                                "delta_quantity": rx_line.received_qty,
                                "previous_quantity": prev_q,
                                "new_quantity": prev_q + rx_line.received_qty,
                                "po_number": po.po_number,
                            },
                        )
                    )
                else:
                    store_row = (
                        await self.db.execute(
                            select(HospitalStoreStock)
                            .where(
                                HospitalStoreStock.hospital_id == po.hospital_id,
                                HospitalStoreStock.item_name == li.item_name,
                            )
                            .with_for_update()
                        )
                    ).scalar_one_or_none()
                    if store_row:
                        prev_store_qty = store_row.quantity_on_hand
                        await self.db.execute(
                            update(HospitalStoreStock)
                            .where(HospitalStoreStock.id == store_row.id)
                            .values(
                                quantity_on_hand=HospitalStoreStock.quantity_on_hand + rx_line.received_qty,
                                last_unit_cost=li.unit_price,
                            )
                        )
                        await self.db.flush()
                        await self.db.refresh(store_row)
                    else:
                        prev_store_qty = 0
                        store_row = HospitalStoreStock(
                            id=uuid.uuid4(),
                            hospital_id=po.hospital_id,
                            item_name=li.item_name,
                            item_type=li.item_type,
                            quantity_on_hand=rx_line.received_qty,
                            last_unit_cost=li.unit_price,
                        )
                        self.db.add(store_row)
                        await self.db.flush()
                    self.db.add(
                        AuditLog(
                            id=uuid.uuid4(),
                            user_id=actor.id,
                            action="HOSPITAL_STORE_STOCK_TRANSACTION",
                            entity_type="hospital_store_stock",
                            entity_id=str(store_row.id),
                            log_metadata={
                                "hospital_id": str(po.hospital_id),
                                "item_name": li.item_name,
                                "transaction_type": "PROCUREMENT_GRN",
                                "delta_quantity": rx_line.received_qty,
                                "previous_quantity": prev_store_qty,
                                "new_quantity": prev_store_qty + rx_line.received_qty,
                                "po_number": po.po_number,
                            },
                        )
                    )

        all_complete = all(li.received_qty >= li.ordered_qty for li in po.line_items)
        po.status = "RECEIVED" if all_complete else "PARTIALLY_RECEIVED"
        po.version += 1

        delivery_status = "DISCREPANCY" if has_discrepancy else ("COMPLETE" if all_complete else "PARTIAL")
        grn = GoodsReceivedNote(
            id=uuid.uuid4(),
            hospital_id=po.hospital_id,
            purchase_order_id=po.id,
            pharmacy_id=target_pharmacy.id if target_pharmacy else None,
            grn_number=f"GRN-{utcnow_naive().strftime('%Y%m%d')}-{secrets.token_hex(3).upper()}",
            delivery_status=delivery_status,
            discrepancy_notes=payload.discrepancy_notes,
            received_items=received_summary,
            idempotency_key=payload.idempotency_key,
            received_by_user_id=actor.id,
        )
        self.db.add(grn)
        await self.access.log_audit(
            actor.id,
            "PROCUREMENT_GRN_RECORDED",
            "goods_received_note",
            str(grn.id),
            {"po_id": str(po.id), "delivery_status": delivery_status},
        )
        await self.db.commit()
        await self.db.refresh(grn)
        return GoodsReceivedNoteOut.model_validate(grn)

    async def create_purchase_return(
        self, actor: User, payload: PurchaseReturnCreateIn
    ) -> PurchaseReturnOut:
        if actor.effective_role not in (Role.HOSPITAL_ADMIN, Role.PHARMACY_ADMIN, Role.SYSTEM_ADMIN):
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Unauthorized to create purchase returns")
        po = (
            await self.db.execute(select(PurchaseOrder).where(PurchaseOrder.id == payload.purchase_order_id).with_for_update())
        ).scalar_one_or_none()
        if not po:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Purchase order not found")
        await self._resolve_hospital_id(actor, po.hospital_id)

        linked_grn: GoodsReceivedNote | None = None
        target_pharmacy: Pharmacy | None = None
        if payload.grn_id is not None:
            linked_grn = await self.db.get(GoodsReceivedNote, payload.grn_id)
            if not linked_grn or linked_grn.purchase_order_id != po.id:
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Linked GRN not found for this purchase order")
            if linked_grn.pharmacy_id is not None:
                target_pharmacy = await self.db.get(Pharmacy, linked_grn.pharmacy_id)
                if not target_pharmacy:
                    raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Linked GRN pharmacy not found")
                if actor.effective_role != Role.SYSTEM_ADMIN:
                    await PharmacyService(self.db).verify_pharmacy_ownership(actor, target_pharmacy)

        line_map = {li.id: li for li in po.line_items}
        credit_expected = Decimal("0.00")
        ret_summary: list[dict] = []
        for item in payload.items:
            li = line_map.get(item.po_item_id)
            if not li:
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="PO item not found")
            returnable = li.received_qty - li.returned_qty
            if item.return_qty > returnable:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail=f"Return quantity ({item.return_qty}) exceeds returnable received quantity ({returnable})",
                )
            li.returned_qty += item.return_qty
            credit_expected = _q2(credit_expected + Decimal(item.return_qty) * _q2(li.unit_price))
            ret_summary.append({"po_item_id": str(li.id), "item_name": li.item_name, "return_qty": item.return_qty})

            if li.item_type == ProcurementItemType.MEDICINE.value and li.medicine_id and target_pharmacy:
                inv = (
                    await self.db.execute(
                        select(PharmacyInventory)
                        .where(
                            PharmacyInventory.pharmacy_id == target_pharmacy.id,
                            PharmacyInventory.medicine_id == li.medicine_id,
                        )
                        .with_for_update()
                    )
                ).scalar_one_or_none()
                if not inv or inv.stock_quantity < item.return_qty:
                    raise HTTPException(
                        status_code=status.HTTP_409_CONFLICT,
                        detail=f"Insufficient pharmacy stock to return {item.return_qty} units of '{li.item_name}'",
                    )
                prev_q = inv.stock_quantity
                await self.db.execute(
                    update(PharmacyInventory)
                    .where(PharmacyInventory.id == inv.id)
                    .values(stock_quantity=PharmacyInventory.stock_quantity - item.return_qty)
                )
                await self.db.flush()
                self.db.add(
                    AuditLog(
                        id=uuid.uuid4(),
                        user_id=actor.id,
                        action="PHARMACY_INVENTORY_TRANSACTION",
                        entity_type="pharmacy_inventory",
                        entity_id=str(target_pharmacy.id),
                        log_metadata={
                            "inventory_id": str(inv.id),
                            "medicine_id": str(li.medicine_id),
                            "transaction_type": "PROCUREMENT_RETURN",
                            "delta_quantity": -item.return_qty,
                            "previous_quantity": prev_q,
                            "new_quantity": prev_q - item.return_qty,
                            "po_number": po.po_number,
                        },
                    )
                )
            else:
                # Decrement HospitalStoreStock atomically if tracked in hospital stores
                store_row = (
                    await self.db.execute(
                        select(HospitalStoreStock)
                        .where(
                            HospitalStoreStock.hospital_id == po.hospital_id,
                            HospitalStoreStock.item_name == li.item_name,
                        )
                        .with_for_update()
                    )
                ).scalar_one_or_none()
                if not store_row:
                    if li.item_type == ProcurementItemType.MEDICINE.value and li.medicine_id:
                        raise HTTPException(
                            status_code=status.HTTP_409_CONFLICT,
                            detail=(
                                f"Cannot establish inventory source for medicine return '{li.item_name}'; "
                                "provide grn_id referencing the receiving pharmacy GRN"
                            ),
                        )
                    raise HTTPException(
                        status_code=status.HTTP_409_CONFLICT,
                        detail=f"Hospital store stock record not found for '{li.item_name}'",
                    )
                if store_row.quantity_on_hand < item.return_qty:
                    raise HTTPException(
                        status_code=status.HTTP_409_CONFLICT,
                        detail=f"Insufficient hospital store stock to return {item.return_qty} units of '{li.item_name}'",
                    )
                prev_store = store_row.quantity_on_hand
                new_qty = prev_store - item.return_qty
                await self.db.execute(
                    update(HospitalStoreStock)
                    .where(HospitalStoreStock.id == store_row.id)
                    .values(quantity_on_hand=HospitalStoreStock.quantity_on_hand - item.return_qty)
                )
                await self.db.flush()
                self.db.add(
                    AuditLog(
                        id=uuid.uuid4(),
                        user_id=actor.id,
                        action="HOSPITAL_STORE_STOCK_TRANSACTION",
                        entity_type="hospital_store_stock",
                        entity_id=str(store_row.id),
                        log_metadata={
                            "hospital_id": str(po.hospital_id),
                            "item_name": li.item_name,
                            "transaction_type": "PROCUREMENT_RETURN",
                            "delta_quantity": -item.return_qty,
                            "previous_quantity": prev_store,
                            "new_quantity": new_qty,
                            "po_number": po.po_number,
                        },
                    )
                )

        ret = PurchaseReturn(
            id=uuid.uuid4(),
            hospital_id=po.hospital_id,
            purchase_order_id=po.id,
            grn_id=payload.grn_id,
            vendor_id=po.vendor_id,
            return_number=f"RET-{utcnow_naive().strftime('%Y%m%d')}-{secrets.token_hex(3).upper()}",
            reason=payload.reason.strip(),
            returned_items=ret_summary,
            credit_expected_amount=credit_expected,
            status="INITIATED",
            created_by_user_id=actor.id,
        )
        self.db.add(ret)
        await self.access.log_audit(actor.id, "PROCUREMENT_RETURN_INITIATED", "purchase_return", str(ret.id), {"credit_expected": str(credit_expected)})
        await self.db.commit()
        await self.db.refresh(ret)
        return PurchaseReturnOut.model_validate(ret)

    async def list_requisitions(self, actor: User) -> list[PurchaseRequisitionOut]:
        stmt = select(PurchaseRequisition)
        if actor.effective_role != Role.SYSTEM_ADMIN:
            owned = await self.access.get_owned_hospital_ids(actor) if actor.effective_role == Role.HOSPITAL_ADMIN else await self.access.get_staff_hospital_ids(actor)
            if not owned:
                return []
            stmt = stmt.where(PurchaseRequisition.hospital_id.in_(owned))
        rows = (await self.db.execute(stmt.order_by(desc(PurchaseRequisition.created_at)))).scalars().all()
        return [PurchaseRequisitionOut.model_validate(r) for r in rows]

    async def list_purchase_orders(self, actor: User) -> list[PurchaseOrderOut]:
        stmt = select(PurchaseOrder)
        if actor.effective_role != Role.SYSTEM_ADMIN:
            owned = await self.access.get_owned_hospital_ids(actor) if actor.effective_role == Role.HOSPITAL_ADMIN else await self.access.get_staff_hospital_ids(actor)
            if not owned:
                return []
            stmt = stmt.where(PurchaseOrder.hospital_id.in_(owned))
        rows = (await self.db.execute(stmt.order_by(desc(PurchaseOrder.created_at)))).scalars().all()
        return [PurchaseOrderOut.model_validate(r) for r in rows]

    async def list_store_stock(self, actor: User) -> list[HospitalStoreStockOut]:
        stmt = select(HospitalStoreStock)
        if actor.effective_role != Role.SYSTEM_ADMIN:
            owned = await self.access.get_owned_hospital_ids(actor) if actor.effective_role == Role.HOSPITAL_ADMIN else await self.access.get_staff_hospital_ids(actor)
            if not owned:
                return []
            stmt = stmt.where(HospitalStoreStock.hospital_id.in_(owned))
        rows = (await self.db.execute(stmt.order_by(HospitalStoreStock.item_name))).scalars().all()
        return [HospitalStoreStockOut.model_validate(r) for r in rows]

    async def list_grns(self, actor: User) -> list[GoodsReceivedNoteOut]:
        stmt = select(GoodsReceivedNote)
        if actor.effective_role != Role.SYSTEM_ADMIN:
            owned = await self.access.get_owned_hospital_ids(actor) if actor.effective_role == Role.HOSPITAL_ADMIN else await self.access.get_staff_hospital_ids(actor)
            if not owned:
                return []
            stmt = stmt.where(GoodsReceivedNote.hospital_id.in_(owned))
        rows = (await self.db.execute(stmt.order_by(desc(GoodsReceivedNote.received_at)))).scalars().all()
        return [GoodsReceivedNoteOut.model_validate(r) for r in rows]

    async def list_returns(self, actor: User) -> list[PurchaseReturnOut]:
        stmt = select(PurchaseReturn)
        if actor.effective_role != Role.SYSTEM_ADMIN:
            owned = await self.access.get_owned_hospital_ids(actor) if actor.effective_role == Role.HOSPITAL_ADMIN else await self.access.get_staff_hospital_ids(actor)
            if not owned:
                return []
            stmt = stmt.where(PurchaseReturn.hospital_id.in_(owned))
        rows = (await self.db.execute(stmt.order_by(desc(PurchaseReturn.created_at)))).scalars().all()
        return [PurchaseReturnOut.model_validate(r) for r in rows]
