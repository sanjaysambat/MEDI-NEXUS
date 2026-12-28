import uuid
from datetime import datetime, timezone, timedelta
from typing import Sequence

from sqlalchemy import desc, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.exceptions import AppError, Forbidden, NotFound
from app.core.security import (
    create_consent_token,
    create_prescription_token,
    decode_consent_token,
    decode_prescription_token,
)
from app.models.analytics import HealthTimelineEvent, TimelineEventType
from app.models.appointment import Appointment
from app.models.base import utcnow
from app.models.clinical import (
    Consent,
    LaboratoryRecord,
    LabOrder,
    LabResult,
    LabTest,
    MedicalRecord,
    Medicine,
    Pharmacy,
    PharmacyInventory,
    Prescription,
    PrescriptionItem,
)
from app.models.notification import Notification
from app.models.profiles import DoctorProfile, Hospital, PatientProfile
from app.models.user import Role, User
from app.schemas.clinical import (
    ConsentIn,
    ConsentOut,
    ConsentVerifyTokenIn,
    LabOrderIn,
    LabOrderStatusUpdate,
    LabResultsBatchUpdate,
    LaboratoryIn,
    LabTestIn,
    MedicalRecordIn,
    MedicalRecordPatch,
    MedicineIn,
    PharmacyIn,
    PrescriptionDispensePayload,
    PrescriptionIn,
    PrescriptionStatusUpdate,
)
from app.services.audit import AuditService
from app.services.notifications import NotificationService



class BaseClinicalService:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def get_patient_profile(self, user_id: uuid.UUID) -> PatientProfile:
        q = select(PatientProfile).where(PatientProfile.user_id == user_id)
        res = await self.db.execute(q)
        profile = res.scalar_one_or_none()
        if not profile:
            raise NotFound("Patient profile")
        return profile

    async def get_doctor_profile(self, user_id: uuid.UUID) -> DoctorProfile:
        q = select(DoctorProfile).where(DoctorProfile.user_id == user_id)
        res = await self.db.execute(q)
        profile = res.scalar_one_or_none()
        if not profile:
            raise NotFound("Doctor profile")
        return profile

    async def verify_doctor_patient_relationship(
        self, doctor_profile_id: uuid.UUID, patient_profile_id: uuid.UUID
    ) -> bool:
        """Check if doctor has an active or past appointment with this patient."""
        # Find patient's user_id
        patient_res = await self.db.execute(
            select(PatientProfile.user_id).where(PatientProfile.id == patient_profile_id)
        )
        patient_user_id = patient_res.scalar_one_or_none()
        if not patient_user_id:
            return False

        q = select(func.count(Appointment.id)).where(
            Appointment.doctor_id == doctor_profile_id,
            Appointment.patient_user_id == patient_user_id,
        )
        count = (await self.db.execute(q)).scalar_one()
        return count > 0

    async def get_active_consent_scopes(
        self,
        doctor_profile_id: uuid.UUID,
        patient_profile_id: uuid.UUID,
    ) -> set[str]:
        """Returns the set of active, non-expired, non-revoked consent scopes granted to this doctor."""
        patient_res = await self.db.execute(
            select(PatientProfile.user_id).where(PatientProfile.id == patient_profile_id)
        )
        patient_user_id = patient_res.scalar_one_or_none()
        if not patient_user_id:
            return set()

        doc_tag = f"doctor:{doctor_profile_id}"
        doc_id_str = str(doctor_profile_id)

        q = select(Consent).where(
            Consent.user_id == patient_user_id,
            Consent.granted == True,
            Consent.revoked_at.is_(None),
            or_(
                Consent.source == doc_tag,
                Consent.source == doc_id_str,
            ),
        )
        consents = (await self.db.execute(q)).scalars().all()
        now = datetime.now(timezone.utc)
        active_scopes: set[str] = set()

        for c in consents:
            is_expired = False
            if c.version and c.version.startswith("exp:"):
                try:
                    exp_val = c.version.split("exp:")[1].split("|")[0].strip()
                    if exp_val.isdigit():
                        exp_dt = datetime.fromtimestamp(int(exp_val), tz=timezone.utc)
                    else:
                        exp_dt = datetime.fromisoformat(exp_val)
                        if exp_dt.tzinfo is None:
                            exp_dt = exp_dt.replace(tzinfo=timezone.utc)
                    if now > exp_dt:
                        is_expired = True
                except Exception:
                    pass
            elif c.granted_at:
                exp_dt = c.granted_at if c.granted_at.tzinfo else c.granted_at.replace(tzinfo=timezone.utc)
                if now > (exp_dt + timedelta(days=30)):
                    is_expired = True

            if not is_expired:
                active_scopes.add(c.consent_type.upper())

        return active_scopes

    async def has_active_consent(
        self,
        doctor_profile_id: uuid.UUID,
        patient_profile_id: uuid.UUID,
        required_scope: str | None = None,
    ) -> bool:
        """
        Verifies if an active, non-expired, non-revoked consent exists
        granting the doctor access to the patient's data under the required scope.
        """
        active_scopes = await self.get_active_consent_scopes(
            doctor_profile_id, patient_profile_id
        )
        if not active_scopes:
            return False
        if required_scope is None or "ALL" in active_scopes:
            return True

        r_scope = required_scope.upper()
        for c_scope in active_scopes:
            if c_scope == r_scope:
                return True
            if c_scope == "LAB_REPORT" and r_scope in ("LAB_REPORT", "LAB"):
                return True
            if c_scope == "PRESCRIPTION" and r_scope in ("PRESCRIPTION", "MEDICATION"):
                return True
            if c_scope in ("MEDICAL_RECORD", "CLINICAL") and r_scope in ("MEDICAL_RECORD", "CLINICAL", "DISCHARGE"):
                return True
        return False

    async def check_doctor_patient_access(
        self,
        doctor_profile_id: uuid.UUID,
        patient_profile_id: uuid.UUID,
        required_scope: str | None = None,
    ) -> tuple[bool, str]:
        """
        Centralized clinical authorization:
        1. Direct clinical relationship (active or past appointment) -> Always permitted.
        2. External doctor with active, non-expired, non-revoked consent -> Permitted for scope.
        3. Otherwise -> Denied.
        """
        is_related = await self.verify_doctor_patient_relationship(
            doctor_profile_id, patient_profile_id
        )
        if is_related:
            return True, "DIRECT_RELATIONSHIP"

        has_consent = await self.has_active_consent(
            doctor_profile_id, patient_profile_id, required_scope
        )
        if has_consent:
            return True, "CONSENT_GRANTED"

        return False, "NO_RELATIONSHIP_OR_CONSENT"


# ============================================================================
# Laboratory Service
# ============================================================================

