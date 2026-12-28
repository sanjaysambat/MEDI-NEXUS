"""MediNexus AI API v2 - Pharmacy Service.

Encapsulates pharmacy registration, medicine catalogue / formulary management,
and pharmacy stock inventory queries.
"""

from datetime import date, datetime, timezone
from typing import Sequence
import uuid

from fastapi import HTTPException, status
from sqlalchemy import desc, func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.audit import AuditLog
from app.models.pharmacy import Medicine, Pharmacy, PharmacyInventory
from app.models.user import Role, User
from app.schemas.pharmacy import (
    MedicineIn,
    MedicineOut,
    PharmacyIn,
    PharmacyInventoryAddIn,
    PharmacyInventoryAdjustIn,
    PharmacyInventoryOut,
    PharmacyInventoryTransactionListResponse,
    PharmacyInventoryTransactionOut,
    PharmacyOut,
)


class PharmacyService:
    """Service orchestrating pharmacy facilities, formulary medicines, and inventory stock."""

    def __init__(self, db: AsyncSession):
        self.db = db

    async def list_pharmacies(
        self,
        city: str | None = None,
        verification_status: str | None = None,
        skip: int = 0,
        limit: int = 50,
    ) -> list[PharmacyOut]:
        """List registered pharmacies with optional city and verification status filters."""
        q = select(Pharmacy)
        if city:
            q = q.where(Pharmacy.city.ilike(f"%{city.strip()}%"))
        if verification_status:
            q = q.where(Pharmacy.verification_status == verification_status.strip().upper())
        q = q.order_by(Pharmacy.name).offset(skip).limit(limit)

        rows = (await self.db.execute(q)).scalars().all()
        return [PharmacyOut.model_validate(p) for p in rows]

    async def get_pharmacy(self, pharmacy_id: uuid.UUID) -> Pharmacy:
        """Retrieve pharmacy by UUID or raise 404."""
        pharmacy = await self.db.get(Pharmacy, pharmacy_id)
        if not pharmacy:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Pharmacy not found",
            )
        return pharmacy

    async def create_pharmacy(self, user: User, data: PharmacyIn) -> PharmacyOut:
        """Register a new pharmacy facility (Admin role required)."""
        role = user.effective_role
        if role not in (Role.SYSTEM_ADMIN, Role.HOSPITAL_ADMIN, Role.PHARMACY_ADMIN):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Only administrators can register pharmacies",
            )

        # Check unique registration number if provided
        if data.registration_number:
            reg_clean = data.registration_number.strip()
            existing_stmt = select(Pharmacy).where(Pharmacy.registration_number == reg_clean)
            existing = (await self.db.execute(existing_stmt)).scalar_one_or_none()
            if existing:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="A pharmacy with this registration number already exists",
                )

        verification_status = "VERIFIED" if role == Role.SYSTEM_ADMIN else "PENDING"
        resolved_email = data.email.strip() if data.email else (user.email if role == Role.PHARMACY_ADMIN else None)
        pharmacy = Pharmacy(
            name=data.name.strip(),
            registration_number=data.registration_number.strip() if data.registration_number else None,
            address=data.address.strip() if data.address else None,
            city=data.city.strip() if data.city else None,
            state=data.state.strip() if data.state else None,
            phone=data.phone.strip() if data.phone else None,
            email=resolved_email,
            verification_status=verification_status,
        )
        self.db.add(pharmacy)
        await self.db.flush()
        if role == Role.PHARMACY_ADMIN:
            self.db.add(
                AuditLog(
                    user_id=user.id,
                    action="PHARMACY_OWNER_ASSIGNED",
                    entity_type="pharmacy",
                    entity_id=str(pharmacy.id),
                    log_metadata={"owner_user_id": str(user.id)},
                )
            )
        await self.db.commit()
        await self.db.refresh(pharmacy)
        return PharmacyOut.model_validate(pharmacy)

    async def list_medicines(
        self,
        search: str | None = None,
        skip: int = 0,
        limit: int = 50,
    ) -> list[MedicineOut]:
        """Search formulary medicine catalogue by name or generic name."""
        q = select(Medicine)
        if search:
            term = f"%{search.strip()}%"
            q = q.where(or_(Medicine.name.ilike(term), Medicine.generic_name.ilike(term)))
        q = q.order_by(Medicine.name).offset(skip).limit(limit)

        rows = (await self.db.execute(q)).scalars().all()
        return [MedicineOut.model_validate(m) for m in rows]

    async def create_medicine(self, user: User, data: MedicineIn) -> MedicineOut:
        """Add a medication to the formulary catalogue (Admin role required)."""
        if user.role not in (Role.SYSTEM_ADMIN, Role.HOSPITAL_ADMIN, Role.PHARMACY_ADMIN):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Only administrators can register medicines",
            )

        medicine = Medicine(
            name=data.name.strip(),
            generic_name=data.generic_name.strip() if data.generic_name else None,
            brand_name=data.brand_name.strip() if data.brand_name else None,
            manufacturer=data.manufacturer.strip() if data.manufacturer else None,
            strength=data.strength.strip() if data.strength else None,
            dosage_form=data.dosage_form.strip() if data.dosage_form else None,
            description=data.description.strip() if data.description else None,
            prescription_required=data.prescription_required,
        )
        self.db.add(medicine)
        await self.db.commit()
        await self.db.refresh(medicine)
        return MedicineOut.model_validate(medicine)

    async def get_pharmacy_inventory(self, pharmacy_id: uuid.UUID) -> list[PharmacyInventoryOut]:
        """Query real-time stock levels of medicines for a specific pharmacy."""
        await self.get_pharmacy(pharmacy_id)
        q = (
            select(PharmacyInventory, Medicine)
            .join(Medicine, Medicine.id == PharmacyInventory.medicine_id)
            .where(PharmacyInventory.pharmacy_id == pharmacy_id)
            .order_by(Medicine.name)
        )
        rows = (await self.db.execute(q)).all()
        return [
            PharmacyInventoryOut(
                id=inv.id,
                pharmacy_id=inv.pharmacy_id,
                medicine_id=inv.medicine_id,
                medicine_name=med.name,
                medicine_generic_name=med.generic_name,
                stock_quantity=inv.stock_quantity,
                price=inv.price,
                batch_number=inv.batch_number,
                expiry_date=inv.expiry_date,
            )
            for inv, med in rows
        ]

    async def verify_pharmacy_ownership(self, user: User, pharmacy: Pharmacy) -> None:
        """Enforce pharmacy ownership & anti-cross-facility isolation."""
        role = user.effective_role
        if role == Role.SYSTEM_ADMIN:
            return
        if role not in (Role.PHARMACY_ADMIN, Role.HOSPITAL_ADMIN):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Insufficient permissions for pharmacy inventory operations",
            )

        # 1. Check explicit ownership assignment logs on target pharmacy
        latest_owner_log = await self.db.scalar(
            select(AuditLog)
            .where(
                AuditLog.entity_type == "pharmacy",
                AuditLog.entity_id == str(pharmacy.id),
                AuditLog.action == "PHARMACY_OWNER_ASSIGNED",
            )
            .order_by(desc(AuditLog.created_at))
            .limit(1)
        )
        explicit_owner_id = (
            (latest_owner_log.log_metadata or {}).get("owner_user_id")
            if latest_owner_log
            else None
        )
        if explicit_owner_id and explicit_owner_id != str(user.id):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Cross-pharmacy access forbidden: pharmacy is owned by another administrator",
            )

        # 2. Check pharmacy email ownership mismatch
        if pharmacy.email and pharmacy.email.lower().strip() != user.email.lower().strip():
            # Allow only if explicitly bound via PHARMACY_OWNER_ASSIGNED above
            if explicit_owner_id != str(user.id):
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Cross-pharmacy access forbidden: email ownership mismatch",
                )

        # 3. Ensure user bound to another specific pharmacy cannot operate on unowned third-party pharmacy
        if explicit_owner_id == str(user.id) or (
            pharmacy.email and pharmacy.email.lower().strip() == user.email.lower().strip()
        ):
            return

        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Pharmacy ownership assignment is required to modify stock inventory",
        )

    async def add_or_restock_inventory(
        self,
        user: User,
        pharmacy_id: uuid.UUID,
        data: PharmacyInventoryAddIn,
    ) -> PharmacyInventoryOut:
        """Atomically add a medicine SKU or replenish stock units at an owned pharmacy."""
        pharmacy = await self.get_pharmacy(pharmacy_id)
        await self.verify_pharmacy_ownership(user, pharmacy)

        med = await self.db.get(Medicine, data.medicine_id)
        if not med:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Medicine not found")

        stmt = (
            select(PharmacyInventory)
            .where(
                PharmacyInventory.pharmacy_id == pharmacy_id,
                PharmacyInventory.medicine_id == data.medicine_id,
            )
            .with_for_update()
        )
        inv = (await self.db.execute(stmt)).scalar_one_or_none()
        if inv:
            update_values: dict[str, object] = {
                "stock_quantity": PharmacyInventory.stock_quantity + data.quantity,
            }
            if data.price is not None:
                update_values["price"] = data.price
            if data.batch_number is not None:
                update_values["batch_number"] = data.batch_number.strip()
            if data.expiry_date is not None:
                update_values["expiry_date"] = data.expiry_date

            await self.db.execute(
                update(PharmacyInventory)
                .where(PharmacyInventory.id == inv.id)
                .values(**update_values)
            )
            await self.db.flush()
            await self.db.refresh(inv)
            new_qty = inv.stock_quantity
            prev_qty = new_qty - data.quantity
            tx_type = "RESTOCK"
        else:
            prev_qty = 0
            inv = PharmacyInventory(
                pharmacy_id=pharmacy_id,
                medicine_id=data.medicine_id,
                stock_quantity=data.quantity,
                price=data.price,
                batch_number=data.batch_number.strip() if data.batch_number else None,
                expiry_date=data.expiry_date,
            )
            self.db.add(inv)
            await self.db.flush()
            tx_type = "ADDITION"

        self.db.add(
            AuditLog(
                id=uuid.uuid4(),
                user_id=user.id,
                action="PHARMACY_INVENTORY_TRANSACTION",
                entity_type="pharmacy_inventory",
                entity_id=str(pharmacy_id),
                log_metadata={
                    "inventory_id": str(inv.id),
                    "medicine_id": str(med.id),
                    "medicine_name": med.name,
                    "transaction_type": tx_type,
                    "delta_quantity": data.quantity,
                    "previous_quantity": prev_qty,
                    "new_quantity": inv.stock_quantity,
                    "batch_number": inv.batch_number,
                    "expiry_date": inv.expiry_date.isoformat() if inv.expiry_date else None,
                    "reason": data.reason.strip() if data.reason else "Stock replenishment",
                },
            )
        )
        await self.db.commit()
        await self.db.refresh(inv)
        return PharmacyInventoryOut(
            id=inv.id,
            pharmacy_id=inv.pharmacy_id,
            medicine_id=inv.medicine_id,
            medicine_name=med.name,
            medicine_generic_name=med.generic_name,
            stock_quantity=inv.stock_quantity,
            price=inv.price,
            batch_number=inv.batch_number,
            expiry_date=inv.expiry_date,
        )

    async def adjust_inventory(
        self,
        user: User,
        pharmacy_id: uuid.UUID,
        inventory_id: uuid.UUID,
        data: PharmacyInventoryAdjustIn,
    ) -> PharmacyInventoryOut:
        """Atomically adjust stock quantity or batch metadata while blocking negative stock."""
        pharmacy = await self.get_pharmacy(pharmacy_id)
        await self.verify_pharmacy_ownership(user, pharmacy)

        stmt = (
            select(PharmacyInventory)
            .where(
                PharmacyInventory.id == inventory_id,
                PharmacyInventory.pharmacy_id == pharmacy_id,
            )
            .with_for_update()
        )
        inv = (await self.db.execute(stmt)).scalar_one_or_none()
        if not inv:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Pharmacy inventory record not found",
            )

        if data.quantity_delta is not None:
            delta = data.quantity_delta
            cond_stmt = (
                update(PharmacyInventory)
                .where(
                    PharmacyInventory.id == inv.id,
                    PharmacyInventory.stock_quantity + delta >= 0,
                )
                .values(stock_quantity=PharmacyInventory.stock_quantity + delta)
            )
            upd_res = await self.db.execute(cond_stmt)
            if (upd_res.rowcount or 0) != 1:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                    detail="NEGATIVE_INVENTORY_FORBIDDEN: Inventory stock quantity cannot become negative",
                )
            await self.db.flush()
            await self.db.refresh(inv)
            new_qty = inv.stock_quantity
            prev_qty = new_qty - delta
        elif data.stock_quantity is not None:
            prev_qty = inv.stock_quantity
            new_qty = data.stock_quantity
            delta = new_qty - prev_qty
            inv.stock_quantity = new_qty
        else:
            prev_qty = inv.stock_quantity
            new_qty = prev_qty
            delta = 0

        if data.price is not None:
            inv.price = data.price
        if data.batch_number is not None:
            inv.batch_number = data.batch_number.strip()
        if data.expiry_date is not None:
            inv.expiry_date = data.expiry_date

        med = await self.db.get(Medicine, inv.medicine_id)
        self.db.add(
            AuditLog(
                id=uuid.uuid4(),
                user_id=user.id,
                action="PHARMACY_INVENTORY_TRANSACTION",
                entity_type="pharmacy_inventory",
                entity_id=str(pharmacy_id),
                log_metadata={
                    "inventory_id": str(inv.id),
                    "medicine_id": str(inv.medicine_id),
                    "medicine_name": med.name if med else None,
                    "transaction_type": data.transaction_type,
                    "delta_quantity": delta,
                    "previous_quantity": prev_qty,
                    "new_quantity": new_qty,
                    "batch_number": inv.batch_number,
                    "expiry_date": inv.expiry_date.isoformat() if inv.expiry_date else None,
                    "reason": data.reason.strip(),
                },
            )
        )
        await self.db.commit()
        await self.db.refresh(inv)
        return PharmacyInventoryOut(
            id=inv.id,
            pharmacy_id=inv.pharmacy_id,
            medicine_id=inv.medicine_id,
            medicine_name=med.name if med else None,
            medicine_generic_name=med.generic_name if med else None,
            stock_quantity=inv.stock_quantity,
            price=inv.price,
            batch_number=inv.batch_number,
            expiry_date=inv.expiry_date,
        )

    async def list_inventory_transactions(
        self,
        user: User,
        pharmacy_id: uuid.UUID,
        *,
        limit: int = 50,
    ) -> PharmacyInventoryTransactionListResponse:
        """Retrieve immutable stock transaction ledger for an owned pharmacy."""
        pharmacy = await self.get_pharmacy(pharmacy_id)
        await self.verify_pharmacy_ownership(user, pharmacy)

        q = (
            select(AuditLog)
            .where(
                AuditLog.entity_type == "pharmacy_inventory",
                AuditLog.entity_id == str(pharmacy_id),
                AuditLog.action == "PHARMACY_INVENTORY_TRANSACTION",
            )
            .order_by(desc(AuditLog.created_at))
            .limit(limit)
        )
        rows = (await self.db.execute(q)).scalars().all()
        items: list[PharmacyInventoryTransactionOut] = []
        for r in rows:
            meta = r.log_metadata or {}
            items.append(
                PharmacyInventoryTransactionOut(
                    id=r.id,
                    pharmacy_id=pharmacy_id,
                    inventory_id=uuid.UUID(meta["inventory_id"]) if meta.get("inventory_id") else None,
                    medicine_id=uuid.UUID(meta["medicine_id"]) if meta.get("medicine_id") else None,
                    medicine_name=meta.get("medicine_name"),
                    transaction_type=str(meta.get("transaction_type", "ADJUSTMENT")),
                    delta_quantity=int(meta.get("delta_quantity", 0)),
                    previous_quantity=meta.get("previous_quantity"),
                    new_quantity=meta.get("new_quantity"),
                    batch_number=meta.get("batch_number"),
                    expiry_date=meta.get("expiry_date"),
                    reason=meta.get("reason"),
                    actor_user_id=r.user_id,
                    created_at=r.created_at,
                )
            )
        return PharmacyInventoryTransactionListResponse(items=items, total=len(items))
