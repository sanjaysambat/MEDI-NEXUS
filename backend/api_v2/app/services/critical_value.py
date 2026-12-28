"""MediNexus AI API v2 - Laboratory Critical Value Escalation Service."""

from collections.abc import Awaitable, Callable
from datetime import timedelta
import re
import uuid

from fastapi import HTTPException, status
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.clinical_alert import ClinicalAlert
from app.models.core_clinical import LabCriticalAlert, LabCriticalThreshold
from app.models.diagnostic_order import LabOrder
from app.models.diagnostic_report import LabResult
from app.models.doctor import DoctorProfile
from app.models.hospital import Hospital
from app.models.lab_test import LabTest
from app.models.notification import Notification
from app.models.patient import PatientProfile
from app.models.user import Role, User
from app.schemas.critical_value import (
    CriticalAlertAcknowledgeIn,
    CriticalAlertEscalateIn,
    CriticalAlertResolveIn,
    CriticalAlertStatus,
    CriticalThresholdCreate,
    CriticalThresholdOut,
    LabCriticalAlertOut,
)
from app.services.clinical_access import ClinicalAccessHelper, utcnow_naive

NUMERIC_TOKEN_RE = re.compile(r"[-+]?\d+(?:\.\d+)?")
MAX_NOTIFICATION_ATTEMPTS = 3


def parse_numeric_value(raw: str | None) -> float | None:
    """Extract numeric scalar from a laboratory result string safely."""
    if raw is None:
        return None
    text = raw.strip()
    if not text:
        return None
    m = NUMERIC_TOKEN_RE.search(text)
    if not m:
        return None
    try:
        return float(m.group(0))
    except ValueError:
        return None