class LaboratoryService(BaseClinicalService):
    async def list_laboratories(
        self,
        city: str | None = None,
        verification_status: str | None = None,
        skip: int = 0,
        limit: int = 50,
    ) -> Sequence[LaboratoryRecord]:
        q = select(LaboratoryRecord)
        if city:
            q = q.where(LaboratoryRecord.city.ilike(f"%{city}%"))
        if verification_status:
            q = q.where(LaboratoryRecord.verification_status == verification_status)
        q = q.order_by(LaboratoryRecord.name).offset(skip).limit(limit)
        return (await self.db.execute(q)).scalars().all()

    async def get_laboratory(self, lab_id: uuid.UUID) -> LaboratoryRecord:
        lab = await self.db.get(LaboratoryRecord, lab_id)
        if not lab:
            raise NotFound("Laboratory")
        return lab

    async def list_lab_tests(self, lab_id: uuid.UUID) -> Sequence[LabTest]:
        await self.get_laboratory(lab_id)
        q = (
            select(LabTest)
            .where(LabTest.laboratory_id == lab_id)
            .order_by(LabTest.name)
        )
        return (await self.db.execute(q)).scalars().all()

    async def create_laboratory(self, user: User, data: LaboratoryIn) -> LaboratoryRecord:
        if user.role not in (Role.SYSTEM_ADMIN, Role.HOSPITAL_ADMIN, Role.LAB_ADMIN):
            raise Forbidden("Only administrators can register laboratories")
        lab = LaboratoryRecord(
            name=data.name,
            registration_number=data.registration_number,
            address=data.address,
            city=data.city,
            state=data.state,
            phone=data.phone,
            email=data.email,
            verification_status="VERIFIED" if user.role == Role.SYSTEM_ADMIN else "PENDING",
        )
        self.db.add(lab)
        await self.db.flush()
        return lab

    async def create_lab_test(
        self, user: User, lab_id: uuid.UUID, data: LabTestIn
    ) -> LabTest:
        if user.role not in (Role.SYSTEM_ADMIN, Role.HOSPITAL_ADMIN, Role.LAB_ADMIN):
            raise Forbidden("Only administrators can add laboratory tests")
        await self.get_laboratory(lab_id)
        test = LabTest(
            laboratory_id=lab_id,
            name=data.name,
            code=data.code,
            description=data.description,
            price=data.price,
        )
        self.db.add(test)
        await self.db.flush()
        return test

    # --- Patient & Doctor Scoped Lab Orders & Results ---

    async def list_orders(
        self,
        user: User,
        patient_id: uuid.UUID | None = None,
        status: str | None = None,
        laboratory_id: uuid.UUID | None = None,
    ) -> Sequence[dict]:
        """Lists lab orders strictly enforcing authorization boundaries."""
        q = select(LabOrder, LaboratoryRecord.name.label("lab_name")).outerjoin(
            LaboratoryRecord, LaboratoryRecord.id == LabOrder.laboratory_id
        )

        if user.role == Role.PATIENT:
            patient_profile = await self.get_patient_profile(user.id)
            if patient_id and patient_id != patient_profile.id:
                raise Forbidden("You can only access your own laboratory orders")
            q = q.where(LabOrder.patient_id == patient_profile.id)

        elif user.role == Role.DOCTOR:
            doctor_profile = await self.get_doctor_profile(user.id)
            if patient_id:
                allowed, reason = await self.check_doctor_patient_access(
                    doctor_profile.id, patient_id, "LAB_REPORT"
                )
                if not allowed:
                    raise Forbidden("No clinical relationship or active consent with this patient")
                if reason == "CONSENT_GRANTED":
                    await AuditService(self.db).log(
                        user_id=user.id,
                        action="CONSENT_ACCESSED",
                        entity_type="lab_orders",
                        entity_id=str(patient_id),
                        metadata={"patient_id": str(patient_id), "scope": "LAB_REPORT"},
                    )
                q = q.where(LabOrder.patient_id == patient_id)
            else:
                q = q.where(LabOrder.doctor_id == doctor_profile.id)

        elif user.role not in (Role.SYSTEM_ADMIN, Role.HOSPITAL_ADMIN, Role.LAB_ADMIN):
            raise Forbidden("Unauthorized role for laboratory orders")

        if status:
            q = q.where(LabOrder.status == status)
        if laboratory_id:
            q = q.where(LabOrder.laboratory_id == laboratory_id)

        q = q.order_by(desc(LabOrder.created_at))
        rows = (await self.db.execute(q)).all()

        results_list = []
        for order, lab_name in rows:
            # Load results for this order
            res_q = (
                select(LabResult, LabTest.name.label("test_name"))
                .join(LabTest, LabTest.id == LabResult.lab_test_id)
                .where(LabResult.lab_order_id == order.id)
            )
            order_results = (await self.db.execute(res_q)).all()
            results_out = [
                {
                    "id": res.id,
                    "labOrderId": res.lab_order_id,
                    "labTestId": res.lab_test_id,
                    "testName": test_name,
                    "resultValue": res.result_value,
                    "unit": res.unit,
                    "referenceRange": res.reference_range,
                    "status": res.status,
                    "createdAt": res.created_at,
                }
                for res, test_name in order_results
            ]
            results_list.append(
                {
                    "id": order.id,
                    "patientId": order.patient_id,
                    "doctorId": order.doctor_id,
                    "laboratoryId": order.laboratory_id,
                    "laboratoryName": lab_name,
                    "status": order.status,
                    "orderNotes": order.order_notes,
                    "createdAt": order.created_at,
                    "results": results_out,
                }
            )
        return results_list

    async def get_order(self, user: User, order_id: uuid.UUID) -> dict:
        q = (
            select(LabOrder, LaboratoryRecord.name.label("lab_name"))
            .outerjoin(LaboratoryRecord, LaboratoryRecord.id == LabOrder.laboratory_id)
            .where(LabOrder.id == order_id)
        )
        row = (await self.db.execute(q)).first()
        if not row:
            raise NotFound("Lab order")
        order, lab_name = row

        # Authorization check
        if user.role == Role.PATIENT:
            patient_profile = await self.get_patient_profile(user.id)
            if order.patient_id != patient_profile.id:
                raise Forbidden("Access denied: You do not own this laboratory order")
        elif user.role == Role.DOCTOR:
            doctor_profile = await self.get_doctor_profile(user.id)
            if order.doctor_id != doctor_profile.id:
                allowed, reason = await self.check_doctor_patient_access(
                    doctor_profile.id, order.patient_id, "LAB_REPORT"
                )
                if not allowed:
                    raise Forbidden("Access denied: No clinical relationship or active consent for this order")
                if reason == "CONSENT_GRANTED":
                    await AuditService(self.db).log(
                        user_id=user.id,
                        action="CONSENT_ACCESSED",
                        entity_type="lab_order",
                        entity_id=str(order.id),
                        metadata={"patient_id": str(order.patient_id), "scope": "LAB_REPORT"},
                    )
        elif user.role not in (Role.SYSTEM_ADMIN, Role.HOSPITAL_ADMIN, Role.LAB_ADMIN):
            raise Forbidden("Unauthorized role for lab order")

        res_q = (
            select(LabResult, LabTest.name.label("test_name"))
            .join(LabTest, LabTest.id == LabResult.lab_test_id)
            .where(LabResult.lab_order_id == order.id)
        )
        order_results = (await self.db.execute(res_q)).all()
        results_out = [
            {
                "id": res.id,
                "labOrderId": res.lab_order_id,
                "labTestId": res.lab_test_id,
                "testName": test_name,
                "resultValue": res.result_value,
                "unit": res.unit,
                "referenceRange": res.reference_range,
                "status": res.status,
                "createdAt": res.created_at,
            }
            for res, test_name in order_results
        ]
        return {
            "id": order.id,
            "patientId": order.patient_id,
            "doctorId": order.doctor_id,
            "laboratoryId": order.laboratory_id,
            "laboratoryName": lab_name,
            "status": order.status,
            "orderNotes": order.order_notes,
            "createdAt": order.created_at,
            "results": results_out,
        }

    async def create_order(self, user: User, data: LabOrderIn) -> dict:
        await self.get_laboratory(data.laboratory_id)

        target_patient_id: uuid.UUID
        doctor_id: uuid.UUID | None = None

        if user.role == Role.PATIENT:
            patient_profile = await self.get_patient_profile(user.id)
            target_patient_id = patient_profile.id
        elif user.role == Role.DOCTOR:
            doctor_profile = await self.get_doctor_profile(user.id)
            if not data.patient_id:
                raise AppError("PATIENT_REQUIRED", "Doctor must specify target patient ID", 422)
            target_patient_id = data.patient_id
            doctor_id = doctor_profile.id
        elif user.role in (Role.SYSTEM_ADMIN, Role.HOSPITAL_ADMIN, Role.LAB_ADMIN):
            if not data.patient_id:
                raise AppError("PATIENT_REQUIRED", "Admin must specify target patient ID", 422)
            target_patient_id = data.patient_id
        else:
            raise Forbidden("Unauthorized to place laboratory orders")

        # Verify patient exists
        p = await self.db.get(PatientProfile, target_patient_id)
        if not p:
            raise NotFound("Patient profile")

        # Verify tests exist
        for test_id in data.test_ids:
            t = await self.db.get(LabTest, test_id)
            if not t or t.laboratory_id != data.laboratory_id:
                raise NotFound(f"Lab test with ID {test_id} not found in this laboratory")

        order = LabOrder(
            patient_id=target_patient_id,
            doctor_id=doctor_id,
            laboratory_id=data.laboratory_id,
            status="ordered",
            order_notes=data.order_notes,
        )
        self.db.add(order)
        await self.db.flush()

        # Seed initial pending lab results for each requested test
        results_out = []
        for test_id in data.test_ids:
            test = await self.db.get(LabTest, test_id)
            lr = LabResult(
                lab_order_id=order.id,
                lab_test_id=test_id,
                status="pending",
            )
            self.db.add(lr)
            await self.db.flush()
            results_out.append(
                {
                    "id": lr.id,
                    "labOrderId": lr.lab_order_id,
                    "labTestId": lr.lab_test_id,
                    "testName": test.name if test else None,
                    "resultValue": None,
                    "unit": None,
                    "referenceRange": None,
                    "status": "pending",
                    "createdAt": lr.created_at,
                }
            )

        lab = await self.db.get(LaboratoryRecord, data.laboratory_id)
        return {
            "id": order.id,
            "patientId": order.patient_id,
            "doctorId": order.doctor_id,
            "laboratoryId": order.laboratory_id,
            "laboratoryName": lab.name if lab else None,
            "status": order.status,
            "orderNotes": order.order_notes,
            "createdAt": order.created_at,
            "results": results_out,
        }

    async def update_order_status(
        self, user: User, order_id: uuid.UUID, new_status: str
    ) -> dict:
        if user.role not in (Role.SYSTEM_ADMIN, Role.HOSPITAL_ADMIN, Role.LAB_ADMIN):
            raise Forbidden("Only laboratory staff and administrators can update order status")
        order = await self.db.get(LabOrder, order_id)
        if not order:
            raise NotFound("Lab order")

        current_status = order.status
        if current_status == new_status:
            if new_status == "completed":
                await self.publish_lab_report(user, order_id)
            return await self.get_order(user, order_id)

        if current_status in ("completed", "cancelled"):
            raise AppError(
                "TERMINAL_STATUS",
                f"Cannot update lab order that is already in terminal status '{current_status}'",
                400,
            )

        allowed_transitions = {
            "ordered": ["in_progress", "cancelled"],
            "in_progress": ["completed", "cancelled"],
        }
        if new_status not in allowed_transitions.get(current_status, []):
            raise AppError(
                "INVALID_STATUS_TRANSITION",
                f"Cannot transition lab order from '{current_status}' to '{new_status}'",
                400,
            )

        if new_status == "completed":
            results_q = (
                select(LabResult, LabTest.name.label("test_name"))
                .join(LabTest, LabTest.id == LabResult.lab_test_id)
                .where(LabResult.lab_order_id == order_id)
            )
            order_results_rows = (await self.db.execute(results_q)).all()
            if not order_results_rows:
                raise AppError(
                    "NO_RESULTS",
                    "Cannot mark lab order completed without associated lab test results",
                    400,
                )
            unrecorded = [
                test_name
                for lr, test_name in order_results_rows
                if lr.result_value is None or not str(lr.result_value).strip()
            ]
            if unrecorded:
                raise AppError(
                    "INCOMPLETE_RESULTS",
                    f"Cannot complete lab order with unrecorded results for: {', '.join(unrecorded)}",
                    400,
                )

        old_status = order.status
        order.status = new_status
        await self.db.flush()

        audit = AuditService(self.db)
        await audit.log(
            user_id=user.id,
            action="UPDATE_LAB_ORDER_STATUS",
            entity_type="lab_order",
            entity_id=str(order_id),
            metadata={"from_status": old_status, "to_status": new_status},
        )

        if new_status == "completed":
            await self.publish_lab_report(user, order_id)

        return await self.get_order(user, order_id)

    async def publish_lab_report(
        self, user: User, order_id: uuid.UUID
    ) -> dict:
        """
        Idempotently publishes a completed laboratory order to the patient's EHR (MedicalRecord),
        creates a health timeline event, dispatches notifications, and logs compliance audit.
        """
        if user.role not in (Role.SYSTEM_ADMIN, Role.HOSPITAL_ADMIN, Role.LAB_ADMIN):
            raise Forbidden("Only laboratory staff and administrators can publish lab reports")

        order = await self.db.get(LabOrder, order_id)
        if not order:
            raise NotFound("Lab order")

        if order.status != "completed":
            raise AppError("ORDER_NOT_COMPLETED", "Only completed lab orders can be published to EHR", 400)

        # 1. Fetch lab details
        lab_name = "Authorized Diagnostic Laboratory"
        if order.laboratory_id:
            lab_record = await self.db.get(LaboratoryRecord, order.laboratory_id)
            if lab_record and lab_record.name:
                lab_name = lab_record.name

        # 2. Fetch all test results
        results_q = (
            select(LabResult, LabTest.name.label("test_name"))
            .join(LabTest, LabTest.id == LabResult.lab_test_id)
            .where(LabResult.lab_order_id == order_id)
        )
        order_results_rows = (await self.db.execute(results_q)).all()
        if not order_results_rows:
            raise AppError("NO_RESULTS", "Cannot publish lab report without associated results", 400)

        # Ensure no incomplete results
        unrecorded = [
            test_name
            for lr, test_name in order_results_rows
            if lr.result_value is None or not str(lr.result_value).strip()
        ]
        if unrecorded:
            raise AppError(
                "INCOMPLETE_RESULTS",
                f"Cannot publish report with unrecorded results for: {', '.join(unrecorded)}",
                400,
            )

        # 3. Format clinical summary & diagnosis notes
        result_lines = []
        abnormal_items = []
        for lr, test_name in order_results_rows:
            # Mark result verified if still pending or completed
            if lr.status != "verified":
                lr.status = "verified"
            val = str(lr.result_value).strip()
            unit_str = f" {lr.unit.strip()}" if lr.unit and lr.unit.strip() else ""
            ref_str = f" (Ref: {lr.reference_range.strip()})" if lr.reference_range and lr.reference_range.strip() else ""
            flag_str = f" [{lr.status.upper()}]" if lr.status else ""
            result_lines.append(f"• {test_name}: {val}{unit_str}{ref_str}{flag_str}")
            if any(term in val.lower() for term in ("high", "low", "abnormal", "critical")):
                abnormal_items.append(f"{test_name}: {val}{unit_str}")

        clinical_summary = "\n".join(result_lines)
        if abnormal_items:
            diagnosis_notes = f"Verified Findings (Abnormal): {'; '.join(abnormal_items)}"
        else:
            diagnosis_notes = f"All {len(order_results_rows)} diagnostic test result(s) verified by {lab_name}."

        test_names_summary = ", ".join(t_name for _, t_name in order_results_rows[:3])
        if len(order_results_rows) > 3:
            test_names_summary += f" and {len(order_results_rows) - 3} more"

        order_tag = f"[LAB_ORDER_ID:{order.id}]"

        # 4. Check for existing MedicalRecord (Duplicate Prevention)
        record = await self.db.scalar(
            select(MedicalRecord).where(
                MedicalRecord.patient_id == order.patient_id,
                MedicalRecord.record_type == "lab_report",
                MedicalRecord.description.like(f"%{order_tag}%"),
            ).limit(1)
        )
        record_created = False
        if not record:
            record = MedicalRecord(
                patient_id=order.patient_id,
                doctor_id=order.doctor_id,
                hospital_id=None,
                appointment_id=None,
                record_type="lab_report",
                title=f"Diagnostic Report: {test_names_summary} — {lab_name}",
                description=f"{order_tag} Diagnostic laboratory evaluation verified by {lab_name}. Order notes: {order.order_notes or 'None'}.",
                diagnosis_notes=diagnosis_notes,
                clinical_notes=clinical_summary,
                ai_generated=False,
                authored_by_clinician=True,
            )
            self.db.add(record)
            await self.db.flush()
            record_created = True

        # 5. Check for existing HealthTimelineEvent (Duplicate Prevention)
        timeline_event = await self.db.scalar(
            select(HealthTimelineEvent).where(
                HealthTimelineEvent.patient_id == order.patient_id,
                HealthTimelineEvent.source_table == "lab_orders",
                HealthTimelineEvent.source_id == str(order.id),
            ).limit(1)
        )
        timeline_created = False
        if not timeline_event:
            timeline_event = HealthTimelineEvent(
                patient_id=order.patient_id,
                event_type=TimelineEventType.LAB_RESULT.value,
                event_date=datetime.now(timezone.utc).replace(tzinfo=None),
                title=f"Laboratory Report — {lab_name}",
                description=f"{len(order_results_rows)} test(s) verified: {test_names_summary}.",
                source_table="lab_orders",
                source_id=str(order.id),
                doctor_id=order.doctor_id,
                extra_json={
                    "medical_record_id": str(record.id),
                    "laboratory_id": str(order.laboratory_id) if order.laboratory_id else None,
                    "laboratory_name": lab_name,
                    "test_count": len(order_results_rows),
                },
            )
            self.db.add(timeline_event)
            timeline_created = True

        # 6. Patient Notification (Duplicate Prevention)
        patient_profile = await self.db.get(PatientProfile, order.patient_id)
        if patient_profile:
            patient_user_id = patient_profile.user_id
            existing_notif = await self.db.scalar(
                select(Notification).where(
                    Notification.user_id == patient_user_id,
                    Notification.type == "LAB_REPORT_READY",
                    Notification.message.like(f"%{order_tag}%"),
                ).limit(1)
            )
            if not existing_notif:
                await NotificationService(self.db).send(
                    user_id=patient_user_id,
                    type_="LAB_REPORT_READY",
                    title="Laboratory Report Available",
                    message=f"Your verified diagnostic report from {lab_name} is now available in your MediNexus medical records. {order_tag}",
                )

        # 7. Doctor Notification (if ordering doctor exists, Duplicate Prevention)
        if order.doctor_id:
            doctor_profile = await self.db.get(DoctorProfile, order.doctor_id)
            if doctor_profile:
                doctor_user_id = doctor_profile.user_id
                existing_doc_notif = await self.db.scalar(
                    select(Notification).where(
                        Notification.user_id == doctor_user_id,
                        Notification.type == "LAB_REPORT_AVAILABLE",
                        Notification.message.like(f"%{order_tag}%"),
                    ).limit(1)
                )
                if not existing_doc_notif:
                    patient_user = await self.db.get(User, patient_user_id) if patient_profile else None
                    patient_name = patient_user.full_name if patient_user else "Patient"
                    await NotificationService(self.db).send(
                        user_id=doctor_user_id,
                        type_="LAB_REPORT_AVAILABLE",
                        title="Patient Lab Report Available",
                        message=f"Laboratory results for {patient_name} from {lab_name} have been verified and published to the patient's medical records. {order_tag}",
                    )

        # 8. Audit Logging (Only log publication event if record was freshly created or on explicit publish)
        if record_created or timeline_created:
            audit = AuditService(self.db)
            await audit.log(
                user_id=user.id,
                action="LAB_REPORT_PUBLISHED_TO_EHR",
                entity_type="lab_order",
                entity_id=str(order.id),
                metadata={
                    "patient_id": str(order.patient_id),
                    "doctor_id": str(order.doctor_id) if order.doctor_id else None,
                    "laboratory_id": str(order.laboratory_id) if order.laboratory_id else None,
                    "medical_record_id": str(record.id),
                    "tests_count": len(order_results_rows),
                },
            )

        await self.db.flush()

        document_id = None
        from app.core.config import get_settings

        if get_settings().medical_document_encryption_key:
            from app.services.document_vault import DocumentVaultService

            sealed = await DocumentVaultService(self.db).seal_lab_report_pdf(user, order.id)
            document_id = sealed["id"]

        return {
            "orderId": order.id,
            "medicalRecordId": record.id,
            "documentId": document_id,
            "status": "published",
            "recordCreated": record_created,
            "timelineCreated": timeline_created,
        }

    async def enter_results(
        self, user: User, order_id: uuid.UUID, data: LabResultsBatchUpdate
    ) -> dict:
        if user.role not in (Role.SYSTEM_ADMIN, Role.HOSPITAL_ADMIN, Role.LAB_ADMIN):
            raise Forbidden("Only laboratory staff and administrators can enter or review test results")
        order = await self.db.get(LabOrder, order_id)
        if not order:
            raise NotFound("Lab order")

        if order.status == "cancelled":
            raise AppError("ORDER_CANCELLED", "Cannot enter results for a cancelled lab order", 400)

        for item in data.results:
            lr = await self.db.get(LabResult, item.result_id)
            if not lr or lr.lab_order_id != order_id:
                raise NotFound(f"Result entry {item.result_id} does not belong to this lab order")
            if item.result_value is not None:
                lr.result_value = item.result_value.strip()
            if item.unit is not None:
                lr.unit = item.unit.strip()
            if item.reference_range is not None:
                lr.reference_range = item.reference_range.strip()
            if item.status:
                lr.status = item.status

        if order.status == "ordered":
            order.status = "in_progress"

        await self.db.flush()

        audit = AuditService(self.db)
        await audit.log(
            user_id=user.id,
            action="ENTER_LAB_RESULTS",
            entity_type="lab_order",
            entity_id=str(order_id),
            metadata={"results_count": len(data.results)},
        )

        return await self.get_order(user, order_id)


