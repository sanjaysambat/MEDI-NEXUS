"""MediNexus AI API v2 - Prescription Service.

Encapsulates prescription issuance, patient/doctor dual ownership validation,
cryptographic verification token handling, and pharmacy stock fulfillment.
"""

from datetime import datetime, timezone
import re
import uuid

from fastapi import HTTPException, status
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import create_prescription_token, decode_prescription_token
from app.models.appointment import Appointment
from app.models.audit import AuditLog
from app.models.doctor import DoctorProfile, VerificationStatus
from app.models.hr_quality import HrStaffMember
from app.models.inpatient import InpatientAdmission
from app.models.patient import PatientProfile
from app.models.pharmacy import Medicine, Pharmacy, PharmacyInventory
from app.models.prescription import Prescription, PrescriptionStatus
from app.models.prescription_item import PrescriptionItem
from app.models.user import Role, User
from app.schemas.prescription import (
    PrescriptionIn,
    PrescriptionItemOut,
    PrescriptionListResponse,
    PrescriptionOut,
)
from app.services.pharmacy import PharmacyService


_QTY_TAG_RE = re.compile(r"\[QTY:(\d+)\]", re.IGNORECASE)
_QTY_TEXT_RE = re.compile(r"\b(?:quantity|qty)\s*[:=]\s*(\d+)\b", re.IGNORECASE)


def _encode_item_instructions(instructions: str | None, quantity: int | None) -> str | None:
    clean = instructions.strip() if instructions else None
    if quantity is not None and quantity >= 1:
        tag = f"[QTY:{quantity}]"
        if clean:
            if _QTY_TAG_RE.search(clean):
                return _QTY_TAG_RE.sub(tag, clean, count=1)
            return f"{tag} {clean}"
        return tag
    return clean


def _extract_item_quantity(item: PrescriptionItem) -> int:
    text = item.instructions or ""
    for pat in (_QTY_TAG_RE, _QTY_TEXT_RE):
        m = pat.search(text)
        if m:
            try:
                val = int(m.group(1))
                if val >= 1:
                    return min(val, 1000)
            except ValueError:
                pass
    return 1


