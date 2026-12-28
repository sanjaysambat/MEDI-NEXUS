"""MediNexus AI API v2 - Diagnostic and Laboratory Order Service.

Business logic for placing diagnostic orders, recording specimen collection,
entering clinical test findings, verifying results, and publishing reports to EHR.
"""

from collections.abc import Sequence
from datetime import datetime, timezone
import hashlib
import hmac
import uuid

from fastapi import HTTPException, status
from sqlalchemy import desc, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.context import get_request_id
from app.core.logging import redact_sensitive_data
from app.models.appointment import Appointment
from app.models.audit import AuditLog
from app.models.diagnostic_order import LabOrder, LabOrderStatus
from app.models.diagnostic_report import LabResult, LabResultStatus, MedicalRecord, MedicalReport
from app.models.doctor import DoctorProfile, VerificationStatus
from app.models.hospital import Hospital
from app.models.imaging import MedicalDocument
from app.models.lab_test import LabTest
from app.models.laboratory import Laboratory
from app.models.patient import PatientProfile
from app.models.user import Role, User
from app.schemas.diagnostic_order import (
    DiagnosticOrderIn,
    DiagnosticOrderListResponse,
    DiagnosticOrderOut,
    SpecimenCollectionIn,
    SpecimenCollectionOut,
)
from app.schemas.diagnostic_report import (
    DiagnosticReportOut,
    LabReportMetadataOut,
    LabReportResultItemOut,
    LabReportVerificationOut,
    LabResultOut,
    LabResultsBatchUpdate,
)
from app.services.ehr import EHRService
from app.services.imaging import EncryptedMedicalVault
from app.services.lab_report_pdf import (
    SIGNATURE_SCHEME_LABEL,
    SIGNATURE_SCHEME_NOTICE,
    LabReportRenderInput,
    LabReportResultRow,
    compute_canonical_data_sha256,
    compute_report_hmac_seal,
    evaluate_abnormal_indicator,
    parse_appointment_id_from_order_notes,
    parse_report_integrity_tags,
    parse_specimen_from_order_notes,
    render_laboratory_report_pdf,
    strip_internal_tags,
    verify_report_hmac_seal,
)


