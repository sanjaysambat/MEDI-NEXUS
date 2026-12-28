"""
MediNexus AI — Step 17
Analytics API Router

Authorization rules (enforced server-side — patient_id is NEVER trusted from client):
  PATIENT     → own data only (patient_profiles.user_id == current_user.id)
  DOCTOR      → their patients' analytics
  HOSPITAL_ADMIN → aggregate/population data only (no individual patient records)
  SYSTEM_ADMIN   → full access

IMPORTANT: All endpoints include mandatory disclaimers in responses.
Predictive outputs are decision support only — NOT diagnoses.
"""
import uuid
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.dependencies import CurrentUser, require_roles
from app.core.exceptions import Forbidden, NotFound
from app.models.analytics import AnalyticsAlert, AlertStatus, PatientRiskScore
from app.models.profiles import PatientProfile
from app.models.user import Role, User
from app.services.analytics import AnalyticsService, PopulationAnalyticsService
from app.services.audit import AuditService
from app.services.clinical import BaseClinicalService
from sqlalchemy import select, func

router = APIRouter(prefix="/analytics", tags=["analytics"])

DB = Annotated[AsyncSession, Depends(get_db)]


# ─── Helper: resolve and authorise patient access ────────────────────────────

async def _resolve_patient(
    patient_id: uuid.UUID, current_user: User, db: AsyncSession
) -> tuple[PatientProfile, uuid.UUID]:
    """
    Resolves patient_id to a PatientProfile and returns (profile, user_id).
    Enforces that PATIENT role can only access their own data.
    DOCTOR / SYSTEM_ADMIN can access any patient.
    """
    result = await db.execute(
        select(PatientProfile).where(PatientProfile.id == patient_id).limit(1)
    )
    profile = result.scalar_one_or_none()
    if not profile:
        raise NotFound("Patient")

    if current_user.role == Role.PATIENT:
        if profile.user_id != current_user.id:
            raise Forbidden("You may only access your own analytics.")

    elif current_user.role == Role.DOCTOR:
        clinical_svc = BaseClinicalService(db)
        doctor_profile = await clinical_svc.get_doctor_profile(current_user.id)
        allowed, reason = await clinical_svc.check_doctor_patient_access(
            doctor_profile.id, profile.id
        )
        if not allowed:
            raise Forbidden("Access denied. The patient's consent is missing, expired, or revoked.")
        if reason == "CONSENT_GRANTED":
            await AuditService(db).log(
                user_id=current_user.id,
                action="CONSENT_ACCESSED",
                entity_type="patient_analytics",
                entity_id=str(profile.id),
                metadata={"patient_id": str(profile.id)},
            )

    elif current_user.role == Role.SYSTEM_ADMIN:
        pass

    else:
        raise Forbidden("Insufficient permissions for analytics.")

    return profile, profile.user_id


async def _resolve_own_patient(
    current_user: User, db: AsyncSession
) -> tuple[PatientProfile, uuid.UUID]:
    """Resolves patient profile for the currently authenticated patient."""
    result = await db.execute(
        select(PatientProfile).where(PatientProfile.user_id == current_user.id).limit(1)
    )
    profile = result.scalar_one_or_none()
    if not profile:
        raise NotFound("Patient profile not found. Please complete your profile setup.")
    return profile, current_user.id


# ─── Patient Analytics Endpoints ─────────────────────────────────────────────

@router.get("/patient/me/run")
async def run_my_analytics(current_user: CurrentUser, db: DB):
    """
    Trigger the full analytics pipeline for the authenticated patient.
    Refreshes timeline, features, risk scores, and alerts.
    Returns the full analytics snapshot.

    Decision Support Only — Not a Diagnosis.
    """
    if current_user.role != Role.PATIENT:
        raise Forbidden("Only patients can use this endpoint. Doctors use /patient/{id}/run.")
    profile, user_id = await _resolve_own_patient(current_user, db)
    service = AnalyticsService(db)
    result = await service.run_patient_analytics(profile.id, user_id)
    return {"success": True, "data": result}


@router.get("/patient/{patient_id}/run")
async def run_patient_analytics(
    patient_id: uuid.UUID, current_user: CurrentUser, db: DB
):
    """
    Trigger the full analytics pipeline for a specific patient.
    Doctors and admins use this endpoint.
    """
    profile, user_id = await _resolve_patient(patient_id, current_user, db)
    service = AnalyticsService(db)
    result = await service.run_patient_analytics(profile.id, user_id)
    return {"success": True, "data": result}


