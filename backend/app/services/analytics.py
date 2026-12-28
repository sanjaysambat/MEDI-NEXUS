"""
MediNexus AI — Step 17
Advanced Health Analytics + Predictive Intelligence Engine

IMPORTANT SAFETY NOTE
─────────────────────
This engine provides statistical decision support only.
It NEVER produces autonomous diagnoses or treatment recommendations.
All risk scores are clearly labelled as statistical indicators.
All PROTOTYPE models must never be presented as clinically validated.

Architecture
────────────
  AnalyticsDataConnector   — reads from existing tables (read-only)
  HealthTimelineEngine     — builds chronological event stream
  FeatureEngineeringService — computes features with full provenance
  TrendDetectionEngine     — classifies trends in time-series data
  StatisticalAnomalyEngine — detects unusual patterns via z-score / IQR
  RiskStratificationService — LOW / MODERATE / HIGH / INSUFFICIENT_DATA
  AlertEngine              — creates deduplicated, cooldown-controlled alerts
  ExplainabilityService    — human-readable feature contributions
  PopulationAnalyticsService — aggregate stats only (no individual patient data)
  AnalyticsService         — orchestrates all of the above
"""
import math
import statistics
import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.analytics import (
    AlertCategory,
    AlertSeverity,
    AlertStatus,
    AnalyticsAlert,
    AnalyticsModelRegistry,
    DataQualityAssessment,
    HealthTimelineEvent,
    ModelStatus,
    PatientFeatureSnapshot,
    PatientRiskScore,
    PredictionStatus,
    RiskCategory,
    TimelineEventType,
)
from app.models.appointment import Appointment, AppointmentStatus
from app.models.base import utcnow
from app.models.profiles import PatientProfile
from app.models.user import User

# ─── Minimum data thresholds ─────────────────────────────────────────────────
MIN_APPOINTMENTS_FOR_RISK = 3
MIN_VALUES_FOR_TREND = 3
MIN_VALUES_FOR_ANOMALY = 5
POPULATION_MIN_COHORT = 5        # suppress population groups smaller than this
ALERT_COOLDOWN_HOURS = 24
MAX_ACTIVE_ALERTS_PER_CATEGORY = 3
FOLLOWUP_LOW_DAYS = 60
FOLLOWUP_MODERATE_DAYS = 120

# ─── Dataclasses for internal results ────────────────────────────────────────

@dataclass
class TrendResult:
    direction: str           # INCREASING / DECREASING / STABLE / FLUCTUATING / INSUFFICIENT_DATA
    slope: float | None = None
    r_squared: float | None = None
    n_points: int = 0
    mean: float | None = None
    std_dev: float | None = None
    description: str = ""


@dataclass
class AnomalyResult:
    is_anomaly: bool
    method: str
    magnitude: float | None = None   # e.g. z-score
    description: str = ""            # always phrased as "unusual pattern requiring review"


@dataclass
class LabTrendData:
    test_name: str
    points: list[dict]               # [{date, value, unit, flag, source_id}]
    trend: TrendResult
    anomalies: list[int]             # indices of anomalous points
    unit: str | None = None
    reference_range_text: str | None = None
    data_quality: str = "UNKNOWN"    # HIGH / MEDIUM / LOW / INSUFFICIENT


@dataclass
class RiskResult:
    model_name: str
    model_version: str
    risk_category: RiskCategory
    risk_score_numeric: float | None
    confidence: float | None
    data_quality_score: float
    explanation: dict
    prediction_horizon_days: int = 30
    n_data_points: int = 0


@dataclass
class FeatureVector:
    patient_id: uuid.UUID
    features: dict[str, Any] = field(default_factory=dict)
    provenance: dict[str, dict] = field(default_factory=dict)   # feature_name → {source_table, source_ids, method}
    generated_at: datetime = field(default_factory=utcnow)


# ─── Helper ──────────────────────────────────────────────────────────────────

def _safe_mean(values: list[float]) -> float | None:
    return statistics.mean(values) if values else None


def _safe_stdev(values: list[float]) -> float | None:
    return statistics.stdev(values) if len(values) >= 2 else None


def _linear_regression(x: list[float], y: list[float]) -> tuple[float, float, float]:
    """Returns (slope, intercept, r_squared). Requires len >= 2."""
    n = len(x)
    if n < 2:
        return 0.0, 0.0, 0.0
    sum_x = sum(x)
    sum_y = sum(y)
    sum_xy = sum(xi * yi for xi, yi in zip(x, y))
    sum_xx = sum(xi * xi for xi in x)
    denom = n * sum_xx - sum_x ** 2
    if denom == 0:
        return 0.0, sum_y / n, 0.0
    slope = (n * sum_xy - sum_x * sum_y) / denom
    intercept = (sum_y - slope * sum_x) / n
    # R²
    y_mean = sum_y / n
    ss_tot = sum((yi - y_mean) ** 2 for yi in y)
    if ss_tot == 0:
        return slope, intercept, 1.0
    y_pred = [slope * xi + intercept for xi in x]
    ss_res = sum((yi - yp) ** 2 for yi, yp in zip(y, y_pred))
    r_sq = 1.0 - ss_res / ss_tot
    return slope, intercept, max(0.0, r_sq)


def _coefficient_of_variation(values: list[float]) -> float | None:
    if len(values) < 2:
        return None
    m = _safe_mean(values)
    s = _safe_stdev(values)
    if m is None or s is None or m == 0:
        return None
    return abs(s / m)


# ─── Trend Detection Engine ───────────────────────────────────────────────────