class DiagnosticOrderService:
    """Service orchestrating diagnostic order workflows and result lifecycle."""

    def __init__(self, db: AsyncSession) -> None:
        self.db = db
        self.vault = EncryptedMedicalVault()

    async def _log_audit(
        self,
        user_id: uuid.UUID | None,
        action: str,
        entity_type: str,
        entity_id: str | None = None,
        metadata: dict | None = None,
    ) -> None:
        """Append metadata-only compliance audit entry without leaking PHI or secrets."""
        try:
            payload_meta = dict(metadata or {})
            payload_meta["request_id"] = get_request_id()
            entry = AuditLog(
                id=uuid.uuid4(),
                user_id=user_id,
                action=action,
                entity_type=entity_type,
                entity_id=entity_id,
                log_metadata=redact_sensitive_data(payload_meta),
            )
            self.db.add(entry)
            await self.db.commit()
        except Exception:
            await self.db.rollback()

    async def _verify_hospital_admin_scope(self, user: User, order: LabOrder | None) -> bool:
        """Check whether a HOSPITAL_ADMIN is authorized for this order/report via affiliated doctor or record."""
        hosp_stmt = select(Hospital.id).where(Hospital.admin_user_id == user.id)
        managed_hospital_ids = set((await self.db.execute(hosp_stmt)).scalars().all())
        if not managed_hospital_ids or order is None:
            return False
        if order.doctor_id:
            doc = await self.db.get(DoctorProfile, order.doctor_id)
            if doc and doc.hospital_id in managed_hospital_ids:
                return True
        return False

    async def _get_doctor_profile(self, user_id: uuid.UUID) -> DoctorProfile:
        q = select(DoctorProfile).where(DoctorProfile.user_id == user_id)
        doc = (await self.db.execute(q)).scalar_one_or_none()
        if not doc:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Doctor profile not found",
            )
        if doc.verification != VerificationStatus.VERIFIED:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Doctor profile must be verified to issue diagnostic orders",
            )
        return doc

    async def _get_patient_profile(self, user_id: uuid.UUID) -> PatientProfile:
        q = select(PatientProfile).where(PatientProfile.user_id == user_id)
        pat = (await self.db.execute(q)).scalar_one_or_none()
        if not pat:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Patient profile not found",
            )
        return pat

    async def _get_assigned_lab(self, user: User) -> Laboratory | None:
        """Find the laboratory facility associated with a LAB_ADMIN by email."""
        if user.role != Role.LAB_ADMIN:
            return None
        q = select(Laboratory).where(Laboratory.email == user.email)
        return (await self.db.execute(q)).scalar_one_or_none()

    async def _require_assigned_lab(self, user: User) -> Laboratory:
        """Fail closed when a LAB_ADMIN is not bound to an authorized laboratory facility."""
        assigned_lab = await self._get_assigned_lab(user)
        if assigned_lab is None:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="No laboratory facility is assigned to this administrator account",
            )
        return assigned_lab

    async def _build_order_dict(self, order: LabOrder, lab_name: str | None = None) -> dict:
        """Format an order with nested results and test names."""
        if lab_name is None and order.laboratory_id:
            lab = await self.db.get(Laboratory, order.laboratory_id)
            lab_name = lab.name if lab else None

        res_q = (
            select(LabResult, LabTest.name.label("test_name"))
            .join(LabTest, LabTest.id == LabResult.lab_test_id)
            .where(LabResult.lab_order_id == order.id)
            .order_by(LabResult.created_at)
        )
        res_rows = (await self.db.execute(res_q)).all()

        results_out = [
            LabResultOut(
                id=lr.id,
                lab_order_id=lr.lab_order_id,
                lab_test_id=lr.lab_test_id,
                test_name=test_name,
                result_value=lr.result_value,
                unit=lr.unit,
                reference_range=lr.reference_range,
                status=lr.status,
                created_at=lr.created_at,
            )
            for lr, test_name in res_rows
        ]

        return {
            "id": order.id,
            "patient_id": order.patient_id,
            "doctor_id": order.doctor_id,
            "laboratory_id": order.laboratory_id,
            "laboratory_name": lab_name,
            "status": order.status,
            "order_notes": order.order_notes,
            "created_at": order.created_at,
            "results": results_out,
        }

    async def create_order(self, user: User, data: DiagnosticOrderIn) -> DiagnosticOrderOut:
        """Create a new diagnostic laboratory order (Doctor, Patient, or Admin)."""
        # 1. Resolve laboratory
        lab = await self.db.get(Laboratory, data.laboratory_id)
        if not lab:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Target laboratory not found",
            )

        # 2. Determine target patient and ordering doctor
        target_patient_id: uuid.UUID
        doctor_id: uuid.UUID | None = None

        if user.role == Role.PATIENT:
            pat_profile = await self._get_patient_profile(user.id)
            target_patient_id = pat_profile.id
        elif user.role == Role.DOCTOR:
            doc_profile = await self._get_doctor_profile(user.id)
            if not data.patient_id:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                    detail="Clinician must specify target patient_id",
                )
            target_patient_id = data.patient_id
            doctor_id = doc_profile.id
        elif user.role in (Role.SYSTEM_ADMIN, Role.HOSPITAL_ADMIN, Role.LAB_ADMIN):
            if not data.patient_id:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                    detail="Admin must specify target patient_id",
                )
            target_patient_id = data.patient_id
        else:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Unauthorized role to place diagnostic laboratory orders",
            )

        # 3. Verify target patient profile exists
        patient = await self.db.get(PatientProfile, target_patient_id)
        if not patient:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Patient profile not found",
            )

        # 4. If appointment is provided, verify ownership
        if data.appointment_id:
            appt = await self.db.get(Appointment, data.appointment_id)
            if not appt:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Referenced consultation appointment not found",
                )
            if appt.patient_user_id != patient.user_id:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Referenced appointment does not belong to the target patient",
                )
            if doctor_id and appt.doctor_id != doctor_id:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Referenced appointment was not conducted by the ordering doctor",
                )

        # 5. Verify all requested tests belong to this laboratory in a single batch query
        unique_tids = list(dict.fromkeys(data.test_ids))
        tests_rows = (
            await self.db.execute(select(LabTest).where(LabTest.id.in_(unique_tids)))
        ).scalars().all()
        tests_by_id = {t.id: t for t in tests_rows}
        for tid in data.test_ids:
            test = tests_by_id.get(tid)
            if not test or test.laboratory_id != data.laboratory_id:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail=f"Diagnostic test '{tid}' is not available at this laboratory",
                )

        # 6. Create order (preserving appointment tag if linked to a consultation encounter)
        order_notes_val = data.order_notes.strip() if data.order_notes else None
        if data.appointment_id:
            appt_tag = f"[APPOINTMENT_ID:{data.appointment_id}]"
            order_notes_val = f"{order_notes_val}\n{appt_tag}".strip() if order_notes_val else appt_tag

        order = LabOrder(
            patient_id=target_patient_id,
            doctor_id=doctor_id,
            laboratory_id=data.laboratory_id,
            status=LabOrderStatus.ORDERED.value,
            order_notes=order_notes_val,
        )
        self.db.add(order)
        await self.db.flush()

        # 7. Seed pending results for each requested test without re-querying LabTest
        results_out = []
        created_results: list[tuple[LabResult, LabTest | None]] = []
        for tid in data.test_ids:
            test = tests_by_id.get(tid)
            lr = LabResult(
                lab_order_id=order.id,
                lab_test_id=tid,
                status=LabResultStatus.PENDING.value,
            )
            self.db.add(lr)
            created_results.append((lr, test))
        await self.db.flush()
        for lr, test in created_results:
            results_out.append(
                LabResultOut(
                    id=lr.id,
                    lab_order_id=lr.lab_order_id,
                    lab_test_id=lr.lab_test_id,
                    test_name=test.name if test else None,
                    result_value=None,
                    unit=None,
                    reference_range=None,
                    status=lr.status,
                    created_at=lr.created_at,
                )
            )

        await self.db.commit()
        await self.db.refresh(order)

        return DiagnosticOrderOut(
            id=order.id,
            patient_id=order.patient_id,
            doctor_id=order.doctor_id,
            laboratory_id=order.laboratory_id,
            laboratory_name=lab.name,
            status=order.status,
            order_notes=order.order_notes,
            created_at=order.created_at,
            results=results_out,
        )

    async def list_orders(
        self,
        user: User,
        patient_id: uuid.UUID | None = None,
        doctor_id: uuid.UUID | None = None,
        laboratory_id: uuid.UUID | None = None,
        status_filter: str | None = None,
        skip: int = 0,
        limit: int = 50,
    ) -> DiagnosticOrderListResponse:
        """List diagnostic orders with strict role-based access boundaries."""
        base_query = select(LabOrder, Laboratory.name.label("lab_name")).outerjoin(
            Laboratory, Laboratory.id == LabOrder.laboratory_id
        )

        if user.role == Role.PATIENT:
            pat = await self._get_patient_profile(user.id)
            if patient_id and patient_id != pat.id:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Access denied: You can only view your own diagnostic orders",
                )
            base_query = base_query.where(LabOrder.patient_id == pat.id)

        elif user.role == Role.DOCTOR:
            doc = await self._get_doctor_profile(user.id)
            if doctor_id and doctor_id != doc.id:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Access denied: You can only query orders you authored",
                )
            base_query = base_query.where(LabOrder.doctor_id == doc.id)
            if patient_id:
                base_query = base_query.where(LabOrder.patient_id == patient_id)

        elif user.role == Role.LAB_ADMIN:
            assigned_lab = await self._require_assigned_lab(user)
            if laboratory_id and laboratory_id != assigned_lab.id:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Access denied: You can only query orders assigned to your laboratory",
                )
            base_query = base_query.where(LabOrder.laboratory_id == assigned_lab.id)

        elif user.role == Role.HOSPITAL_ADMIN:
            hosp_stmt = select(Hospital.id).where(Hospital.admin_user_id == user.id)
            managed_hospital_ids = list((await self.db.execute(hosp_stmt)).scalars().all())
            if not managed_hospital_ids:
                base_query = base_query.where(LabOrder.id.is_(None))
            else:
                doc_subq = select(DoctorProfile.id).where(DoctorProfile.hospital_id.in_(managed_hospital_ids))
                base_query = base_query.where(LabOrder.doctor_id.in_(doc_subq))
            if patient_id:
                base_query = base_query.where(LabOrder.patient_id == patient_id)
            if laboratory_id:
                base_query = base_query.where(LabOrder.laboratory_id == laboratory_id)

        elif user.role == Role.SYSTEM_ADMIN:
            if patient_id:
                base_query = base_query.where(LabOrder.patient_id == patient_id)
            if doctor_id:
                base_query = base_query.where(LabOrder.doctor_id == doctor_id)
            if laboratory_id:
                base_query = base_query.where(LabOrder.laboratory_id == laboratory_id)
        else:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Unauthorized role for diagnostic orders",
            )

        if status_filter:
            base_query = base_query.where(LabOrder.status == status_filter)

        count_query = select(func.count()).select_from(base_query.subquery())
        total = (await self.db.execute(count_query)).scalar_one()

        paged_query = base_query.order_by(desc(LabOrder.created_at)).offset(skip).limit(limit)
        rows = (await self.db.execute(paged_query)).all()

        items = []
        for order, lab_name in rows:
            data = await self._build_order_dict(order, lab_name)
            items.append(DiagnosticOrderOut(**data))

        page = (skip // limit) + 1 if limit > 0 else 1
        return DiagnosticOrderListResponse(
            items=items,
            total=total,
            page=page,
            page_size=limit,
        )

    async def get_order(self, user: User, order_id: uuid.UUID) -> DiagnosticOrderOut:
        """Fetch details of a single diagnostic order validating ownership."""
        order = await self.db.get(LabOrder, order_id)
        if not order:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Diagnostic order not found",
            )

        # Ownership authorization check
        if user.role == Role.PATIENT:
            pat = await self._get_patient_profile(user.id)
            if order.patient_id != pat.id:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Diagnostic order not found",
                )
        elif user.role == Role.DOCTOR:
            doc = await self._get_doctor_profile(user.id)
            if order.doctor_id != doc.id:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Diagnostic order not found",
                )
        elif user.role == Role.LAB_ADMIN:
            assigned_lab = await self._require_assigned_lab(user)
            if order.laboratory_id != assigned_lab.id:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Diagnostic order not found",
                )
        elif user.role == Role.HOSPITAL_ADMIN:
            if not await self._verify_hospital_admin_scope(user, order):
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Diagnostic order not found",
                )
        elif user.role != Role.SYSTEM_ADMIN:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Unauthorized role for diagnostic order",
            )

        data = await self._build_order_dict(order)
        return DiagnosticOrderOut(**data)

    async def record_specimen_collection(
        self, user: User, order_id: uuid.UUID, data: SpecimenCollectionIn
    ) -> SpecimenCollectionOut:
        """Record specimen collection event and advance order to IN_PROGRESS state."""
        if user.role not in (Role.LAB_ADMIN, Role.SYSTEM_ADMIN, Role.HOSPITAL_ADMIN):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Only laboratory personnel can record specimen collection",
            )

        order = await self.db.get(LabOrder, order_id)
        if not order:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Diagnostic order not found",
            )

        if user.role == Role.LAB_ADMIN:
            assigned_lab = await self._require_assigned_lab(user)
            if order.laboratory_id != assigned_lab.id:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="You can only process specimen collection for your laboratory",
                )
        elif user.role == Role.HOSPITAL_ADMIN:
            if not await self._verify_hospital_admin_scope(user, order):
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Cross-hospital specimen collection is forbidden",
                )

        if order.status in (LabOrderStatus.COMPLETED.value, LabOrderStatus.CANCELLED.value):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Cannot collect specimen for order in terminal status '{order.status}'",
            )

        # Transition status to in_progress
        order.status = LabOrderStatus.IN_PROGRESS.value
        note_entry = f"[SPECIMEN: {data.specimen_type} | Notes: {data.collection_notes or 'Standard collection'}]"
        order.order_notes = f"{order.order_notes}\n{note_entry}" if order.order_notes else note_entry

        await self.db.commit()
        await self.db.refresh(order)

        return SpecimenCollectionOut(
            order_id=order.id,
            specimen_type=data.specimen_type,
            status=order.status,
            collected_at=datetime.now(timezone.utc).replace(tzinfo=None),
            notes=data.collection_notes,
        )

    async def enter_results(
        self, user: User, order_id: uuid.UUID, data: LabResultsBatchUpdate
    ) -> DiagnosticOrderOut:
        """Record test findings for an active diagnostic order."""
        if user.role not in (Role.LAB_ADMIN, Role.SYSTEM_ADMIN, Role.HOSPITAL_ADMIN):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Only laboratory personnel can enter or review test results",
            )

        order = await self.db.get(LabOrder, order_id)
        if not order:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Diagnostic order not found",
            )

        if user.role == Role.LAB_ADMIN:
            assigned_lab = await self._require_assigned_lab(user)
            if order.laboratory_id != assigned_lab.id:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="You can only enter results for orders assigned to your laboratory",
                )
        elif user.role == Role.HOSPITAL_ADMIN:
            if not await self._verify_hospital_admin_scope(user, order):
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Cross-hospital test result modification is forbidden",
                )

        if order.status == LabOrderStatus.CANCELLED.value:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Cannot enter results for a cancelled diagnostic order",
            )
        if order.status == LabOrderStatus.COMPLETED.value:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Cannot modify results for a completed and verified diagnostic order",
            )

        result_ids = [item.result_id for item in data.results]
        existing_results = (
            await self.db.execute(select(LabResult).where(LabResult.id.in_(result_ids)))
        ).scalars().all() if result_ids else []
        lr_map = {lr.id: lr for lr in existing_results}

        for item in data.results:
            lr = lr_map.get(item.result_id)
            if not lr or lr.lab_order_id != order_id:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail=f"Result entry '{item.result_id}' does not belong to this diagnostic order",
                )
            if item.result_value is not None:
                lr.result_value = item.result_value.strip()
            if item.unit is not None:
                lr.unit = item.unit.strip()
            if item.reference_range is not None:
                lr.reference_range = item.reference_range.strip()
            if item.status:
                lr.status = item.status

        if order.status == LabOrderStatus.ORDERED.value:
            order.status = LabOrderStatus.IN_PROGRESS.value

        await self.db.commit()
        await self.db.refresh(order)

        # Evaluate configured critical-value panic thresholds (non-blocking)
        try:
            from app.services.critical_value import CriticalValueService

            await CriticalValueService(self.db).evaluate_order_results(
                order.id, actor_user=user
            )
        except Exception:
            await self.db.rollback()

        order_data = await self._build_order_dict(order)
        return DiagnosticOrderOut(**order_data)

    async def update_order_status(
        self, user: User, order_id: uuid.UUID, new_status: str
    ) -> DiagnosticOrderOut:
        """Update diagnostic order status enforcing strict lifecycle state machine."""
        if user.role not in (Role.LAB_ADMIN, Role.SYSTEM_ADMIN, Role.HOSPITAL_ADMIN):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Only laboratory staff and administrators can update order status",
            )

        order = await self.db.get(LabOrder, order_id)
        if not order:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Diagnostic order not found",
            )

        if user.role == Role.LAB_ADMIN:
            assigned_lab = await self._require_assigned_lab(user)
            if order.laboratory_id != assigned_lab.id:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="You can only update orders assigned to your laboratory",
                )
        elif user.role == Role.HOSPITAL_ADMIN:
            if not await self._verify_hospital_admin_scope(user, order):
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Cross-hospital order status modification is forbidden",
                )

        current_status = order.status
        if current_status == new_status:
            order_data = await self._build_order_dict(order)
            return DiagnosticOrderOut(**order_data)

        if current_status in (LabOrderStatus.COMPLETED.value, LabOrderStatus.CANCELLED.value):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Cannot update diagnostic order already in terminal status '{current_status}'",
            )

        allowed_transitions = {
            LabOrderStatus.ORDERED.value: [LabOrderStatus.IN_PROGRESS.value, LabOrderStatus.CANCELLED.value],
            LabOrderStatus.IN_PROGRESS.value: [LabOrderStatus.COMPLETED.value, LabOrderStatus.CANCELLED.value],
        }
        if new_status not in allowed_transitions.get(current_status, []):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Cannot transition diagnostic order from '{current_status}' to '{new_status}'",
            )

        if new_status == LabOrderStatus.COMPLETED.value:
            await self._verify_and_complete_results(order, verifier_user=user)
        else:
            order.status = new_status
            await self.db.commit()
            await self.db.refresh(order)

        order_data = await self._build_order_dict(order)
        return DiagnosticOrderOut(**order_data)

    async def _find_report_by_order_id(self, order_id: uuid.UUID) -> MedicalReport | None:
        """Locate the diagnostic MedicalReport linked to a given LabOrder UUID."""
        stmt = (
            select(MedicalReport)
            .where(
                MedicalReport.report_type == "diagnostic_report",
                MedicalReport.report_text.like(f"%[LAB_ORDER_ID:{order_id}]%"),
            )
            .order_by(desc(MedicalReport.created_at))
        )
        return (await self.db.execute(stmt)).scalars().first()

    async def _find_order_for_report(self, report: MedicalReport) -> LabOrder | None:
        """Resolve the underlying LabOrder referenced by a MedicalReport."""
        tags = parse_report_integrity_tags(report.report_text)
        order_id_str = tags.get("order_id")
        if order_id_str:
            try:
                return await self.db.get(LabOrder, uuid.UUID(order_id_str))
            except ValueError:
                return None
        return None

    async def _verify_and_complete_results(
        self, order: LabOrder, verifier_user: User | None = None
    ) -> MedicalReport:
        """Validate all results are entered, verify results, generate sealed PDF, and publish EHR records."""
        res_q = (
            select(LabResult, LabTest)
            .join(LabTest, LabTest.id == LabResult.lab_test_id)
            .where(LabResult.lab_order_id == order.id)
            .order_by(LabResult.created_at)
        )
        res_rows = (await self.db.execute(res_q)).all()
        if not res_rows:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Cannot complete diagnostic order without associated test results",
            )

        unrecorded = [
            lt.name
            for lr, lt in res_rows
            if lr.result_value is None or not str(lr.result_value).strip()
        ]
        if unrecorded:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Cannot complete diagnostic order with unrecorded results for: {', '.join(unrecorded)}",
            )

        # Check idempotency: if an existing verified report with PDF & seal already exists, do not mutate!
        existing_report = await self._find_report_by_order_id(order.id)
        if existing_report and existing_report.status == "verified" and existing_report.document_id:
            existing_tags = parse_report_integrity_tags(existing_report.report_text)
            if existing_tags.get("hmac_seal") and existing_tags.get("pdf_sha256"):
                return existing_report

        # Mark all individual results as verified
        for lr, _ in res_rows:
            lr.status = LabResultStatus.VERIFIED.value

        order.status = LabOrderStatus.COMPLETED.value

        # Build human-readable clinical summary lines
        findings_lines = []
        canonical_results_list = []
        render_rows = []
        for lr, lt in res_rows:
            unit_str = f" {lr.unit.strip()}" if lr.unit else ""
            ref_str = f" (Ref: {lr.reference_range.strip()})" if lr.reference_range else ""
            indicator = evaluate_abnormal_indicator(lr.result_value, lr.reference_range)
            flag_str = f" [{indicator}]" if indicator not in ("N/A", "PENDING") else ""
            findings_lines.append(f"• {lt.name}: {lr.result_value}{unit_str}{ref_str}{flag_str} [VERIFIED]")
            canonical_results_list.append(
                {
                    "id": str(lr.id),
                    "lab_test_id": str(lr.lab_test_id),
                    "test_name": lt.name,
                    "result_value": lr.result_value,
                    "unit": lr.unit,
                    "reference_range": lr.reference_range,
                    "status": lr.status,
                }
            )
            render_rows.append(
                LabReportResultRow(
                    result_id=str(lr.id),
                    test_name=lt.name,
                    test_code=lt.code,
                    result_value=str(lr.result_value or ""),
                    unit=lr.unit,
                    reference_range=lr.reference_range,
                    abnormal_indicator=indicator,
                    status=lr.status,
                )
            )

        clinical_summary = "\n".join(findings_lines)

        # Resolve authoritative entities (Laboratory, Patient, Doctor, Hospital)
        lab = await self.db.get(Laboratory, order.laboratory_id) if order.laboratory_id else None
        patient = await self.db.get(PatientProfile, order.patient_id)
        patient_user = await self.db.get(User, patient.user_id) if patient else None
        doctor = await self.db.get(DoctorProfile, order.doctor_id) if order.doctor_id else None
        doctor_user = await self.db.get(User, doctor.user_id) if doctor else None
        hospital = await self.db.get(Hospital, doctor.hospital_id) if (doctor and doctor.hospital_id) else None

        appt_id = parse_appointment_id_from_order_notes(order.order_notes)
        specimen = parse_specimen_from_order_notes(order.id, order.order_notes)
        clinical_indication = strip_internal_tags(order.order_notes)

        verified_at = (
            existing_report.reviewed_at
            if (existing_report and existing_report.reviewed_at)
            else datetime.now(timezone.utc)
        )
        if verified_at.tzinfo is None:
            verified_at = verified_at.replace(tzinfo=timezone.utc)
        verified_at_iso = verified_at.isoformat()

        reviewer_id = (
            existing_report.reviewed_by
            if (existing_report and existing_report.reviewed_by)
            else (verifier_user.id if verifier_user else None)
        )
        reviewer_user = (
            verifier_user
            if (verifier_user and reviewer_id == verifier_user.id)
            else (await self.db.get(User, reviewer_id) if reviewer_id else None)
        )
        verified_by_name = reviewer_user.full_name if reviewer_user else "Authorized Laboratory Staff"
        verified_by_role = (
            reviewer_user.role.value
            if (reviewer_user and hasattr(reviewer_user.role, "value"))
            else (str(reviewer_user.role) if reviewer_user else "LAB_ADMIN")
        )

        # Ensure MedicalRecord exists (for EHR timeline & document linkage)
        existing_record = (
            await self.db.execute(
                select(MedicalRecord).where(
                    MedicalRecord.patient_id == order.patient_id,
                    MedicalRecord.record_type == "lab_report",
                    MedicalRecord.description.like(f"%[LAB_ORDER_ID:{order.id}]%"),
                )
            )
        ).scalar_one_or_none()

        if not existing_record:
            med_record = MedicalRecord(
                patient_id=order.patient_id,
                doctor_id=order.doctor_id,
                hospital_id=hospital.id if hospital else None,
                appointment_id=appt_id,
                record_type="lab_report",
                title="Diagnostic Laboratory Report",
                description=f"[LAB_ORDER_ID:{order.id}] Verified diagnostic findings",
                diagnosis_notes="All diagnostic findings verified by laboratory staff.",
                clinical_notes=clinical_summary,
                ai_generated=False,
                authored_by_clinician=True,
            )
            self.db.add(med_record)
            await self.db.flush()
        else:
            med_record = existing_record

        # Create/obtain MedicalReport row first so its UUID is embedded in the PDF
        if existing_report:
            med_report = existing_report
        else:
            med_report = MedicalReport(
                patient_id=order.patient_id,
                doctor_id=order.doctor_id,
                report_type="diagnostic_report",
                report_text=f"[LAB_ORDER_ID:{order.id}]\n{clinical_summary}",
                status="verified",
                reviewed_by=reviewer_id,
                reviewed_at=verified_at,
            )
            self.db.add(med_report)
            await self.db.flush()

        # Compute canonical data SHA-256 digest
        data_sha256 = compute_canonical_data_sha256(
            order_id=order.id,
            patient_id=order.patient_id,
            doctor_id=order.doctor_id,
            laboratory_id=order.laboratory_id,
            reviewed_by=reviewer_id,
            reviewed_at_iso=verified_at_iso,
            results=canonical_results_list,
        )

        generated_at_dt = datetime.now(timezone.utc)
        generated_at_str = generated_at_dt.strftime("%Y-%m-%d %H:%M:%S UTC")
        verified_at_display = verified_at.strftime("%Y-%m-%d %H:%M:%S UTC")
        order_created_display = (
            order.created_at.strftime("%Y-%m-%d %H:%M UTC")
            if order.created_at
            else "Recorded"
        )

        # Render PDF strictly from persisted DB facts
        render_input = LabReportRenderInput(
            report_id=str(med_report.id),
            order_id=str(order.id),
            laboratory_name=lab.name if lab else "MediNexus Registered Laboratory (Unavailable)",
            laboratory_reg_number=lab.registration_number if lab else None,
            laboratory_address=", ".join(
                p for p in [lab.address, lab.city, lab.state] if lab and p
            ) if lab else None,
            laboratory_phone=lab.phone if lab else None,
            laboratory_email=lab.email if lab else None,
            hospital_name=hospital.name if hospital else None,
            hospital_location=", ".join(
                p for p in [hospital.city, hospital.state] if hospital and p
            ) if hospital else None,
            patient_id=str(order.patient_id),
            patient_name=patient_user.full_name if patient_user else f"Patient {str(order.patient_id)[:8]}",
            patient_dob=patient.date_of_birth.isoformat() if (patient and patient.date_of_birth) else None,
            patient_gender=patient.gender if patient else None,
            patient_blood_group=patient.blood_group if patient else None,
            ordering_doctor_name=doctor_user.full_name if doctor_user else None,
            ordering_doctor_specialty=doctor.specialty if doctor else None,
            ordering_doctor_reg=doctor.registration_number if doctor else None,
            order_created_at=order_created_display,
            clinical_indication=clinical_indication,
            specimen=specimen,
            results=render_rows,
            verified_by_name=verified_by_name,
            verified_by_role=verified_by_role,
            verified_at=verified_at_display,
            generated_at=generated_at_str,
            data_sha256=data_sha256,
        )
        pdf_bytes = render_laboratory_report_pdf(render_input)

        # Store PDF encrypted in vault and link MedicalDocument
        storage_key, pdf_sha256 = self.vault.store(pdf_bytes)
        pdf_filename = f"medinexus-lab-report-{str(med_report.id)[:8]}.pdf"
        now_naive = generated_at_dt.replace(tzinfo=None)

        doc = MedicalDocument(
            patient_id=order.patient_id,
            medical_record_id=med_record.id,
            document_type="lab_report_pdf",
            file_name=pdf_filename,
            file_url=f"/api/v1/diagnostics/reports/{med_report.id}/pdf",
            mime_type="application/pdf",
            file_size=len(pdf_bytes),
            checksum=pdf_sha256,
            uploaded_by=reviewer_id,
            uploaded_at=now_naive,
            owner_user_id=patient.user_id if patient else None,
            storage_key=storage_key,
            status="FINALIZED",
        )
        self.db.add(doc)
        await self.db.flush()

        # Seal report with keyed HMAC-SHA256 binding report_id, order_id, data_sha256, pdf_sha256, verifier & timestamp
        hmac_seal = compute_report_hmac_seal(
            report_id=med_report.id,
            order_id=order.id,
            data_sha256=data_sha256,
            pdf_sha256=pdf_sha256,
            reviewed_by=reviewer_id,
            reviewed_at_iso=verified_at_iso,
        )

        med_report.document_id = doc.id
        med_report.reviewed_by = reviewer_id
        med_report.reviewed_at = verified_at
        med_report.status = "verified"
        med_report.report_text = (
            f"[LAB_ORDER_ID:{order.id}]\n"
            f"{clinical_summary}\n"
            f"[DATA_SHA256:{data_sha256}]\n"
            f"[PDF_SHA256:{pdf_sha256}]\n"
            f"[HMAC_SEAL:{hmac_seal}]"
        )

        await self.db.commit()
        await self.db.refresh(order)
        await self.db.refresh(med_report)

        await self._log_audit(
            user_id=reviewer_id,
            action="LAB_REPORT_FINALIZED",
            entity_type="medical_report",
            entity_id=str(med_report.id),
            metadata={
                "order_id": str(order.id),
                "document_id": str(doc.id),
                "pdf_sha256": pdf_sha256,
                "signature_scheme": SIGNATURE_SCHEME_LABEL,
            },
        )
        try:
            from app.services.critical_value import CriticalValueService

            await CriticalValueService(self.db).evaluate_order_results(
                order.id, actor_user=verifier_user
            )
        except Exception:
            await self.db.rollback()
        return med_report

    async def _authorize_report_access(
        self,
        user: User,
        report: MedicalReport,
        order: LabOrder | None = None,
    ) -> LabOrder | None:
        """Enforce strict role-scoped IDOR & hospital isolation for report metadata, PDF, and verification."""
        if order is None:
            order = await self._find_order_for_report(report)

        if user.role == Role.PATIENT:
            pat = await self._get_patient_profile(user.id)
            if report.patient_id != pat.id:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Diagnostic report not found",
                )
        elif user.role == Role.DOCTOR:
            doc = await self._get_doctor_profile(user.id)
            if report.doctor_id != doc.id:
                ehr_svc = EHRService(self.db)
                allowed, _ = await ehr_svc.check_doctor_patient_access(doc.id, report.patient_id)
                if not allowed:
                    raise HTTPException(
                        status_code=status.HTTP_404_NOT_FOUND,
                        detail="Diagnostic report not found",
                    )
        elif user.role == Role.LAB_ADMIN:
            assigned_lab = await self._require_assigned_lab(user)
            if order is None or order.laboratory_id != assigned_lab.id:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Diagnostic report not found",
                )
        elif user.role == Role.HOSPITAL_ADMIN:
            if not await self._verify_hospital_admin_scope(user, order):
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Diagnostic report not found",
                )
        elif user.role != Role.SYSTEM_ADMIN:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Unauthorized role for diagnostic report",
            )

        return order

    async def _evaluate_report_integrity(
        self,
        report: MedicalReport,
        order: LabOrder | None,
        supplied_pdf_bytes: bytes | None = None,
        supplied_sha256: str | None = None,
    ) -> tuple[LabReportVerificationOut, bytes | None]:
        """Verify vault checksum, canonical data SHA-256, and HMAC-SHA256 seal integrity."""
        checked_at = datetime.now(timezone.utc)
        tags = parse_report_integrity_tags(report.report_text)
        recorded_data_sha = tags.get("data_sha256")
        recorded_pdf_sha = tags.get("pdf_sha256")
        hmac_seal = tags.get("hmac_seal")

        reviewer = await self.db.get(User, report.reviewed_by) if report.reviewed_by else None
        verified_by_name = reviewer.full_name if reviewer else None

        failure_reasons: list[str] = []
        if report.status != "verified":
            failure_reasons.append(f"Report status is '{report.status}', expected 'verified'")

        doc = await self.db.get(MedicalDocument, report.document_id) if report.document_id else None
        decrypted_pdf: bytes | None = None
        actual_pdf_sha: str | None = None
        pdf_checksum_valid = False

        if not doc:
            failure_reasons.append("No finalized PDF document is linked to this report")
        else:
            try:
                decrypted_pdf = self.vault.retrieve(doc.storage_key, expected_checksum=None)
                actual_pdf_sha = hashlib.sha256(decrypted_pdf).hexdigest()
                matches_doc_checksum = bool(
                    doc.checksum and hmac.compare_digest(actual_pdf_sha, doc.checksum.lower())
                )
                matches_report_tag = (
                    hmac.compare_digest(actual_pdf_sha, recorded_pdf_sha.lower())
                    if recorded_pdf_sha
                    else False
                )
                if not matches_doc_checksum:
                    failure_reasons.append("Vault PDF checksum does not match MedicalDocument record")
                if not matches_report_tag:
                    failure_reasons.append("Vault PDF checksum does not match sealed MedicalReport record")
                pdf_checksum_valid = matches_doc_checksum and matches_report_tag
            except HTTPException as exc:
                failure_reasons.append(f"PDF vault retrieval failed: {exc.detail}")
            except Exception:
                failure_reasons.append("Encrypted PDF failed authenticated decryption or was tampered")

        # Recompute canonical data SHA-256 directly from live DB LabOrder & LabResults
        actual_data_sha: str | None = None
        data_digest_valid = False
        if order is None:
            failure_reasons.append("Associated laboratory order record could not be resolved")
        else:
            res_q = (
                select(LabResult, LabTest.name.label("test_name"))
                .join(LabTest, LabTest.id == LabResult.lab_test_id)
                .where(LabResult.lab_order_id == order.id)
                .order_by(LabResult.created_at)
            )
            res_rows = (await self.db.execute(res_q)).all()
            canonical_results = [
                {
                    "id": str(lr.id),
                    "lab_test_id": str(lr.lab_test_id),
                    "test_name": tname,
                    "result_value": lr.result_value,
                    "unit": lr.unit,
                    "reference_range": lr.reference_range,
                    "status": lr.status,
                }
                for lr, tname in res_rows
            ]
            reviewed_at_dt = report.reviewed_at
            if reviewed_at_dt and reviewed_at_dt.tzinfo is None:
                reviewed_at_dt = reviewed_at_dt.replace(tzinfo=timezone.utc)
            reviewed_at_iso = reviewed_at_dt.isoformat() if reviewed_at_dt else ""
            actual_data_sha = compute_canonical_data_sha256(
                order_id=order.id,
                patient_id=order.patient_id,
                doctor_id=order.doctor_id,
                laboratory_id=order.laboratory_id,
                reviewed_by=report.reviewed_by,
                reviewed_at_iso=reviewed_at_iso,
                results=canonical_results,
            )
            if not recorded_data_sha:
                failure_reasons.append("Missing canonical data SHA-256 digest tag on report")
            elif not hmac.compare_digest(actual_data_sha, recorded_data_sha.lower()):
                failure_reasons.append("Database test result records no longer match finalized data digest")
            else:
                data_digest_valid = True

        # Verify HMAC-SHA256 seal
        hmac_seal_valid = False
        if not hmac_seal:
            failure_reasons.append("Missing cryptographic HMAC-SHA256 integrity seal")
        elif order is not None and actual_data_sha and actual_pdf_sha:
            reviewed_at_dt = report.reviewed_at
            if reviewed_at_dt and reviewed_at_dt.tzinfo is None:
                reviewed_at_dt = reviewed_at_dt.replace(tzinfo=timezone.utc)
            reviewed_at_iso = reviewed_at_dt.isoformat() if reviewed_at_dt else ""
            hmac_seal_valid = verify_report_hmac_seal(
                provided_seal=hmac_seal,
                report_id=report.id,
                order_id=order.id,
                data_sha256=actual_data_sha,
                pdf_sha256=actual_pdf_sha,
                reviewed_by=report.reviewed_by,
                reviewed_at_iso=reviewed_at_iso,
            )
            if not hmac_seal_valid:
                failure_reasons.append("HMAC-SHA256 integrity seal verification failed")

        # Optional comparison against client-supplied file bytes or SHA-256
        supplied_match: bool | None = None
        target_supplied_sha: str | None = None
        if supplied_pdf_bytes is not None:
            target_supplied_sha = hashlib.sha256(supplied_pdf_bytes).hexdigest()
        elif supplied_sha256:
            target_supplied_sha = supplied_sha256.strip().lower()

        if target_supplied_sha is not None:
            compare_ref = recorded_pdf_sha.lower() if recorded_pdf_sha else (actual_pdf_sha or "")
            supplied_match = bool(compare_ref and hmac.compare_digest(target_supplied_sha, compare_ref))
            if not supplied_match:
                failure_reasons.append("Supplied PDF content or checksum does not match sealed report")

        if report.status != "verified":
            integrity_status = "UNVERIFIED"
        elif not doc and not hmac_seal:
            integrity_status = "MISSING_DOCUMENT"
        elif (
            pdf_checksum_valid
            and data_digest_valid
            and hmac_seal_valid
            and (supplied_match is None or supplied_match)
        ):
            integrity_status = "VALID"
        else:
            integrity_status = "TAMPERED"

        verified_bool = integrity_status == "VALID"

        verification_out = LabReportVerificationOut(
            report_id=report.id,
            order_id=order.id if order else None,
            status=report.status,
            verified=verified_bool,
            integrity_status=integrity_status,
            signature_scheme=SIGNATURE_SCHEME_LABEL,
            pki_digital_signature_available=False,
            scheme_notice=SIGNATURE_SCHEME_NOTICE,
            reviewed_by=report.reviewed_by,
            verified_by_name=verified_by_name,
            reviewed_at=report.reviewed_at,
            recorded_pdf_sha256=recorded_pdf_sha,
            actual_pdf_sha256=actual_pdf_sha,
            recorded_data_sha256=recorded_data_sha,
            actual_data_sha256=actual_data_sha,
            hmac_seal_valid=hmac_seal_valid,
            data_digest_valid=data_digest_valid,
            pdf_checksum_valid=pdf_checksum_valid,
            supplied_file_match=supplied_match,
            failure_reasons=failure_reasons,
            verified_checked_at=checked_at,
        )
        return verification_out, decrypted_pdf

    async def _build_report_metadata(
        self,
        report: MedicalReport,
        order: LabOrder,
    ) -> LabReportMetadataOut:
        """Assemble structured finalized laboratory report metadata and verification summary."""
        lab = await self.db.get(Laboratory, order.laboratory_id) if order.laboratory_id else None
        patient = await self.db.get(PatientProfile, order.patient_id)
        patient_user = await self.db.get(User, patient.user_id) if patient else None
        doctor = await self.db.get(DoctorProfile, order.doctor_id) if order.doctor_id else None
        doctor_user = await self.db.get(User, doctor.user_id) if doctor else None
        hospital = await self.db.get(Hospital, doctor.hospital_id) if (doctor and doctor.hospital_id) else None
        reviewer = await self.db.get(User, report.reviewed_by) if report.reviewed_by else None
        doc = await self.db.get(MedicalDocument, report.document_id) if report.document_id else None

        res_q = (
            select(LabResult, LabTest)
            .join(LabTest, LabTest.id == LabResult.lab_test_id)
            .where(LabResult.lab_order_id == order.id)
            .order_by(LabResult.created_at)
        )
        res_rows = (await self.db.execute(res_q)).all()

        result_items: list[LabReportResultItemOut] = []
        abnormal_count = 0
        for lr, lt in res_rows:
            indicator = evaluate_abnormal_indicator(lr.result_value, lr.reference_range)
            if indicator in ("HIGH", "LOW", "ABNORMAL"):
                abnormal_count += 1
            result_items.append(
                LabReportResultItemOut(
                    id=lr.id,
                    lab_test_id=lr.lab_test_id,
                    test_name=lt.name,
                    test_code=lt.code,
                    result_value=lr.result_value,
                    unit=lr.unit,
                    reference_range=lr.reference_range,
                    abnormal_indicator=indicator,
                    status=lr.status,
                )
            )

        tags = parse_report_integrity_tags(report.report_text)
        verification_out, _ = await self._evaluate_report_integrity(report, order)
        specimen = parse_specimen_from_order_notes(order.id, order.order_notes)
        appt_id = parse_appointment_id_from_order_notes(order.order_notes)

        return LabReportMetadataOut(
            report_id=report.id,
            order_id=order.id,
            patient_id=order.patient_id,
            patient_name=patient_user.full_name if patient_user else None,
            doctor_id=order.doctor_id,
            ordering_doctor_name=doctor_user.full_name if doctor_user else None,
            appointment_id=appt_id,
            laboratory_id=order.laboratory_id,
            laboratory_name=lab.name if lab else None,
            hospital_id=hospital.id if hospital else None,
            hospital_name=hospital.name if hospital else None,
            document_id=report.document_id,
            status=report.status,
            reviewed_by=report.reviewed_by,
            verified_by_name=reviewer.full_name if reviewer else None,
            verified_by_role=(
                reviewer.role.value if (reviewer and hasattr(reviewer.role, "value")) else (str(reviewer.role) if reviewer else None)
            ),
            reviewed_at=report.reviewed_at,
            generated_at=doc.uploaded_at if doc else report.created_at,
            pdf_available=bool(doc and report.status == "verified"),
            pdf_filename=doc.file_name if doc else None,
            pdf_size_bytes=doc.file_size if doc else None,
            pdf_sha256=tags.get("pdf_sha256") or (doc.checksum if doc else None),
            data_sha256=tags.get("data_sha256"),
            integrity_seal_present=bool(tags.get("hmac_seal")),
            signature_scheme=SIGNATURE_SCHEME_LABEL,
            pki_digital_signature_available=False,
            scheme_notice=SIGNATURE_SCHEME_NOTICE,
            integrity_status=verification_out.integrity_status,
            specimen_recorded=specimen.recorded,
            specimen_reference=specimen.specimen_reference,
            specimen_type=specimen.specimen_type,
            result_count=len(result_items),
            abnormal_count=abnormal_count,
            results=result_items,
            download_url=f"/api/v1/diagnostics/reports/{report.id}/pdf" if (doc and report.status == "verified") else None,
        )

    async def finalize_order_report(self, user: User, order_id: uuid.UUID) -> LabReportMetadataOut:
        """Verify results and generate/finalize PDF laboratory report for an order."""
        if user.role not in (Role.LAB_ADMIN, Role.SYSTEM_ADMIN, Role.HOSPITAL_ADMIN):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Only authorized laboratory personnel can verify and finalize laboratory reports",
            )

        order = await self.db.get(LabOrder, order_id)
        if not order:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Diagnostic order not found",
            )

        if user.role == Role.LAB_ADMIN:
            assigned_lab = await self._require_assigned_lab(user)
            if order.laboratory_id != assigned_lab.id:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="You can only finalize reports for orders assigned to your laboratory",
                )
        elif user.role == Role.HOSPITAL_ADMIN:
            if not await self._verify_hospital_admin_scope(user, order):
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Cross-hospital report finalization is forbidden",
                )

        if order.status == LabOrderStatus.CANCELLED.value:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Cannot finalize a cancelled diagnostic order",
            )

        report = await self._verify_and_complete_results(order, verifier_user=user)
        return await self._build_report_metadata(report, order)

    async def get_order_report_metadata(self, user: User, order_id: uuid.UUID) -> LabReportMetadataOut:
        """Retrieve finalized report metadata associated with a diagnostic order."""
        order = await self.db.get(LabOrder, order_id)
        if not order:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Diagnostic order not found",
            )

        report = await self._find_report_by_order_id(order.id)
        if not report:
            # Verify caller has access to the order first so unauthorized users get 404
            await self.get_order(user, order_id)
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Diagnostic report has not been finalized for this order yet",
            )

        await self._authorize_report_access(user, report, order=order)
        return await self._build_report_metadata(report, order)

    async def get_report_metadata(self, user: User, report_id: uuid.UUID) -> LabReportMetadataOut:
        """Retrieve comprehensive metadata and verification status for a laboratory report."""
        report = await self.db.get(MedicalReport, report_id)
        if not report:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Diagnostic report not found",
            )

        order = await self._authorize_report_access(user, report)
        if not order:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Associated laboratory order metadata not found",
            )
        return await self._build_report_metadata(report, order)

    async def download_report_pdf(
        self, user: User, report_id: uuid.UUID
    ) -> tuple[str, bytes, str]:
        """Download authorized finalized laboratory report PDF after verifying status and integrity."""
        report = await self.db.get(MedicalReport, report_id)
        if not report:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Diagnostic report not found",
            )

        order = await self._authorize_report_access(user, report)

        if report.status != "verified":
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Pending or unverified reports cannot be downloaded as finalized laboratory documents",
            )

        if not report.document_id:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Finalized PDF document has not been generated for this report",
            )

        doc = await self.db.get(MedicalDocument, report.document_id)
        if not doc:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Stored PDF document metadata not found",
            )

        verification_out, pdf_bytes = await self._evaluate_report_integrity(report, order)
        if not verification_out.verified or pdf_bytes is None:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="Report cryptographic integrity check failed; PDF download blocked",
            )

        await self._log_audit(
            user_id=user.id,
            action="LAB_REPORT_PDF_DOWNLOADED",
            entity_type="medical_report",
            entity_id=str(report.id),
            metadata={
                "order_id": str(order.id) if order else None,
                "document_id": str(doc.id),
                "integrity_status": verification_out.integrity_status,
            },
        )
        return doc.file_name, pdf_bytes, verification_out.actual_pdf_sha256 or (doc.checksum or "")

    async def download_order_report_pdf(
        self, user: User, order_id: uuid.UUID
    ) -> tuple[str, bytes, str]:
        """Resolve a laboratory order's finalized report and stream its PDF."""
        order = await self.db.get(LabOrder, order_id)
        if not order:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Diagnostic order not found",
            )
        report = await self._find_report_by_order_id(order.id)
        if not report:
            await self.get_order(user, order_id)
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Order results have not been verified and finalized into a PDF report yet",
            )
        return await self.download_report_pdf(user, report.id)

    async def verify_report_integrity(
        self,
        user: User,
        report_id: uuid.UUID,
        supplied_pdf_bytes: bytes | None = None,
        supplied_sha256: str | None = None,
    ) -> LabReportVerificationOut:
        """Verify finalized report cryptographic integrity (vault PDF + canonical DB digest + HMAC seal)."""
        report = await self.db.get(MedicalReport, report_id)
        if not report:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Diagnostic report not found",
            )

        order = await self._authorize_report_access(user, report)
        verification_out, _ = await self._evaluate_report_integrity(
            report,
            order,
            supplied_pdf_bytes=supplied_pdf_bytes,
            supplied_sha256=supplied_sha256,
        )

        await self._log_audit(
            user_id=user.id,
            action="LAB_REPORT_INTEGRITY_VERIFIED",
            entity_type="medical_report",
            entity_id=str(report.id),
            metadata={
                "integrity_status": verification_out.integrity_status,
                "verified": verification_out.verified,
            },
        )
        return verification_out

    async def _enrich_report_out(self, report: MedicalReport) -> DiagnosticReportOut:
        """Populate DiagnosticReportOut with optional PDF and verification status metadata."""
        tags = parse_report_integrity_tags(report.report_text)
        order_id: uuid.UUID | None = None
        if tags.get("order_id"):
            try:
                order_id = uuid.UUID(tags["order_id"])  # type: ignore[arg-type]
            except ValueError:
                order_id = None

        lab_name: str | None = None
        appt_id: uuid.UUID | None = None
        if order_id:
            order = await self.db.get(LabOrder, order_id)
            if order:
                appt_id = parse_appointment_id_from_order_notes(order.order_notes)
                if order.laboratory_id:
                    lab = await self.db.get(Laboratory, order.laboratory_id)
                    lab_name = lab.name if lab else None

        reviewer_name: str | None = None
        if report.reviewed_by:
            rev_user = await self.db.get(User, report.reviewed_by)
            reviewer_name = rev_user.full_name if rev_user else None

        pdf_available = bool(report.document_id and report.status == "verified")
        integrity_status = (
            "SEALED"
            if (pdf_available and tags.get("hmac_seal"))
            else ("UNVERIFIED" if report.status != "verified" else "NO_PDF_ATTACHED")
        )

        return DiagnosticReportOut(
            id=report.id,
            patient_id=report.patient_id,
            doctor_id=report.doctor_id,
            document_id=report.document_id,
            order_id=order_id,
            report_type=report.report_type,
            report_text=report.report_text,
            status=report.status,
            reviewed_by=report.reviewed_by,
            verified_by_name=reviewer_name,
            reviewed_at=report.reviewed_at,
            created_at=report.created_at,
            pdf_available=pdf_available,
            pdf_sha256=tags.get("pdf_sha256"),
            signature_scheme=SIGNATURE_SCHEME_LABEL if tags.get("hmac_seal") else None,
            integrity_status=integrity_status,
            laboratory_name=lab_name,
            appointment_id=appt_id,
        )

    async def list_reports(
        self,
        user: User,
        patient_id: uuid.UUID | None = None,
        order_id: uuid.UUID | None = None,
        appointment_id: uuid.UUID | None = None,
        skip: int = 0,
        limit: int = 50,
    ) -> Sequence[DiagnosticReportOut]:
        """List verified diagnostic reports respecting patient, doctor, lab, and hospital boundaries."""
        q = select(MedicalReport).where(MedicalReport.status == "verified")

        if user.role == Role.PATIENT:
            pat = await self._get_patient_profile(user.id)
            if patient_id and patient_id != pat.id:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Access denied: You can only view your own diagnostic reports",
                )
            q = q.where(MedicalReport.patient_id == pat.id)
        elif user.role == Role.DOCTOR:
            doc = await self._get_doctor_profile(user.id)
            if patient_id:
                ehr_svc = EHRService(self.db)
                allowed, _ = await ehr_svc.check_doctor_patient_access(doc.id, patient_id)
                if not allowed:
                    raise HTTPException(
                        status_code=status.HTTP_403_FORBIDDEN,
                        detail="No clinical relationship or active consent exists with this patient",
                    )
                q = q.where(MedicalReport.patient_id == patient_id)
            else:
                q = q.where(MedicalReport.doctor_id == doc.id)
        elif user.role == Role.LAB_ADMIN:
            assigned_lab = await self._require_assigned_lab(user)
            lab_orders = (
                await self.db.execute(
                    select(LabOrder.id).where(LabOrder.laboratory_id == assigned_lab.id)
                )
            ).scalars().all()
            if not lab_orders:
                return []
            q = q.where(
                or_(*[MedicalReport.report_text.like(f"%[LAB_ORDER_ID:{oid}]%") for oid in lab_orders])
            )
            if patient_id:
                q = q.where(MedicalReport.patient_id == patient_id)
        elif user.role == Role.HOSPITAL_ADMIN:
            hosp_stmt = select(Hospital.id).where(Hospital.admin_user_id == user.id)
            managed_hospital_ids = list((await self.db.execute(hosp_stmt)).scalars().all())
            if not managed_hospital_ids:
                return []
            doc_ids = (
                await self.db.execute(
                    select(DoctorProfile.id).where(DoctorProfile.hospital_id.in_(managed_hospital_ids))
                )
            ).scalars().all()
            if not doc_ids:
                return []
            q = q.where(MedicalReport.doctor_id.in_(doc_ids))
            if patient_id:
                q = q.where(MedicalReport.patient_id == patient_id)
        elif user.role == Role.SYSTEM_ADMIN:
            if patient_id:
                q = q.where(MedicalReport.patient_id == patient_id)
        else:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Unauthorized role to list diagnostic reports",
            )

        if order_id:
            q = q.where(MedicalReport.report_text.like(f"%[LAB_ORDER_ID:{order_id}]%"))

        q = q.order_by(desc(MedicalReport.created_at))
        if not appointment_id:
            q = q.offset(skip).limit(limit)

        reports = (await self.db.execute(q)).scalars().all()
        enriched = [await self._enrich_report_out(r) for r in reports]

        if appointment_id:
            # Also match reports linked via MedicalRecord.appointment_id
            linked_doc_ids = set(
                (
                    await self.db.execute(
                        select(MedicalDocument.id)
                        .join(MedicalRecord, MedicalRecord.id == MedicalDocument.medical_record_id)
                        .where(MedicalRecord.appointment_id == appointment_id)
                    )
                ).scalars().all()
            )
            enriched = [
                rep
                for rep in enriched
                if rep.appointment_id == appointment_id or (rep.document_id and rep.document_id in linked_doc_ids)
            ][skip : skip + limit]

        return enriched

    async def list_encounter_reports(
        self,
        user: User,
        encounter_id: uuid.UUID,
        skip: int = 0,
        limit: int = 50,
    ) -> Sequence[DiagnosticReportOut]:
        """Retrieve authorized verified laboratory reports linked to an appointment/clinical encounter."""
        appt = await self.db.get(Appointment, encounter_id)
        if appt:
            if user.role == Role.PATIENT:
                if appt.patient_user_id != user.id:
                    raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Encounter not found")
            elif user.role == Role.DOCTOR:
                doc = await self._get_doctor_profile(user.id)
                if appt.doctor_id != doc.id:
                    pat = (
                        await self.db.execute(
                            select(PatientProfile).where(PatientProfile.user_id == appt.patient_user_id)
                        )
                    ).scalar_one_or_none()
                    if not pat:
                        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Encounter not found")
                    allowed, _ = await EHRService(self.db).check_doctor_patient_access(doc.id, pat.id)
                    if not allowed:
                        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Encounter not found")
            elif user.role == Role.HOSPITAL_ADMIN:
                hosp_stmt = select(Hospital.id).where(Hospital.admin_user_id == user.id)
                managed = set((await self.db.execute(hosp_stmt)).scalars().all())
                doc = await self.db.get(DoctorProfile, appt.doctor_id)
                if not doc or doc.hospital_id not in managed:
                    raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Encounter not found")
            elif user.role not in (Role.SYSTEM_ADMIN, Role.LAB_ADMIN):
                raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Unauthorized role")

            return await self.list_reports(user=user, appointment_id=encounter_id, skip=skip, limit=limit)

        # Fallback: encounter_id might refer to a MedicalRecord ID
        rec = await self.db.get(MedicalRecord, encounter_id)
        if rec:
            if user.role == Role.PATIENT:
                pat = await self._get_patient_profile(user.id)
                if rec.patient_id != pat.id:
                    raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Encounter not found")
            elif user.role == Role.DOCTOR:
                doc = await self._get_doctor_profile(user.id)
                if rec.doctor_id != doc.id:
                    allowed, _ = await EHRService(self.db).check_doctor_patient_access(doc.id, rec.patient_id)
                    if not allowed:
                        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Encounter not found")
            elif user.role == Role.HOSPITAL_ADMIN:
                hosp_stmt = select(Hospital.id).where(Hospital.admin_user_id == user.id)
                managed = set((await self.db.execute(hosp_stmt)).scalars().all())
                if rec.hospital_id not in managed:
                    raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Encounter not found")
            elif user.role not in (Role.SYSTEM_ADMIN, Role.LAB_ADMIN):
                raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Unauthorized role")

            order_tags = parse_report_integrity_tags(rec.description)
            linked_oid: uuid.UUID | None = None
            if order_tags.get("order_id"):
                try:
                    linked_oid = uuid.UUID(order_tags["order_id"])  # type: ignore[arg-type]
                except ValueError:
                    linked_oid = None
            if linked_oid:
                return await self.list_reports(user=user, order_id=linked_oid, skip=skip, limit=limit)
            if rec.appointment_id:
                return await self.list_reports(user=user, appointment_id=rec.appointment_id, skip=skip, limit=limit)
            return []

        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Clinical encounter not found",
        )

    async def get_report(self, user: User, report_id: uuid.UUID) -> DiagnosticReportOut:
        """Retrieve single diagnostic report verifying ownership and authorization."""
        report = await self.db.get(MedicalReport, report_id)
        if not report:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Diagnostic report not found",
            )

        await self._authorize_report_access(user, report)
        return await self._enrich_report_out(report)