@router.get("/patient/me/summary")
async def get_my_summary(current_user: CurrentUser, db: DB):
    """Lightweight analytics summary for the authenticated patient."""
    if current_user.role != Role.PATIENT:
        raise Forbidden("Only patients can use this endpoint.")
    profile, user_id = await _resolve_own_patient(current_user, db)
    service = AnalyticsService(db)
    result = await service.get_patient_summary(profile.id, user_id)
    return {"success": True, "data": result}


@router.get("/patient/{patient_id}/summary")
async def get_patient_summary(
    patient_id: uuid.UUID, current_user: CurrentUser, db: DB
):
    """Lightweight analytics summary for a specific patient."""
    profile, user_id = await _resolve_patient(patient_id, current_user, db)
    service = AnalyticsService(db)
    result = await service.get_patient_summary(profile.id, user_id)
    return {"success": True, "data": result}


@router.get("/patient/{patient_id}/timeline")
async def get_patient_timeline(
    patient_id: uuid.UUID,
    current_user: CurrentUser,
    db: DB,
    event_types: list[str] | None = Query(default=None),
    date_from: datetime | None = None,
    date_to: datetime | None = None,
    page: int = Query(default=1, ge=1),
    limit: int = Query(default=20, ge=1, le=100),
):
    """
    Paginated chronological health timeline for a patient.
    Filter by event_type, date_from, date_to.
    """
    profile, _ = await _resolve_patient(patient_id, current_user, db)
    effective_event_types = event_types
    if current_user.role == Role.DOCTOR:
        clinical_svc = BaseClinicalService(db)
        doctor_profile = await clinical_svc.get_doctor_profile(current_user.id)
        if not await clinical_svc.verify_doctor_patient_relationship(doctor_profile.id, profile.id):
            scopes = await clinical_svc.get_active_consent_scopes(doctor_profile.id, profile.id)
            if "ALL" not in scopes:
                permitted_events: set[str] = set()
                for sc in scopes:
                    if sc in ("LAB_REPORT", "LAB"):
                        permitted_events.add("LAB_RESULT")
                    elif sc in ("PRESCRIPTION", "MEDICATION"):
                        permitted_events.add("PRESCRIPTION")
                    elif sc in ("MEDICAL_RECORD", "CLINICAL", "DIAGNOSIS"):
                        permitted_events.update(("APPOINTMENT", "TELEMEDICINE", "IMAGING"))
                if event_types:
                    effective_event_types = [et for et in event_types if et in permitted_events]
                else:
                    effective_event_types = sorted(permitted_events)
                if not effective_event_types:
                    raise Forbidden("Active consent scope does not permit these timeline events.")

    service = AnalyticsService(db)
    events, total = await service.timeline_engine.get_paginated_timeline(
        profile.id,
        event_types=effective_event_types,
        date_from=date_from,
        date_to=date_to,
        page=page,
        limit=limit,
    )
    return {
        "success": True,
        "data": {
            "events": [
                {
                    "id": str(e.id),
                    "event_type": e.event_type,
                    "event_date": e.event_date.isoformat(),
                    "title": e.title,
                    "description": e.description,
                    "source_table": e.source_table,
                    "source_id": e.source_id,
                    "extra": e.extra_json,
                }
                for e in events
            ],
            "total": total,
            "page": page,
            "limit": limit,
        },
    }


@router.get("/patient/{patient_id}/lab-trends")
async def get_patient_lab_trends(
    patient_id: uuid.UUID, current_user: CurrentUser, db: DB
):
    """
    Longitudinal lab trend analysis for a patient.
    Includes trend direction, anomaly flags, and reference ranges.
    Results are statistical observations — not diagnoses.
    """
    profile, user_id = await _resolve_patient(patient_id, current_user, db)
    service = AnalyticsService(db)
    labs = await service.connector.get_lab_results_for_patient(user_id)
    lab_trends = service.lab_trend_engine.analyse(labs)
    return {
        "success": True,
        "data": {
            "lab_trends": [
                {
                    "test_name": lt.test_name,
                    "unit": lt.unit,
                    "data_quality": lt.data_quality,
                    "reference_range_text": lt.reference_range_text,
                    "trend_direction": lt.trend.direction,
                    "trend_slope": lt.trend.slope,
                    "trend_description": lt.trend.description,
                    "n_points": lt.trend.n_points,
                    "anomaly_count": len(lt.anomalies),
                    "anomaly_indices": lt.anomalies,
                    "points": lt.points,
                }
                for lt in lab_trends
            ],
            "disclaimer": (
                "Lab trend analysis is a statistical observation of recorded values. "
                "Unusual patterns require clinical review and are not diagnoses."
            ),
        },
    }