# ============================================================================
# Pharmacy Service

# ============================================================================

class PharmacyService(BaseClinicalService):
    async def list_pharmacies(
        self,
        city: str | None = None,
        verification_status: str | None = None,
        skip: int = 0,
        limit: int = 50,
    ) -> Sequence[Pharmacy]:
        q = select(Pharmacy)
        if city:
            q = q.where(Pharmacy.city.ilike(f"%{city}%"))
        if verification_status:
            q = q.where(Pharmacy.verification_status == verification_status)
        q = q.order_by(Pharmacy.name).offset(skip).limit(limit)
        return (await self.db.execute(q)).scalars().all()

    async def get_pharmacy(self, pharmacy_id: uuid.UUID) -> Pharmacy:
        pharmacy = await self.db.get(Pharmacy, pharmacy_id)
        if not pharmacy:
            raise NotFound("Pharmacy")
        return pharmacy

    async def list_medicines(
        self, search: str | None = None, skip: int = 0, limit: int = 50
    ) -> Sequence[Medicine]:
        q = select(Medicine)
        if search:
            term = f"%{search}%"
            q = q.where(or_(Medicine.name.ilike(term), Medicine.generic_name.ilike(term)))
        q = q.order_by(Medicine.name).offset(skip).limit(limit)
        return (await self.db.execute(q)).scalars().all()

    async def get_pharmacy_inventory(
        self, pharmacy_id: uuid.UUID
    ) -> Sequence[dict]:
        await self.get_pharmacy(pharmacy_id)
        q = (
            select(PharmacyInventory, Medicine)
            .join(Medicine, Medicine.id == PharmacyInventory.medicine_id)
            .where(PharmacyInventory.pharmacy_id == pharmacy_id)
            .order_by(Medicine.name)
        )
        rows = (await self.db.execute(q)).all()
        return [
            {
                "id": inv.id,
                "pharmacyId": inv.pharmacy_id,
                "medicineId": inv.medicine_id,
                "medicineName": med.name,
                "medicineGenericName": med.generic_name,
                "stockQuantity": inv.stock_quantity,
                "price": inv.price,
                "batchNumber": inv.batch_number,
                "expiryDate": inv.expiry_date,
            }
            for inv, med in rows
        ]

    async def create_pharmacy(self, user: User, data: PharmacyIn) -> Pharmacy:
        if user.role not in (Role.SYSTEM_ADMIN, Role.HOSPITAL_ADMIN, Role.PHARMACY_ADMIN):
            raise Forbidden("Only administrators can register pharmacies")
        pharmacy = Pharmacy(
            name=data.name,
            registration_number=data.registration_number,
            address=data.address,
            city=data.city,
            state=data.state,
            phone=data.phone,
            email=data.email,
            verification_status="VERIFIED" if user.role == Role.SYSTEM_ADMIN else "PENDING",
        )
        self.db.add(pharmacy)
        await self.db.flush()
        return pharmacy

    async def create_medicine(self, user: User, data: MedicineIn) -> Medicine:
        if user.role not in (Role.SYSTEM_ADMIN, Role.HOSPITAL_ADMIN, Role.PHARMACY_ADMIN):
            raise Forbidden("Only administrators can register medicines")
        medicine = Medicine(
            name=data.name,
            generic_name=data.generic_name,
            brand_name=data.brand_name,
            manufacturer=data.manufacturer,
            strength=data.strength,
            dosage_form=data.dosage_form,
            description=data.description,
            prescription_required=data.prescription_required,
        )
        self.db.add(medicine)
        await self.db.flush()
        return medicine

    # --- Patient & Doctor Prescriptions ---

    async def list_prescriptions(
        self,
        user: User,
        patient_id: uuid.UUID | None = None,
        status: str | None = None,
    ) -> Sequence[dict]:
        q = (
            select(Prescription, User.full_name.label("doctor_name"))
            .join(DoctorProfile, DoctorProfile.id == Prescription.doctor_id)
            .join(User, User.id == DoctorProfile.user_id)
        )

        if user.role == Role.PATIENT:
            patient_profile = await self.get_patient_profile(user.id)
            if patient_id and patient_id != patient_profile.id:
                raise Forbidden("You can only access your own prescriptions")
            q = q.where(Prescription.patient_id == patient_profile.id)

        elif user.role == Role.DOCTOR:
            doctor_profile = await self.get_doctor_profile(user.id)
            if patient_id:
                allowed, reason = await self.check_doctor_patient_access(
                    doctor_profile.id, patient_id, "PRESCRIPTION"
                )
                if not allowed:
                    raise Forbidden("No clinical relationship or active consent with this patient")
                if reason == "CONSENT_GRANTED":
                    await AuditService(self.db).log(
                        user_id=user.id,
                        action="CONSENT_ACCESSED",
                        entity_type="prescriptions",
                        entity_id=str(patient_id),
                        metadata={"patient_id": str(patient_id), "scope": "PRESCRIPTION"},
                    )
                q = q.where(Prescription.patient_id == patient_id)
            else:
                q = q.where(Prescription.doctor_id == doctor_profile.id)

        elif user.role not in (Role.SYSTEM_ADMIN, Role.HOSPITAL_ADMIN, Role.PHARMACY_ADMIN):
            raise Forbidden("Unauthorized role for prescriptions")

        if status:
            q = q.where(Prescription.status == status)

        q = q.order_by(desc(Prescription.created_at))
        rows = (await self.db.execute(q)).all()

        prescriptions_out = []
        for prescription, doctor_name in rows:
            item_q = (
                select(PrescriptionItem, Medicine.name.label("med_name"))
                .join(Medicine, Medicine.id == PrescriptionItem.medicine_id)
                .where(PrescriptionItem.prescription_id == prescription.id)
            )
            items = (await self.db.execute(item_q)).all()
            items_out = [
                {
                    "id": item.id,
                    "medicineId": item.medicine_id,
                    "medicineName": med_name,
                    "dosage": item.dosage,
                    "frequency": item.frequency,
                    "duration": item.duration,
                    "route": item.route,
                    "instructions": item.instructions,
                }
                for item, med_name in items
            ]
            prescriptions_out.append(
                {
                    "id": prescription.id,
                    "patientId": prescription.patient_id,
                    "doctorId": prescription.doctor_id,
                    "doctorName": doctor_name,
                    "appointmentId": prescription.appointment_id,
                    "status": prescription.status,
                    "issuedAt": prescription.issued_at,
                    "expiresAt": prescription.expires_at,
                    "notes": prescription.notes,
                    "verificationToken": create_prescription_token(prescription.id, prescription.expires_at),
                    "createdAt": prescription.created_at,
                    "items": items_out,
                }
            )
        return prescriptions_out

    async def get_prescription(self, user: User, prescription_id: uuid.UUID) -> dict:
        q = (
            select(Prescription, User.full_name.label("doctor_name"))
            .join(DoctorProfile, DoctorProfile.id == Prescription.doctor_id)
            .join(User, User.id == DoctorProfile.user_id)
            .where(Prescription.id == prescription_id)
        )
        row = (await self.db.execute(q)).first()
        if not row:
            raise NotFound("Prescription")
        prescription, doctor_name = row

        # Authorization check
        if user.role == Role.PATIENT:
            patient_profile = await self.get_patient_profile(user.id)
            if prescription.patient_id != patient_profile.id:
                raise Forbidden("Access denied: You do not own this prescription")
        elif user.role == Role.DOCTOR:
            doctor_profile = await self.get_doctor_profile(user.id)
            if prescription.doctor_id != doctor_profile.id:
                allowed, reason = await self.check_doctor_patient_access(
                    doctor_profile.id, prescription.patient_id, "PRESCRIPTION"
                )
                if not allowed:
                    raise Forbidden("Access denied: No clinical relationship or active consent for this prescription")
                if reason == "CONSENT_GRANTED":
                    await AuditService(self.db).log(
                        user_id=user.id,
                        action="CONSENT_ACCESSED",
                        entity_type="prescription",
                        entity_id=str(prescription.id),
                        metadata={"patient_id": str(prescription.patient_id), "scope": "PRESCRIPTION"},
                    )
        elif user.role not in (Role.SYSTEM_ADMIN, Role.HOSPITAL_ADMIN, Role.PHARMACY_ADMIN):
            raise Forbidden("Unauthorized role for prescription")

        item_q = (
            select(PrescriptionItem, Medicine.name.label("med_name"))
            .join(Medicine, Medicine.id == PrescriptionItem.medicine_id)
            .where(PrescriptionItem.prescription_id == prescription.id)
        )
        items = (await self.db.execute(item_q)).all()
        items_out = [
            {
                "id": item.id,
                "medicineId": item.medicine_id,
                "medicineName": med_name,
                "dosage": item.dosage,
                "frequency": item.frequency,
                "duration": item.duration,
                "route": item.route,
                "instructions": item.instructions,
            }
            for item, med_name in items
        ]
        return {
            "id": prescription.id,
            "patientId": prescription.patient_id,
            "doctorId": prescription.doctor_id,
            "doctorName": doctor_name,
            "appointmentId": prescription.appointment_id,
            "status": prescription.status,
            "issuedAt": prescription.issued_at,
            "expiresAt": prescription.expires_at,
            "notes": prescription.notes,
            "verificationToken": create_prescription_token(prescription.id, prescription.expires_at),
            "createdAt": prescription.created_at,
            "items": items_out,
        }

    async def verify_prescription_token(self, user: User, token: str) -> dict:
        if user.role not in (Role.SYSTEM_ADMIN, Role.HOSPITAL_ADMIN, Role.PHARMACY_ADMIN):
            raise Forbidden("Only authorized pharmacy staff and administrators can verify prescription tokens")
        try:
            payload = decode_prescription_token(token)
        except Exception as e:
            raise AppError("INVALID_TOKEN", f"Invalid or expired verification token: {e}", 400)

        rx_id_str = payload.get("sub")
        if not rx_id_str:
            raise AppError("INVALID_TOKEN", "Malformed verification token", 400)

        try:
            rx_id = uuid.UUID(rx_id_str)
        except ValueError:
            raise AppError("INVALID_TOKEN", "Invalid prescription ID in token", 400)

        return await self.get_prescription(user, rx_id)

    async def create_prescription(self, user: User, data: PrescriptionIn) -> dict:
        if user.role != Role.DOCTOR:
            raise Forbidden("Only doctors can issue prescriptions")
        doctor_profile = await self.get_doctor_profile(user.id)

        # Verify patient exists
        patient = await self.db.get(PatientProfile, data.patient_id)
        if not patient:
            raise NotFound("Patient profile")

        # Verify clinical doctor-patient relationship
        if data.appointment_id:
            appt = await self.db.get(Appointment, data.appointment_id)
            if not appt:
                raise NotFound("Appointment")
            if appt.doctor_id != doctor_profile.id:
                raise Forbidden("Appointment does not belong to this doctor")
            if appt.patient_user_id != patient.user_id:
                raise Forbidden("Appointment does not belong to this patient")
        else:
            is_related = await self.verify_doctor_patient_relationship(
                doctor_profile.id, data.patient_id
            )
            patient_appts_count = (
                await self.db.execute(
                    select(func.count(Appointment.id)).where(Appointment.patient_user_id == patient.user_id)
                )
            ).scalar_one()
            if patient_appts_count > 0 and not is_related:
                raise Forbidden("Doctor does not have an active or verified clinical relationship with this patient")

        # Verify all medicines exist
        med_items = []
        for item in data.items:
            m = await self.db.get(Medicine, item.medicine_id)
            if not m:
                raise NotFound(f"Medicine with ID {item.medicine_id} not found")
            med_items.append((item, m))

        issued_time = utcnow()
        expires_time = data.expires_at.replace(tzinfo=None) if data.expires_at and data.expires_at.tzinfo else data.expires_at
        prescription = Prescription(
            patient_id=data.patient_id,
            doctor_id=doctor_profile.id,
            appointment_id=data.appointment_id,
            status="active",
            issued_at=issued_time,
            expires_at=expires_time,
            notes=data.notes,
        )
        self.db.add(prescription)
        await self.db.flush()

        items_out = []
        for item, med in med_items:
            pi = PrescriptionItem(
                prescription_id=prescription.id,
                medicine_id=item.medicine_id,
                dosage=item.dosage,
                frequency=item.frequency,
                duration=item.duration,
                route=item.route,
                instructions=item.instructions,
            )
            self.db.add(pi)
            await self.db.flush()
            items_out.append(
                {
                    "id": pi.id,
                    "medicineId": pi.medicine_id,
                    "medicineName": med.name if med else None,
                    "dosage": pi.dosage,
                    "frequency": pi.frequency,
                    "duration": pi.duration,
                    "route": pi.route,
                    "instructions": pi.instructions,
                }
            )

        # 1. Format clinical medication summary
        item_lines = []
        for itm in items_out:
            line = f"• {itm['medicineName']}: {itm.get('dosage') or 'Standard'} | {itm.get('frequency') or 'As directed'} | Duration: {itm.get('duration') or 'N/A'}"
            if itm.get("route"):
                line += f" | Route: {itm['route']}"
            if itm.get("instructions"):
                line += f" (Notes: {itm['instructions']})"
            item_lines.append(line)
        clinical_summary = "\n".join(item_lines)

        med_names = [itm["medicineName"] for itm in items_out if itm.get("medicineName")]
        med_names_summary = ", ".join(med_names[:3])
        if len(med_names) > 3:
            med_names_summary += f" and {len(med_names) - 3} more"

        rx_tag = f"[PRESCRIPTION_ID:{prescription.id}]"

        # 2. Check and create MedicalRecord (Idempotent)
        record = await self.db.scalar(
            select(MedicalRecord).where(
                MedicalRecord.patient_id == prescription.patient_id,
                MedicalRecord.record_type == "prescription",
                MedicalRecord.description.like(f"%{rx_tag}%"),
            ).limit(1)
        )
        if not record:
            record = MedicalRecord(
                patient_id=prescription.patient_id,
                doctor_id=prescription.doctor_id,
                hospital_id=None,
                appointment_id=prescription.appointment_id,
                record_type="prescription",
                title=f"Prescription: {med_names_summary} — Dr. {user.full_name}",
                description=f"{rx_tag} Digital prescription issued by Dr. {user.full_name}. Notes: {prescription.notes or 'None'}.",
                diagnosis_notes=prescription.notes,
                clinical_notes=clinical_summary,
                ai_generated=False,
                authored_by_clinician=True,
            )
            self.db.add(record)
            await self.db.flush()

        # 3. Check and create HealthTimelineEvent (Idempotent)
        timeline_event = await self.db.scalar(
            select(HealthTimelineEvent).where(
                HealthTimelineEvent.patient_id == prescription.patient_id,
                HealthTimelineEvent.source_table == "prescriptions",
                HealthTimelineEvent.source_id == str(prescription.id),
            ).limit(1)
        )
        if not timeline_event:
            timeline_event = HealthTimelineEvent(
                patient_id=prescription.patient_id,
                event_type=TimelineEventType.PRESCRIPTION.value,
                event_date=datetime.now(timezone.utc).replace(tzinfo=None),
                title=f"Prescription Issued — Dr. {user.full_name}",
                description=f"Prescribed medications: {med_names_summary}.",
                source_table="prescriptions",
                source_id=str(prescription.id),
                doctor_id=prescription.doctor_id,
                extra_json={
                    "prescription_id": str(prescription.id),
                    "medical_record_id": str(record.id) if record else None,
                    "appointment_id": str(prescription.appointment_id) if prescription.appointment_id else None,
                    "item_count": len(items_out),
                },
            )
            self.db.add(timeline_event)
            await self.db.flush()

        # 4. Patient Notification (Idempotent)
        existing_notif = await self.db.scalar(
            select(Notification).where(
                Notification.user_id == patient.user_id,
                Notification.type == "PRESCRIPTION_ISSUED",
                Notification.message.like(f"%{rx_tag}%"),
            ).limit(1)
        )
        if not existing_notif:
            await NotificationService(self.db).send(
                user_id=patient.user_id,
                type_="PRESCRIPTION_ISSUED",
                title="Digital Prescription Issued",
                message=f"Dr. {user.full_name} has issued a digital prescription for you: {med_names_summary}. {rx_tag}",
            )

        # 5. Audit Logging
        audit = AuditService(self.db)
        await audit.log(
            user_id=user.id,
            action="ISSUE_PRESCRIPTION",
            entity_type="prescription",
            entity_id=str(prescription.id),
            metadata={
                "patient_id": str(data.patient_id),
                "appointment_id": str(data.appointment_id) if data.appointment_id else None,
                "items_count": len(items_out),
            },
        )

        from app.core.config import get_settings

        if get_settings().medical_document_encryption_key:
            from app.services.document_vault import DocumentVaultService

            await DocumentVaultService(self.db).seal_prescription_pdf(user, prescription.id)

        return {
            "id": prescription.id,
            "patientId": prescription.patient_id,
            "doctorId": prescription.doctor_id,
            "doctorName": user.full_name,
            "appointmentId": prescription.appointment_id,
            "status": prescription.status,
            "issuedAt": prescription.issued_at,
            "expiresAt": prescription.expires_at,
            "notes": prescription.notes,
            "verificationToken": create_prescription_token(prescription.id, prescription.expires_at),
            "createdAt": prescription.created_at,
            "items": items_out,
        }

    async def dispense_prescription(
        self, user: User, prescription_id: uuid.UUID, pharmacy_id: uuid.UUID | None = None
    ) -> dict:
        if user.role not in (Role.SYSTEM_ADMIN, Role.HOSPITAL_ADMIN, Role.PHARMACY_ADMIN):
            raise Forbidden("Only pharmacy staff and administrators can dispense prescriptions")

        prescription = await self.db.get(Prescription, prescription_id)
        if not prescription:
            raise NotFound("Prescription")

        # Safe duplicate-processing prevention
        if prescription.status == "dispensed":
            raise AppError("ALREADY_DISPENSED", "Prescription has already been dispensed", 400)
        if prescription.status == "cancelled":
            raise AppError("PRESCRIPTION_CANCELLED", "Cannot dispense cancelled prescription", 400)

        # Expiry check
        if prescription.expires_at:
            now = datetime.now(timezone.utc)
            exp = prescription.expires_at
            if exp.tzinfo is None:
                exp = exp.replace(tzinfo=timezone.utc)
            if exp < now:
                raise AppError("PRESCRIPTION_EXPIRED", "Prescription has expired and cannot be dispensed", 400)

        # Inventory check & deduction if pharmacy_id provided
        if pharmacy_id:
            await self.get_pharmacy(pharmacy_id)
            items_q = select(PrescriptionItem).where(PrescriptionItem.prescription_id == prescription_id)
            items = (await self.db.execute(items_q)).scalars().all()
            for it in items:
                inv_q = select(PharmacyInventory).where(
                    PharmacyInventory.pharmacy_id == pharmacy_id,
                    PharmacyInventory.medicine_id == it.medicine_id,
                )
                inv = (await self.db.execute(inv_q)).scalar_one_or_none()
                if not inv or inv.stock_quantity < 1:
                    med = await self.db.get(Medicine, it.medicine_id)
                    med_name = med.name if med else "Prescribed medicine"
                    raise AppError(
                        "INSUFFICIENT_STOCK",
                        f"Insufficient stock for '{med_name}' at selected pharmacy",
                        400,
                    )
                inv.stock_quantity -= 1

        prescription.status = "dispensed"
        await self.db.flush()

        # Patient notification on dispensing
        patient_profile = await self.db.get(PatientProfile, prescription.patient_id)
        if patient_profile:
            await NotificationService(self.db).send(
                user_id=patient_profile.user_id,
                type_="PRESCRIPTION_DISPENSED",
                title="Prescription Dispensed",
                message=f"Your prescription [PRESCRIPTION_ID:{prescription.id}] has been dispensed by the pharmacy.",
            )

        audit = AuditService(self.db)
        await audit.log(
            user_id=user.id,
            action="DISPENSE_PRESCRIPTION",
            entity_type="prescription",
            entity_id=str(prescription_id),
            metadata={"pharmacy_id": str(pharmacy_id) if pharmacy_id else None},
        )

        return await self.get_prescription(user, prescription_id)

    async def update_prescription_status(
        self, user: User, prescription_id: uuid.UUID, new_status: str
    ) -> dict:
        if user.role not in (Role.SYSTEM_ADMIN, Role.HOSPITAL_ADMIN, Role.PHARMACY_ADMIN):
            raise Forbidden("Only pharmacy staff and administrators can update prescription status")

        prescription = await self.db.get(Prescription, prescription_id)
        if not prescription:
            raise NotFound("Prescription")

        if prescription.status == "dispensed":
            raise AppError("TERMINAL_STATUS", "Dispensed prescriptions cannot have status modified", 400)

        if prescription.status == new_status:
            return await self.get_prescription(user, prescription_id)

        old_status = prescription.status
        prescription.status = new_status
        await self.db.flush()

        audit = AuditService(self.db)
        await audit.log(
            user_id=user.id,
            action="UPDATE_PRESCRIPTION_STATUS",
            entity_type="prescription",
            entity_id=str(prescription_id),
            metadata={"from_status": old_status, "to_status": new_status},
        )

        return await self.get_prescription(user, prescription_id)