class CriticalValueService:
    """Service orchestrating critical-value threshold configuration, detection, notification retries, acknowledgement, escalation, and resolution."""

    def __init__(self, db: AsyncSession) -> None:
        self.db = db
        self.access = ClinicalAccessHelper(db)

    async def create_threshold(
        self, actor: User, payload: CriticalThresholdCreate
    ) -> CriticalThresholdOut:
        if actor.effective_role not in (
            Role.LAB_ADMIN,
            Role.DOCTOR,
            Role.HOSPITAL_ADMIN,
            Role.QUALITY_ADMIN,
            Role.SYSTEM_ADMIN,
        ):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Only authorized laboratory, medical, quality, or system leads may configure critical-value thresholds",
            )

        if payload.lab_test_id is not None:
            lt = await self.db.get(LabTest, payload.lab_test_id)
            if not lt:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Referenced LabTest catalog entry not found",
                )

        now = utcnow_naive()
        qual_vals = (
            [v.strip() for v in payload.critical_qualitative_values if v and v.strip()]
            if payload.critical_qualitative_values
            else None
        )
        threshold = LabCriticalThreshold(
            id=uuid.uuid4(),
            lab_test_id=payload.lab_test_id,
            test_code=payload.test_code.strip() if payload.test_code else None,
            parameter_name=payload.parameter_name.strip(),
            unit=payload.unit.strip(),
            critical_low=payload.critical_low,
            critical_high=payload.critical_high,
            critical_qualitative_values=qual_vals,
            reference_standard=payload.reference_standard.strip(),
            escalation_sla_minutes=payload.escalation_sla_minutes,
            is_active=True,
            validated_by_user_id=actor.id,
            validated_at=now,
        )
        self.db.add(threshold)
        await self.access.log_audit(
            actor.id,
            "CRITICAL_THRESHOLD_CONFIGURED",
            "lab_critical_threshold",
            str(threshold.id),
            {
                "parameter_name": threshold.parameter_name,
                "reference_standard": threshold.reference_standard,
                "sla_minutes": threshold.escalation_sla_minutes,
            },
        )
        await self.db.commit()
        await self.db.refresh(threshold)
        return CriticalThresholdOut.model_validate(threshold)

    async def list_thresholds(
        self, actor: User, *, active_only: bool = True
    ) -> list[CriticalThresholdOut]:
        if actor.effective_role == Role.PATIENT:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Patients cannot manage clinical critical-value threshold catalogs",
            )
        stmt = select(LabCriticalThreshold)
        if active_only:
            stmt = stmt.where(LabCriticalThreshold.is_active.is_(True))
        rows = (
            await self.db.execute(
                stmt.order_by(LabCriticalThreshold.parameter_name)
            )
        ).scalars().all()
        return [CriticalThresholdOut.model_validate(r) for r in rows]

    def _match_threshold(
        self,
        lab_result: LabResult,
        lab_test: LabTest,
        thresholds: list[LabCriticalThreshold],
    ) -> LabCriticalThreshold | None:
        # 1. Exact lab_test_id match
        for t in thresholds:
            if t.lab_test_id and t.lab_test_id == lab_test.id:
                return t
        # 2. Exact test code match
        if lab_test.code:
            code_l = lab_test.code.strip().lower()
            for t in thresholds:
                if t.test_code and t.test_code.strip().lower() == code_l:
                    return t
        # 3. Parameter name match (case-insensitive substring/exact)
        test_name_l = lab_test.name.strip().lower()
        for t in thresholds:
            pname_l = t.parameter_name.strip().lower()
            if pname_l == test_name_l or pname_l in test_name_l or test_name_l in pname_l:
                return t
        return None

    def _check_critical_trigger(
        self, lab_result: LabResult, threshold: LabCriticalThreshold
    ) -> str | None:
        raw_val = (lab_result.result_value or "").strip()
        if not raw_val:
            return None

        # Unit compatibility check when both result & threshold units are present
        if lab_result.unit and threshold.unit:
            if lab_result.unit.strip().lower() != threshold.unit.strip().lower():
                return None

        numeric_val = parse_numeric_value(raw_val)
        if numeric_val is not None:
            if threshold.critical_low is not None and numeric_val <= threshold.critical_low:
                return "CRITICAL_LOW"
            if threshold.critical_high is not None and numeric_val >= threshold.critical_high:
                return "CRITICAL_HIGH"

        if threshold.critical_qualitative_values:
            raw_l = raw_val.lower()
            for marker in threshold.critical_qualitative_values:
                if marker.strip().lower() in raw_l:
                    return "CRITICAL_QUALITATIVE"
        return None

    async def _deliver_notification(
        self,
        alert: LabCriticalAlert,
        recipient_user_id: uuid.UUID | None,
        actor_user_id: uuid.UUID | None,
        *,
        transport_fn: Callable[[uuid.UUID, str, str], Awaitable[None]] | None = None,
    ) -> None:
        now = utcnow_naive()
        alert.notification_attempts += 1
        history = list(alert.escalation_history or [])

        if recipient_user_id is None:
            alert.notification_delivery_status = "FAILED"
            alert.last_notification_error = "No responsible clinician user_id available for critical notification"
            alert.next_retry_at = now + timedelta(minutes=2)
            history.append(
                {
                    "event": "NOTIFICATION_FAILED",
                    "attempt": alert.notification_attempts,
                    "error": alert.last_notification_error,
                    "at": now.isoformat(),
                }
            )
            alert.escalation_history = history
            return

        title = f"CRITICAL LAB VALUE: {alert.parameter_name}"
        message = (
            f"Critical laboratory result ({alert.observed_value} {alert.unit or ''}) "
            f"[{alert.trigger_direction}] requires immediate clinician review for Order #{str(alert.lab_order_id)[:8]}."
        )
        try:
            if transport_fn is not None:
                await transport_fn(recipient_user_id, title, message)
            else:
                notif = Notification(
                    id=uuid.uuid4(),
                    user_id=recipient_user_id,
                    type="CRITICAL_LAB_VALUE",
                    title=title,
                    message=message,
                    channel="IN_APP",
                    is_read=False,
                    created_at=now,
                    updated_at=now,
                )
                self.db.add(notif)

            alert.notification_delivery_status = "DELIVERED"
            alert.last_notification_error = None
            alert.next_retry_at = None
            alert.notified_at = now
            if alert.status == CriticalAlertStatus.OPEN.value:
                alert.status = CriticalAlertStatus.NOTIFIED.value
            history.append(
                {
                    "event": "NOTIFICATION_DELIVERED",
                    "attempt": alert.notification_attempts,
                    "recipient_user_id": str(recipient_user_id),
                    "at": now.isoformat(),
                }
            )
            alert.escalation_history = history
            await self.access.log_audit(
                actor_user_id,
                "CRITICAL_ALERT_NOTIFIED",
                "lab_critical_alert",
                str(alert.id),
                {
                    "attempt": alert.notification_attempts,
                    "recipient_user_id": str(recipient_user_id),
                },
            )
        except Exception as exc:
            err_msg = str(exc)[:300] or "Notification delivery failed"
            alert.last_notification_error = err_msg
            backoff_mins = min(30, 2 ** alert.notification_attempts)
            if alert.notification_attempts >= MAX_NOTIFICATION_ATTEMPTS:
                alert.notification_delivery_status = "EXHAUSTED"
                alert.next_retry_at = None
                alert.status = CriticalAlertStatus.ESCALATED.value
                alert.escalation_level += 1
                alert.escalated_at = now
            else:
                alert.notification_delivery_status = "RETRY_SCHEDULED"
                alert.next_retry_at = now + timedelta(minutes=backoff_mins)

            history.append(
                {
                    "event": "NOTIFICATION_ATTEMPT_FAILED",
                    "attempt": alert.notification_attempts,
                    "delivery_status": alert.notification_delivery_status,
                    "error": err_msg,
                    "at": now.isoformat(),
                }
            )
            alert.escalation_history = history
            await self.access.log_audit(
                actor_user_id,
                "CRITICAL_ALERT_NOTIFICATION_FAILED",
                "lab_critical_alert",
                str(alert.id),
                {
                    "attempt": alert.notification_attempts,
                    "delivery_status": alert.notification_delivery_status,
                },
            )

    async def evaluate_order_results(
        self,
        order_id: uuid.UUID,
        *,
        actor_user: User | None = None,
        transport_fn: Callable[[uuid.UUID, str, str], Awaitable[None]] | None = None,
    ) -> list[LabCriticalAlertOut]:
        """Scan LabResults on an order against active LabCriticalThresholds and create auditable alerts."""
        order = await self.db.get(LabOrder, order_id)
        if not order:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Diagnostic order not found",
            )

        thresholds = (
            await self.db.execute(
                select(LabCriticalThreshold).where(LabCriticalThreshold.is_active.is_(True))
            )
        ).scalars().all()
        if not thresholds:
            return []

        rows = (
            await self.db.execute(
                select(LabResult, LabTest)
                .join(LabTest, LabTest.id == LabResult.lab_test_id)
                .where(LabResult.lab_order_id == order.id)
            )
        ).all()

        doctor = (
            await self.db.get(DoctorProfile, order.doctor_id)
            if order.doctor_id
            else None
        )
        hospital_id = doctor.hospital_id if doctor else None
        recipient_user_id = doctor.user_id if doctor else None
        if recipient_user_id is None and hospital_id is not None:
            hosp = await self.db.get(Hospital, hospital_id)
            recipient_user_id = hosp.admin_user_id if hosp else None

        now = utcnow_naive()
        alerts_out: list[LabCriticalAlert] = []
        for lr, lt in rows:
            threshold = self._match_threshold(lr, lt, list(thresholds))
            if threshold is None:
                continue
            direction = self._check_critical_trigger(lr, threshold)
            if direction is None:
                continue

            existing = await self.db.scalar(
                select(LabCriticalAlert).where(LabCriticalAlert.lab_result_id == lr.id)
            )
            if existing is not None:
                alerts_out.append(existing)
                continue

            clin_alert = ClinicalAlert(
                id=uuid.uuid4(),
                patient_id=order.patient_id,
                doctor_id=order.doctor_id,
                alert_category="LAB_CRITICAL_VALUE",
                severity="CRITICAL",
                title=f"Critical Lab Value: {threshold.parameter_name} ({lr.result_value} {lr.unit or threshold.unit})",
                detail=(
                    f"Direction={direction}; Observed={lr.result_value} {lr.unit or threshold.unit}; "
                    f"RefStandard={threshold.reference_standard}"
                ),
                status="ACTIVE",
                dedup_key=f"lab_crit:{lr.id}",
            )
            self.db.add(clin_alert)
            await self.db.flush()

            alert = LabCriticalAlert(
                id=uuid.uuid4(),
                lab_order_id=order.id,
                lab_result_id=lr.id,
                threshold_id=threshold.id,
                patient_id=order.patient_id,
                responsible_doctor_id=order.doctor_id,
                hospital_id=hospital_id,
                clinical_alert_id=clin_alert.id,
                parameter_name=threshold.parameter_name,
                observed_value=str(lr.result_value or ""),
                unit=lr.unit or threshold.unit,
                trigger_direction=direction,
                severity="CRITICAL",
                status=CriticalAlertStatus.OPEN.value,
                escalation_level=1,
                notification_attempts=0,
                notification_delivery_status="PENDING",
                detected_at=now,
                escalation_history=[
                    {
                        "event": "CRITICAL_VALUE_DETECTED",
                        "direction": direction,
                        "observed_value": str(lr.result_value or ""),
                        "at": now.isoformat(),
                    }
                ],
            )
            self.db.add(alert)
            await self.db.flush()

            await self.access.log_audit(
                actor_user.id if actor_user else None,
                "CRITICAL_LAB_VALUE_DETECTED",
                "lab_critical_alert",
                str(alert.id),
                {
                    "lab_order_id": str(order.id),
                    "lab_result_id": str(lr.id),
                    "direction": direction,
                },
            )
            await self._deliver_notification(
                alert,
                recipient_user_id,
                actor_user.id if actor_user else None,
                transport_fn=transport_fn,
            )
            alerts_out.append(alert)

        if alerts_out:
            await self.db.commit()
            for a in alerts_out:
                await self.db.refresh(a)

        return [LabCriticalAlertOut.model_validate(a) for a in alerts_out]

    async def _authorize_alert_view(
        self, actor: User, alert: LabCriticalAlert
    ) -> None:
        role = actor.effective_role
        if role == Role.SYSTEM_ADMIN:
            return
        if role == Role.LAB_ADMIN:
            order = await self.db.get(LabOrder, alert.lab_order_id)
            lab_ids = await self.access.get_assigned_lab_ids(actor)
            if not order or not order.laboratory_id or order.laboratory_id not in lab_ids:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Cross-laboratory critical alert access is forbidden",
                )
            return
        await self.access.enforce_patient_clinical_access(
            actor, alert.patient_id, hospital_id=alert.hospital_id
        )

    async def list_alerts(
        self,
        actor: User,
        *,
        status_filter: str | None = None,
        order_id: uuid.UUID | None = None,
        limit: int = 50,
    ) -> list[LabCriticalAlertOut]:
        role = actor.effective_role
        stmt = select(LabCriticalAlert)

        if role == Role.PATIENT:
            pat = await self.access.get_patient_by_user_or_404(actor.id)
            stmt = stmt.where(LabCriticalAlert.patient_id == pat.id)
        elif role == Role.DOCTOR:
            doc = await self.access.get_verified_doctor_or_403(actor.id)
            stmt = stmt.where(LabCriticalAlert.responsible_doctor_id == doc.id)
        elif role == Role.LAB_ADMIN:
            lab_ids = await self.access.get_assigned_lab_ids(actor)
            if not lab_ids:
                return []
            order_ids_sub = select(LabOrder.id).where(
                LabOrder.laboratory_id.in_(lab_ids)
            )
            stmt = stmt.where(LabCriticalAlert.lab_order_id.in_(order_ids_sub))
        elif role == Role.HOSPITAL_ADMIN:
            hids = await self.access.get_owned_hospital_ids(actor)
            if not hids:
                return []
            stmt = stmt.where(LabCriticalAlert.hospital_id.in_(hids))
        elif role == Role.NURSE:
            hids = await self.access.get_staff_hospital_ids(actor)
            if not hids:
                return []
            stmt = stmt.where(LabCriticalAlert.hospital_id.in_(hids))
        elif role != Role.SYSTEM_ADMIN:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Insufficient permissions to view laboratory critical-value alerts",
            )

        if status_filter:
            stmt = stmt.where(LabCriticalAlert.status == status_filter.strip().upper())
        if order_id is not None:
            stmt = stmt.where(LabCriticalAlert.lab_order_id == order_id)

        rows = (
            await self.db.execute(
                stmt.order_by(desc(LabCriticalAlert.detected_at)).limit(limit)
            )
        ).scalars().all()
        return [LabCriticalAlertOut.model_validate(r) for r in rows]

    async def retry_notification(
        self,
        actor: User,
        alert_id: uuid.UUID,
        *,
        transport_fn: Callable[[uuid.UUID, str, str], Awaitable[None]] | None = None,
    ) -> LabCriticalAlertOut:
        if actor.effective_role not in (
            Role.LAB_ADMIN,
            Role.DOCTOR,
            Role.HOSPITAL_ADMIN,
            Role.SYSTEM_ADMIN,
        ):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Unauthorized role to retry critical-value notification delivery",
            )
        alert = await self.db.get(LabCriticalAlert, alert_id)
        if not alert:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Critical-value alert not found",
            )
        await self._authorize_alert_view(actor, alert)

        if alert.status == CriticalAlertStatus.RESOLVED.value:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Cannot retry notifications for an already resolved critical alert",
            )

        recipient_user_id: uuid.UUID | None = None
        if alert.responsible_doctor_id:
            doc = await self.db.get(DoctorProfile, alert.responsible_doctor_id)
            recipient_user_id = doc.user_id if doc else None
        if recipient_user_id is None and alert.hospital_id:
            hosp = await self.db.get(Hospital, alert.hospital_id)
            recipient_user_id = hosp.admin_user_id if hosp else None

        await self._deliver_notification(
            alert,
            recipient_user_id,
            actor.id,
            transport_fn=transport_fn,
        )
        await self.db.commit()
        await self.db.refresh(alert)
        return LabCriticalAlertOut.model_validate(alert)

    async def escalate_alert(
        self, actor: User, alert_id: uuid.UUID, payload: CriticalAlertEscalateIn
    ) -> LabCriticalAlertOut:
        if actor.effective_role not in (
            Role.LAB_ADMIN,
            Role.DOCTOR,
            Role.NURSE,
            Role.HOSPITAL_ADMIN,
            Role.SYSTEM_ADMIN,
        ):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Unauthorized role to escalate critical-value alert",
            )
        stmt = (
            select(LabCriticalAlert)
            .where(LabCriticalAlert.id == alert_id)
            .with_for_update()
        )
        alert = (await self.db.execute(stmt)).scalar_one_or_none()
        if not alert:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Critical-value alert not found",
            )
        await self._authorize_alert_view(actor, alert)

        if alert.status in (
            CriticalAlertStatus.ACKNOWLEDGED.value,
            CriticalAlertStatus.RESOLVED.value,
        ):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Cannot escalate alert in '{alert.status}' state",
            )

        now = utcnow_naive()
        alert.status = CriticalAlertStatus.ESCALATED.value
        alert.escalation_level += 1
        alert.escalated_at = now
        history = list(alert.escalation_history or [])
        history.append(
            {
                "event": "ESCALATED",
                "level": alert.escalation_level,
                "reason": payload.escalation_reason.strip(),
                "actor_user_id": str(actor.id),
                "at": now.isoformat(),
            }
        )
        alert.escalation_history = history

        # Notify facility hospital admin on escalation
        if alert.hospital_id:
            hosp = await self.db.get(Hospital, alert.hospital_id)
            if hosp and hosp.admin_user_id:
                self.db.add(
                    Notification(
                        id=uuid.uuid4(),
                        user_id=hosp.admin_user_id,
                        type="CRITICAL_LAB_ESCALATION",
                        title=f"ESCALATED Critical Lab Alert (Level {alert.escalation_level})",
                        message=(
                            f"{alert.parameter_name} ({alert.observed_value} {alert.unit or ''}) "
                            f"escalated: {payload.escalation_reason.strip()}"
                        ),
                        channel="IN_APP",
                        is_read=False,
                        created_at=now,
                        updated_at=now,
                    )
                )

        await self.access.log_audit(
            actor.id,
            "CRITICAL_ALERT_ESCALATED",
            "lab_critical_alert",
            str(alert.id),
            {"escalation_level": alert.escalation_level},
        )
        await self.db.commit()
        await self.db.refresh(alert)
        return LabCriticalAlertOut.model_validate(alert)

    async def acknowledge_alert(
        self, actor: User, alert_id: uuid.UUID, payload: CriticalAlertAcknowledgeIn
    ) -> LabCriticalAlertOut:
        role = actor.effective_role
        if role not in (
            Role.DOCTOR,
            Role.NURSE,
            Role.HOSPITAL_ADMIN,
            Role.SYSTEM_ADMIN,
        ):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Only authorized clinicians or facility clinical leads may acknowledge critical alerts",
            )
        stmt = (
            select(LabCriticalAlert)
            .where(LabCriticalAlert.id == alert_id)
            .with_for_update()
        )
        alert = (await self.db.execute(stmt)).scalar_one_or_none()
        if not alert:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Critical-value alert not found",
            )
        await self._authorize_alert_view(actor, alert)

        if alert.status == CriticalAlertStatus.RESOLVED.value:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Critical alert is already resolved",
            )

        now = utcnow_naive()
        alert.status = CriticalAlertStatus.ACKNOWLEDGED.value
        alert.acknowledged_by_user_id = actor.id
        alert.acknowledged_at = now
        alert.acknowledgement_notes = payload.acknowledgement_notes.strip()
        history = list(alert.escalation_history or [])
        history.append(
            {
                "event": "ACKNOWLEDGED",
                "actor_user_id": str(actor.id),
                "notes": alert.acknowledgement_notes,
                "at": now.isoformat(),
            }
        )
        alert.escalation_history = history

        if alert.clinical_alert_id:
            ca = await self.db.get(ClinicalAlert, alert.clinical_alert_id)
            if ca:
                ca.status = "ACKNOWLEDGED"
                ca.acknowledged_by = actor.id
                ca.acknowledged_at = now

        await self.access.log_audit(
            actor.id,
            "CRITICAL_ALERT_ACKNOWLEDGED",
            "lab_critical_alert",
            str(alert.id),
            {"role": role.value},
        )
        await self.db.commit()
        await self.db.refresh(alert)
        return LabCriticalAlertOut.model_validate(alert)

    async def resolve_alert(
        self, actor: User, alert_id: uuid.UUID, payload: CriticalAlertResolveIn
    ) -> LabCriticalAlertOut:
        role = actor.effective_role
        if role not in (Role.DOCTOR, Role.HOSPITAL_ADMIN, Role.SYSTEM_ADMIN):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Only authorized doctors or hospital/system administrators may resolve critical alerts",
            )
        stmt = (
            select(LabCriticalAlert)
            .where(LabCriticalAlert.id == alert_id)
            .with_for_update()
        )
        alert = (await self.db.execute(stmt)).scalar_one_or_none()
        if not alert:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Critical-value alert not found",
            )
        await self._authorize_alert_view(actor, alert)

        if alert.status == CriticalAlertStatus.RESOLVED.value:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Critical alert is already resolved",
            )

        # Healthcare safety invariant: never resolve without prior clinician acknowledgement
        if (
            alert.acknowledged_at is None
            or alert.acknowledged_by_user_id is None
            or alert.status != CriticalAlertStatus.ACKNOWLEDGED.value
        ):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Safety block: critical-value alert cannot be resolved prior to authorized clinician acknowledgement",
            )

        now = utcnow_naive()
        alert.status = CriticalAlertStatus.RESOLVED.value
        alert.resolved_by_user_id = actor.id
        alert.resolved_at = now
        alert.resolution_evidence = payload.resolution_evidence.strip()
        history = list(alert.escalation_history or [])
        history.append(
            {
                "event": "RESOLVED",
                "actor_user_id": str(actor.id),
                "evidence": alert.resolution_evidence,
                "at": now.isoformat(),
            }
        )
        alert.escalation_history = history

        if alert.clinical_alert_id:
            ca = await self.db.get(ClinicalAlert, alert.clinical_alert_id)
            if ca:
                ca.status = "RESOLVED"
                ca.resolved_at = now

        await self.access.log_audit(
            actor.id,
            "CRITICAL_ALERT_RESOLVED",
            "lab_critical_alert",
            str(alert.id),
            {"acknowledged_by": str(alert.acknowledged_by_user_id)},
        )
        await self.db.commit()
        await self.db.refresh(alert)
        return LabCriticalAlertOut.model_validate(alert)
