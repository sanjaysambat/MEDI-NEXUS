"""MediNexus AI API v2 - Billing & Revenue Cycle Management (RCM) Service."""

from decimal import Decimal, ROUND_HALF_UP
import secrets
import uuid

from fastapi import HTTPException, status
from sqlalchemy import desc, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.appointment import Appointment
from app.models.doctor import DoctorProfile
from app.models.core_clinical import (
    BillingTransaction,
    InvoiceLineItem,
    PatientInvoice,
)
from app.models.inpatient import InpatientAdmission
from app.models.insurance import (
    InsuranceClaim,
    InsurancePolicy,
    InsurancePreAuthorization,
    InsuranceProvider,
)
from app.models.user import Role, User
from app.schemas.billing import (
    BillingAdjustmentIn,
    BillingPaymentIn,
    BillingTransactionOut,
    BillingTransactionType,
    InvoiceChargeIn,
    InvoiceCreateIn,
    InvoiceStatus,
    PatientInvoiceOut,
)
from app.services.clinical_access import ClinicalAccessHelper, utcnow_naive

CENT = Decimal("0.01")


def _q2(val: Decimal | int | float | str) -> Decimal:
    return Decimal(str(val)).quantize(CENT, rounding=ROUND_HALF_UP)


class BillingService:
    """Service layer managing itemized invoices, insurance linkage, payments, credits, and immutable financial ledger."""

    def __init__(self, db: AsyncSession) -> None:
        self.db = db
        self.access = ClinicalAccessHelper(db)

    def _recompute_totals(self, inv: PatientInvoice) -> None:
        inv.subtotal_amount = _q2(inv.subtotal_amount)
        inv.tax_amount = _q2(inv.tax_amount)
        inv.adjustment_amount = _q2(inv.adjustment_amount)
        inv.paid_amount = _q2(inv.paid_amount)
        total = _q2(inv.subtotal_amount + inv.tax_amount + inv.adjustment_amount)
        if total < Decimal("0.00"):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Adjustment would produce negative invoice total",
            )
        inv.total_amount = total
        balance = _q2(total - inv.paid_amount)
        if balance < Decimal("0.00"):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Balance due cannot become negative; issue a refund instead of credit adjustment",
            )
        inv.balance_due = balance

    async def _authorize_invoice_read(
        self, actor: User, inv: PatientInvoice
    ) -> None:
        role = actor.effective_role
        if role == Role.SYSTEM_ADMIN:
            return
        if role == Role.PATIENT:
            pat = await self.access.get_patient_by_user_or_404(actor.id)
            if inv.patient_id != pat.id:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Invoice not found",
                )
            return
        if role == Role.INSURANCE_AGENT:
            provider = await self.db.scalar(
                select(InsuranceProvider).where(
                    InsuranceProvider.owner_user_id == actor.id
                )
            )
            if not provider or not inv.insurance_policy_id:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Insurance officer can only inspect invoices linked to their organization's policies",
                )
            pol = await self.db.get(InsurancePolicy, inv.insurance_policy_id)
            if not pol or pol.provider_id != provider.id:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Cross-insurer billing access forbidden",
                )
            return
        await self.access.enforce_patient_clinical_access(
            actor, inv.patient_id, hospital_id=inv.hospital_id
        )

    async def _authorize_billing_write(
        self, actor: User, hospital_id: uuid.UUID | None
    ) -> uuid.UUID | None:
        role = actor.effective_role
        if role not in (Role.HOSPITAL_ADMIN, Role.SYSTEM_ADMIN):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Only authorized hospital billing administrators or system administrators may mutate invoices or ledger entries",
            )
        if role == Role.HOSPITAL_ADMIN:
            owned = await self.access.get_owned_hospital_ids(actor)
            if not owned:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Hospital administrator is not bound to any hospital facility",
                )
            if hospital_id is not None and hospital_id not in owned:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Cross-hospital billing mutation is forbidden",
                )
            if hospital_id is None:
                hospital_id = next(iter(owned))
        return hospital_id

    async def _validate_insurance_links(
        self,
        patient_id: uuid.UUID,
        policy_id: uuid.UUID | None,
        claim_id: uuid.UUID | None,
        preauth_id: uuid.UUID | None,
    ) -> None:
        if policy_id is not None:
            pol = await self.db.get(InsurancePolicy, policy_id)
            if not pol or pol.patient_id != patient_id:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Insurance policy not found for target patient",
                )
        if claim_id is not None:
            clm = await self.db.get(InsuranceClaim, claim_id)
            if not clm or clm.patient_id != patient_id:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Insurance claim not found for target patient",
                )
        if preauth_id is not None:
            pa = await self.db.get(InsurancePreAuthorization, preauth_id)
            if not pa or pa.patient_id != patient_id:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Insurance pre-authorization not found for target patient",
                )

    async def _append_charge_row(
        self, inv: PatientInvoice, charge: InvoiceChargeIn
    ) -> InvoiceLineItem:
        qty = _q2(charge.quantity)
        unit_price = _q2(charge.unit_price)
        line_total = _q2(qty * unit_price)

        src_type = charge.source_entity_type.value if charge.source_entity_type else None
        if charge.source_entity_id is not None:
            effective_src_type = src_type or "manual"
            dup = await self.db.scalar(
                select(InvoiceLineItem.id).where(
                    InvoiceLineItem.source_entity_type == effective_src_type,
                    InvoiceLineItem.source_entity_id == charge.source_entity_id,
                    InvoiceLineItem.charge_category == charge.charge_category.value,
                )
            )
            if dup is not None:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail=(
                        f"Duplicate billing prevented: charge already exists for "
                        f"{effective_src_type}:{charge.source_entity_id} ({charge.charge_category.value})"
                    ),
                )
            src_type = effective_src_type

        item = InvoiceLineItem(
            id=uuid.uuid4(),
            invoice_id=inv.id,
            charge_category=charge.charge_category.value,
            source_entity_type=src_type,
            source_entity_id=charge.source_entity_id,
            billing_code=charge.billing_code.strip() if charge.billing_code else None,
            description=charge.description.strip(),
            quantity=qty,
            unit_price=unit_price,
            line_total=line_total,
        )
        self.db.add(item)
        inv.subtotal_amount = _q2(Decimal(inv.subtotal_amount) + line_total)
        return item

    async def create_invoice(
        self, actor: User, payload: InvoiceCreateIn
    ) -> PatientInvoiceOut:
        hospital_id = await self._authorize_billing_write(actor, payload.hospital_id)
        patient = await self.access.get_patient_or_404(payload.patient_id)

        if payload.appointment_id:
            appt = await self.db.get(Appointment, payload.appointment_id)
            if not appt or appt.patient_user_id != patient.user_id:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Appointment not found for target patient",
                )
            if hospital_id is None and appt.doctor_id:
                doc = await self.db.get(DoctorProfile, appt.doctor_id)
                hospital_id = doc.hospital_id if doc else None

        if payload.admission_id:
            adm = await self.db.get(InpatientAdmission, payload.admission_id)
            if not adm or adm.patient_id != patient.id:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Admission not found for target patient",
                )
            hospital_id = hospital_id or adm.hospital_id

        await self._authorize_billing_write(actor, hospital_id)
        await self._validate_insurance_links(
            patient.id,
            payload.insurance_policy_id,
            payload.insurance_claim_id,
            payload.preauthorization_id,
        )

        currency = payload.currency.strip().upper()
        if not currency.isalpha() or len(currency) != 3:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="Currency must be a valid 3-letter ISO 4217 code (e.g. INR, USD)",
            )

        now = utcnow_naive()
        inv = PatientInvoice(
            id=uuid.uuid4(),
            invoice_number=f"INV-{now.strftime('%Y%m%d')}-{secrets.token_hex(3).upper()}",
            patient_id=patient.id,
            hospital_id=hospital_id,
            appointment_id=payload.appointment_id,
            admission_id=payload.admission_id,
            insurance_policy_id=payload.insurance_policy_id,
            insurance_claim_id=payload.insurance_claim_id,
            preauthorization_id=payload.preauthorization_id,
            currency=currency,
            status=(
                InvoiceStatus.ISSUED.value
                if payload.issue_immediately
                else InvoiceStatus.DRAFT.value
            ),
            subtotal_amount=Decimal("0.00"),
            tax_amount=_q2(payload.tax_amount),
            adjustment_amount=Decimal("0.00"),
            total_amount=Decimal("0.00"),
            paid_amount=Decimal("0.00"),
            balance_due=Decimal("0.00"),
            due_date=payload.due_date,
            issued_at=now if payload.issue_immediately else None,
            notes=payload.notes,
            created_by_user_id=actor.id,
            version=1,
        )
        self.db.add(inv)
        await self.db.flush()

        for charge in payload.charges:
            await self._append_charge_row(inv, charge)

        self._recompute_totals(inv)
        try:
            await self.db.flush()
        except IntegrityError as exc:
            await self.db.rollback()
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Duplicate invoice or duplicate billable clinical source charge rejected",
            ) from exc

        await self.access.log_audit(
            actor.id,
            "INVOICE_CREATED",
            "patient_invoice",
            str(inv.id),
            {
                "invoice_number": inv.invoice_number,
                "patient_id": str(inv.patient_id),
                "total_amount": str(inv.total_amount),
                "currency": inv.currency,
                "status": inv.status,
            },
        )
        await self.db.commit()
        await self.db.refresh(inv)
        return PatientInvoiceOut.model_validate(inv)

    async def add_charge(
        self, actor: User, invoice_id: uuid.UUID, charge: InvoiceChargeIn
    ) -> PatientInvoiceOut:
        stmt = (
            select(PatientInvoice)
            .where(PatientInvoice.id == invoice_id)
            .with_for_update()
        )
        inv = (await self.db.execute(stmt)).scalar_one_or_none()
        if not inv:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Invoice not found"
            )
        await self._authorize_billing_write(actor, inv.hospital_id)

        if inv.status in (InvoiceStatus.VOIDED.value, InvoiceStatus.REFUNDED.value):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Cannot add charges to invoice in status '{inv.status}'",
            )
        if inv.status == InvoiceStatus.PAID.value:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Cannot modify charges on a fully settled invoice; create a new invoice",
            )

        await self._append_charge_row(inv, charge)
        self._recompute_totals(inv)
        inv.version += 1

        try:
            await self.db.flush()
        except IntegrityError as exc:
            await self.db.rollback()
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Duplicate charge for this clinical source item is prohibited",
            ) from exc

        await self.access.log_audit(
            actor.id,
            "INVOICE_CHARGE_ADDED",
            "patient_invoice",
            str(inv.id),
            {
                "category": charge.charge_category.value,
                "total_amount": str(inv.total_amount),
                "balance_due": str(inv.balance_due),
            },
        )
        await self.db.commit()
        await self.db.refresh(inv)
        return PatientInvoiceOut.model_validate(inv)

    async def issue_invoice(
        self, actor: User, invoice_id: uuid.UUID
    ) -> PatientInvoiceOut:
        stmt = (
            select(PatientInvoice)
            .where(PatientInvoice.id == invoice_id)
            .with_for_update()
        )
        inv = (await self.db.execute(stmt)).scalar_one_or_none()
        if not inv:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Invoice not found"
            )
        await self._authorize_billing_write(actor, inv.hospital_id)

        if inv.status != InvoiceStatus.DRAFT.value:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Only DRAFT invoices can be issued (current: '{inv.status}')",
            )
        if not inv.line_items:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="Cannot issue an empty invoice with no charge line items",
            )

        inv.status = (
            InvoiceStatus.PAID.value
            if inv.balance_due == Decimal("0.00")
            else InvoiceStatus.ISSUED.value
        )
        inv.issued_at = utcnow_naive()
        inv.version += 1

        await self.access.log_audit(
            actor.id,
            "INVOICE_ISSUED",
            "patient_invoice",
            str(inv.id),
            {"invoice_number": inv.invoice_number, "total_amount": str(inv.total_amount)},
        )
        await self.db.commit()
        await self.db.refresh(inv)
        return PatientInvoiceOut.model_validate(inv)

    async def record_payment(
        self, actor: User, invoice_id: uuid.UUID, payload: BillingPaymentIn
    ) -> PatientInvoiceOut:
        amount = _q2(payload.amount)

        if payload.idempotency_key:
            existing_txn = await self.db.scalar(
                select(BillingTransaction).where(
                    BillingTransaction.idempotency_key == payload.idempotency_key
                )
            )
            if existing_txn is not None:
                if (
                    existing_txn.invoice_id != invoice_id
                    or existing_txn.transaction_type != BillingTransactionType.PAYMENT.value
                    or _q2(existing_txn.amount) != amount
                ):
                    raise HTTPException(
                        status_code=status.HTTP_409_CONFLICT,
                        detail="Idempotency key already used with different payment parameters",
                    )
                inv_existing = await self.db.get(PatientInvoice, invoice_id)
                await self._authorize_billing_write(actor, inv_existing.hospital_id if inv_existing else None)
                return PatientInvoiceOut.model_validate(inv_existing)

        stmt = (
            select(PatientInvoice)
            .where(PatientInvoice.id == invoice_id)
            .with_for_update()
        )
        inv = (await self.db.execute(stmt)).scalar_one_or_none()
        if not inv:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Invoice not found"
            )
        await self._authorize_billing_write(actor, inv.hospital_id)

        if payload.expected_version is not None and inv.version != payload.expected_version:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Concurrent invoice modification detected; reload latest balance",
            )
        if inv.status not in (
            InvoiceStatus.ISSUED.value,
            InvoiceStatus.PARTIALLY_PAID.value,
        ):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Payments can only be posted to ISSUED or PARTIALLY_PAID invoices (current: '{inv.status}')",
            )

        prev_balance = _q2(inv.balance_due)
        if amount > prev_balance:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Payment amount {amount} exceeds remaining balance due {prev_balance}",
            )

        inv.paid_amount = _q2(Decimal(inv.paid_amount) + amount)
        self._recompute_totals(inv)
        inv.status = (
            InvoiceStatus.PAID.value
            if inv.balance_due == Decimal("0.00")
            else InvoiceStatus.PARTIALLY_PAID.value
        )
        inv.version += 1

        txn = BillingTransaction(
            id=uuid.uuid4(),
            invoice_id=inv.id,
            transaction_type=BillingTransactionType.PAYMENT.value,
            amount=amount,
            currency=inv.currency,
            payment_method=payload.payment_method.value,
            reference_number=payload.reference_number,
            idempotency_key=payload.idempotency_key,
            reason=payload.notes,
            authorized_by_user_id=actor.id,
            previous_balance=prev_balance,
            new_balance=inv.balance_due,
        )
        self.db.add(txn)

        try:
            await self.db.flush()
        except IntegrityError as exc:
            await self.db.rollback()
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Duplicate transaction idempotency key conflict",
            ) from exc

        await self.access.log_audit(
            actor.id,
            "BILLING_PAYMENT_RECORDED",
            "billing_transaction",
            str(txn.id),
            {
                "invoice_id": str(inv.id),
                "amount": str(amount),
                "currency": inv.currency,
                "new_balance": str(inv.balance_due),
                "status": inv.status,
            },
        )
        await self.db.commit()
        await self.db.refresh(inv)
        return PatientInvoiceOut.model_validate(inv)

    async def apply_adjustment_or_refund(
        self, actor: User, invoice_id: uuid.UUID, payload: BillingAdjustmentIn
    ) -> PatientInvoiceOut:
        if payload.transaction_type == BillingTransactionType.PAYMENT:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="Use /payments endpoint to record patient payments",
            )

        amount = _q2(payload.amount)
        if payload.idempotency_key:
            existing_txn = await self.db.scalar(
                select(BillingTransaction).where(
                    BillingTransaction.idempotency_key == payload.idempotency_key
                )
            )
            if existing_txn is not None:
                if (
                    existing_txn.invoice_id != invoice_id
                    or existing_txn.transaction_type != payload.transaction_type.value
                    or _q2(existing_txn.amount) != amount
                ):
                    raise HTTPException(
                        status_code=status.HTTP_409_CONFLICT,
                        detail="Idempotency key conflict on financial adjustment",
                    )
                inv_existing = await self.db.get(PatientInvoice, invoice_id)
                await self._authorize_billing_write(actor, inv_existing.hospital_id if inv_existing else None)
                return PatientInvoiceOut.model_validate(inv_existing)

        stmt = (
            select(PatientInvoice)
            .where(PatientInvoice.id == invoice_id)
            .with_for_update()
        )
        inv = (await self.db.execute(stmt)).scalar_one_or_none()
        if not inv:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Invoice not found"
            )
        await self._authorize_billing_write(actor, inv.hospital_id)

        if payload.expected_version is not None and inv.version != payload.expected_version:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Concurrent invoice modification detected",
            )
        if inv.status in (InvoiceStatus.DRAFT.value, InvoiceStatus.VOIDED.value):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Cannot record credit note/refund/adjustment for invoice in status '{inv.status}'",
            )

        prev_balance = _q2(inv.balance_due)
        if payload.transaction_type == BillingTransactionType.REFUND:
            paid = _q2(inv.paid_amount)
            if amount > paid:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail=f"Refund amount {amount} exceeds paid amount {paid}",
                )
            inv.paid_amount = _q2(paid - amount)
            self._recompute_totals(inv)
            inv.status = (
                InvoiceStatus.REFUNDED.value
                if inv.paid_amount == Decimal("0.00")
                else InvoiceStatus.PARTIALLY_PAID.value
            )
        else:
            # CREDIT_NOTE or ADJUSTMENT reduces net balance due
            if amount > prev_balance:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail=f"{payload.transaction_type.value} amount {amount} exceeds current balance due {prev_balance}",
                )
            inv.adjustment_amount = _q2(Decimal(inv.adjustment_amount) - amount)
            self._recompute_totals(inv)
            if inv.balance_due == Decimal("0.00") and inv.paid_amount >= Decimal("0.00"):
                inv.status = InvoiceStatus.PAID.value

        inv.version += 1
        txn = BillingTransaction(
            id=uuid.uuid4(),
            invoice_id=inv.id,
            transaction_type=payload.transaction_type.value,
            amount=amount,
            currency=inv.currency,
            reference_number=payload.reference_number,
            idempotency_key=payload.idempotency_key,
            reason=payload.reason.strip(),
            authorized_by_user_id=actor.id,
            previous_balance=prev_balance,
            new_balance=inv.balance_due,
        )
        self.db.add(txn)
        try:
            await self.db.flush()
        except IntegrityError as exc:
            await self.db.rollback()
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Duplicate transaction idempotency key conflict",
            ) from exc

        await self.access.log_audit(
            actor.id,
            f"BILLING_{payload.transaction_type.value}_RECORDED",
            "billing_transaction",
            str(txn.id),
            {
                "invoice_id": str(inv.id),
                "amount": str(amount),
                "new_balance": str(inv.balance_due),
                "status": inv.status,
            },
        )
        await self.db.commit()
        await self.db.refresh(inv)
        return PatientInvoiceOut.model_validate(inv)

    async def list_invoices(
        self,
        actor: User,
        *,
        patient_id: uuid.UUID | None = None,
        status_filter: str | None = None,
        limit: int = 50,
    ) -> list[PatientInvoiceOut]:
        role = actor.effective_role
        stmt = select(PatientInvoice)

        if role == Role.PATIENT:
            pat = await self.access.get_patient_by_user_or_404(actor.id)
            if patient_id is not None and patient_id != pat.id:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Cannot access another patient's invoices",
                )
            stmt = stmt.where(PatientInvoice.patient_id == pat.id)
        elif role == Role.HOSPITAL_ADMIN:
            hids = await self.access.get_owned_hospital_ids(actor)
            if not hids:
                return []
            stmt = stmt.where(PatientInvoice.hospital_id.in_(hids))
            if patient_id is not None:
                stmt = stmt.where(PatientInvoice.patient_id == patient_id)
        elif role == Role.INSURANCE_AGENT:
            provider = await self.db.scalar(
                select(InsuranceProvider).where(
                    InsuranceProvider.owner_user_id == actor.id
                )
            )
            if not provider:
                return []
            pol_ids = select(InsurancePolicy.id).where(
                InsurancePolicy.provider_id == provider.id
            )
            stmt = stmt.where(PatientInvoice.insurance_policy_id.in_(pol_ids))
            if patient_id is not None:
                stmt = stmt.where(PatientInvoice.patient_id == patient_id)
        elif role == Role.SYSTEM_ADMIN:
            if patient_id is not None:
                stmt = stmt.where(PatientInvoice.patient_id == patient_id)
        elif role == Role.DOCTOR:
            if patient_id is None:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="patient_id filter is required for physician billing view",
                )
            await self.access.enforce_patient_clinical_access(actor, patient_id)
            stmt = stmt.where(PatientInvoice.patient_id == patient_id)
        else:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Insufficient role permissions to access billing records",
            )

        if status_filter:
            stmt = stmt.where(PatientInvoice.status == status_filter.strip().upper())

        rows = (
            await self.db.execute(
                stmt.order_by(desc(PatientInvoice.created_at)).limit(limit)
            )
        ).scalars().all()
        return [PatientInvoiceOut.model_validate(r) for r in rows]

    async def get_invoice(
        self, actor: User, invoice_id: uuid.UUID
    ) -> PatientInvoiceOut:
        inv = await self.db.get(PatientInvoice, invoice_id)
        if not inv:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Invoice not found"
            )
        await self._authorize_invoice_read(actor, inv)
        return PatientInvoiceOut.model_validate(inv)

    async def list_transactions(
        self, actor: User, invoice_id: uuid.UUID
    ) -> list[BillingTransactionOut]:
        inv = await self.db.get(PatientInvoice, invoice_id)
        if not inv:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Invoice not found"
            )
        await self._authorize_invoice_read(actor, inv)
        rows = (
            await self.db.execute(
                select(BillingTransaction)
                .where(BillingTransaction.invoice_id == invoice_id)
                .order_by(desc(BillingTransaction.created_at))
            )
        ).scalars().all()
        return [BillingTransactionOut.model_validate(r) for r in rows]