# ============================================================================
# Medical Record Service
# ============================================================================

class MedicalRecordService(BaseClinicalService):
    async def list_records(
        self,
        user: User,
        patient_id: uuid.UUID | None = None,
        record_type: str | None = None,
        skip: int = 0,
        limit: int = 50,
    ) -> Sequence[dict]:
        q = (
            select(MedicalRecord, User.full_name.label("doctor_name"))
            .outerjoin(DoctorProfile, DoctorProfile.id == MedicalRecord.doctor_id)
            .outerjoin(User, User.id == DoctorProfile.user_id)
        )

        if user.role == Role.PATIENT:
            patient_profile = await self.get_patient_profile(user.id)
            if patient_id and patient_id != patient_profile.id:
                raise Forbidden("You can only access your own medical records")
            q = q.where(MedicalRecord.patient_id == patient_profile.id)

        elif user.role == Role.DOCTOR:
            doctor_profile = await self.get_doctor_profile(user.id)
            if patient_id:
                if record_type:
                    req_scope = record_type.upper()
                    allowed, reason = await self.check_doctor_patient_access(
                        doctor_profile.id, patient_id, req_scope
                    )
                    if not allowed:
                        raise Forbidden("No clinical relationship or active consent with this patient")
                    if reason == "CONSENT_GRANTED":
                        await AuditService(self.db).log(
                            user_id=user.id,
                            action="CONSENT_ACCESSED",
                            entity_type="medical_records",
                            entity_id=str(patient_id),
                            metadata={"patient_id": str(patient_id), "scope": req_scope},
                        )
                else:
                    is_related = await self.verify_doctor_patient_relationship(
                        doctor_profile.id, patient_id
                    )
                    if not is_related:
                        scopes = await self.get_active_consent_scopes(
                            doctor_profile.id, patient_id
                        )
                        if not scopes:
                            raise Forbidden("No clinical relationship or active consent with this patient")
                        if "ALL" not in scopes:
                            allowed_types: set[str] = set()
                            for sc in scopes:
                                if sc in ("LAB_REPORT", "LAB"):
                                    allowed_types.update(("lab_report", "lab"))
                                elif sc in ("PRESCRIPTION", "MEDICATION"):
                                    allowed_types.update(("prescription", "medication"))
                                elif sc in ("MEDICAL_RECORD", "CLINICAL"):
                                    allowed_types.update(("clinical", "medical_record", "discharge"))
                                elif sc == "DIAGNOSIS":
                                    allowed_types.add("diagnosis")
                            if not allowed_types:
                                raise Forbidden("Active consent does not permit medical record access")
                            q = q.where(func.lower(MedicalRecord.record_type).in_(allowed_types))
                        await AuditService(self.db).log(
                            user_id=user.id,
                            action="CONSENT_ACCESSED",
                            entity_type="medical_records",
                            entity_id=str(patient_id),
                            metadata={"patient_id": str(patient_id), "scopes": sorted(scopes)},
                        )
                q = q.where(MedicalRecord.patient_id == patient_id)
            else:
                q = q.where(MedicalRecord.doctor_id == doctor_profile.id)

        elif user.role not in (Role.SYSTEM_ADMIN, Role.HOSPITAL_ADMIN):
            raise Forbidden("Unauthorized role for medical records")

        if record_type:
            q = q.where(MedicalRecord.record_type == record_type)

        q = q.order_by(desc(MedicalRecord.created_at)).offset(skip).limit(limit)
        rows = (await self.db.execute(q)).all()

        return [
            {
                "id": rec.id,
                "patientId": rec.patient_id,
                "doctorId": rec.doctor_id,
                "doctorName": doctor_name,
                "hospitalId": rec.hospital_id,
                "appointmentId": rec.appointment_id,
                "recordType": rec.record_type,
                "title": rec.title,
                "description": rec.description,
                "diagnosisNotes": rec.diagnosis_notes,
                "clinicalNotes": rec.clinical_notes,
                "aiGenerated": rec.ai_generated,
                "authoredByClinician": rec.authored_by_clinician,
                "createdAt": rec.created_at,
                "updatedAt": rec.updated_at,
            }
            for rec, doctor_name in rows
        ]

    async def get_record(self, user: User, record_id: uuid.UUID) -> dict:
        q = (
            select(MedicalRecord, User.full_name.label("doctor_name"))
            .outerjoin(DoctorProfile, DoctorProfile.id == MedicalRecord.doctor_id)
            .outerjoin(User, User.id == DoctorProfile.user_id)
            .where(MedicalRecord.id == record_id)
        )
        row = (await self.db.execute(q)).first()
        if not row:
            raise NotFound("Medical record")
        rec, doctor_name = row

        if user.role == Role.PATIENT:
            patient_profile = await self.get_patient_profile(user.id)
            if rec.patient_id != patient_profile.id:
                raise Forbidden("Access denied: You do not own this medical record")
        elif user.role == Role.DOCTOR:
            doctor_profile = await self.get_doctor_profile(user.id)
            if rec.doctor_id != doctor_profile.id:
                req_scope = rec.record_type.upper() if rec.record_type else "MEDICAL_RECORD"
                allowed, reason = await self.check_doctor_patient_access(
                    doctor_profile.id, rec.patient_id, req_scope
                )
                if not allowed:
                    raise Forbidden("Access denied: No clinical relationship or active consent with this patient")
                if reason == "CONSENT_GRANTED":
                    await AuditService(self.db).log(
                        user_id=user.id,
                        action="CONSENT_ACCESSED",
                        entity_type="medical_record",
                        entity_id=str(rec.id),
                        metadata={"patient_id": str(rec.patient_id), "scope": req_scope},
                    )
        elif user.role not in (Role.SYSTEM_ADMIN, Role.HOSPITAL_ADMIN):
            raise Forbidden("Unauthorized role for medical record")

        return {
            "id": rec.id,
            "patientId": rec.patient_id,
            "doctorId": rec.doctor_id,
            "doctorName": doctor_name,
            "hospitalId": rec.hospital_id,
            "appointmentId": rec.appointment_id,
            "recordType": rec.record_type,
            "title": rec.title,
            "description": rec.description,
            "diagnosisNotes": rec.diagnosis_notes,
            "clinicalNotes": rec.clinical_notes,
            "aiGenerated": rec.ai_generated,
            "authoredByClinician": rec.authored_by_clinician,
            "createdAt": rec.created_at,
            "updatedAt": rec.updated_at,
        }

    async def create_record(self, user: User, data: MedicalRecordIn) -> dict:
        if user.role not in (Role.DOCTOR, Role.SYSTEM_ADMIN, Role.HOSPITAL_ADMIN):
            raise Forbidden("Only clinicians or administrators can create medical records")

        patient = await self.db.get(PatientProfile, data.patient_id)
        if not patient:
            raise NotFound("Patient profile")

        doctor_id: uuid.UUID | None = None
        hospital_id: uuid.UUID | None = None
        doctor_name: str | None = None

        if user.role == Role.DOCTOR:
            doctor_profile = await self.get_doctor_profile(user.id)
            doctor_id = doctor_profile.id
            hospital_id = doctor_profile.hospital_id
            doctor_name = user.full_name

        rec = MedicalRecord(
            patient_id=data.patient_id,
            doctor_id=doctor_id,
            hospital_id=hospital_id,
            appointment_id=data.appointment_id,
            record_type=data.record_type,
            title=data.title,
            description=data.description,
            diagnosis_notes=data.diagnosis_notes,
            clinical_notes=data.clinical_notes,
            ai_generated=False,
            authored_by_clinician=True,
        )
        self.db.add(rec)
        await self.db.flush()

        return {
            "id": rec.id,
            "patientId": rec.patient_id,
            "doctorId": rec.doctor_id,
            "doctorName": doctor_name,
            "hospitalId": rec.hospital_id,
            "appointmentId": rec.appointment_id,
            "recordType": rec.record_type,
            "title": rec.title,
            "description": rec.description,
            "diagnosisNotes": rec.diagnosis_notes,
            "clinicalNotes": rec.clinical_notes,
            "aiGenerated": rec.ai_generated,
            "authoredByClinician": rec.authored_by_clinician,
            "createdAt": rec.created_at,
            "updatedAt": rec.updated_at,
        }

    async def update_record(
        self, user: User, record_id: uuid.UUID, data: MedicalRecordPatch
    ) -> dict:
        if user.role not in (Role.DOCTOR, Role.SYSTEM_ADMIN, Role.HOSPITAL_ADMIN):
            raise Forbidden("Only clinicians or administrators can update medical records")

        rec = await self.db.get(MedicalRecord, record_id)
        if not rec:
            raise NotFound("Medical record")

        if user.role == Role.DOCTOR:
            doctor_profile = await self.get_doctor_profile(user.id)
            if rec.doctor_id != doctor_profile.id:
                raise Forbidden("Only the authoring clinician can update this record")

        if data.title is not None:
            rec.title = data.title
        if data.record_type is not None:
            rec.record_type = data.record_type
        if data.description is not None:
            rec.description = data.description
        if data.diagnosis_notes is not None:
            rec.diagnosis_notes = data.diagnosis_notes
        if data.clinical_notes is not None:
            rec.clinical_notes = data.clinical_notes

        rec.updated_at = utcnow()
        await self.db.flush()

        # Load doctor name
        doctor_name = None
        if rec.doctor_id:
            doc_user_q = (
                select(User.full_name)
                .join(DoctorProfile, DoctorProfile.user_id == User.id)
                .where(DoctorProfile.id == rec.doctor_id)
            )
            doctor_name = (await self.db.execute(doc_user_q)).scalar_one_or_none()

        return {
            "id": rec.id,
            "patientId": rec.patient_id,
            "doctorId": rec.doctor_id,
            "doctorName": doctor_name,
            "hospitalId": rec.hospital_id,
            "appointmentId": rec.appointment_id,
            "recordType": rec.record_type,
            "title": rec.title,
            "description": rec.description,
            "diagnosisNotes": rec.diagnosis_notes,
            "clinicalNotes": rec.clinical_notes,
            "aiGenerated": rec.ai_generated,
            "authoredByClinician": rec.authored_by_clinician,
            "createdAt": rec.created_at,
            "updatedAt": rec.updated_at,
        }