@router.get("/patient/{patient_id}/risk")
async def get_patient_risk(
    patient_id: uuid.UUID, current_user: CurrentUser, db: DB
):
    """
    Latest risk stratification scores for a patient.
    All scores are PROTOTYPE statistical indicators — not clinical diagnoses.
    """
    profile, _ = await _resolve_patient(patient_id, current_user, db)

    result = await db.execute(
        select(PatientRiskScore)
        .where(PatientRiskScore.patient_id == profile.id)
        .order_by(PatientRiskScore.prediction_timestamp.desc())
        .limit(20)
    )
    scores = list(result.scalars().all())

    # De-duplicate by model_name (keep most recent per model)
    seen: set[str] = set()
    deduped = []
    for s in scores:
        if s.model_name not in seen:
            seen.add(s.model_name)
            deduped.append(s)

    return {
        "success": True,
        "data": {
            "risk_scores": [
                {
                    "id": str(s.id),
                    "model_name": s.model_name,
                    "model_version": s.model_version,
                    "model_status": "PROTOTYPE",
                    "risk_category": s.risk_category,
                    "risk_score_numeric": s.risk_score_numeric,
                    "confidence": s.confidence,
                    "data_quality_score": s.data_quality_score,
                    "prediction_horizon_days": s.prediction_horizon_days,
                    "prediction_timestamp": s.prediction_timestamp.isoformat(),
                    "status": s.status,
                    "explanation": s.explanation_json,
                }
                for s in deduped
            ],
            "mandatory_disclaimer": (
                "These are PROTOTYPE statistical indicators for clinical decision support only. "
                "They are NOT diagnoses, prognoses, or treatment recommendations. "
                "These models have NOT been clinically validated. "
                "Clinical review is required before any action is taken."
            ),
        },
    }


@router.get("/patient/{patient_id}/alerts")
async def get_patient_alerts(
    patient_id: uuid.UUID,
    current_user: CurrentUser,
    db: DB,
    page: int = Query(default=1, ge=1),
    limit: int = Query(default=20, ge=1, le=100),
):
    """Paginated analytics alerts for a patient."""
    profile, _ = await _resolve_patient(patient_id, current_user, db)
    service = AnalyticsService(db)
    alerts, total = await service.alert_engine.get_alerts_for_patient(profile.id, page, limit)
    return {
        "success": True,
        "data": {
            "alerts": [
                {
                    "id": str(a.id),
                    "category": a.alert_category,
                    "severity": a.severity,
                    "title": a.title,
                    "detail": a.detail,
                    "status": a.status,
                    "source_model": a.source_model,
                    "created_at": a.created_at.isoformat(),
                    "acknowledged_at": a.acknowledged_at.isoformat() if a.acknowledged_at else None,
                }
                for a in alerts
            ],
            "total": total,
            "page": page,
            "limit": limit,
        },
    }


@router.post("/patient/{patient_id}/alerts/{alert_id}/acknowledge")
async def acknowledge_alert(
    patient_id: uuid.UUID,
    alert_id: uuid.UUID,
    current_user: CurrentUser,
    db: DB,
):
    """Acknowledge an analytics alert (marks it as reviewed)."""
    profile, _ = await _resolve_patient(patient_id, current_user, db)
    service = AnalyticsService(db)
    alert = await service.alert_engine.acknowledge_alert(alert_id, current_user.id)
    if not alert:
        raise NotFound("Alert")
    if alert.patient_id != profile.id:
        raise Forbidden()
    await db.commit()
    return {"success": True, "data": {"alert_id": str(alert_id), "status": alert.status}}


@router.get("/patient/{patient_id}/data-quality")
async def get_patient_data_quality(
    patient_id: uuid.UUID, current_user: CurrentUser, db: DB
):
    """Latest data quality assessment for a patient."""
    profile, user_id = await _resolve_patient(patient_id, current_user, db)
    service = AnalyticsService(db)
    dqa = await service.dq_service.assess(profile.id, user_id, db)
    await db.commit()
    return {
        "success": True,
        "data": {
            "overall_score": dqa.overall_score,
            "completeness_score": dqa.completeness_score,
            "consistency_score": dqa.consistency_score,
            "recency_score": dqa.recency_score,
            "issues": dqa.issues_json or [],
            "assessed_at": dqa.assessed_at.isoformat(),
        },
    }


# ─── Doctor Analytics Endpoints ──────────────────────────────────────────────