class PrescriptionService:
    """Service orchestrating digital prescriptions, verification, and pharmacy dispensing."""

    def __init__(self, db: AsyncSession):
        self.db = db

    def _build_prescription_out(
        self,
        prescription: Prescription,
        doctor_name: str | None = None,
    ) -> PrescriptionOut:
        """Compose a structured PrescriptionOut model with populated medicine line items."""
        items_out = [
            PrescriptionItemOut(
                id=item.id,
                medicine_id=item.medicine_id,
                medicine_name=item.medicine.name if item.medicine else None,
                dosage=item.dosage,
                frequency=item.frequency,
                duration=item.duration,
                route=item.route,
                instructions=item.instructions,
                quantity=_extract_item_quantity(item),
            )
            for item in prescription.items
        ]

        doc_name = doctor_name
        if not doc_name and prescription.doctor and prescription.doctor.user:
            doc_name = prescription.doctor.user.full_name

        token = create_prescription_token(prescription.id, prescription.expires_at)

        return PrescriptionOut(
            id=prescription.id,
            patient_id=prescription.patient_id,
            doctor_id=prescription.doctor_id,
            doctor_name=doc_name,
            appointment_id=prescription.appointment_id,
            status=prescription.status,
            issued_at=prescription.issued_at,
            expires_at=prescription.expires_at,
            notes=prescription.notes,
            verification_token=token,
            created_at=prescription.created_at,
            items=items_out,
        )

    async def create_prescription(self, user: User, data: PrescriptionIn) -> PrescriptionOut:
        """Issue a digital prescription strictly bound to an authenticated doctor."""
        if user.role != Role.DOCTOR:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Only doctors can issue prescriptions",
            )

        # 1. Resolve and verify doctor profile
        doc_stmt = select(DoctorProfile).where(DoctorProfile.user_id == user.id)
        doctor = (await self.db.execute(doc_stmt)).scalar_one_or_none()
        if not doctor:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Doctor profile not found",
            )
        if doctor.verification != VerificationStatus.VERIFIED:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Only verified doctors are authorized to issue prescriptions",
            )

        # 2. Verify target patient exists
        patient = await self.db.get(PatientProfile, data.patient_id)
        if not patient:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Patient profile not found",
            )

        # 3. Validate appointment and clinical relationship if specified
        if data.appointment_id:
            appt = await self.db.get(Appointment, data.appointment_id)
            if not appt:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Referenced appointment not found",
                )
            if appt.doctor_id != doctor.id:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Appointment does not belong to this doctor",
                )
            if appt.patient_user_id != patient.user_id:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Appointment does not belong to this patient",
                )
        else:
            # Check if doctor has a clinical relationship (appointment history) with patient
            rel_stmt = select(func.count(Appointment.id)).where(
                Appointment.doctor_id == doctor.id,
                Appointment.patient_user_id == patient.user_id,
            )
            rel_count = (await self.db.execute(rel_stmt)).scalar_one()

            patient_total_stmt = select(func.count(Appointment.id)).where(
                Appointment.patient_user_id == patient.user_id
            )
            patient_total = (await self.db.execute(patient_total_stmt)).scalar_one()

            if patient_total > 0 and rel_count == 0:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Doctor does not have an active clinical relationship with this patient",
                )

        # 4. Verify all prescribed medicines exist in the formulary in one batch query
        unique_med_ids = list({item.medicine_id for item in data.items})
        meds_rows = (
            await self.db.execute(select(Medicine).where(Medicine.id.in_(unique_med_ids)))
        ).scalars().all() if unique_med_ids else []
        med_map = {m.id: m for m in meds_rows}
        med_items: list[tuple[any, Medicine]] = []
        for item in data.items:
            med = med_map.get(item.medicine_id)
            if not med:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail=f"Medicine with ID {item.medicine_id} not found in formulary",
                )
            med_items.append((item, med))

        # 5. Persist prescription
        now = datetime.now(timezone.utc).replace(tzinfo=None)
        expires_time = data.expires_at.replace(tzinfo=None) if data.expires_at and data.expires_at.tzinfo else data.expires_at

        prescription = Prescription(
            patient_id=data.patient_id,
            doctor_id=doctor.id,
            appointment_id=data.appointment_id,
            status=PrescriptionStatus.ACTIVE.value,
            issued_at=now,
            expires_at=expires_time,
            notes=data.notes.strip() if data.notes else None,
        )
        self.db.add(prescription)
        await self.db.flush()

        # 6. Persist line items
        for itm, med in med_items:
            pi = PrescriptionItem(
                prescription_id=prescription.id,
                medicine_id=itm.medicine_id,
                dosage=itm.dosage.strip() if itm.dosage else None,
                frequency=itm.frequency.strip() if itm.frequency else None,
                duration=itm.duration.strip() if itm.duration else None,
                route=itm.route.strip() if itm.route else None,
                instructions=_encode_item_instructions(itm.instructions, getattr(itm, "quantity", None)),
            )
            self.db.add(pi)

        await self.db.commit()
        await self.db.refresh(prescription)

        return self._build_prescription_out(prescription, doctor_name=user.full_name)

    async def list_prescriptions(
        self,
        user: User,
        patient_id: uuid.UUID | None = None,
        status_filter: str | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> PrescriptionListResponse:
        """List prescriptions enforcing role-based boundaries and IDOR isolation."""
        q = (
            select(Prescription, User.full_name.label("doctor_name"))
            .join(DoctorProfile, DoctorProfile.id == Prescription.doctor_id)
            .join(User, User.id == DoctorProfile.user_id)
        )

        actor_role = user.effective_role
        if actor_role == Role.PATIENT:
            patient_stmt = select(PatientProfile).where(PatientProfile.user_id == user.id)
            patient_profile = (await self.db.execute(patient_stmt)).scalar_one_or_none()
            if not patient_profile:
                return PrescriptionListResponse(items=[], total=0, page=page, page_size=page_size)
            if patient_id and patient_id != patient_profile.id:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Access denied: You can only view your own prescriptions",
                )
            q = q.where(Prescription.patient_id == patient_profile.id)

        elif actor_role == Role.DOCTOR:
            doc_stmt = select(DoctorProfile).where(DoctorProfile.user_id == user.id)
            doc_profile = (await self.db.execute(doc_stmt)).scalar_one_or_none()
            if not doc_profile:
                return PrescriptionListResponse(items=[], total=0, page=page, page_size=page_size)

            if patient_id:
                # Verify doctor-patient clinical relationship
                rel_stmt = select(func.count(Appointment.id)).join(
                    PatientProfile, PatientProfile.user_id == Appointment.patient_user_id
                ).where(
                    Appointment.doctor_id == doc_profile.id,
                    PatientProfile.id == patient_id,
                )
                if (await self.db.execute(rel_stmt)).scalar_one() == 0:
                    raise HTTPException(
                        status_code=status.HTTP_403_FORBIDDEN,
                        detail="No clinical relationship with this patient",
                    )
                q = q.where(Prescription.patient_id == patient_id)
            else:
                q = q.where(Prescription.doctor_id == doc_profile.id)

        elif actor_role == Role.NURSE:
            nurse_hids = list(
                (
                    await self.db.execute(
                        select(HrStaffMember.hospital_id).where(
                            HrStaffMember.user_id == user.id,
                            HrStaffMember.hospital_id.is_not(None),
                        )
                    )
                )
                .scalars()
                .all()
            )
            if not nurse_hids:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Nurse account is not bound to an authorized hospital facility",
                )
            adm_pids = select(InpatientAdmission.patient_id).where(
                InpatientAdmission.hospital_id.in_(nurse_hids)
            )
            q = q.where(
                (DoctorProfile.hospital_id.in_(nurse_hids))
                | (Prescription.patient_id.in_(adm_pids))
            )
            if patient_id:
                q = q.where(Prescription.patient_id == patient_id)

        elif actor_role in (Role.PHARMACY_ADMIN, Role.SYSTEM_ADMIN, Role.HOSPITAL_ADMIN):
            if patient_id:
                q = q.where(Prescription.patient_id == patient_id)
        else:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Unauthorized role for prescription lookup",
            )

        if status_filter:
            q = q.where(Prescription.status == status_filter.strip().lower())

        count_stmt = select(func.count()).select_from(q.subquery())
        total = (await self.db.execute(count_stmt)).scalar_one()

        stmt = q.order_by(Prescription.created_at.desc()).offset((page - 1) * page_size).limit(page_size)
        rows = (await self.db.execute(stmt)).all()

        items = [self._build_prescription_out(rx, doctor_name=d_name) for rx, d_name in rows]

        return PrescriptionListResponse(
            items=items,
            total=total,
            page=page,
            page_size=page_size,
        )

    async def get_prescription(self, user: User, prescription_id: uuid.UUID) -> PrescriptionOut:
        """Retrieve a single prescription subject to strict dual ownership and authorization."""
        q = (
            select(Prescription, User.full_name.label("doctor_name"))
            .join(DoctorProfile, DoctorProfile.id == Prescription.doctor_id)
            .join(User, User.id == DoctorProfile.user_id)
            .where(Prescription.id == prescription_id)
        )
        row = (await self.db.execute(q)).first()
        if not row:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Prescription not found",
            )
        prescription, doc_name = row

        # Enforce dual ownership
        actor_role = user.effective_role
        if actor_role == Role.PATIENT:
            p_profile = (
                await self.db.execute(select(PatientProfile).where(PatientProfile.user_id == user.id))
            ).scalar_one_or_none()
            if not p_profile or prescription.patient_id != p_profile.id:
                # Return 404 to prevent resource enumeration
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Prescription not found",
                )

        elif actor_role == Role.DOCTOR:
            d_profile = (
                await self.db.execute(select(DoctorProfile).where(DoctorProfile.user_id == user.id))
            ).scalar_one_or_none()
            if not d_profile:
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Prescription not found")

            if prescription.doctor_id != d_profile.id:
                # Check for active clinical relationship
                rel_stmt = select(func.count(Appointment.id)).join(
                    PatientProfile, PatientProfile.user_id == Appointment.patient_user_id
                ).where(
                    Appointment.doctor_id == d_profile.id,
                    PatientProfile.id == prescription.patient_id,
                )
                if (await self.db.execute(rel_stmt)).scalar_one() == 0:
                    raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Prescription not found")

        elif actor_role == Role.NURSE:
            nurse_hids = list(
                (
                    await self.db.execute(
                        select(HrStaffMember.hospital_id).where(
                            HrStaffMember.user_id == user.id,
                            HrStaffMember.hospital_id.is_not(None),
                        )
                    )
                )
                .scalars()
                .all()
            )
            if not nurse_hids:
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Prescription not found")
            doc_prof = await self.db.get(DoctorProfile, prescription.doctor_id)
            doc_in_hosp = bool(doc_prof and doc_prof.hospital_id in nurse_hids)
            adm_in_hosp = await self.db.scalar(
                select(func.count(InpatientAdmission.id)).where(
                    InpatientAdmission.patient_id == prescription.patient_id,
                    InpatientAdmission.hospital_id.in_(nurse_hids),
                )
            )
            if not (doc_in_hosp or (adm_in_hosp or 0) > 0):
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Prescription not found")

        elif actor_role not in (Role.PHARMACY_ADMIN, Role.SYSTEM_ADMIN, Role.HOSPITAL_ADMIN):
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Prescription not found")

        return self._build_prescription_out(prescription, doctor_name=doc_name)

    async def verify_prescription_token(self, user: User, token: str) -> PrescriptionOut:
        """Verify prescription cryptographic token for authorized pharmacy staff."""
        if user.role not in (Role.PHARMACY_ADMIN, Role.SYSTEM_ADMIN, Role.HOSPITAL_ADMIN):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Only authorized pharmacy staff and administrators can verify prescription tokens",
            )

        try:
            payload = decode_prescription_token(token)
        except Exception as e:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Invalid or expired verification token: {e}",
            )

        rx_id_str = payload.get("sub")
        if not rx_id_str:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Malformed verification token",
            )

        try:
            rx_id = uuid.UUID(rx_id_str)
        except ValueError:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid prescription ID in token",
            )

        return await self.get_prescription(user, rx_id)

    async def dispense_prescription(
        self,
        user: User,
        prescription_id: uuid.UUID,
        pharmacy_id: uuid.UUID | None = None,
    ) -> PrescriptionOut:
        """Fulfill and dispense prescription, decrementing pharmacy stock levels safely."""
        if user.role not in (Role.PHARMACY_ADMIN, Role.SYSTEM_ADMIN, Role.HOSPITAL_ADMIN):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Only pharmacy staff and administrators can dispense prescriptions",
            )

        prescription = await self.db.get(Prescription, prescription_id)
        if not prescription:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Prescription not found",
            )

        # State checks
        if prescription.status == "dispensed":
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="ALREADY_DISPENSED: Prescription has already been dispensed",
            )
        if prescription.status == "cancelled":
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="PRESCRIPTION_CANCELLED: Cannot dispense cancelled prescription",
            )

        # Expiry check
        if prescription.expires_at:
            now = datetime.now(timezone.utc)
            exp = prescription.expires_at if prescription.expires_at.tzinfo else prescription.expires_at.replace(tzinfo=timezone.utc)
            if exp < now:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="PRESCRIPTION_EXPIRED: Prescription has expired and cannot be dispensed",
                )

        # Verify pharmacy facility ownership BEFORE claiming or deducting inventory
        pharmacy: Pharmacy | None = None
        if pharmacy_id:
            pharmacy = await self.db.get(Pharmacy, pharmacy_id)
            if not pharmacy:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Pharmacy facility not found",
                )
            await PharmacyService(self.db).verify_pharmacy_ownership(user, pharmacy)

        # Atomic single-dispense claim prevents concurrent double-dispense
        claim_res = await self.db.execute(
            update(Prescription)
            .where(
                Prescription.id == prescription_id,
                Prescription.status.notin_(["dispensed", "cancelled"]),
            )
            .values(status="dispensed")
        )
        if (claim_res.rowcount or 0) != 1:
            await self.db.rollback()
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="ALREADY_DISPENSED: Prescription has already been dispensed",
            )

        # Inventory stock check and atomic deduction for prescribed quantities
        if pharmacy_id and pharmacy:
            items_stmt = select(PrescriptionItem).where(PrescriptionItem.prescription_id == prescription_id)
            items = (await self.db.execute(items_stmt)).scalars().all()

            for it in items:
                dispense_qty = _extract_item_quantity(it)
                inv_stmt = (
                    select(PharmacyInventory)
                    .where(
                        PharmacyInventory.pharmacy_id == pharmacy_id,
                        PharmacyInventory.medicine_id == it.medicine_id,
                    )
                    .with_for_update()
                )
                inv = (await self.db.execute(inv_stmt)).scalar_one_or_none()
                med = await self.db.get(Medicine, it.medicine_id)
                med_name = med.name if med else "Prescribed medicine"

                if not inv:
                    await self.db.rollback()
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail=f"INSUFFICIENT_STOCK: Insufficient stock for '{med_name}' at selected pharmacy",
                    )

                deduct_res = await self.db.execute(
                    update(PharmacyInventory)
                    .where(
                        PharmacyInventory.id == inv.id,
                        PharmacyInventory.stock_quantity >= dispense_qty,
                    )
                    .values(stock_quantity=PharmacyInventory.stock_quantity - dispense_qty)
                )
                if (deduct_res.rowcount or 0) != 1:
                    await self.db.rollback()
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail=f"INSUFFICIENT_STOCK: Insufficient stock for '{med_name}' at selected pharmacy",
                    )
                await self.db.flush()
                await self.db.refresh(inv)
                new_qty = inv.stock_quantity
                prev_qty = new_qty + dispense_qty
                self.db.add(
                    AuditLog(
                        id=uuid.uuid4(),
                        user_id=user.id,
                        action="PHARMACY_INVENTORY_TRANSACTION",
                        entity_type="pharmacy_inventory",
                        entity_id=str(pharmacy_id),
                        log_metadata={
                            "inventory_id": str(inv.id),
                            "medicine_id": str(it.medicine_id),
                            "medicine_name": med_name,
                            "transaction_type": "DISPENSE",
                            "delta_quantity": -dispense_qty,
                            "previous_quantity": prev_qty,
                            "new_quantity": new_qty,
                            "batch_number": inv.batch_number,
                            "expiry_date": inv.expiry_date.isoformat() if inv.expiry_date else None,
                            "reason": f"Dispensed prescription {prescription_id} (qty={dispense_qty})",
                        },
                    )
                )

        await self.db.commit()
        await self.db.refresh(prescription)

        return await self.get_prescription(user, prescription_id)

    async def update_prescription_status(
        self,
        user: User,
        prescription_id: uuid.UUID,
        new_status: str,
    ) -> PrescriptionOut:
        """Update prescription lifecycle status (e.g. cancellation)."""
        if user.role not in (Role.PHARMACY_ADMIN, Role.SYSTEM_ADMIN, Role.HOSPITAL_ADMIN):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Only pharmacy staff and administrators can update prescription status",
            )

        prescription = await self.db.get(Prescription, prescription_id)
        if not prescription:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Prescription not found",
            )

        if prescription.status == "dispensed":
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Dispensed prescriptions cannot have status modified",
            )

        prescription.status = new_status.strip().lower()
        await self.db.commit()
        await self.db.refresh(prescription)

        return await self.get_prescription(user, prescription_id)
