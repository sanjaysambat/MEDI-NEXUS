"""MediNexus AI API v2 - Phase 22 Predictive AI, Forecasting & Governance Schemas."""

from datetime import datetime
from typing import Any, Literal
import uuid

from pydantic import BaseModel, ConfigDict, Field


class TrainModelRequest(BaseModel):
    model_name: Literal[
        "deterioration_risk",
        "readmission_risk",
        "length_of_stay_days",
        "clinical_risk_stratification",
    ]
    model_version: str = Field(default="1.0.0", min_length=1, max_length=50)
    sample_size: int = Field(default=600, ge=150, le=5000)
    seed: int = Field(default=42, ge=1, le=99999)
    notes: str | None = Field(default=None, max_length=1000)


class PatientClinicalFeatureInput(BaseModel):
    age_years: float = Field(ge=0.0, le=120.0)
    biological_sex_female: int = Field(ge=0, le=1)
    systolic_bp: float = Field(ge=40.0, le=300.0)
    heart_rate: float = Field(ge=20.0, le=260.0)
    spo2_pct: float = Field(ge=40.0, le=100.0)
    respiratory_rate: float = Field(ge=4.0, le=70.0)
    temperature_c: float = Field(ge=30.0, le=43.0)
    prior_admissions_90d: int = Field(default=0, ge=0, le=50)
    charlson_comorbidity_index: int = Field(default=0, ge=0, le=20)
    creatinine_mg_dl: float = Field(default=1.0, ge=0.1, le=25.0)
    hemoglobin_g_dl: float = Field(default=13.5, ge=2.0, le=25.0)
    icu_flag: int = Field(default=0, ge=0, le=1)


class PredictRiskRequest(BaseModel):
    patient_id: uuid.UUID
    model_name: Literal[
        "deterioration_risk",
        "readmission_risk",
        "length_of_stay_days",
        "clinical_risk_stratification",
    ]
    features_override: PatientClinicalFeatureInput | None = None


class GovernanceTransitionRequest(BaseModel):
    target_status: Literal["STAGING", "PRODUCTION", "RETIRED"]
    rationale: str = Field(min_length=5, max_length=2000)


class RollbackModelRequest(BaseModel):
    target_version: str = Field(min_length=1, max_length=50)
    rationale: str = Field(min_length=5, max_length=2000)


class DriftCheckRequest(BaseModel):
    model_registry_id: uuid.UUID
    samples: list[PatientClinicalFeatureInput] = Field(min_length=20, max_length=2000)


class BedForecastRequest(BaseModel):
    hospital_id: uuid.UUID | None = None
    department: str = Field(default="ALL_WARDS", min_length=1, max_length=120)
    horizon_days: int = Field(default=7, ge=1, le=30)
    history_days: int = Field(default=30, ge=14, le=180)


class PharmacyForecastRequest(BaseModel):
    hospital_id: uuid.UUID | None = None
    medicine_id: uuid.UUID | None = None
    medicine_name: str | None = Field(default=None, max_length=160)
    horizon_days: int = Field(default=14, ge=1, le=60)
    history_days: int = Field(default=30, ge=14, le=180)


class EntityVerifyItem(BaseModel):
    entity_id: uuid.UUID
    decision: Literal["VERIFIED", "REJECTED"]


class VerifyDocumentEntitiesRequest(BaseModel):
    decisions: list[EntityVerifyItem] = Field(min_length=1, max_length=100)
    commit_to_medical_record: bool = Field(default=True)
    clinical_notes: str | None = Field(default=None, max_length=2000)


class RagAccessPolicyRequest(BaseModel):
    hospital_id: uuid.UUID | None = None
    allowed_roles: list[str] = Field(default_factory=list)
    patient_scope_id: uuid.UUID | None = None
    sensitivity_tier: Literal["STANDARD", "CLINICAL_STAFF_ONLY", "FACILITY_RESTRICTED"] = "STANDARD"


class ModelEvaluationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    model_registry_id: uuid.UUID
    dataset_version_id: uuid.UUID
    task_type: str
    artifact_sha256: str
    decision_threshold: float | None = None
    class_imbalance_ratio: float | None = None
    auroc: float | None = None
    auprc: float | None = None
    sensitivity: float | None = None
    specificity: float | None = None
    brier_score: float | None = None
    ece_score: float | None = None
    mae: float | None = None
    rmse: float | None = None
    smape: float | None = None
    confidence_intervals_json: dict[str, Any]
    subgroup_metrics_json: dict[str, Any]
    calibration_bins_json: list[dict[str, Any]]
    feature_importances_json: list[dict[str, Any]]
    limitations_json: list[str]
    evaluated_at: datetime


class DatasetVersionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    dataset_name: str
    dataset_version: str
    dataset_type: str
    target_name: str
    prediction_horizon: str
    row_count: int
    positive_count: int | None = None
    sha256_hash: str
    feature_schema_json: dict[str, Any]
    split_config_json: dict[str, Any]
    leakage_checks_json: dict[str, Any]
    provenance_notes: str
    created_at: datetime