@router.get("/doctor/overview")
async def get_doctor_overview(
    current_user: Annotated[User, Depends(require_roles(Role.DOCTOR, Role.SYSTEM_ADMIN))],
    db: DB,
):
    """
    Clinical intelligence overview for a doctor.
    Shows aggregate of their patients' risk status and alert counts.
    """
    from app.models.profiles import DoctorProfile
    from app.models.appointment import Appointment

    # Get doctor profile
    dr_result = await db.execute(
        select(DoctorProfile).where(DoctorProfile.user_id == current_user.id).limit(1)
    )
    doctor = dr_result.scalar_one_or_none()
    if not doctor:
        raise NotFound("Doctor profile")

    # Distinct patients this doctor has appointments with
    patient_q = await db.execute(
        select(Appointment.patient_user_id).where(
            Appointment.doctor_id == doctor.id
        ).distinct()
    )
    patient_user_ids = [r[0] for r in patient_q.all()]

    # Map patient_user_id → patient_profile_id
    if patient_user_ids:
        p_result = await db.execute(
            select(PatientProfile).where(PatientProfile.user_id.in_(patient_user_ids))
        )
        patient_profiles = list(p_result.scalars().all())
    else:
        patient_profiles = []

    patient_ids = [p.id for p in patient_profiles]

    # Risk score summary
    risk_summary = {"LOW": 0, "MODERATE": 0, "HIGH": 0, "INSUFFICIENT_DATA": 0}
    if patient_ids:
        # Get latest risk score per patient per model
        for pid in patient_ids:
            rs_result = await db.execute(
                select(PatientRiskScore)
                .where(PatientRiskScore.patient_id == pid)
                .order_by(PatientRiskScore.prediction_timestamp.desc())
                .limit(5)
            )
            for rs in rs_result.scalars().all():
                cat = rs.risk_category if isinstance(rs.risk_category, str) else rs.risk_category.value
                risk_summary[cat] = risk_summary.get(cat, 0) + 1

    # Active alert count
    alert_count = 0
    if patient_ids:
        alert_count_result = await db.execute(
            select(func.count(AnalyticsAlert.id))
            .where(AnalyticsAlert.patient_id.in_(patient_ids))
            .where(AnalyticsAlert.status == AlertStatus.ACTIVE.value)
        )
        alert_count = alert_count_result.scalar() or 0

    # Pending reviews
    pending_reviews = 0
    if patient_ids:
        pr_result = await db.execute(
            select(func.count(PatientRiskScore.id))
            .where(PatientRiskScore.patient_id.in_(patient_ids))
            .where(PatientRiskScore.status == "GENERATED")
        )
        pending_reviews = pr_result.scalar() or 0

    return {
        "success": True,
        "data": {
            "total_patients": len(patient_profiles),
            "risk_summary": risk_summary,
            "active_alert_count": alert_count,
            "pending_reviews": pending_reviews,
            "disclaimer": "Aggregate statistics for decision support only.",
        },
    }


# ─── Hospital Analytics Endpoints ────────────────────────────────────────────

@router.get("/hospital/overview")
async def get_hospital_overview(
    current_user: Annotated[User, Depends(require_roles(Role.HOSPITAL_ADMIN, Role.SYSTEM_ADMIN))],
    db: DB,
    days: int = Query(default=90, ge=7, le=365),
):
    """
    Aggregate hospital analytics.
    IMPORTANT: Individual patient data is NOT included in this response.
    """
    pop_service = PopulationAnalyticsService(db)
    appt_summary = await pop_service.get_appointment_summary(days)
    utilization_trend = await pop_service.get_utilization_trend(days)
    return {
        "success": True,
        "data": {
            "appointment_summary": appt_summary,
            "utilization_trend": utilization_trend,
            "privacy_notice": (
                "Population aggregate statistics only. "
                "Individual patient data is not displayed here."
            ),
        },
    }


# ─── Population Analytics ────────────────────────────────────────────────────

@router.get("/population/summary")
async def get_population_summary(
    current_user: Annotated[User, Depends(require_roles(Role.SYSTEM_ADMIN))],
    db: DB,
    days: int = Query(default=90, ge=7, le=365),
):
    """System admin only. Population-level aggregate analytics."""
    pop_service = PopulationAnalyticsService(db)
    appt_summary = await pop_service.get_appointment_summary(days)
    utilization_trend = await pop_service.get_utilization_trend(days)
    return {
        "success": True,
        "data": {
            "appointment_summary": appt_summary,
            "utilization_trend": utilization_trend,
            "note": (
                f"Groups smaller than {5} individuals are suppressed. "
                "Individual patient data is not returned by this endpoint."
            ),
        },
    }


# ─── Model Registry ──────────────────────────────────────────────────────────

@router.get("/models")
async def get_analytics_models(
    current_user: Annotated[User, Depends(require_roles(Role.DOCTOR, Role.SYSTEM_ADMIN))],
    db: DB,
):
    """Returns the analytics model registry — model names, versions, status, limitations."""
    pop_service = PopulationAnalyticsService(db)
    models = await pop_service.get_model_registry_summary()
    return {
        "success": True,
        "data": {
            "models": models,
            "note": (
                "PROTOTYPE models are research/development only and have NOT been "
                "clinically validated for diagnostic use."
            ),
        },
    }