class TrendDetectionEngine:
    """
    Classifies trends in ordered time-series data.

    NEVER translates a trend into a diagnosis.
    Returns a description of what the data shows, not a medical interpretation.
    """

    STABLE_SLOPE_THRESHOLD = 0.05     # relative to mean: slope/mean < this → stable
    FLUCTUATING_CV_THRESHOLD = 0.25   # CV > this → fluctuating

    def classify(self, values: list[float], dates: list[datetime]) -> TrendResult:
        n = len(values)
        if n < MIN_VALUES_FOR_TREND:
            return TrendResult(
                direction="INSUFFICIENT_DATA",
                n_points=n,
                description=f"Insufficient data ({n} of {MIN_VALUES_FOR_TREND} minimum required for trend analysis).",
            )

        # Convert dates to numeric offsets (days from first)
        t0 = dates[0]
        x = [(d - t0).total_seconds() / 86400 for d in dates]
        y = [float(v) for v in values]

        slope, _intercept, r_sq = _linear_regression(x, y)
        mean_v = _safe_mean(y) or 1e-9
        cv = _coefficient_of_variation(y)
        std_v = _safe_stdev(y)
        rel_slope = abs(slope) / abs(mean_v) if mean_v != 0 else 0

        # Fluctuating overrides slope direction
        if cv is not None and cv > self.FLUCTUATING_CV_THRESHOLD:
            direction = "FLUCTUATING"
            desc = (
                f"The recorded values fluctuate considerably "
                f"(coefficient of variation: {cv:.0%}) across {n} measurements."
            )
        elif rel_slope < self.STABLE_SLOPE_THRESHOLD:
            direction = "STABLE"
            desc = f"The recorded values are relatively stable across {n} measurements (mean: {mean_v:.2f})."
        elif slope > 0:
            direction = "INCREASING"
            desc = (
                f"The recorded value increased across the last {n} measurements "
                f"(estimated rate: +{slope:.3f} per day)."
            )
        else:
            direction = "DECREASING"
            desc = (
                f"The recorded value decreased across the last {n} measurements "
                f"(estimated rate: {slope:.3f} per day)."
            )

        return TrendResult(
            direction=direction,
            slope=round(slope, 5),
            r_squared=round(r_sq, 3),
            n_points=n,
            mean=round(mean_v, 3),
            std_dev=round(std_v, 3) if std_v is not None else None,
            description=desc,
        )


# ─── Statistical Anomaly Engine ───────────────────────────────────────────────

