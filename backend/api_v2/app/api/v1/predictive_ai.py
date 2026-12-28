"""MediNexus AI API v2 - Phase 22 Predictive AI, Forecasting, Document Verification & Governance Router."""

from typing import Any
import uuid

from fastapi import APIRouter, Depends, Header, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import get_current_active_user
from app.db.session import get_db
from app.models.ai_knowledge import AIKnowledgeDocument
from app.models.ai_predictive import AiKnowledgeAccessPolicy
from app.models.audit import AuditLog
from app.models.imaging import MedicalDocument
from app.models.user import Role, User
from app.schemas.predictive_ai import (
    BedForecastRequest,
    DriftCheckRequest,
    GovernanceTransitionRequest,
    PharmacyForecastRequest,
    PredictRiskRequest,
    RagAccessPolicyRequest,
    RollbackModelRequest,
    TrainModelRequest,
    VerifyDocumentEntitiesRequest,
)
from app.services.document_intelligence import DocumentIntelligenceService
from app.services.forecasting_ai import ForecastingAIService
from app.services.imaging import ImagingService
from app.services.ml_pipeline import PredictiveMLService

router = APIRouter()


@router.post("/models/train", status_code=status.HTTP_201_CREATED, summary="Train & Evaluate Predictive Clinical Model")
async def train_predictive_model(
    body: TrainModelRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
) -> dict[str, Any]:
    svc = PredictiveMLService(db)
    data = await svc.train_and_evaluate(
        actor=current_user,
        model_name=body.model_name,
        model_version=body.model_version,
        sample_size=body.sample_size,
        seed=body.seed,
        notes=body.notes,
    )
    return {"success": True, "message": "Model trained and evaluated", "data": data}


@router.post("/models/predict", status_code=status.HTTP_200_OK, summary="Generate Governed Patient Risk Score")
async def predict_patient_risk(
    body: PredictRiskRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
) -> dict[str, Any]:
    svc = PredictiveMLService(db)
    data = await svc.predict_patient_risk(
        actor=current_user,
        patient_id=body.patient_id,
        model_name=body.model_name,
        features_override=body.features_override,
    )
    return {"success": True, "message": "Advisory prediction generated", "data": data}


@router.get("/models/governance", status_code=status.HTTP_200_OK, summary="List AI Models, Evaluations, Drift & Approvals")
async def get_governance_overview(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
) -> dict[str, Any]:
    svc = PredictiveMLService(db)
    data = await svc.list_governance_overview(current_user)
    return {"success": True, "message": "AI governance registry retrieved", "data": data}


@router.post("/models/{registry_id}/transition", status_code=status.HTTP_200_OK, summary="Promote or Retire Registered AI Model")
async def transition_model_status(
    registry_id: uuid.UUID,
    body: GovernanceTransitionRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
) -> dict[str, Any]:
    svc = PredictiveMLService(db)
    data = await svc.transition_model_status(
        actor=current_user,
        model_registry_id=registry_id,
        target_status=body.target_status,
        rationale=body.rationale,
    )
    return {"success": True, "message": "Model lifecycle status updated", "data": data}


@router.post("/models/{model_name}/rollback", status_code=status.HTTP_200_OK, summary="Rollback Model to Prior Verified Version")
async def rollback_model_version(
    model_name: str,
    body: RollbackModelRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
) -> dict[str, Any]:
    svc = PredictiveMLService(db)
    data = await svc.rollback_model(
        actor=current_user,
        model_name=model_name,
        target_version=body.target_version,
        rationale=body.rationale,
    )
    return {"success": True, "message": "Model rolled back cleanly", "data": data}


@router.post("/models/drift-check", status_code=status.HTTP_200_OK, summary="Run Feature Distribution PSI & KS Drift Check")
async def run_drift_check(
    body: DriftCheckRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
) -> dict[str, Any]:
    svc = PredictiveMLService(db)
    data = await svc.check_feature_drift(
        actor=current_user,
        model_registry_id=body.model_registry_id,
        samples=body.samples,
    )
    return {"success": True, "message": "Feature drift check completed", "data": data}


@router.post("/forecast/beds", status_code=status.HTTP_200_OK, summary="Forecast Department/Hospital Bed Occupancy")
async def forecast_beds(
    body: BedForecastRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
) -> dict[str, Any]:
    svc = ForecastingAIService(db)
    data = await svc.forecast_bed_occupancy(
        actor=current_user,
        hospital_id=body.hospital_id,
        department=body.department,
        horizon_days=body.horizon_days,
        history_days=body.history_days,
    )
    return {"success": True, "message": "Bed occupancy forecast generated", "data": data}


