"""MediNexus AI API v2 - Electronic Medication Administration Record (eMAR) Service."""

from datetime import datetime, timedelta, timezone
import uuid

from fastapi import HTTPException, status
from sqlalchemy import desc, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.analytics import HealthTimelineEvent, TimelineEventType
from app.models.clinical_alert import ClinicalAlert
from app.models.core_clinical import EmarAdministration
from app.models.doctor import DoctorProfile
from app.models.inpatient import InpatientAdmission
from app.models.medical_record import MedicalRecord
from app.models.patient import PatientProfile
from app.models.pharmacy import Medicine
from app.models.prescription import Prescription, PrescriptionStatus
from app.models.prescription_item import PrescriptionItem
from app.models.user import Role, User
from app.schemas.clinical_ai import STANDARD_CLINICAL_DISCLAIMER
from app.schemas.emar import (
    EmarAdministrationOut,
    EmarAdministrationRecordIn,
    EmarSafetyCheckOut,
    EmarSafetyWarningOut,
    EmarScheduleCreate,
    EmarStatus,
)
from app.services.clinical_access import ClinicalAccessHelper, utcnow_naive
from app.services.clinical_ai import (
    ALLERGY_CROSS_CLASSES,
    KNOWN_DRUG_INTERACTIONS,
    ClinicalAIService,
)

TERMINAL_EMAR_STATUSES = frozenset(
    {
        EmarStatus.ADMINISTERED.value,
        EmarStatus.WITHHELD.value,
        EmarStatus.REFUSED.value,
        EmarStatus.MISSED.value,
    }
)


def _to_naive_utc(dt: datetime) -> datetime:
    if dt.tzinfo is not None:
        return dt.astimezone(timezone.utc).replace(tzinfo=None)
    return dt