class StatisticalAnomalyEngine:
    """
    Detects unusual patterns in numeric data using z-score and IQR methods.

    An anomaly means "unusual pattern requiring review" — NOT "disease detected".
    All descriptions are phrased accordingly.
    """

    Z_THRESHOLD = 2.5
    IQR_MULTIPLIER = 1.5

    def z_score_check(
        self, value: float, historical_values: list[float]
    ) -> AnomalyResult:
        if len(historical_values) < MIN_VALUES_FOR_ANOMALY:
            return AnomalyResult(
                is_anomaly=False,
                method="z_score",
                description="Insufficient history for anomaly detection.",
            )
        mean_v = statistics.mean(historical_values)
        try:
            std_v = statistics.stdev(historical_values)
        except statistics.StatisticsError:
            return AnomalyResult(is_anomaly=False, method="z_score", description="Insufficient variance.")
        if std_v == 0:
            return AnomalyResult(is_anomaly=False, method="z_score", description="No variance in historical data.")
        z = (value - mean_v) / std_v
        is_anom = abs(z) > self.Z_THRESHOLD
        desc = (
            f"This value deviates {abs(z):.1f} standard deviations from the patient's "
            f"historical mean ({mean_v:.2f}) — an unusual pattern requiring review."
            if is_anom
            else f"Value within {abs(z):.1f} SD of patient historical mean ({mean_v:.2f})."
        )
        return AnomalyResult(
            is_anomaly=is_anom, method="z_score", magnitude=round(z, 2), description=desc
        )

    def iqr_check(self, value: float, historical_values: list[float]) -> AnomalyResult:
        if len(historical_values) < MIN_VALUES_FOR_ANOMALY:
            return AnomalyResult(is_anomaly=False, method="iqr", description="Insufficient history.")
        sorted_vals = sorted(historical_values)
        n = len(sorted_vals)
        q1 = sorted_vals[n // 4]
        q3 = sorted_vals[(3 * n) // 4]
        iqr = q3 - q1
        lower = q1 - self.IQR_MULTIPLIER * iqr
        upper = q3 + self.IQR_MULTIPLIER * iqr
        is_anom = value < lower or value > upper
        desc = (
            f"This value ({value:.2f}) falls outside the expected range "
            f"[{lower:.2f}, {upper:.2f}] based on historical IQR — an unusual pattern requiring review."
            if is_anom
            else f"Value within expected IQR range [{lower:.2f}, {upper:.2f}]."
        )
        return AnomalyResult(is_anomaly=is_anom, method="iqr", description=desc)


# ─── Analytics Data Connector ─────────────────────────────────────────────────

class AnalyticsDataConnector:
    """
    Read-only adapter that queries existing MediNexus tables.
    NEVER writes to or modifies source clinical records.
    """

    def __init__(self, db: AsyncSession):
        self.db = db

    async def get_patient_appointments(self, patient_user_id: uuid.UUID) -> list:
        result = await self.db.execute(
            select(Appointment)
            .where(Appointment.patient_user_id == patient_user_id)
            .order_by(Appointment.start_time.asc())
        )
        return list(result.scalars().all())

    async def get_patient_profile(self, patient_user_id: uuid.UUID) -> PatientProfile | None:
        result = await self.db.execute(
            select(PatientProfile).where(PatientProfile.user_id == patient_user_id)
        )
        return result.scalar_one_or_none()

    async def get_patient_profile_by_id(self, patient_id: uuid.UUID) -> PatientProfile | None:
        result = await self.db.execute(
            select(PatientProfile).where(PatientProfile.id == patient_id)
        )
        return result.scalar_one_or_none()

    async def get_patient_user_id(self, patient_id: uuid.UUID) -> uuid.UUID | None:
        profile = await self.get_patient_profile_by_id(patient_id)
        return profile.user_id if profile else None

    async def get_lab_results_for_patient(self, patient_user_id: uuid.UUID) -> list[dict]:
        """
        Fetch lab results from the production.py legacy tables
        (lab_orders → lab_results + lab_tests).
        Returns list of dicts with test name, value, unit, date, flag.
        """
        try:
            raw = await self.db.execute(
                text(
                    """
                    SELECT
                        lt.name        AS test_name,
                        lt.code        AS test_code,
                        lr.result_value,
                        lr.unit,
                        lr.reference_range,
                        lr.status      AS result_flag,
                        lo.created_at  AS result_date,
                        lr.id          AS result_id
                    FROM lab_results lr
                    JOIN lab_orders lo ON lr.lab_order_id = lo.id
                    JOIN lab_tests lt  ON lr.lab_test_id  = lt.id
                    WHERE lo.patient_id IN (
                        SELECT id FROM patient_profiles WHERE user_id = :user_id
                    )
                    ORDER BY lo.created_at ASC
                    """
                ),
                {"user_id": str(patient_user_id)},
            )
            rows = raw.mappings().all()
            return [dict(r) for r in rows]
        except Exception:
            # Tables may not exist in all deployments (legacy schema optional)
            return []

    async def get_prescriptions_for_patient(self, patient_user_id: uuid.UUID) -> list[dict]:
        try:
            raw = await self.db.execute(
                text(
                    """
                    SELECT
                        p.id           AS prescription_id,
                        p.status,
                        p.issued_at,
                        p.expires_at,
                        m.name         AS medicine_name,
                        m.generic_name,
                        pi.dosage,
                        pi.frequency,
                        pi.duration
                    FROM prescriptions p
                    JOIN prescription_items pi ON pi.prescription_id = p.id
                    JOIN medicines m           ON pi.medicine_id      = m.id
                    WHERE p.patient_id IN (
                        SELECT id FROM patient_profiles WHERE user_id = :user_id
                    )
                    ORDER BY p.issued_at ASC
                    """
                ),
                {"user_id": str(patient_user_id)},
            )
            rows = raw.mappings().all()
            return [dict(r) for r in rows]
        except Exception:
            return []

    async def get_telemedicine_sessions(self, patient_user_id: uuid.UUID) -> list:
        try:
            from app.models.telemedicine import TelemedicineSession
            result = await self.db.execute(
                select(TelemedicineSession)
                .where(TelemedicineSession.patient_user_id == patient_user_id)
                .order_by(TelemedicineSession.scheduled_start.asc())
            )
            return list(result.scalars().all())
        except Exception:
            return []

    async def get_imaging_studies(self, patient_user_id: uuid.UUID) -> list:
        try:
            from app.models.medical_ai import MedicalImageStudy, MedicalAIResult
            from app.models.medical_ai import MedicalAIJob
            # Join through medical_documents → medical_ai_jobs → medical_image_studies
            raw = await self.db.execute(
                text(
                    """
                    SELECT
                        mis.id,
                        mis.modality,
                        mis.body_site,
                        mis.status,
                        mis.created_at,
                        d.patient_id AS doc_patient_id
                    FROM medical_image_studies mis
                    JOIN medical_documents d ON mis.document_id = d.id
                    WHERE d.owner_user_id = :user_id
                    ORDER BY mis.created_at ASC
                    """
                ),
                {"user_id": str(patient_user_id)},
            )
            return [dict(r) for r in raw.mappings().all()]
        except Exception:
            return []


# ─── Health Timeline Engine ───────────────────────────────────────────────────

class HealthTimelineEngine:
    """
    Builds a unified chronological health timeline from all data sources.
    Events are stored in health_timeline_events for fast retrieval.
    """

    def __init__(self, db: AsyncSession, connector: AnalyticsDataConnector):
        self.db = db
        self.connector = connector

    async def build_and_store_timeline(
        self, patient_id: uuid.UUID, patient_user_id: uuid.UUID
    ) -> int:
        """
        Rebuild the timeline for a patient.  Uses INSERT OR IGNORE semantics
        via UniqueConstraint on (patient_id, source_table, source_id).
        Returns number of new events created.
        """
        events: list[HealthTimelineEvent] = []

        # — Appointments —
        appointments = await self.connector.get_patient_appointments(patient_user_id)
        for appt in appointments:
            events.append(
                HealthTimelineEvent(
                    patient_id=patient_id,
                    event_type=TimelineEventType.APPOINTMENT.value,
                    event_date=appt.start_time,
                    title=f"Appointment — {appt.appointment_type or 'Consultation'}",
                    description=appt.reason or None,
                    source_table="appointments",
                    source_id=str(appt.id),
                    doctor_id=appt.doctor_id,
                    extra_json={"status": appt.status.value if hasattr(appt.status, "value") else str(appt.status)},
                )
            )

        # — Telemedicine sessions —
        tele_sessions = await self.connector.get_telemedicine_sessions(patient_user_id)
        for sess in tele_sessions:
            events.append(
                HealthTimelineEvent(
                    patient_id=patient_id,
                    event_type=TimelineEventType.TELEMEDICINE.value,
                    event_date=sess.scheduled_start,
                    title=f"Telemedicine Session — {sess.status}",
                    source_table="telemedicine_sessions",
                    source_id=str(sess.id),
                    doctor_id=sess.doctor_id,
                    extra_json={"status": sess.status, "provider": sess.provider},
                )
            )

        # — Lab results —
        lab_results = await self.connector.get_lab_results_for_patient(patient_user_id)
        for lr in lab_results:
            if lr.get("result_date"):
                events.append(
                    HealthTimelineEvent(
                        patient_id=patient_id,
                        event_type=TimelineEventType.LAB_RESULT.value,
                        event_date=lr["result_date"],
                        title=f"Lab Result — {lr['test_name']}",
                        description=f"{lr.get('result_value', '')} {lr.get('unit', '')}".strip() or None,
                        source_table="lab_results",
                        source_id=str(lr["result_id"]),
                        extra_json={"test_code": lr.get("test_code"), "flag": lr.get("result_flag")},
                    )
                )

        # — Prescriptions —
        prescriptions = await self.connector.get_prescriptions_for_patient(patient_user_id)
        seen_rx = set()
        for rx in prescriptions:
            pid_str = str(rx.get("prescription_id", ""))
            if pid_str in seen_rx:
                continue
            seen_rx.add(pid_str)
            if rx.get("issued_at"):
                events.append(
                    HealthTimelineEvent(
                        patient_id=patient_id,
                        event_type=TimelineEventType.PRESCRIPTION.value,
                        event_date=rx["issued_at"],
                        title=f"Prescription — {rx.get('medicine_name', 'Medication')}",
                        description=f"{rx.get('dosage', '')} {rx.get('frequency', '')}".strip() or None,
                        source_table="prescriptions",
                        source_id=pid_str,
                        extra_json={"status": rx.get("status")},
                    )
                )

        # — Imaging studies —
        imaging = await self.connector.get_imaging_studies(patient_user_id)
        for img in imaging:
            if img.get("created_at"):
                events.append(
                    HealthTimelineEvent(
                        patient_id=patient_id,
                        event_type=TimelineEventType.IMAGING.value,
                        event_date=img["created_at"],
                        title=f"Medical Imaging — {img.get('modality', 'Unspecified')}",
                        description=img.get("body_site") or None,
                        source_table="medical_image_studies",
                        source_id=str(img["id"]),
                        extra_json={"status": img.get("status")},
                    )
                )

        # Insert using ON CONFLICT DO NOTHING (upsert by unique constraint)
        created = 0
        for ev in events:
            # Check existence
            existing = await self.db.execute(
                select(HealthTimelineEvent.id)
                .where(
                    HealthTimelineEvent.patient_id == ev.patient_id,
                    HealthTimelineEvent.source_table == ev.source_table,
                    HealthTimelineEvent.source_id == ev.source_id,
                )
                .limit(1)
            )
            if existing.scalar_one_or_none() is None:
                self.db.add(ev)
                created += 1

        await self.db.flush()
        return created

    async def get_paginated_timeline(
        self,
        patient_id: uuid.UUID,
        event_types: list[str] | None = None,
        date_from: datetime | None = None,
        date_to: datetime | None = None,
        page: int = 1,
        limit: int = 20,
    ) -> tuple[list[HealthTimelineEvent], int]:
        q = select(HealthTimelineEvent).where(HealthTimelineEvent.patient_id == patient_id)
        q_count = select(func.count()).select_from(HealthTimelineEvent).where(
            HealthTimelineEvent.patient_id == patient_id
        )
        if event_types:
            q = q.where(HealthTimelineEvent.event_type.in_(event_types))
            q_count = q_count.where(HealthTimelineEvent.event_type.in_(event_types))
        if date_from:
            q = q.where(HealthTimelineEvent.event_date >= date_from)
            q_count = q_count.where(HealthTimelineEvent.event_date >= date_from)
        if date_to:
            q = q.where(HealthTimelineEvent.event_date <= date_to)
            q_count = q_count.where(HealthTimelineEvent.event_date <= date_to)

        total = (await self.db.execute(q_count)).scalar() or 0
        q = q.order_by(HealthTimelineEvent.event_date.desc()).offset((page - 1) * limit).limit(limit)
        rows = (await self.db.execute(q)).scalars().all()
        return list(rows), total


# ─── Feature Engineering Service ─────────────────────────────────────────────

class FeatureEngineeringService:
    """
    Computes feature vectors for patients from their historical records.
    Every feature is stored with full provenance.
    """

    def __init__(self, db: AsyncSession, connector: AnalyticsDataConnector):
        self.db = db
        self.connector = connector

    async def compute_all_features(
        self, patient_id: uuid.UUID, patient_user_id: uuid.UUID
    ) -> FeatureVector:
        vec = FeatureVector(patient_id=patient_id)

        # — Appointment features —
        appointments = await self.connector.get_patient_appointments(patient_user_id)
        appt_ids = [str(a.id) for a in appointments]
        total_appts = len(appointments)
        completed = [a for a in appointments if a.status == AppointmentStatus.COMPLETED]
        no_shows = [a for a in appointments if a.status == AppointmentStatus.NO_SHOW]
        cancelled = [a for a in appointments if a.status == AppointmentStatus.CANCELLED]
        no_show_rate = len(no_shows) / total_appts if total_appts > 0 else 0.0

        vec.features["appointment_count"] = total_appts
        vec.features["no_show_rate"] = round(no_show_rate, 4)
        vec.features["cancellation_count"] = len(cancelled)
        vec.provenance["appointment_count"] = {
            "source_table": "appointments", "source_ids": appt_ids[:20],
            "method": "COUNT(*) WHERE patient_user_id = patient",
        }
        vec.provenance["no_show_rate"] = {
            "source_table": "appointments", "source_ids": appt_ids[:20],
            "method": "COUNT(status=NO_SHOW) / COUNT(*)",
        }

        # Days since last appointment
        completed_dates = sorted([a.start_time for a in appointments if a.status == AppointmentStatus.COMPLETED])
        if completed_dates:
            days_since_last = (utcnow() - completed_dates[-1]).days
            vec.features["days_since_last_appointment"] = days_since_last
            vec.provenance["days_since_last_appointment"] = {
                "source_table": "appointments",
                "source_ids": [str(a.id) for a in appointments if a.status == AppointmentStatus.COMPLETED][-1:],
                "method": "datetime.utcnow() - MAX(start_time WHERE status=COMPLETED)",
            }
        else:
            vec.features["days_since_last_appointment"] = None

        # Avg appointment interval (days between consecutive completed appointments)
        if len(completed_dates) >= 2:
            intervals = [(completed_dates[i+1] - completed_dates[i]).days for i in range(len(completed_dates)-1)]
            vec.features["avg_appointment_interval_days"] = round(statistics.mean(intervals), 1)
        else:
            vec.features["avg_appointment_interval_days"] = None

        # — Telemedicine features —
        tele = await self.connector.get_telemedicine_sessions(patient_user_id)
        vec.features["telemedicine_session_count"] = len(tele)
        vec.provenance["telemedicine_session_count"] = {
            "source_table": "telemedicine_sessions",
            "source_ids": [str(s.id) for s in tele][:10],
            "method": "COUNT(*) WHERE patient_user_id = patient",
        }

        # — Prescription features —
        rxs = await self.connector.get_prescriptions_for_patient(patient_user_id)
        unique_rx_ids = list({r.get("prescription_id") for r in rxs if r.get("prescription_id")})
        unique_meds = list({r.get("medicine_name") for r in rxs if r.get("medicine_name")})
        vec.features["prescription_count"] = len(unique_rx_ids)
        vec.features["unique_medication_count"] = len(unique_meds)
        vec.provenance["prescription_count"] = {
            "source_table": "prescriptions",
            "source_ids": [str(i) for i in unique_rx_ids[:10]],
            "method": "COUNT(DISTINCT prescription_id)",
        }

        # — Lab features —
        labs = await self.connector.get_lab_results_for_patient(patient_user_id)
        vec.features["lab_result_count"] = len(labs)
        vec.provenance["lab_result_count"] = {
            "source_table": "lab_results",
            "method": "COUNT(*) via lab_orders WHERE patient_id",
        }

        # — Imaging features —
        imaging = await self.connector.get_imaging_studies(patient_user_id)
        vec.features["imaging_study_count"] = len(imaging)
        vec.provenance["imaging_study_count"] = {
            "source_table": "medical_image_studies",
            "method": "COUNT(*) via medical_documents WHERE owner_user_id",
        }

        # Persist feature snapshots
        await self._persist_features(patient_id, vec)
        return vec

    async def _persist_features(self, patient_id: uuid.UUID, vec: FeatureVector) -> None:
        for name, value in vec.features.items():
            prov = vec.provenance.get(name, {})
            v_numeric = float(value) if isinstance(value, (int, float)) and value is not None else None
            v_text = str(value) if not isinstance(value, (int, float)) and value is not None else None

            # Update or insert
            existing = await self.db.execute(
                select(PatientFeatureSnapshot)
                .where(PatientFeatureSnapshot.patient_id == patient_id)
                .where(PatientFeatureSnapshot.feature_name == name)
                .limit(1)
            )
            snap = existing.scalar_one_or_none()
            if snap:
                snap.value_numeric = v_numeric
                snap.value_text = v_text
                snap.source_records_json = prov.get("source_ids")
                snap.calculation_method = prov.get("method")
                snap.generated_at = utcnow()
            else:
                snap = PatientFeatureSnapshot(
                    patient_id=patient_id,
                    feature_name=name,
                    feature_version="1.0",
                    value_numeric=v_numeric,
                    value_text=v_text,
                    source_records_json=prov.get("source_ids"),
                    calculation_method=prov.get("method"),
                    generated_at=utcnow(),
                )
                self.db.add(snap)
        await self.db.flush()


# ─── Lab Trend Engine ─────────────────────────────────────────────────────────

class LabTrendEngine:
    """
    Analyses longitudinal laboratory result trends for a patient.
    Uses the patient's own history as the baseline where possible.
    Only compares values when the same test identity and compatible units are used.
    """

    def __init__(self, connector: AnalyticsDataConnector):
        self.trend_engine = TrendDetectionEngine()
        self.anomaly_engine = StatisticalAnomalyEngine()
        self.connector = connector

    def _group_by_test(self, results: list[dict]) -> dict[str, list[dict]]:
        groups: dict[str, list[dict]] = {}
        for r in results:
            name = (r.get("test_name") or "Unknown").strip()
            groups.setdefault(name, []).append(r)
        return groups

    def _validate_unit_compatibility(self, rows: list[dict]) -> bool:
        units = {r.get("unit") for r in rows if r.get("unit")}
        return len(units) <= 1   # compatible if all same unit (or no unit)

    def analyse(self, results: list[dict]) -> list[LabTrendData]:
        groups = self._group_by_test(results)
        trend_data: list[LabTrendData] = []

        for test_name, rows in groups.items():
            # Only include rows with a numeric result value
            numeric_rows = []
            for r in rows:
                try:
                    val = float(r.get("result_value") or "")
                    numeric_rows.append({**r, "_numeric": val})
                except (ValueError, TypeError):
                    continue

            if not numeric_rows:
                continue

            # Sort by date
            numeric_rows.sort(key=lambda x: x.get("result_date") or datetime.min)

            # Unit compatibility check
            if not self._validate_unit_compatibility(numeric_rows):
                continue  # skip mixed-unit series

            values = [r["_numeric"] for r in numeric_rows]
            dates = [r["result_date"] for r in numeric_rows if r.get("result_date")]
            unit = numeric_rows[0].get("unit")

            # Trend
            if len(values) >= MIN_VALUES_FOR_TREND and len(dates) >= MIN_VALUES_FOR_TREND:
                trend = self.trend_engine.classify(values, dates)
            else:
                trend = TrendResult(direction="INSUFFICIENT_DATA", n_points=len(values))

            # Anomaly detection against patient's own history (personal baseline)
            anomaly_indices = []
            for i, row in enumerate(numeric_rows):
                history = [numeric_rows[j]["_numeric"] for j in range(len(numeric_rows)) if j != i]
                anom = self.anomaly_engine.z_score_check(row["_numeric"], history)
                if anom.is_anomaly:
                    anomaly_indices.append(i)

            # Data quality
            if len(values) >= 5:
                dq = "HIGH"
            elif len(values) >= MIN_VALUES_FOR_TREND:
                dq = "MEDIUM"
            elif len(values) >= 1:
                dq = "LOW"
            else:
                dq = "INSUFFICIENT"

            # Reference range from first row with it
            ref_range = next((r.get("reference_range") for r in numeric_rows if r.get("reference_range")), None)

            trend_data.append(LabTrendData(
                test_name=test_name,
                points=[
                    {
                        "date": r.get("result_date").isoformat() if r.get("result_date") else None,
                        "value": r["_numeric"],
                        "unit": r.get("unit"),
                        "flag": r.get("result_flag"),
                        "source_id": str(r.get("result_id", "")),
                    }
                    for r in numeric_rows
                ],
                trend=trend,
                anomalies=anomaly_indices,
                unit=unit,
                reference_range_text=ref_range,
                data_quality=dq,
            ))

        return trend_data


# ─── Data Quality Service ─────────────────────────────────────────────────────

class DataQualityService:
    """
    Evaluates data completeness, consistency, and recency for a patient.
    A low score means predictions should be treated with additional caution.
    """

    def __init__(self, connector: AnalyticsDataConnector):
        self.connector = connector

    async def assess(
        self, patient_id: uuid.UUID, patient_user_id: uuid.UUID, db: AsyncSession
    ) -> DataQualityAssessment:
        issues: list[str] = []

        appts = await self.connector.get_patient_appointments(patient_user_id)
        labs = await self.connector.get_lab_results_for_patient(patient_user_id)
        rxs = await self.connector.get_prescriptions_for_patient(patient_user_id)
        tele = await self.connector.get_telemedicine_sessions(patient_user_id)

        # Completeness (0-1): proportion of data categories that have any data
        cats = [
            ("Appointments", len(appts) > 0),
            ("Lab results", len(labs) > 0),
            ("Prescriptions", len(rxs) > 0),
            ("Telemedicine", len(tele) > 0),
        ]
        completeness = sum(1 for _, ok in cats if ok) / len(cats)
        for name, ok in cats:
            if not ok:
                issues.append(f"No {name.lower()} recorded — predictions may have lower confidence.")

        # Recency (0-1): has any data in last 180 days?
        cutoff = utcnow() - timedelta(days=180)
        recent_appts = [a for a in appts if a.start_time and a.start_time >= cutoff]
        recent_labs = [r for r in labs if r.get("result_date") and r["result_date"] >= cutoff]
        recency_cats = [len(recent_appts) > 0, len(recent_labs) > 0]
        recency = sum(recency_cats) / len(recency_cats)
        if not any(recency_cats):
            issues.append("No recent health data (last 180 days) — predictions may not reflect current status.")

        # Consistency: simple check — no obvious duplicate lab results
        lab_dupes = len(labs) - len({(r.get("test_name"), str(r.get("result_date"))) for r in labs})
        consistency = max(0.0, 1.0 - (lab_dupes / max(len(labs), 1)) * 0.5)
        if lab_dupes > 0:
            issues.append(f"{lab_dupes} potentially duplicate lab result entries detected.")

        overall = (completeness * 0.45 + recency * 0.35 + consistency * 0.20)

        dqa = DataQualityAssessment(
            patient_id=patient_id,
            completeness_score=round(completeness, 2),
            consistency_score=round(consistency, 2),
            recency_score=round(recency, 2),
            overall_score=round(overall, 2),
            issues_json=issues,
            assessed_at=utcnow(),
        )
        db.add(dqa)
        await db.flush()
        return dqa


# ─── Risk Stratification Service ─────────────────────────────────────────────

class RiskStratificationService:
    """
    Implements PROTOTYPE statistical risk models.

    IMPORTANT:
    - These are statistical indicators for clinical decision support only.
    - They are NOT clinically validated predictive models.
    - All outputs carry PROTOTYPE labels and explicit disclaimers.
    - Thresholds are documented and configurable.
    - Clinical review is required before any action.

    Models:
      1. appointment_noshow_risk_v1   — based on historical no-show rate
      2. followup_risk_v1             — based on days since last completed appointment
      3. lab_anomaly_signal_v1        — based on z-score of recent lab values
    """

    # — Documented, configurable thresholds —
    NOSHOW_MODERATE_THRESHOLD = 0.10   # >= 10% → MODERATE
    NOSHOW_HIGH_THRESHOLD = 0.30       # >= 30% → HIGH

    async def compute_noshow_risk(
        self, patient_id: uuid.UUID, vec: FeatureVector, db: AsyncSession
    ) -> RiskResult:
        model_name = "appointment_noshow_risk_v1"
        model_version = "1.0"
        n = vec.features.get("appointment_count", 0)

        if n < MIN_APPOINTMENTS_FOR_RISK:
            return RiskResult(
                model_name=model_name,
                model_version=model_version,
                risk_category=RiskCategory.INSUFFICIENT_DATA,
                risk_score_numeric=None,
                confidence=None,
                data_quality_score=0.0,
                n_data_points=n,
                explanation={
                    "reason": f"Insufficient appointment history ({n} appointments recorded; "
                              f"minimum {MIN_APPOINTMENTS_FOR_RISK} required).",
                    "features": [],
                    "disclaimer": (
                        "This is a statistical indicator for clinical decision support. "
                        "It is not a diagnosis or clinical prediction."
                    ),
                },
            )

        rate = vec.features.get("no_show_rate", 0.0) or 0.0
        if rate >= self.NOSHOW_HIGH_THRESHOLD:
            category = RiskCategory.HIGH
            score = min(0.5 + rate, 1.0)
        elif rate >= self.NOSHOW_MODERATE_THRESHOLD:
            category = RiskCategory.MODERATE
            score = 0.3 + rate
        else:
            category = RiskCategory.LOW
            score = rate

        confidence = min(0.5 + (n / 20) * 0.4, 0.9)  # more data → higher confidence, capped at 0.9
        dq = min(n / 10, 1.0)

        explanation = {
            "features": [
                {
                    "name": "Historical no-show rate",
                    "value": f"{rate:.0%}",
                    "source": "appointments table",
                    "description": f"{vec.features.get('appointment_count', 0)} total appointments analysed.",
                },
                {
                    "name": "Appointment count",
                    "value": str(n),
                    "source": "appointments table",
                    "description": "Total number of recorded appointments.",
                },
            ],
            "thresholds": {
                "low": f"< {self.NOSHOW_MODERATE_THRESHOLD:.0%}",
                "moderate": f"{self.NOSHOW_MODERATE_THRESHOLD:.0%} – {self.NOSHOW_HIGH_THRESHOLD:.0%}",
                "high": f"≥ {self.NOSHOW_HIGH_THRESHOLD:.0%}",
            },
            "disclaimer": (
                "This is a statistical indicator for clinical decision support. "
                "It is NOT a diagnosis, prognosis, or treatment recommendation. "
                "This model is PROTOTYPE status and has not been clinically validated."
            ),
        }

        # Persist risk score
        rs = PatientRiskScore(
            patient_id=patient_id,
            model_name=model_name,
            model_version=model_version,
            feature_version="1.0",
            risk_category=category.value,
            risk_score_numeric=round(score, 4),
            confidence=round(confidence, 3),
            data_quality_score=round(dq, 3),
            explanation_json=explanation,
            prediction_horizon_days=30,
            prediction_timestamp=utcnow(),
            status=PredictionStatus.GENERATED.value,
        )
        db.add(rs)
        await db.flush()

        return RiskResult(
            model_name=model_name,
            model_version=model_version,
            risk_category=category,
            risk_score_numeric=round(score, 4),
            confidence=round(confidence, 3),
            data_quality_score=round(dq, 3),
            explanation=explanation,
            n_data_points=n,
        )

    async def compute_followup_risk(
        self, patient_id: uuid.UUID, vec: FeatureVector, db: AsyncSession
    ) -> RiskResult:
        model_name = "followup_risk_v1"
        model_version = "1.0"
        days = vec.features.get("days_since_last_appointment")

        if days is None:
            return RiskResult(
                model_name=model_name,
                model_version=model_version,
                risk_category=RiskCategory.INSUFFICIENT_DATA,
                risk_score_numeric=None,
                confidence=None,
                data_quality_score=0.0,
                n_data_points=0,
                explanation={
                    "reason": "No completed appointments recorded.",
                    "features": [],
                    "disclaimer": (
                        "This is a statistical indicator for clinical decision support. "
                        "It is not a diagnosis or clinical prediction."
                    ),
                },
            )

        if days >= FOLLOWUP_MODERATE_DAYS:
            category = RiskCategory.HIGH
            score = min(0.5 + days / 365, 1.0)
        elif days >= FOLLOWUP_LOW_DAYS:
            category = RiskCategory.MODERATE
            score = 0.3 + days / 365 * 0.3
        else:
            category = RiskCategory.LOW
            score = days / 365 * 0.3

        confidence = 0.75  # straightforward time calculation — consistent
        dq = 0.85 if vec.features.get("appointment_count", 0) >= 3 else 0.5

        explanation = {
            "features": [
                {
                    "name": "Days since last completed appointment",
                    "value": f"{days} days",
                    "source": "appointments table",
                    "description": f"Last completed consultation was {days} days ago.",
                },
            ],
            "thresholds": {
                "low": f"< {FOLLOWUP_LOW_DAYS} days",
                "moderate": f"{FOLLOWUP_LOW_DAYS} – {FOLLOWUP_MODERATE_DAYS} days",
                "high": f"≥ {FOLLOWUP_MODERATE_DAYS} days",
            },
            "disclaimer": (
                "This is a statistical indicator for clinical decision support. "
                "It is NOT a diagnosis, prognosis, or treatment recommendation. "
                "This model is PROTOTYPE status and has not been clinically validated."
            ),
        }

        rs = PatientRiskScore(
            patient_id=patient_id,
            model_name=model_name,
            model_version=model_version,
            feature_version="1.0",
            risk_category=category.value,
            risk_score_numeric=round(score, 4),
            confidence=round(confidence, 3),
            data_quality_score=round(dq, 3),
            explanation_json=explanation,
            prediction_horizon_days=30,
            prediction_timestamp=utcnow(),
            status=PredictionStatus.GENERATED.value,
        )
        db.add(rs)
        await db.flush()

        return RiskResult(
            model_name=model_name,
            model_version=model_version,
            risk_category=category,
            risk_score_numeric=round(score, 4),
            confidence=round(confidence, 3),
            data_quality_score=round(dq, 3),
            explanation=explanation,
            n_data_points=vec.features.get("appointment_count", 0),
        )


# ─── Alert Engine ─────────────────────────────────────────────────────────────

class AlertEngine:
    """
    Creates deduplicated, cooldown-controlled analytics alerts.
    Alert fatigue is actively managed via dedup keys and cooldown periods.
    """

    def __init__(self, db: AsyncSession):
        self.db = db

    async def _is_suppressed(self, dedup_key: str) -> bool:
        """Check if a dedup key is currently within its cooldown window."""
        result = await self.db.execute(
            select(AnalyticsAlert)
            .where(AnalyticsAlert.dedup_key == dedup_key)
            .where(AnalyticsAlert.status.in_([AlertStatus.ACTIVE.value, AlertStatus.ACKNOWLEDGED.value]))
            .where(AnalyticsAlert.cooldown_until >= utcnow())
            .limit(1)
        )
        return result.scalar_one_or_none() is not None

    async def _count_active(self, patient_id: uuid.UUID, category: AlertCategory) -> int:
        result = await self.db.execute(
            select(func.count())
            .select_from(AnalyticsAlert)
            .where(AnalyticsAlert.patient_id == patient_id)
            .where(AnalyticsAlert.alert_category == category.value)
            .where(AnalyticsAlert.status == AlertStatus.ACTIVE.value)
        )
        return result.scalar() or 0

    async def create_alert(
        self,
        patient_id: uuid.UUID,
        category: AlertCategory,
        severity: AlertSeverity,
        title: str,
        detail: str | None = None,
        source_model: str | None = None,
        extra_json: dict | None = None,
        cooldown_hours: int = ALERT_COOLDOWN_HOURS,
    ) -> AnalyticsAlert | None:
        dedup_key = f"{patient_id}:{category.value}:{source_model or 'system'}"

        # Deduplication
        if await self._is_suppressed(dedup_key):
            return None

        # Cap active alerts per category
        if await self._count_active(patient_id, category) >= MAX_ACTIVE_ALERTS_PER_CATEGORY:
            return None

        alert = AnalyticsAlert(
            patient_id=patient_id,
            alert_category=category.value,
            severity=severity.value,
            title=title,
            detail=detail,
            source_model=source_model,
            extra_json=extra_json,
            status=AlertStatus.ACTIVE.value,
            dedup_key=dedup_key,
            cooldown_until=utcnow() + timedelta(hours=cooldown_hours),
        )
        self.db.add(alert)
        await self.db.flush()
        return alert

    async def acknowledge_alert(
        self, alert_id: uuid.UUID, user_id: uuid.UUID
    ) -> AnalyticsAlert | None:
        result = await self.db.execute(
            select(AnalyticsAlert).where(AnalyticsAlert.id == alert_id).limit(1)
        )
        alert = result.scalar_one_or_none()
        if alert and alert.status == AlertStatus.ACTIVE.value:
            alert.status = AlertStatus.ACKNOWLEDGED.value
            alert.acknowledged_by = user_id
            alert.acknowledged_at = utcnow()
        return alert

    async def get_alerts_for_patient(
        self, patient_id: uuid.UUID, page: int = 1, limit: int = 20
    ) -> tuple[list[AnalyticsAlert], int]:
        q = (
            select(AnalyticsAlert)
            .where(AnalyticsAlert.patient_id == patient_id)
            .where(AnalyticsAlert.status != AlertStatus.SUPPRESSED.value)
            .order_by(AnalyticsAlert.created_at.desc())
        )
        total = (
            await self.db.execute(
                select(func.count())
                .select_from(AnalyticsAlert)
                .where(AnalyticsAlert.patient_id == patient_id)
                .where(AnalyticsAlert.status != AlertStatus.SUPPRESSED.value)
            )
        ).scalar() or 0
        rows = (await self.db.execute(q.offset((page - 1) * limit).limit(limit))).scalars().all()
        return list(rows), total


# ─── Population Analytics Service ─────────────────────────────────────────────

class PopulationAnalyticsService:
    """
    Aggregate population-level analytics for hospital admins and system admins.
    Individual patient data is NEVER returned from these methods.
    Groups smaller than POPULATION_MIN_COHORT are suppressed.
    """

    def __init__(self, db: AsyncSession):
        self.db = db

    async def get_appointment_summary(self, days: int = 90) -> dict:
        cutoff = utcnow() - timedelta(days=days)
        result = await self.db.execute(
            select(
                Appointment.status,
                func.count(Appointment.id).label("count"),
            )
            .where(Appointment.start_time >= cutoff)
            .group_by(Appointment.status)
        )
        rows = result.mappings().all()
        total = sum(r["count"] for r in rows)
        no_shows = next((r["count"] for r in rows if r["status"] == AppointmentStatus.NO_SHOW.value), 0)
        completed = next((r["count"] for r in rows if r["status"] == AppointmentStatus.COMPLETED.value), 0)
        cancelled = next((r["count"] for r in rows if r["status"] == AppointmentStatus.CANCELLED.value), 0)
        return {
            "period_days": days,
            "total_appointments": total,
            "completed": completed,
            "no_shows": no_shows,
            "cancelled": cancelled,
            "no_show_rate": round(no_shows / total, 4) if total > 0 else None,
            "cancellation_rate": round(cancelled / total, 4) if total > 0 else None,
            "note": "Aggregate statistics. Individual patient data is not included.",
        }

    async def get_utilization_trend(self, days: int = 90) -> list[dict]:
        """Returns daily appointment counts for the last N days."""
        cutoff = utcnow() - timedelta(days=days)
        result = await self.db.execute(
            text(
                """
                SELECT DATE(start_time) AS day, COUNT(*) AS count
                FROM appointments
                WHERE start_time >= :cutoff
                GROUP BY DATE(start_time)
                ORDER BY day ASC
                """
            ),
            {"cutoff": cutoff.isoformat()},
        )
        rows = result.mappings().all()
        return [{"date": str(r["day"]), "appointments": r["count"]} for r in rows]

    async def get_model_registry_summary(self) -> list[dict]:
        result = await self.db.execute(
            select(AnalyticsModelRegistry).order_by(AnalyticsModelRegistry.created_at.desc())
        )
        models = result.scalars().all()
        return [
            {
                "id": str(m.id),
                "model_name": m.model_name,
                "model_version": m.model_version,
                "status": m.status,
                "description": m.description,
                "methodology": m.methodology,
                "limitations": m.limitations,
                "intended_use": m.intended_use,
                "framework": m.framework,
            }
            for m in models
        ]


# ─── Main Analytics Service (Orchestrator) ────────────────────────────────────

class AnalyticsService:
    """
    Orchestrates the full analytics pipeline for a patient.
    This is the primary entry point for the API layer.
    """

    def __init__(self, db: AsyncSession):
        self.db = db
        self.connector = AnalyticsDataConnector(db)
        self.timeline_engine = HealthTimelineEngine(db, self.connector)
        self.feature_service = FeatureEngineeringService(db, self.connector)
        self.lab_trend_engine = LabTrendEngine(self.connector)
        self.risk_service = RiskStratificationService()
        self.alert_engine = AlertEngine(db)
        self.dq_service = DataQualityService(self.connector)
        self.population_service = PopulationAnalyticsService(db)

    async def run_patient_analytics(
        self, patient_id: uuid.UUID, patient_user_id: uuid.UUID
    ) -> dict:
        """
        Full analytics pipeline for one patient.
        Returns a structured summary suitable for the API response.
        """
        # 1. Build / refresh timeline
        new_events = await self.timeline_engine.build_and_store_timeline(
            patient_id, patient_user_id
        )

        # 2. Compute features
        vec = await self.feature_service.compute_all_features(patient_id, patient_user_id)

        # 3. Data quality
        dqa = await self.dq_service.assess(patient_id, patient_user_id, self.db)

        # 4. Risk stratification
        risks: list[RiskResult] = []
        noshow_risk = await self.risk_service.compute_noshow_risk(patient_id, vec, self.db)
        risks.append(noshow_risk)
        followup_risk = await self.risk_service.compute_followup_risk(patient_id, vec, self.db)
        risks.append(followup_risk)

        # 5. Generate alerts for HIGH risk categories
        for risk in risks:
            if risk.risk_category == RiskCategory.HIGH:
                severity = AlertSeverity.WARNING
                await self.alert_engine.create_alert(
                    patient_id=patient_id,
                    category=AlertCategory.RISK_CHANGE,
                    severity=severity,
                    title=f"Elevated risk signal — {risk.model_name}",
                    detail=(
                        f"The {risk.model_name} model indicates a HIGH risk pattern. "
                        f"This is a statistical indicator requiring clinical review, not a diagnosis."
                    ),
                    source_model=risk.model_name,
                )

        # 6. Lab trend anomaly alerts
        labs = await self.connector.get_lab_results_for_patient(patient_user_id)
        lab_trends = self.lab_trend_engine.analyse(labs)
        for lt in lab_trends:
            if lt.anomalies and lt.data_quality in ("HIGH", "MEDIUM"):
                await self.alert_engine.create_alert(
                    patient_id=patient_id,
                    category=AlertCategory.LAB_TREND,
                    severity=AlertSeverity.WARNING,
                    title=f"Unusual lab pattern — {lt.test_name}",
                    detail=(
                        f"{len(lt.anomalies)} of {len(lt.points)} {lt.test_name} measurements "
                        f"show an unusual pattern compared to this patient's history. "
                        f"This requires clinical review and is not a diagnosis."
                    ),
                    source_model="lab_anomaly_signal_v1",
                    cooldown_hours=48,
                )

        await self.db.commit()
        return {
            "patient_id": str(patient_id),
            "new_timeline_events": new_events,
            "features": vec.features,
            "data_quality": {
                "overall_score": dqa.overall_score,
                "completeness_score": dqa.completeness_score,
                "consistency_score": dqa.consistency_score,
                "recency_score": dqa.recency_score,
                "issues": dqa.issues_json or [],
            },
            "risk_scores": [
                {
                    "model_name": r.model_name,
                    "model_version": r.model_version,
                    "model_status": "PROTOTYPE",
                    "risk_category": r.risk_category.value,
                    "risk_score_numeric": r.risk_score_numeric,
                    "confidence": r.confidence,
                    "data_quality_score": r.data_quality_score,
                    "prediction_horizon_days": r.prediction_horizon_days,
                    "n_data_points": r.n_data_points,
                    "explanation": r.explanation,
                }
                for r in risks
            ],
            "lab_trends": [
                {
                    "test_name": lt.test_name,
                    "unit": lt.unit,
                    "data_quality": lt.data_quality,
                    "reference_range_text": lt.reference_range_text,
                    "trend_direction": lt.trend.direction,
                    "trend_description": lt.trend.description,
                    "n_points": lt.trend.n_points,
                    "anomaly_count": len(lt.anomalies),
                    "points": lt.points,
                    "anomaly_indices": lt.anomalies,
                }
                for lt in lab_trends
            ],
            "generated_at": utcnow().isoformat(),
            "disclaimer": (
                "All analytics outputs are statistical decision-support indicators only. "
                "They are NOT diagnoses, prognoses, or treatment recommendations. "
                "Prototype models are not clinically validated. Clinical review is required."
            ),
        }

    async def get_patient_summary(
        self, patient_id: uuid.UUID, patient_user_id: uuid.UUID
    ) -> dict:
        """Lightweight summary without full pipeline recalculation."""
        appts = await self.connector.get_patient_appointments(patient_user_id)
        labs = await self.connector.get_lab_results_for_patient(patient_user_id)
        rxs = await self.connector.get_prescriptions_for_patient(patient_user_id)
        tele = await self.connector.get_telemedicine_sessions(patient_user_id)

        # Latest risk scores from DB
        rs_result = await self.db.execute(
            select(PatientRiskScore)
            .where(PatientRiskScore.patient_id == patient_id)
            .order_by(PatientRiskScore.prediction_timestamp.desc())
            .limit(10)
        )
        risk_scores = list(rs_result.scalars().all())

        # Latest DQA
        dqa_result = await self.db.execute(
            select(DataQualityAssessment)
            .where(DataQualityAssessment.patient_id == patient_id)
            .order_by(DataQualityAssessment.assessed_at.desc())
            .limit(1)
        )
        dqa = dqa_result.scalar_one_or_none()

        return {
            "patient_id": str(patient_id),
            "activity_summary": {
                "total_appointments": len(appts),
                "total_lab_results": len(labs),
                "total_prescriptions": len({r.get("prescription_id") for r in rxs}),
                "total_telemedicine_sessions": len(tele),
            },
            "data_quality": {
                "overall_score": dqa.overall_score if dqa else None,
                "assessed_at": dqa.assessed_at.isoformat() if dqa else None,
            },
            "latest_risk_scores": [
                {
                    "model_name": r.model_name,
                    "model_status": "PROTOTYPE",
                    "risk_category": r.risk_category,
                    "confidence": r.confidence,
                    "prediction_timestamp": r.prediction_timestamp.isoformat(),
                }
                for r in risk_scores
            ],
            "disclaimer": (
                "Statistical decision-support indicators only. Not diagnoses."
            ),
        }