# ============================================================================
# Phase 6 Step 3: Consent Service
# ============================================================================

class ConsentService(BaseClinicalService):
    async def grant_consent(self, user: User, data: ConsentIn) -> dict:
        if user.role != Role.PATIENT:
            raise Forbidden("Only patients can grant medical record consent")

        patient = await self.get_patient_profile(user.id)
        if data.patient_id and data.patient_id != patient.id:
            raise Forbidden("You can only grant consent for your own records")

        doctor = await self.db.get(DoctorProfile, data.recipient_doctor_id)
        if not doctor:
            raise NotFound("Recipient doctor profile")

        now = datetime.now(timezone.utc)
        expires_at = now + timedelta(days=data.duration_days)
        clean_purpose = (data.purpose or "External consultation").strip()[:20]
        version_str = f"exp:{int(expires_at.timestamp())}|{clean_purpose}"

        # Idempotent handling for existing active consent
        existing_q = select(Consent).where(
            Consent.user_id == user.id,
            Consent.source == f"doctor:{data.recipient_doctor_id}",
            Consent.consent_type == data.consent_type,
            Consent.granted == True,
            Consent.revoked_at.is_(None),
        )
        existing_consent = (await self.db.execute(existing_q)).scalars().first()

        if existing_consent:
            is_new = False
            existing_consent.granted_at = utcnow()
            existing_consent.version = version_str
            consent = existing_consent
        else:
            is_new = True
            consent = Consent(
                user_id=user.id,
                patient_id=patient.id,
                consent_type=data.consent_type,
                granted=True,
                granted_at=utcnow(),
                revoked_at=None,
                source=f"doctor:{data.recipient_doctor_id}",
                version=version_str,
            )
            self.db.add(consent)

        await self.db.flush()

        audit_svc = AuditService(self.db)
        audit_meta = {
            "patient_id": str(patient.id),
            "recipient_doctor_id": str(data.recipient_doctor_id),
            "consent_type": data.consent_type,
            "duration_days": data.duration_days,
            "purpose": clean_purpose,
        }
        if is_new:
            await audit_svc.log(
                user_id=user.id,
                action="CONSENT_CREATED",
                entity_type="consent",
                entity_id=str(consent.id),
                metadata=audit_meta,
            )
        await audit_svc.log(
            user_id=user.id,
            action="CONSENT_GRANTED",
            entity_type="consent",
            entity_id=str(consent.id),
            metadata=audit_meta,
        )

        # Notify recipient doctor once on creation
        if is_new:
            doctor_user = await self.db.get(User, doctor.user_id)
            if doctor_user:
                await NotificationService(self.db).send(
                    user_id=doctor.user_id,
                    type_="SYSTEM",
                    title="Medical Access Consent Granted",
                    message=f"A patient has granted you access to their medical records ({data.consent_type}).",
                )

        return await self._format_consent(consent)

    async def revoke_consent(self, user: User, consent_id: uuid.UUID) -> dict:
        if user.role != Role.PATIENT:
            raise Forbidden("Only patients can revoke consent")

        patient = await self.get_patient_profile(user.id)
        consent = await self.db.get(Consent, consent_id)
        if not consent:
            raise NotFound("Consent record")

        if consent.user_id != user.id:
            raise Forbidden("You can only revoke your own consent")

        if consent.granted and consent.revoked_at is None:
            consent.granted = False
            consent.revoked_at = utcnow()
            await self.db.flush()

            await AuditService(self.db).log(
                user_id=user.id,
                action="CONSENT_REVOKED",
                entity_type="consent",
                entity_id=str(consent.id),
                metadata={
                    "patient_id": str(patient.id),
                    "consent_type": consent.consent_type,
                    "source": consent.source,
                },
            )

        return await self._format_consent(consent)

    async def list_consents(
        self, user: User, patient_id: uuid.UUID | None = None
    ) -> Sequence[dict]:
        if user.role == Role.PATIENT:
            q = select(Consent).where(Consent.user_id == user.id).order_by(desc(Consent.created_at))
        elif user.role == Role.DOCTOR:
            doctor_profile = await self.get_doctor_profile(user.id)
            doc_tag = f"doctor:{doctor_profile.id}"
            doc_id_str = str(doctor_profile.id)
            q = (
                select(Consent)
                .where(or_(Consent.source == doc_tag, Consent.source == doc_id_str))
                .order_by(desc(Consent.created_at))
            )
        elif user.role in (Role.SYSTEM_ADMIN, Role.HOSPITAL_ADMIN):
            q = select(Consent).order_by(desc(Consent.created_at))
            if patient_id:
                q = q.where(Consent.patient_id == patient_id)
        else:
            raise Forbidden("Unauthorized to list consents")

        rows = (await self.db.execute(q)).scalars().all()
        return [await self._format_consent(c) for c in rows]

    async def get_consent(self, user: User, consent_id: uuid.UUID) -> dict:
        consent = await self.db.get(Consent, consent_id)
        if not consent:
            raise NotFound("Consent record")

        if user.role == Role.PATIENT:
            if consent.user_id != user.id:
                raise Forbidden("Access denied: Not your consent record")
        elif user.role == Role.DOCTOR:
            doctor_profile = await self.get_doctor_profile(user.id)
            doc_tag = f"doctor:{doctor_profile.id}"
            doc_id_str = str(doctor_profile.id)
            if consent.source not in (doc_tag, doc_id_str):
                raise Forbidden("Access denied: Consent was not granted to you")
        elif user.role not in (Role.SYSTEM_ADMIN, Role.HOSPITAL_ADMIN):
            raise Forbidden("Unauthorized to view consent")

        return await self._format_consent(consent)

    async def verify_consent_token(self, user: User, token: str) -> dict:
        if user.role not in (Role.DOCTOR, Role.SYSTEM_ADMIN, Role.HOSPITAL_ADMIN, Role.PATIENT):
            raise Forbidden("Unauthorized to verify consent token")
        try:
            payload = decode_consent_token(token)
        except Exception as e:
            raise AppError("INVALID_TOKEN", f"Invalid or expired consent token: {e}", 400)

        cid_str = payload.get("sub")
        if not cid_str:
            raise AppError("INVALID_TOKEN", "Malformed verification token", 400)

        try:
            consent_id = uuid.UUID(cid_str)
        except ValueError:
            raise AppError("INVALID_TOKEN", "Invalid consent ID in token", 400)

        consent = await self.db.get(Consent, consent_id)
        if not consent:
            raise NotFound("Consent record")

        if user.role == Role.DOCTOR:
            doctor_profile = await self.get_doctor_profile(user.id)
            if payload.get("recipient_id") != str(doctor_profile.id):
                raise Forbidden("This consent token was granted to another doctor")
        elif user.role == Role.PATIENT:
            if consent.user_id != user.id:
                raise Forbidden("This consent token belongs to another patient")

        formatted = await self._format_consent(consent)
        if not formatted["isActive"]:
            raise Forbidden("Access denied. The patient's consent is missing, expired, or revoked.")

        if user.role == Role.DOCTOR:
            await AuditService(self.db).log(
                user_id=user.id,
                action="CONSENT_ACCESSED",
                entity_type="consent",
                entity_id=str(consent.id),
                metadata={
                    "patient_id": str(consent.patient_id),
                    "scope": consent.consent_type,
                    "via": "token_verification",
                },
            )

        return formatted

    async def _format_consent(self, consent: Consent) -> dict:
        recipient_id = None
        recipient_name = None
        recipient_specialty = None

        if consent.source and consent.source.startswith("doctor:"):
            try:
                recipient_id = uuid.UUID(consent.source.split("doctor:")[1])
            except ValueError:
                pass
        elif consent.source:
            try:
                recipient_id = uuid.UUID(consent.source)
            except ValueError:
                pass

        if recipient_id:
            doc_row = (
                await self.db.execute(
                    select(DoctorProfile, User.full_name)
                    .join(User, User.id == DoctorProfile.user_id)
                    .where(DoctorProfile.id == recipient_id)
                )
            ).first()
            if doc_row:
                doc_profile, doc_full_name = doc_row
                recipient_name = doc_full_name
                recipient_specialty = doc_profile.specialty

        expires_at = None
        purpose = None
        if consent.version:
            if consent.version.startswith("exp:"):
                parts = consent.version[4:].split("|", 1)
                exp_val = parts[0].strip()
                if exp_val.isdigit():
                    expires_at = datetime.fromtimestamp(int(exp_val), tz=timezone.utc)
                if len(parts) > 1:
                    purpose = parts[1]
            else:
                purpose = consent.version

        if not expires_at and consent.granted_at:
            exp_base = (
                consent.granted_at
                if consent.granted_at.tzinfo
                else consent.granted_at.replace(tzinfo=timezone.utc)
            )
            expires_at = exp_base + timedelta(days=30)

        now = datetime.now(timezone.utc)
        is_active = bool(
            consent.granted
            and (consent.revoked_at is None)
            and (expires_at is None or now <= expires_at)
        )

        token = None
        if is_active and recipient_id and consent.patient_id:
            token = create_consent_token(
                consent.id,
                consent.patient_id,
                recipient_id,
                consent.consent_type,
                expires_at,
            )

        return {
            "id": consent.id,
            "patientId": consent.patient_id,
            "recipientId": recipient_id,
            "recipientName": recipient_name,
            "recipientSpecialty": recipient_specialty,
            "consentType": consent.consent_type,
            "granted": consent.granted,
            "purpose": purpose,
            "grantedAt": consent.granted_at,
            "expiresAt": expires_at,
            "revokedAt": consent.revoked_at,
            "isActive": is_active,
            "verificationToken": token,
            "createdAt": consent.created_at,
        }
