"""MediNexus AI API v2 - Clinical AI & Decision Support Router.

Exposes structured clinical decision-support endpoints for medication safety checks,
drug-drug interaction screening, clinical risk rule evaluation, and alert management.
"""

from collections.abc import Sequence
import uuid

from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import get_current_user, require_roles
from app.db.session import get_db
from app.models.user import Role, User
from app.schemas.clinical_ai import (
    ClinicalAlertOut,
    ClinicalDecisionSupportIn,
    ClinicalDecisionSupportOut,
    ClinicalRiskCheckIn,
    ClinicalRiskCheckOut,
    DrugInteractionCheckIn,
    DrugInteractionCheckOut,
    MedicationSafetyCheckIn,
    MedicationSafetyCheckOut,
)
from app.services.clinical_ai import ClinicalAIService

router = APIRouter()


@router.post(
    "/medication-check",
    response_model=MedicationSafetyCheckOut,
    summary="Medication safety & allergy contraindication check",
    description="Screen proposed or prescribed medications against patient allergy records, active therapies, and age guidelines.",
)
async def check_medication_safety(
    payload: MedicationSafetyCheckIn,
    current_user: User = Depends(require_roles(Role.PATIENT, Role.DOCTOR, Role.SYSTEM_ADMIN)),
    db: AsyncSession = Depends(get_db),
) -> MedicationSafetyCheckOut:
    service = ClinicalAIService(db)
    return await service.check_medication_safety(current_user, payload)


@router.post(
    "/interaction-check",
    response_model=DrugInteractionCheckOut,
    summary="Pairwise drug-drug interaction screening",
    description="Screen 2 or more medications for pharmacodynamic and pharmacokinetic interactions with clinical recommendations.",
)
async def check_drug_interactions(
    payload: DrugInteractionCheckIn,
    current_user: User = Depends(require_roles(Role.PATIENT, Role.DOCTOR, Role.SYSTEM_ADMIN)),
    db: AsyncSession = Depends(get_db),
) -> DrugInteractionCheckOut:
    service = ClinicalAIService(db)
    return await service.check_drug_interactions(current_user, payload)


@router.post(
    "/risk-check",
    response_model=ClinicalRiskCheckOut,
    summary="Clinical risk factors & red flag screening",
    description="Screen encounter symptoms, notes, and patient records for emergency red flags and clinical guideline warnings.",
)
async def check_clinical_risk(
    payload: ClinicalRiskCheckIn,
    current_user: User = Depends(require_roles(Role.PATIENT, Role.DOCTOR, Role.SYSTEM_ADMIN)),
    db: AsyncSession = Depends(get_db),
) -> ClinicalRiskCheckOut:
    service = ClinicalAIService(db)
    return await service.check_clinical_risk(current_user, payload)


@router.get(
    "/alerts/{patient_id}",
    response_model=list[ClinicalAlertOut],
    summary="List active clinical intelligence alerts",
    description="Retrieve active decision support alerts for an authorized patient profile.",
)
async def get_patient_alerts(
    patient_id: uuid.UUID,
    current_user: User = Depends(require_roles(Role.PATIENT, Role.DOCTOR, Role.SYSTEM_ADMIN)),
    db: AsyncSession = Depends(get_db),
) -> list[ClinicalAlertOut]:
    service = ClinicalAIService(db)
    return await service.get_patient_alerts(current_user, patient_id)


@router.post(
    "/decision-support",
    response_model=ClinicalDecisionSupportOut,
    summary="Comprehensive clinical decision support synthesis",
    description="Synthesizes factual patient clinical data, deterministic rules, interaction checks, and structured clinician suggestions.",
)
async def generate_decision_support(
    payload: ClinicalDecisionSupportIn,
    current_user: User = Depends(require_roles(Role.PATIENT, Role.DOCTOR, Role.SYSTEM_ADMIN)),
    db: AsyncSession = Depends(get_db),
) -> ClinicalDecisionSupportOut:
    service = ClinicalAIService(db)
    return await service.generate_decision_support(current_user, payload)