@router.post("/forecast/pharmacy", status_code=status.HTTP_200_OK, summary="Forecast Medicine Demand & Stock Coverage")
async def forecast_pharmacy(
    body: PharmacyForecastRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
) -> dict[str, Any]:
    svc = ForecastingAIService(db)
    data = await svc.forecast_pharmacy_demand(
        actor=current_user,
        hospital_id=body.hospital_id,
        medicine_id=body.medicine_id,
        medicine_name=body.medicine_name,
        horizon_days=body.horizon_days,
        history_days=body.history_days,
    )
    return {"success": True, "message": "Pharmacy demand forecast generated", "data": data}


@router.post("/documents/{document_id}/entities/verify", status_code=status.HTTP_200_OK, summary="Clinician Verification of Extracted OCR Entities")
async def verify_ocr_entities(
    document_id: uuid.UUID,
    body: VerifyDocumentEntitiesRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
) -> dict[str, Any]:
    img_svc = ImagingService(db)
    doc = await db.get(MedicalDocument, document_id)
    if doc is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Medical document not found")
    await img_svc._verify_document_access(current_user, doc)
    doc_intel = DocumentIntelligenceService(db)
    data = await doc_intel.verify_entities_and_commit_to_ehr(
        actor=current_user,
        document=doc,
        decisions=[item.model_dump() for item in body.decisions],
        commit_to_medical_record=body.commit_to_medical_record,
        clinical_notes=body.clinical_notes,
    )
    return {"success": True, "message": "OCR entities clinician-verified", "data": data}


@router.post("/imaging/{document_id}/screen", status_code=status.HTTP_200_OK, summary="Modular Non-Diagnostic Imaging Technical Screening")
async def screen_imaging_study(
    document_id: uuid.UUID,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
) -> dict[str, Any]:
    img_svc = ImagingService(db)
    doc = await db.get(MedicalDocument, document_id)
    if doc is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Medical document not found")
    await img_svc._verify_document_access(current_user, doc)
    doc_intel = DocumentIntelligenceService(db)
    res = await doc_intel.run_modular_image_screening(
        user=current_user,
        document=doc,
        idempotency_key=idempotency_key or str(uuid.uuid4()),
    )
    return {"success": True, "message": "Modular imaging technical quality screen complete", "data": res.model_dump(by_alias=True)}


@router.put("/rag/documents/{document_id}/acl", status_code=status.HTTP_200_OK, summary="Set Document-Level ACL for RAG Knowledge Retrieval")
async def upsert_rag_document_acl(
    document_id: uuid.UUID,
    body: RagAccessPolicyRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
) -> dict[str, Any]:
    if current_user.effective_role not in (Role.SYSTEM_ADMIN, Role.HOSPITAL_ADMIN, Role.QUALITY_ADMIN):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Governance role required for RAG ACL policy")
    doc = await db.get(AIKnowledgeDocument, document_id)
    if doc is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Knowledge document not found")

    policy = await db.scalar(
        select(AiKnowledgeAccessPolicy).where(AiKnowledgeAccessPolicy.document_id == document_id)
    )
    normalized_roles = [r.strip().upper() for r in body.allowed_roles if r.strip()]
    if policy is None:
        policy = AiKnowledgeAccessPolicy(
            document_id=document_id,
            hospital_id=body.hospital_id,
            allowed_roles_json=normalized_roles,
            patient_scope_id=body.patient_scope_id,
            sensitivity_tier=body.sensitivity_tier,
        )
        db.add(policy)
    else:
        policy.hospital_id = body.hospital_id
        policy.allowed_roles_json = normalized_roles
        policy.patient_scope_id = body.patient_scope_id
        policy.sensitivity_tier = body.sensitivity_tier

    db.add(
        AuditLog(
            user_id=current_user.id,
            action="RAG_DOCUMENT_ACL_UPDATED",
            entity_type="AIKnowledgeDocument",
            entity_id=str(document_id),
            log_metadata={"tier": body.sensitivity_tier, "allowed_roles": normalized_roles, "hospital_id": str(body.hospital_id) if body.hospital_id else None},
        )
    )
    await db.commit()
    return {
        "success": True,
        "message": "RAG document ACL policy saved",
        "data": {
            "document_id": str(document_id),
            "hospital_id": str(body.hospital_id) if body.hospital_id else None,
            "allowed_roles": normalized_roles,
            "patient_scope_id": str(body.patient_scope_id) if body.patient_scope_id else None,
            "sensitivity_tier": body.sensitivity_tier,
        },
    }