class EmarService:
    """Service layer managing eMAR scheduling, safety screening, and administration recording."""

    def __init__(self, db: AsyncSession) -> None:
        self.db = db
        self.access = ClinicalAccessHelper(db)

    async def _enrich_out(self, row: EmarAdministration) -> EmarAdministrationOut:
        med = await self.db.get(Medicine, row.medicine_id)
        out = EmarAdministrationOut.model_validate(row)
        out.medicine_name = med.name if med else None
        return out

    async def _evaluate_safety(
        self,
        patient: PatientProfile,
        medicine: Medicine,
        current_emar_id: uuid.UUID,
    ) -> tuple[list[str], list[EmarSafetyWarningOut]]:
        ai_svc = ClinicalAIService(self.db)
        known_allergies = await ai_svc._extract_known_allergies(patient)
        med_terms = {
            t.strip().lower()
            for t in (medicine.name, medicine.generic_name, medicine.brand_name)
            if t and t.strip()
        }

        warnings: list[EmarSafetyWarningOut] = []

        # 1. Direct & cross-reactivity allergy checks
        for allergy in known_allergies:
            alg = allergy.strip().lower()
            if not alg:
                continue
            direct_hit = any(alg in mt or mt in alg for mt in med_terms)
            cross_family_terms: list[str] = []
            for family, members in ALLERGY_CROSS_CLASSES.items():
                if alg in family or family in alg or any(alg in m for m in members):
                    cross_family_terms.extend(members)
            cross_hit = any(
                member in mt for mt in med_terms for member in cross_family_terms
            )
            if direct_hit or cross_hit:
                warnings.append(
                    EmarSafetyWarningOut(
                        category="ALLERGY_CONTRAINDICATION",
                        severity="CRITICAL",
                        title=f"Allergy Alert: {medicine.name} vs recorded allergy '{allergy}'",
                        detail=(
                            f"Patient profile records allergy to '{allergy}', which matches or "
                            f"cross-reacts with {medicine.name}."
                        ),
                        recommendation="Hold medication and confirm with prescribing physician before administration.",
                    )
                )

        # 2. Gather patient's active prescriptions & recent 24h MAR administrations for DDI checks
        active_med_names: set[str] = set()
        rx_rows = (
            await self.db.execute(
                select(Medicine.name, Medicine.generic_name)
                .join(PrescriptionItem, PrescriptionItem.medicine_id == Medicine.id)
                .join(Prescription, Prescription.id == PrescriptionItem.prescription_id)
                .where(
                    Prescription.patient_id == patient.id,
                    Prescription.status.in_(
                        [PrescriptionStatus.ACTIVE.value, PrescriptionStatus.DISPENSED.value]
                    ),
                )
            )
        ).all()
        for mname, gname in rx_rows:
            if mname:
                active_med_names.add(mname.lower())
            if gname:
                active_med_names.add(gname.lower())

        recent_cutoff = utcnow_naive() - timedelta(hours=24)
        mar_rows = (
            await self.db.execute(
                select(Medicine.name, Medicine.generic_name)
                .join(EmarAdministration, EmarAdministration.medicine_id == Medicine.id)
                .where(
                    EmarAdministration.patient_id == patient.id,
                    EmarAdministration.id != current_emar_id,
                    EmarAdministration.status == EmarStatus.ADMINISTERED.value,
                    EmarAdministration.administered_at >= recent_cutoff,
                )
            )
        ).all()
        for mname, gname in mar_rows:
            if mname:
                active_med_names.add(mname.lower())
            if gname:
                active_med_names.add(gname.lower())

        for rule in KNOWN_DRUG_INTERACTIONS:
            pair = list(rule["pair"])
            if len(pair) != 2:
                continue
            a, b = pair[0].lower(), pair[1].lower()
            target_is_a = any(a in mt for mt in med_terms)
            target_is_b = any(b in mt for mt in med_terms)
            if target_is_a and any(b in act for act in active_med_names):
                warnings.append(
                    EmarSafetyWarningOut(
                        category="DRUG_INTERACTION",
                        severity=rule["severity"].value if hasattr(rule["severity"], "value") else str(rule["severity"]),
                        title=f"Interaction: {medicine.name} + {b.title()}",
                        detail=rule["description"],
                        recommendation=rule["recommendation"],
                    )
                )
            elif target_is_b and any(a in act for act in active_med_names):
                warnings.append(
                    EmarSafetyWarningOut(
                        category="DRUG_INTERACTION",
                        severity=rule["severity"].value if hasattr(rule["severity"], "value") else str(rule["severity"]),
                        title=f"Interaction: {medicine.name} + {a.title()}",
                        detail=rule["description"],
                        recommendation=rule["recommendation"],
                    )
                )

        return known_allergies, warnings

    async def schedule_administration(
        self, actor: User, payload: EmarScheduleCreate
    ) -> EmarAdministrationOut:
        """Create a scheduled MAR dose linked to a valid non-cancelled prescription."""
        role = actor.effective_role
        if role not in (
            Role.DOCTOR,
            Role.NURSE,
            Role.HOSPITAL_ADMIN,
            Role.SYSTEM_ADMIN,
        ):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Only authorized clinical staff can schedule eMAR administrations",
            )

        hospital_id = payload.hospital_id
        if payload.admission_id:
            adm = await self.db.get(InpatientAdmission, payload.admission_id)
            if not adm or adm.patient_id != payload.patient_id:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Inpatient admission not found for this patient",
                )
            hospital_id = hospital_id or adm.hospital_id

        patient = await self.access.enforce_patient_clinical_access(
            actor, payload.patient_id, hospital_id=hospital_id
        )

        rx = await self.db.get(Prescription, payload.prescription_id)
        if not rx or rx.patient_id != patient.id:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Prescription not found for target patient",
            )
        if rx.status in (
            PrescriptionStatus.CANCELLED.value,
            PrescriptionStatus.EXPIRED.value,
        ):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Cannot schedule eMAR for prescription in status '{rx.status}'",
            )

        medicine = await self.db.get(Medicine, payload.medicine_id)
        if not medicine:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Medicine not found",
            )

        if payload.prescription_item_id:
            rx_item = await self.db.get(PrescriptionItem, payload.prescription_item_id)
            if not rx_item or rx_item.prescription_id != rx.id:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Prescription item does not belong to target prescription",
                )
            if rx_item.medicine_id != medicine.id:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                    detail="Medicine does not match the referenced prescription item",
                )
        else:
            item_cnt = await self.db.scalar(
                select(func.count(PrescriptionItem.id)).where(
                    PrescriptionItem.prescription_id == rx.id
                )
            )
            has_med = await self.db.scalar(
                select(PrescriptionItem.id).where(
                    PrescriptionItem.prescription_id == rx.id,
                    PrescriptionItem.medicine_id == medicine.id,
                )
            )
            if (item_cnt or 0) > 0 and has_med is None:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                    detail="Medicine is not listed on the referenced prescription",
                )

        if hospital_id is None and rx.doctor_id:
            doc = await self.db.get(DoctorProfile, rx.doctor_id)
            if doc:
                hospital_id = doc.hospital_id

        await self.access.enforce_facility_scope(
            actor, hospital_id, resource_label="eMAR administration schedule"
        )

        scheduled_dt = _to_naive_utc(payload.scheduled_for)
        record = EmarAdministration(
            id=uuid.uuid4(),
            patient_id=patient.id,
            hospital_id=hospital_id,
            prescription_id=rx.id,
            prescription_item_id=payload.prescription_item_id,
            medicine_id=medicine.id,
            admission_id=payload.admission_id,
            dose=payload.dose.strip(),
            route=payload.route.value,
            scheduled_for=scheduled_dt,
            status=EmarStatus.SCHEDULED.value,
            safety_check_status="PENDING",
            clinical_notes=payload.clinical_notes,
            scheduled_by_user_id=actor.id,
            version=1,
        )
        self.db.add(record)
        try:
            await self.db.flush()
        except IntegrityError as exc:
            await self.db.rollback()
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Duplicate eMAR schedule exists for this prescription, medicine, and time slot",
            ) from exc

        await self.access.log_audit(
            actor.id,
            "EMAR_SCHEDULED",
            "emar_administration",
            str(record.id),
            {
                "patient_id": str(patient.id),
                "prescription_id": str(rx.id),
                "medicine_id": str(medicine.id),
                "scheduled_for": scheduled_dt.isoformat(),
            },
        )
        await self.db.commit()
        await self.db.refresh(record)
        return await self._enrich_out(record)

    async def run_safety_check(
        self, actor: User, emar_id: uuid.UUID
    ) -> EmarSafetyCheckOut:
        """Screen patient allergies and concurrent therapies prior to medication administration."""
        record = await self.db.get(EmarAdministration, emar_id)
        if not record:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="eMAR record not found",
            )

        patient = await self.access.enforce_patient_clinical_access(
            actor, record.patient_id, hospital_id=record.hospital_id
        )
        medicine = await self.db.get(Medicine, record.medicine_id)
        if not medicine:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Medicine not found",
            )

        allergies, warnings = await self._evaluate_safety(patient, medicine, record.id)
        has_critical = any(w.severity in ("CRITICAL", "HIGH") for w in warnings)

        record.safety_warnings = [w.model_dump() for w in warnings]
        record.safety_check_status = "BLOCKED" if has_critical else "PASSED"

        await self.access.log_audit(
            actor.id,
            "EMAR_SAFETY_CHECK",
            "emar_administration",
            str(record.id),
            {
                "warning_count": len(warnings),
                "has_critical": has_critical,
            },
        )
        await self.db.commit()

        return EmarSafetyCheckOut(
            emar_id=record.id,
            patient_id=patient.id,
            medicine_id=medicine.id,
            medicine_name=medicine.name,
            safe_to_administer=not has_critical,
            requires_override_justification=has_critical,
            known_allergies=allergies,
            warnings=warnings,
            checked_at=utcnow_naive(),
            disclaimer=STANDARD_CLINICAL_DISCLAIMER,
        )

    async def record_administration(
        self,
        actor: User,
        emar_id: uuid.UUID,
        payload: EmarAdministrationRecordIn,
    ) -> EmarAdministrationOut:
        """Record bedside medication administration state with concurrency & allergy safety checks."""
        role = actor.effective_role
        if role not in (Role.NURSE, Role.DOCTOR, Role.SYSTEM_ADMIN):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Only authorized nurses, doctors, or system administrators can record medication administration",
            )

        if payload.status == EmarStatus.SCHEDULED:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="Target administration state must be ADMINISTERED, WITHHELD, REFUSED, MISSED, or DELAYED",
            )

        # Idempotent replay check before locking
        if payload.idempotency_key:
            existing_idem = await self.db.scalar(
                select(EmarAdministration).where(
                    EmarAdministration.idempotency_key == payload.idempotency_key
                )
            )
            if existing_idem is not None:
                if existing_idem.id != emar_id or existing_idem.status != payload.status.value:
                    raise HTTPException(
                        status_code=status.HTTP_409_CONFLICT,
                        detail="Idempotency key already bound to a different eMAR administration outcome",
                    )
                await self.access.enforce_patient_clinical_access(
                    actor, existing_idem.patient_id, hospital_id=existing_idem.hospital_id
                )
                return await self._enrich_out(existing_idem)

        stmt = (
            select(EmarAdministration)
            .where(EmarAdministration.id == emar_id)
            .with_for_update()
        )
        record = (await self.db.execute(stmt)).scalar_one_or_none()
        if not record:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="eMAR administration schedule not found",
            )

        patient = await self.access.enforce_patient_clinical_access(
            actor, record.patient_id, hospital_id=record.hospital_id
        )

        if payload.expected_version is not None and record.version != payload.expected_version:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Concurrent update detected: eMAR record version has changed",
            )

        if record.status in TERMINAL_EMAR_STATUSES:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Duplicate administration blocked: dose already finalized as '{record.status}'",
            )

        rx = await self.db.get(Prescription, record.prescription_id)
        if not rx or rx.status in (
            PrescriptionStatus.CANCELLED.value,
            PrescriptionStatus.EXPIRED.value,
        ):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Underlying prescription is no longer active or valid for administration",
            )

        medicine = await self.db.get(Medicine, record.medicine_id)
        if not medicine:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Medicine record not found",
            )

        now = utcnow_naive()
        admin_time = _to_naive_utc(payload.administered_at) if payload.administered_at else now

        if payload.status == EmarStatus.ADMINISTERED:
            if admin_time > now + timedelta(minutes=15):
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                    detail="Administration timestamp cannot be recorded in the future",
                )
            _, warnings = await self._evaluate_safety(patient, medicine, record.id)
            record.safety_warnings = [w.model_dump() for w in warnings]
            critical_warnings = [w for w in warnings if w.severity in ("CRITICAL", "HIGH")]
            if critical_warnings:
                override_reason = (payload.allergy_override_reason or "").strip()
                if not payload.override_allergy_or_interaction_alert or len(override_reason) < 10:
                    raise HTTPException(
                        status_code=status.HTTP_409_CONFLICT,
                        detail=(
                            f"Medication safety hold ({critical_warnings[0].title}): "
                            "explicit clinician override justification (>=10 characters) is required."
                        ),
                    )
                record.safety_check_status = "WARNING_OVERRIDDEN"
                record.allergy_override_reason = override_reason
                self.db.add(
                    ClinicalAlert(
                        id=uuid.uuid4(),
                        patient_id=patient.id,
                        doctor_id=rx.doctor_id,
                        alert_category="MEDICATION_SAFETY_OVERRIDE",
                        severity="HIGH",
                        title=f"eMAR Safety Override: {medicine.name}",
                        detail=f"Administered with documented clinical override: {override_reason}",
                        status="ACTIVE",
                        acknowledged_by=actor.id,
                        acknowledged_at=now,
                    )
                )
            else:
                record.safety_check_status = "PASSED"

            record.administered_at = admin_time
        else:
            reason = (payload.hold_or_refusal_reason or "").strip()
            if len(reason) < 3:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                    detail=f"Clinical reason is required when marking dose as '{payload.status.value}'",
                )
            record.hold_or_refusal_reason = reason
            if payload.status != EmarStatus.DELAYED:
                record.administered_at = None

        if payload.dose is not None:
            record.dose = payload.dose.strip()
        if payload.route is not None:
            record.route = payload.route.value
        if payload.clinical_notes is not None:
            record.clinical_notes = payload.clinical_notes.strip()
        if payload.idempotency_key:
            record.idempotency_key = payload.idempotency_key

        record.status = payload.status.value
        record.administered_by_user_id = actor.id
        record.version += 1

        # Link completed/non-delayed MAR outcomes into patient MedicalRecord & HealthTimelineEvent
        if payload.status != EmarStatus.DELAYED:
            outcome_line = (
                f"Status: {record.status} | Dose: {record.dose} | Route: {record.route} | "
                f"Scheduled: {record.scheduled_for.isoformat()} | "
                f"RecordedAt: {(record.administered_at or now).isoformat()}"
            )
            if record.hold_or_refusal_reason:
                outcome_line += f" | Reason: {record.hold_or_refusal_reason}"
            med_record = MedicalRecord(
                id=uuid.uuid4(),
                patient_id=patient.id,
                doctor_id=rx.doctor_id,
                hospital_id=record.hospital_id,
                appointment_id=rx.appointment_id,
                record_type="medication_administration",
                title=f"eMAR: {medicine.name} ({record.status})",
                description=f"[PRESCRIPTION_ID:{rx.id}] [EMAR_ID:{record.id}]",
                clinical_notes=outcome_line,
                ai_generated=False,
                authored_by_clinician=True,
            )
            self.db.add(med_record)
            await self.db.flush()
            record.medical_record_id = med_record.id

            self.db.add(
                HealthTimelineEvent(
                    id=uuid.uuid4(),
                    patient_id=patient.id,
                    event_type=TimelineEventType.PRESCRIPTION.value,
                    event_date=record.administered_at or now,
                    title=f"Medication {record.status.title()}: {medicine.name}",
                    description=outcome_line,
                    source_table="emar_administrations",
                    source_id=str(record.id),
                    doctor_id=rx.doctor_id,
                )
            )

        await self.access.log_audit(
            actor.id,
            "EMAR_ADMINISTRATION_RECORDED",
            "emar_administration",
            str(record.id),
            {
                "patient_id": str(patient.id),
                "prescription_id": str(rx.id),
                "status": record.status,
                "safety_check_status": record.safety_check_status,
            },
        )
        await self.db.commit()
        await self.db.refresh(record)
        return await self._enrich_out(record)

    async def list_administrations(
        self,
        actor: User,
        *,
        patient_id: uuid.UUID | None = None,
        prescription_id: uuid.UUID | None = None,
        status_filter: str | None = None,
        limit: int = 50,
    ) -> list[EmarAdministrationOut]:
        """List eMAR entries strictly scoped to actor role, patient ownership, or hospital facility."""
        role = actor.effective_role
        stmt = select(EmarAdministration)

        if patient_id is not None:
            await self.access.enforce_patient_clinical_access(actor, patient_id)
            stmt = stmt.where(EmarAdministration.patient_id == patient_id)
        elif role == Role.PATIENT:
            pat = await self.access.get_patient_by_user_or_404(actor.id)
            stmt = stmt.where(EmarAdministration.patient_id == pat.id)
        elif role == Role.HOSPITAL_ADMIN:
            hids = await self.access.get_owned_hospital_ids(actor)
            if not hids:
                return []
            stmt = stmt.where(EmarAdministration.hospital_id.in_(hids))
        elif role == Role.NURSE:
            hids = await self.access.get_staff_hospital_ids(actor)
            if not hids:
                return []
            stmt = stmt.where(EmarAdministration.hospital_id.in_(hids))
        elif role == Role.DOCTOR:
            doc = await self.access.get_verified_doctor_or_403(actor.id)
            rx_ids_sub = select(Prescription.id).where(Prescription.doctor_id == doc.id)
            stmt = stmt.where(EmarAdministration.prescription_id.in_(rx_ids_sub))
        elif role != Role.SYSTEM_ADMIN:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Insufficient role permissions to view eMAR records",
            )

        if prescription_id is not None:
            stmt = stmt.where(EmarAdministration.prescription_id == prescription_id)
        if status_filter:
            stmt = stmt.where(EmarAdministration.status == status_filter.strip().upper())

        rows = (
            await self.db.execute(
                stmt.order_by(desc(EmarAdministration.scheduled_for)).limit(limit)
            )
        ).scalars().all()
        return [await self._enrich_out(r) for r in rows]
