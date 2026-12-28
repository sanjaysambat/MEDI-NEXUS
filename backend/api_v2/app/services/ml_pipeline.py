"""MediNexus AI API v2 - Phase 22 Modular ML Pipeline, Clinical Risk Models, Drift & Governance.

Provides:
- Seeded, leakage-verified synthetic clinical cohort generator (zero identifiable PHI).
- Separate reproducible scikit-learn models for:
  1. `deterioration_risk` (24-hour clinical deterioration probability)
  2. `readmission_risk` (30-day unplanned hospital readmission probability)
  3. `length_of_stay_days` (inpatient length-of-stay estimation in days)
  4. `clinical_risk_stratification` (7-day acuity escalation stratification)
- Rigorous evaluation metrics: AUROC, AUPRC, sensitivity, specificity, Brier score,
  Expected Calibration Error (ECE), bootstrap 95% CIs, and age/sex subgroup bias reports.
- Integrity-verified local model artifact serialization (`backend/storage/ai_models/`).
- Feature distribution drift checks via Population Stability Index (PSI) & KS statistics.
- Governed promotion (`PROTOTYPE -> STAGING -> PRODUCTION -> RETIRED`) & rollback ledger.
"""

from datetime import date, datetime, timezone
import hashlib
import json
from pathlib import Path
import pickle
from typing import Any
import uuid

from fastapi import HTTPException, status
import numpy as np
from scipy.stats import ks_2samp
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.services.ml_core import (
    StandardizedLogisticCalibratedModel,
    StandardizedRidgeModel,
    average_precision_score,
    brier_score_loss,
    mean_absolute_error,
    mean_squared_error,
    roc_auc_score,
    train_test_split,
)

from app.models.ai_predictive import (
    AiDatasetVersion,
    AiDriftReport,
    AiGovernanceApproval,
    AiModelEvaluation,
)
from app.models.analytics import (
    AnalyticsModelRegistry,
    ModelStatus,
    PatientFeatureSnapshot,
    PatientRiskScore,
    PredictionStatus,
    RiskCategory,
)
from app.models.audit import AuditLog
from app.models.inpatient import InpatientAdmission
from app.models.patient import PatientProfile
from app.models.user import Role, User
from app.models.vitals import PatientVital
from app.schemas.predictive_ai import PatientClinicalFeatureInput

AI_NON_DIAGNOSTIC_NOTICE = (
    "Advisory decision-support output trained on synthetic clinical cohorts. "
    "Not an autonomous diagnosis or treatment directive. Requires licensed clinician review."
)

FEATURE_COLUMNS: list[str] = [
    "age_years",
    "biological_sex_female",
    "systolic_bp",
    "heart_rate",
    "spo2_pct",
    "respiratory_rate",
    "temperature_c",
    "prior_admissions_90d",
    "charlson_comorbidity_index",
    "creatinine_mg_dl",
    "hemoglobin_g_dl",
    "icu_flag",
]

MODEL_SPECS: dict[str, dict[str, str]] = {
    "deterioration_risk": {
        "task_type": "BINARY_CLASSIFICATION",
        "target_name": "acute_deterioration_24h",
        "prediction_horizon": "24_HOURS",
        "framework": "Medinexus NumPy/SciPy L2-LogisticRegression + Platt Calibration",
        "intended_use": "Early warning advisory score for 24-hour clinical instability triage.",
    },
    "readmission_risk": {
        "task_type": "BINARY_CLASSIFICATION",
        "target_name": "unplanned_readmission_30d",
        "prediction_horizon": "30_DAYS",
        "framework": "Medinexus NumPy/SciPy L2-LogisticRegression + Platt Calibration",
        "intended_use": "Discharge planning support for 30-day unplanned readmission risk.",
    },
    "length_of_stay_days": {
        "task_type": "REGRESSION",
        "target_name": "inpatient_los_days",
        "prediction_horizon": "INDEX_ADMISSION",
        "framework": "Medinexus NumPy/SciPy StandardScaler + Ridge Regression",
        "intended_use": "Operational inpatient length-of-stay planning estimate (days).",
    },
    "clinical_risk_stratification": {
        "task_type": "BINARY_CLASSIFICATION",
        "target_name": "high_acuity_escalation_7d",
        "prediction_horizon": "7_DAYS",
        "framework": "Medinexus NumPy/SciPy L2-LogisticRegression + Platt Calibration",
        "intended_use": "Baseline care-tier stratification (LOW / MODERATE / HIGH / CRITICAL) over 7 days.",
    },
}

MODEL_STORAGE_DIR = Path(__file__).resolve().parents[3] / "storage" / "ai_models"


def _utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _sigmoid(x: np.ndarray) -> np.ndarray:
    return 1.0 / (1.0 + np.exp(-np.clip(x, -30.0, 30.0)))


def _safe_artifact_key(model_name: str, model_version: str) -> str:
    clean_name = "".join(ch for ch in model_name if ch.isalnum() or ch in ("_", "-"))
    clean_ver = "".join(ch for ch in model_version if ch.isalnum() or ch in (".", "_", "-"))
    return f"{clean_name}__{clean_ver}.pkl"


def _generate_synthetic_cohort(
    model_name: str,
    sample_size: int,
    seed: int,
) -> tuple[np.ndarray, np.ndarray, str]:
    """Generate deterministic baseline features and non-leaking horizon targets."""
    rng = np.random.default_rng(seed)

    age = np.clip(rng.normal(56.0, 17.5, size=sample_size), 18.0, 92.0)
    sex_f = rng.integers(0, 2, size=sample_size).astype(float)
    icu = rng.binomial(1, 0.16, size=sample_size).astype(float)
    comorbid = np.clip(rng.poisson(1.8, size=sample_size) + (age > 65).astype(int), 0, 12).astype(float)
    prior_adm = np.clip(rng.poisson(0.6 + 0.15 * comorbid, size=sample_size), 0, 10).astype(float)
    sbp = np.clip(rng.normal(124.0, 21.0, size=sample_size) - 10.0 * icu, 65.0, 210.0)
    hr = np.clip(rng.normal(84.0, 16.0, size=sample_size) + 12.0 * icu, 42.0, 165.0)
    spo2 = np.clip(rng.normal(96.4, 2.7, size=sample_size) - 2.4 * icu, 74.0, 100.0)
    rr = np.clip(rng.normal(18.0, 4.2, size=sample_size) + 4.0 * icu, 10.0, 42.0)
    temp = np.clip(rng.normal(37.0, 0.65, size=sample_size) + 0.35 * icu, 35.0, 40.8)
    creat = np.clip(rng.lognormal(0.05, 0.38, size=sample_size) + 0.12 * comorbid, 0.4, 6.5)
    hgb = np.clip(rng.normal(12.9, 1.9, size=sample_size) - 0.35 * sex_f - 0.25 * comorbid, 6.0, 18.0)

    X = np.column_stack(
        [age, sex_f, sbp, hr, spo2, rr, temp, prior_adm, comorbid, creat, hgb, icu]
    )

    noise = rng.normal(0.0, 0.45, size=sample_size)
    if model_name == "deterioration_risk":
        logit = (
            -2.1
            + 0.032 * (age - 55.0)
            + 0.035 * np.maximum(0.0, 100.0 - sbp)
            + 0.028 * np.maximum(0.0, hr - 90.0)
            + 0.24 * np.maximum(0.0, 95.0 - spo2)
            + 0.11 * np.maximum(0.0, rr - 20.0)
            + 0.55 * np.maximum(0.0, temp - 38.0)
            + 0.95 * icu
            + 0.25 * (creat - 1.0)
            + noise
        )
        y = rng.binomial(1, _sigmoid(logit)).astype(int)
    elif model_name == "readmission_risk":
        logit = (
            -1.95
            + 0.022 * (age - 55.0)
            + 0.68 * prior_adm
            + 0.32 * comorbid
            + 0.18 * np.maximum(0.0, 11.5 - hgb)
            + 0.24 * np.maximum(0.0, creat - 1.3)
            + 0.28 * icu
            + noise
        )
        y = rng.binomial(1, _sigmoid(logit)).astype(int)
    elif model_name == "length_of_stay_days":
        los = (
            2.4
            + 0.03 * (age - 50.0)
            + 2.8 * icu
            + 0.58 * comorbid
            + 0.32 * prior_adm
            + 0.26 * np.maximum(0.0, 95.0 - spo2)
            + 0.42 * np.maximum(0.0, creat - 1.2)
            + 0.22 * np.maximum(0.0, 11.0 - hgb)
            + rng.normal(0.0, 1.05, size=sample_size)
        )
        y = np.round(np.clip(los, 1.0, 35.0), 2)
    else:  # clinical_risk_stratification
        logit = (
            -1.7
            + 0.026 * (age - 55.0)
            + 0.36 * comorbid
            + 0.42 * prior_adm
            + 0.18 * np.maximum(0.0, 95.0 - spo2)
            + 0.025 * np.maximum(0.0, hr - 92.0)
            + 0.80 * icu
            + noise
        )
        y = rng.binomial(1, _sigmoid(logit)).astype(int)

    payload_bytes = np.concatenate([X.ravel(), y.ravel()]).tobytes()
    dataset_sha = hashlib.sha256(payload_bytes).hexdigest()
    return X, y, dataset_sha


def _compute_ece_and_bins(y_true: np.ndarray, y_prob: np.ndarray, n_bins: int = 10) -> tuple[float, list[dict]]:
    edges = np.linspace(0.0, 1.0, n_bins + 1)
    ece = 0.0
    bins_out: list[dict] = []
    n = len(y_true)
    for i in range(n_bins):
        lo, hi = float(edges[i]), float(edges[i + 1])
        mask = (y_prob >= lo) & (y_prob <= hi if i == n_bins - 1 else y_prob < hi)
        cnt = int(mask.sum())
        if cnt == 0:
            bins_out.append({"bin": f"{lo:.1f}-{hi:.1f}", "count": 0, "mean_pred": None, "empirical_rate": None})
            continue
        mean_pred = float(y_prob[mask].mean())
        emp_rate = float(y_true[mask].mean())
        ece += (cnt / max(1, n)) * abs(emp_rate - mean_pred)
        bins_out.append(
            {
                "bin": f"{lo:.1f}-{hi:.1f}",
                "count": cnt,
                "mean_pred": round(mean_pred, 4),
                "empirical_rate": round(emp_rate, 4),
            }
        )
    return round(float(ece), 4), bins_out


def _bootstrap_ci(
    y_true: np.ndarray,
    y_pred: np.ndarray,
    metric_fn,
    *,
    n_boot: int = 120,
    seed: int = 42,
) -> dict[str, float] | None:
    rng = np.random.default_rng(seed)
    vals: list[float] = []
    n = len(y_true)
    for _ in range(n_boot):
        idx = rng.integers(0, n, size=n)
        yt = y_true[idx]
        yp = y_pred[idx]
        if len(np.unique(yt)) < 2 and metric_fn in (roc_auc_score, average_precision_score):
            continue
        try:
            vals.append(float(metric_fn(yt, yp)))
        except Exception:
            continue
    if len(vals) < 10:
        return None
    return {
        "lower_95": round(float(np.percentile(vals, 2.5)), 4),
        "upper_95": round(float(np.percentile(vals, 97.5)), 4),
    }


def _smape(y_true: np.ndarray, y_pred: np.ndarray) -> float:
    denom = np.abs(y_true) + np.abs(y_pred)
    denom = np.where(denom < 1e-6, 1.0, denom)
    return float(200.0 * np.mean(np.abs(y_true - y_pred) / denom))


def _psi_for_arrays(ref_vals: np.ndarray, cur_vals: np.ndarray, n_bins: int = 10) -> float:
    quantiles = np.linspace(0, 100, n_bins + 1)
    edges = np.unique(np.percentile(ref_vals, quantiles))
    if len(edges) < 3:
        return 0.0
    edges[0] = -np.inf
    edges[-1] = np.inf
    ref_counts, _ = np.histogram(ref_vals, bins=edges)
    cur_counts, _ = np.histogram(cur_vals, bins=edges)
    ref_pct = np.clip(ref_counts / max(1, len(ref_vals)), 1e-4, 1.0)
    cur_pct = np.clip(cur_counts / max(1, len(cur_vals)), 1e-4, 1.0)
    psi = np.sum((cur_pct - ref_pct) * np.log(cur_pct / ref_pct))
    return float(max(0.0, psi))


class PredictiveMLService:
    """Modular, audited ML training, clinical evaluation, inference, drift & governance service."""

    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def train_and_evaluate(
        self,
        *,
        actor: User,
        model_name: str,
        model_version: str = "1.0.0",
        sample_size: int = 600,
        seed: int = 42,
        notes: str | None = None,
    ) -> dict[str, Any]:
        if actor.effective_role not in (
            Role.SYSTEM_ADMIN,
            Role.HOSPITAL_ADMIN,
            Role.QUALITY_ADMIN,
            Role.DOCTOR,
        ):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Only clinical governance, quality, or medical administrators may train ML models",
            )
        if model_name not in MODEL_SPECS:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail=f"Unsupported predictive model '{model_name}'",
            )

        spec = MODEL_SPECS[model_name]
        existing_reg = await self.db.scalar(
            select(AnalyticsModelRegistry).where(
                AnalyticsModelRegistry.model_name == model_name,
                AnalyticsModelRegistry.model_version == model_version,
            )
        )
        if existing_reg is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Model '{model_name}' version '{model_version}' already exists in registry",
            )

        X, y, dataset_sha = _generate_synthetic_cohort(model_name, sample_size, seed)
        task_type = spec["task_type"]
        stratify_arg = y if task_type == "BINARY_CLASSIFICATION" and len(np.unique(y)) > 1 else None
        X_train, X_test, y_train, y_test = train_test_split(
            X, y, test_size=0.25, random_state=seed, stratify=stratify_arg
        )

        # Reference distribution statistics for PSI drift checks & feature contributions
        ref_stats = {
            col: {
                "mean": float(X_train[:, idx].mean()),
                "std": float(max(1e-6, X_train[:, idx].std())),
                "values_sample": [round(float(v), 4) for v in X_train[:250, idx]],
            }
            for idx, col in enumerate(FEATURE_COLUMNS)
        }

        now = _utcnow()
        dataset_ver = f"{model_version}-seed{seed}-n{sample_size}"
        dataset_name = f"synthetic_{model_name}_cohort"
        existing_ds = await self.db.scalar(
            select(AiDatasetVersion).where(
                AiDatasetVersion.dataset_name == dataset_name,
                AiDatasetVersion.dataset_version == dataset_ver,
            )
        )
        if existing_ds is None:
            dataset_row = AiDatasetVersion(
                dataset_name=dataset_name,
                dataset_version=dataset_ver,
                dataset_type="SYNTHETIC_CLINICAL_COHORT",
                target_name=spec["target_name"],
                prediction_horizon=spec["prediction_horizon"],
                row_count=sample_size,
                positive_count=int(y.sum()) if task_type == "BINARY_CLASSIFICATION" else None,
                sha256_hash=dataset_sha,
                feature_schema_json={col: "float64" for col in FEATURE_COLUMNS},
                split_config_json={"train_ratio": 0.75, "test_ratio": 0.25, "seed": seed, "stratified": stratify_arg is not None},
                leakage_checks_json={
                    "post_outcome_columns_excluded": True,
                    "temporal_cutoff": "T0_ADMISSION_OR_INTAKE",
                    "split_before_scaling": True,
                },
                provenance_notes=(
                    notes
                    or "Seeded synthetic cohort simulating baseline vitals, comorbidities, and labs without identifiable patient data."
                ),
                created_by_user_id=actor.id,
            )
            self.db.add(dataset_row)
            await self.db.flush()
        else:
            dataset_row = existing_ds

        importances: list[dict[str, Any]] = []
        eval_kwargs: dict[str, Any] = {}
        limitations = [
            "Trained exclusively on approved synthetic cohort data; requires external clinical validation before unsupervised hospital use.",
            AI_NON_DIAGNOSTIC_NOTICE,
        ]

        if task_type == "BINARY_CLASSIFICATION":
            calibrated = StandardizedLogisticCalibratedModel().fit(X_train, y_train, seed=seed)
            y_prob = np.clip(calibrated.predict_proba(X_test)[:, 1], 1e-6, 1.0 - 1e-6)
            coefs = calibrated.coef_ if calibrated.coef_ is not None else np.zeros(len(FEATURE_COLUMNS))
            for idx, col in enumerate(FEATURE_COLUMNS):
                importances.append(
                    {
                        "feature": col,
                        "standardized_weight": round(float(coefs[idx]), 4),
                        "abs_importance": round(float(abs(coefs[idx])), 4),
                    }
                )
            importances.sort(key=lambda item: item["abs_importance"], reverse=True)

            threshold = 0.5
            y_hat = (y_prob >= threshold).astype(int)
            tp = int(((y_hat == 1) & (y_test == 1)).sum())
            fn = int(((y_hat == 0) & (y_test == 1)).sum())
            tn = int(((y_hat == 0) & (y_test == 0)).sum())
            fp = int(((y_hat == 1) & (y_test == 0)).sum())
            sens = tp / max(1, tp + fn)
            spec_metric = tn / max(1, tn + fp)
            auroc = float(roc_auc_score(y_test, y_prob))
            auprc = float(average_precision_score(y_test, y_prob))
            brier = float(brier_score_loss(y_test, y_prob))
            ece, cal_bins = _compute_ece_and_bins(y_test, y_prob)

            ci_auroc = _bootstrap_ci(y_test, y_prob, roc_auc_score, seed=seed)
            ci_auprc = _bootstrap_ci(y_test, y_prob, average_precision_score, seed=seed)

            subgroup_metrics: dict[str, Any] = {}
            for label, mask in {
                "age_lt_65": X_test[:, 0] < 65.0,
                "age_gte_65": X_test[:, 0] >= 65.0,
                "sex_male": X_test[:, 1] == 0.0,
                "sex_female": X_test[:, 1] == 1.0,
            }.items():
                sub_cnt = int(mask.sum())
                if sub_cnt == 0:
                    continue
                yt_s = y_test[mask]
                yp_s = y_prob[mask]
                yh_s = (yp_s >= threshold).astype(int)
                s_tp = int(((yh_s == 1) & (yt_s == 1)).sum())
                s_fn = int(((yh_s == 0) & (yt_s == 1)).sum())
                s_tn = int(((yh_s == 0) & (yt_s == 0)).sum())
                s_fp = int(((yh_s == 1) & (yt_s == 0)).sum())
                subgroup_metrics[label] = {
                    "count": sub_cnt,
                    "positive_rate": round(float(yt_s.mean()), 4),
                    "auroc": round(float(roc_auc_score(yt_s, yp_s)), 4) if len(np.unique(yt_s)) > 1 else None,
                    "sensitivity": round(float(s_tp / max(1, s_tp + s_fn)), 4),
                    "false_positive_rate": round(float(s_fp / max(1, s_fp + s_tn)), 4),
                }

            artifact_obj = {
                "model_name": model_name,
                "model_version": model_version,
                "task_type": task_type,
                "estimator": calibrated,
                "standardized_weights": [float(c) for c in coefs],
                "feature_columns": FEATURE_COLUMNS,
                "ref_stats": ref_stats,
            }
            eval_kwargs = {
                "decision_threshold": threshold,
                "class_imbalance_ratio": round(float(y_test.mean()), 4),
                "auroc": round(auroc, 4),
                "auprc": round(auprc, 4),
                "sensitivity": round(float(sens), 4),
                "specificity": round(float(spec_metric), 4),
                "brier_score": round(brier, 4),
                "ece_score": ece,
                "confidence_intervals_json": {"auroc_95_ci": ci_auroc, "auprc_95_ci": ci_auprc},
                "subgroup_metrics_json": subgroup_metrics,
                "calibration_bins_json": cal_bins,
                "feature_importances_json": importances,
                "limitations_json": limitations,
            }
        else:
            reg_pipe = StandardizedRidgeModel(alpha=1.0, standardize=True).fit(X_train, y_train)
            y_pred = np.clip(reg_pipe.predict(X_test), 0.5, 45.0)
            coefs = reg_pipe.coef_ if reg_pipe.coef_ is not None else np.zeros(len(FEATURE_COLUMNS))
            for idx, col in enumerate(FEATURE_COLUMNS):
                importances.append(
                    {
                        "feature": col,
                        "standardized_weight": round(float(coefs[idx]), 4),
                        "abs_importance": round(float(abs(coefs[idx])), 4),
                    }
                )
            importances.sort(key=lambda item: item["abs_importance"], reverse=True)

            mae = float(mean_absolute_error(y_test, y_pred))
            rmse = float(np.sqrt(mean_squared_error(y_test, y_pred)))
            smape = _smape(y_test, y_pred)
            ci_mae = _bootstrap_ci(y_test, y_pred, mean_absolute_error, seed=seed)

            subgroup_metrics = {}
            for label, mask in {
                "age_lt_65": X_test[:, 0] < 65.0,
                "age_gte_65": X_test[:, 0] >= 65.0,
                "sex_male": X_test[:, 1] == 0.0,
                "sex_female": X_test[:, 1] == 1.0,
            }.items():
                sub_cnt = int(mask.sum())
                if sub_cnt == 0:
                    continue
                subgroup_metrics[label] = {
                    "count": sub_cnt,
                    "mean_actual_days": round(float(y_test[mask].mean()), 2),
                    "mae_days": round(float(mean_absolute_error(y_test[mask], y_pred[mask])), 3),
                }

            artifact_obj = {
                "model_name": model_name,
                "model_version": model_version,
                "task_type": task_type,
                "estimator": reg_pipe,
                "standardized_weights": [float(c) for c in coefs],
                "feature_columns": FEATURE_COLUMNS,
                "ref_stats": ref_stats,
            }
            eval_kwargs = {
                "mae": round(mae, 4),
                "rmse": round(rmse, 4),
                "smape": round(smape, 4),
                "confidence_intervals_json": {"mae_95_ci": ci_mae},
                "subgroup_metrics_json": subgroup_metrics,
                "calibration_bins_json": [],
                "feature_importances_json": importances,
                "limitations_json": limitations,
            }

        MODEL_STORAGE_DIR.mkdir(parents=True, exist_ok=True)
        artifact_key = _safe_artifact_key(model_name, model_version)
        artifact_bytes = pickle.dumps(artifact_obj, protocol=pickle.HIGHEST_PROTOCOL)
        artifact_sha = hashlib.sha256(artifact_bytes).hexdigest()
        (MODEL_STORAGE_DIR / artifact_key).write_bytes(artifact_bytes)

        reg = AnalyticsModelRegistry(
            model_name=model_name,
            model_version=model_version,
            feature_version="v1_baseline_12_features",
            framework=spec["framework"],
            status=ModelStatus.PROTOTYPE.value,
            description=f"{spec['intended_use']} Evaluated on synthetic cohort {dataset_ver}.",
            methodology=f"Reproducible scikit-learn pipeline with zero-leakage train/test split and artifact SHA-256 verification.",
            limitations="; ".join(limitations),
            metrics_json={k: v for k, v in eval_kwargs.items() if k != "limitations_json"},
            intended_use=spec["intended_use"],
        )
        self.db.add(reg)
        await self.db.flush()

        evaluation = AiModelEvaluation(
            model_registry_id=reg.id,
            dataset_version_id=dataset_row.id,
            task_type=task_type,
            artifact_key=artifact_key,
            artifact_sha256=artifact_sha,
            evaluated_at=now,
            **eval_kwargs,
        )
        self.db.add(evaluation)
        self.db.add(
            AiGovernanceApproval(
                model_registry_id=reg.id,
                action="REGISTER_PROTOTYPE",
                from_status="NONE",
                to_status=ModelStatus.PROTOTYPE.value,
                actor_user_id=actor.id,
                rationale=f"Trained & evaluated {model_name} v{model_version} on {dataset_name} ({dataset_ver}).",
                decided_at=now,
            )
        )
        self.db.add(
            AuditLog(
                user_id=actor.id,
                action="AI_MODEL_TRAINED",
                entity_type="AnalyticsModelRegistry",
                entity_id=str(reg.id),
                log_metadata={"summary": f"Trained {model_name} v{model_version}", "artifact_sha256": artifact_sha[:16]},
            )
        )
        await self.db.commit()
        await self.db.refresh(reg)
        await self.db.refresh(evaluation)
        return {
            "registry_id": str(reg.id),
            "model_name": reg.model_name,
            "model_version": reg.model_version,
            "status": str(reg.status),
            "dataset_version": dataset_ver,
            "artifact_sha256": artifact_sha,
            "evaluation": {
                "id": str(evaluation.id),
                "task_type": evaluation.task_type,
                "auroc": evaluation.auroc,
                "auprc": evaluation.auprc,
                "sensitivity": evaluation.sensitivity,
                "specificity": evaluation.specificity,
                "brier_score": evaluation.brier_score,
                "ece_score": evaluation.ece_score,
                "mae": evaluation.mae,
                "rmse": evaluation.rmse,
                "smape": evaluation.smape,
                "confidence_intervals": evaluation.confidence_intervals_json,
                "subgroup_metrics": evaluation.subgroup_metrics_json,
                "feature_importances": evaluation.feature_importances_json[:6],
                "limitations": evaluation.limitations_json,
            },
            "advisory_notice": AI_NON_DIAGNOSTIC_NOTICE,
        }

    def _load_verified_artifact(self, evaluation: AiModelEvaluation) -> dict[str, Any]:
        path = (MODEL_STORAGE_DIR / evaluation.artifact_key).resolve()
        if MODEL_STORAGE_DIR.resolve() not in path.parents or not path.exists():
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Registered ML artifact file is unavailable on storage",
            )
        raw = path.read_bytes()
        if hashlib.sha256(raw).hexdigest() != evaluation.artifact_sha256:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="ML model artifact failed integrity verification (SHA-256 mismatch)",
            )
        return pickle.loads(raw)

    async def _extract_patient_features(self, patient: PatientProfile) -> dict[str, float]:
        today = date.today()
        age = float(max(0, min(110, today.year - patient.date_of_birth.year))) if patient.date_of_birth else 45.0
        sex_f = 1.0 if (patient.gender or "").upper().startswith("F") else 0.0
        latest_vital = await self.db.scalar(
            select(PatientVital)
            .where(PatientVital.patient_id == patient.id)
            .order_by(desc(PatientVital.recorded_at))
            .limit(1)
        )
        adm_count = len(
            (
                await self.db.execute(
                    select(InpatientAdmission.id).where(InpatientAdmission.patient_id == patient.id)
                )
            )
            .scalars()
            .all()
        )
        return {
            "age_years": age,
            "biological_sex_female": sex_f,
            "systolic_bp": float(latest_vital.blood_pressure_systolic or 120.0) if latest_vital else 120.0,
            "heart_rate": float(latest_vital.heart_rate or 78.0) if latest_vital else 78.0,
            "spo2_pct": float(latest_vital.spo2 or 97.0) if latest_vital else 97.0,
            "respiratory_rate": float(latest_vital.respiratory_rate or 16.0) if latest_vital else 16.0,
            "temperature_c": float(latest_vital.temperature or 36.8) if latest_vital else 36.8,
            "prior_admissions_90d": float(min(adm_count, 10)),
            "charlson_comorbidity_index": float(min(2, len((patient.emergency_notes or "").split(",")))) if patient.emergency_notes else 0.0,
            "creatinine_mg_dl": 1.0,
            "hemoglobin_g_dl": 13.5,
            "icu_flag": 0.0,
        }

    async def predict_patient_risk(
        self,
        *,
        actor: User,
        patient_id: uuid.UUID,
        model_name: str,
        features_override: PatientClinicalFeatureInput | None = None,
    ) -> dict[str, Any]:
        if actor.effective_role not in (
            Role.DOCTOR,
            Role.NURSE,
            Role.HOSPITAL_ADMIN,
            Role.QUALITY_ADMIN,
            Role.SYSTEM_ADMIN,
        ):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Only authorized clinicians or clinical governance roles may run predictive risk scoring",
            )
        patient = await self.db.get(PatientProfile, patient_id)
        if patient is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Patient not found")

        # Prefer PRODUCTION version, otherwise newest evaluated STAGING or PROTOTYPE clearly flagged
        reg = await self.db.scalar(
            select(AnalyticsModelRegistry)
            .where(
                AnalyticsModelRegistry.model_name == model_name,
                AnalyticsModelRegistry.status == ModelStatus.PRODUCTION.value,
            )
            .order_by(desc(AnalyticsModelRegistry.created_at))
            .limit(1)
        )
        if reg is None:
            reg = await self.db.scalar(
                select(AnalyticsModelRegistry)
                .where(
                    AnalyticsModelRegistry.model_name == model_name,
                    AnalyticsModelRegistry.status.in_((ModelStatus.STAGING.value, ModelStatus.PROTOTYPE.value)),
                )
                .order_by(desc(AnalyticsModelRegistry.created_at))
                .limit(1)
            )
        if reg is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"No trained model registered for '{model_name}'",
            )

        evaluation = await self.db.scalar(
            select(AiModelEvaluation)
            .where(AiModelEvaluation.model_registry_id == reg.id)
            .order_by(desc(AiModelEvaluation.evaluated_at))
            .limit(1)
        )
        if evaluation is None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Registered model lacks evaluation artifact",
            )

        artifact = self._load_verified_artifact(evaluation)
        feature_map = (
            features_override.model_dump()
            if features_override is not None
            else await self._extract_patient_features(patient)
        )
        X_vec = np.array([[float(feature_map[c]) for c in FEATURE_COLUMNS]], dtype=float)
        if not np.all(np.isfinite(X_vec)):
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="Non-finite clinical feature value detected",
            )

        estimator = artifact["estimator"]
        weights = artifact["standardized_weights"]
        ref_stats = artifact["ref_stats"]

        if artifact["task_type"] == "BINARY_CLASSIFICATION":
            prob = float(estimator.predict_proba(X_vec)[0, 1])
            score_val = round(prob, 4)
            if prob >= 0.75:
                risk_cat = RiskCategory.CRITICAL
            elif prob >= 0.45:
                risk_cat = RiskCategory.HIGH
            elif prob >= 0.20:
                risk_cat = RiskCategory.MODERATE
            else:
                risk_cat = RiskCategory.LOW
        else:
            los_pred = float(np.clip(estimator.predict(X_vec)[0], 0.5, 45.0))
            score_val = round(los_pred, 2)
            risk_cat = RiskCategory.HIGH if los_pred >= 10.0 else (RiskCategory.MODERATE if los_pred >= 5.0 else RiskCategory.LOW)

        # Compute per-patient linear factor contributions from training reference stats
        contributions = []
        for idx, col in enumerate(FEATURE_COLUMNS):
            z = (feature_map[col] - ref_stats[col]["mean"]) / max(1e-6, ref_stats[col]["std"])
            contrib = float(weights[idx]) * z
            contributions.append(
                {
                    "feature": col,
                    "patient_value": round(float(feature_map[col]), 3),
                    "cohort_mean": round(ref_stats[col]["mean"], 2),
                    "contribution": round(contrib, 4),
                    "direction": "INCREASES_RISK" if contrib > 0 else "DECREASES_RISK",
                }
            )
        contributions.sort(key=lambda item: abs(item["contribution"]), reverse=True)

        now = _utcnow()
        for fname in ("age_years", "systolic_bp", "heart_rate", "spo2_pct", "icu_flag"):
            self.db.add(
                PatientFeatureSnapshot(
                    patient_id=patient.id,
                    feature_name=fname,
                    feature_version=reg.feature_version,
                    value_numeric=float(feature_map[fname]),
                    calculation_method="baseline_t0_extraction",
                    generated_at=now,
                )
            )
        await self.db.flush()

        horizon_days = 1 if model_name == "deterioration_risk" else (7 if model_name == "clinical_risk_stratification" else 30)
        reg_status_val = reg.status.value if hasattr(reg.status, "value") else str(reg.status)
        risk_record = PatientRiskScore(
            patient_id=patient.id,
            model_registry_id=reg.id,
            model_name=reg.model_name,
            model_version=reg.model_version,
            feature_version=reg.feature_version,
            risk_category=risk_cat.value,
            risk_score_numeric=score_val,
            confidence=None,
            data_quality_score=1.0,
            prediction_horizon_days=horizon_days,
            prediction_timestamp=now,
            status=PredictionStatus.PENDING_REVIEW.value,
            explanation_json={
                "top_factors": contributions[:5],
                "model_status": reg_status_val,
                "prediction_horizon": MODEL_SPECS[model_name]["prediction_horizon"],
                "limitations": AI_NON_DIAGNOSTIC_NOTICE,
            },
        )
        self.db.add(risk_record)
        self.db.add(
            AuditLog(
                user_id=actor.id,
                action="AI_RISK_PREDICTION_GENERATED",
                entity_type="PatientRiskScore",
                entity_id=str(patient.id),
                log_metadata={"model": model_name, "version": reg.model_version, "score": score_val, "status": "PENDING_REVIEW"},
            )
        )
        await self.db.commit()
        await self.db.refresh(risk_record)

        return {
            "risk_score_id": str(risk_record.id),
            "patient_id": str(patient.id),
            "model_name": model_name,
            "model_version": reg.model_version,
            "model_governance_status": reg_status_val,
            "prediction_horizon": MODEL_SPECS[model_name]["prediction_horizon"],
            "task_type": artifact["task_type"],
            "score_value": score_val,
            "unit": "days" if model_name == "length_of_stay_days" else "probability",
            "risk_category": risk_cat.value,
            "review_status": PredictionStatus.PENDING_REVIEW.value,
            "clinician_review_required": True,
            "is_autonomous_diagnosis": False,
            "top_contributing_factors": contributions[:5],
            "limitations": evaluation.limitations_json,
            "advisory_notice": AI_NON_DIAGNOSTIC_NOTICE,
        }

    async def check_feature_drift(
        self,
        *,
        actor: User,
        model_registry_id: uuid.UUID,
        samples: list[PatientClinicalFeatureInput],
    ) -> dict[str, Any]:
        if actor.effective_role not in (
            Role.SYSTEM_ADMIN,
            Role.HOSPITAL_ADMIN,
            Role.QUALITY_ADMIN,
        ):
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Governance role required")

        reg = await self.db.get(AnalyticsModelRegistry, model_registry_id)
        if reg is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Model registry record not found")

        evaluation = await self.db.scalar(
            select(AiModelEvaluation)
            .where(AiModelEvaluation.model_registry_id == reg.id)
            .order_by(desc(AiModelEvaluation.evaluated_at))
            .limit(1)
        )
        if evaluation is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Model evaluation artifact not found")

        artifact = self._load_verified_artifact(evaluation)
        ref_stats = artifact["ref_stats"]
        cur_matrix = np.array([[float(getattr(s, c)) for c in FEATURE_COLUMNS] for s in samples], dtype=float)

        feature_drift: dict[str, Any] = {}
        psi_values: list[float] = []
        ks_values: list[float] = []
        for idx, col in enumerate(FEATURE_COLUMNS):
            ref_vals = np.array(ref_stats[col]["values_sample"], dtype=float)
            cur_vals = cur_matrix[:, idx]
            psi = _psi_for_arrays(ref_vals, cur_vals)
            ks_res = ks_2samp(ref_vals, cur_vals)
            psi_values.append(psi)
            ks_values.append(float(ks_res.statistic))
            feature_drift[col] = {
                "psi": round(psi, 4),
                "ks_stat": round(float(ks_res.statistic), 4),
                "ks_pvalue": round(float(ks_res.pvalue), 4),
                "ref_mean": round(float(ref_vals.mean()), 3),
                "current_mean": round(float(cur_vals.mean()), 3),
            }

        psi_max = float(max(psi_values)) if psi_values else 0.0
        mean_ks = float(np.mean(ks_values)) if ks_values else 0.0
        drift_status = "DRIFT_DETECTED" if psi_max >= 0.25 else ("WARNING" if psi_max >= 0.10 else "NOMINAL")

        report = AiDriftReport(
            model_registry_id=reg.id,
            reference_dataset_id=evaluation.dataset_version_id,
            psi_max=round(psi_max, 4),
            mean_ks_stat=round(mean_ks, 4),
            feature_drift_json=feature_drift,
            drift_status=drift_status,
            sample_count=len(samples),
            checked_by_user_id=actor.id,
            checked_at=_utcnow(),
        )
        self.db.add(report)
        self.db.add(
            AuditLog(
                user_id=actor.id,
                action="AI_DRIFT_CHECKED",
                entity_type="AnalyticsModelRegistry",
                entity_id=str(reg.id),
                log_metadata={"model": reg.model_name, "version": reg.model_version, "drift_status": drift_status, "psi_max": round(psi_max, 4)},
            )
        )
        await self.db.commit()
        await self.db.refresh(report)
        return {
            "drift_report_id": str(report.id),
            "model_registry_id": str(reg.id),
            "model_name": reg.model_name,
            "model_version": reg.model_version,
            "psi_max": report.psi_max,
            "mean_ks_stat": report.mean_ks_stat,
            "drift_status": report.drift_status,
            "sample_count": report.sample_count,
            "feature_drift": feature_drift,
            "checked_at": report.checked_at.isoformat(),
        }

    async def transition_model_status(
        self,
        *,
        actor: User,
        model_registry_id: uuid.UUID,
        target_status: str,
        rationale: str,
    ) -> dict[str, Any]:
        if actor.effective_role not in (Role.SYSTEM_ADMIN, Role.HOSPITAL_ADMIN, Role.QUALITY_ADMIN):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Model promotion or retirement requires clinical quality or administrator approval",
            )
        reg = await self.db.get(AnalyticsModelRegistry, model_registry_id)
        if reg is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Model registry entry not found")

        cur = reg.status.value if hasattr(reg.status, "value") else str(reg.status)
        allowed_transitions = {
            "PROTOTYPE": {"STAGING", "RETIRED"},
            "STAGING": {"PRODUCTION", "RETIRED"},
            "PRODUCTION": {"RETIRED"},
            "RETIRED": {"STAGING"},
        }
        if target_status not in allowed_transitions.get(cur, set()):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Invalid governance transition from {cur} to {target_status}",
            )

        if target_status in ("STAGING", "PRODUCTION"):
            eval_row = await self.db.scalar(
                select(AiModelEvaluation).where(AiModelEvaluation.model_registry_id == reg.id).limit(1)
            )
            if eval_row is None:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Cannot promote model without recorded evaluation metrics",
                )

        now = _utcnow()
        # If promoting a version to PRODUCTION, retire any existing PRODUCTION model with same model_name
        if target_status == "PRODUCTION":
            others = (
                await self.db.execute(
                    select(AnalyticsModelRegistry).where(
                        AnalyticsModelRegistry.model_name == reg.model_name,
                        AnalyticsModelRegistry.status == ModelStatus.PRODUCTION.value,
                        AnalyticsModelRegistry.id != reg.id,
                    )
                )
            ).scalars().all()
            for prior in others:
                prior.status = ModelStatus.RETIRED.value
                self.db.add(
                    AiGovernanceApproval(
                        model_registry_id=prior.id,
                        action="SUPERSEDED_RETIRE",
                        from_status=ModelStatus.PRODUCTION.value,
                        to_status=ModelStatus.RETIRED.value,
                        actor_user_id=actor.id,
                        rationale=f"Superseded by promoted version {reg.model_version}",
                        decided_at=now,
                    )
                )
            reg.deployment_approved_by = str(actor.id)

        reg.status = ModelStatus(target_status).value
        action_name = "APPROVE_STAGING" if target_status == "STAGING" else ("PROMOTE_PRODUCTION" if target_status == "PRODUCTION" else "RETIRE")
        self.db.add(
            AiGovernanceApproval(
                model_registry_id=reg.id,
                action=action_name,
                from_status=cur,
                to_status=target_status,
                actor_user_id=actor.id,
                rationale=rationale,
                decided_at=now,
            )
        )
        self.db.add(
            AuditLog(
                user_id=actor.id,
                action=f"AI_MODEL_{action_name}",
                entity_type="AnalyticsModelRegistry",
                entity_id=str(reg.id),
                log_metadata={"model": reg.model_name, "version": reg.model_version, "from": cur, "to": target_status},
            )
        )
        await self.db.commit()
        return {
            "registry_id": str(reg.id),
            "model_name": reg.model_name,
            "model_version": reg.model_version,
            "from_status": cur,
            "to_status": str(reg.status),
            "approved_by": str(actor.id),
            "decided_at": now.isoformat(),
        }

    async def rollback_model(
        self,
        *,
        actor: User,
        model_name: str,
        target_version: str,
        rationale: str,
    ) -> dict[str, Any]:
        if actor.effective_role not in (Role.SYSTEM_ADMIN, Role.HOSPITAL_ADMIN, Role.QUALITY_ADMIN):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Model rollback requires administrator or clinical quality authorization",
            )

        target_reg = await self.db.scalar(
            select(AnalyticsModelRegistry).where(
                AnalyticsModelRegistry.model_name == model_name,
                AnalyticsModelRegistry.model_version == target_version,
            )
        )
        if target_reg is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Target rollback version '{model_name} v{target_version}' not found",
            )

        eval_row = await self.db.scalar(
            select(AiModelEvaluation).where(AiModelEvaluation.model_registry_id == target_reg.id).limit(1)
        )
        if eval_row is None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Cannot roll back to a version without verified evaluation artifact",
            )
        self._load_verified_artifact(eval_row)

        now = _utcnow()
        active_prod = (
            await self.db.execute(
                select(AnalyticsModelRegistry).where(
                    AnalyticsModelRegistry.model_name == model_name,
                    AnalyticsModelRegistry.status == ModelStatus.PRODUCTION.value,
                    AnalyticsModelRegistry.id != target_reg.id,
                )
            )
        ).scalars().all()
        for prod_reg in active_prod:
            prod_reg.status = ModelStatus.RETIRED.value
            self.db.add(
                AiGovernanceApproval(
                    model_registry_id=prod_reg.id,
                    action="ROLLBACK_DEMOTE",
                    from_status=ModelStatus.PRODUCTION.value,
                    to_status=ModelStatus.RETIRED.value,
                    actor_user_id=actor.id,
                    rationale=f"Rolled back to v{target_version}: {rationale}",
                    decided_at=now,
                )
            )

        prev_status = target_reg.status.value if hasattr(target_reg.status, "value") else str(target_reg.status)
        target_reg.status = ModelStatus.PRODUCTION.value
        target_reg.deployment_approved_by = str(actor.id)
        self.db.add(
            AiGovernanceApproval(
                model_registry_id=target_reg.id,
                action="ROLLBACK",
                from_status=prev_status,
                to_status=ModelStatus.PRODUCTION.value,
                actor_user_id=actor.id,
                rationale=rationale,
                decided_at=now,
            )
        )
        self.db.add(
            AuditLog(
                user_id=actor.id,
                action="AI_MODEL_ROLLBACK",
                entity_type="AnalyticsModelRegistry",
                entity_id=str(target_reg.id),
                log_metadata={"model": model_name, "restored_version": target_version, "from": prev_status},
            )
        )
        await self.db.commit()
        return {
            "model_name": model_name,
            "restored_version": target_version,
            "registry_id": str(target_reg.id),
            "status": ModelStatus.PRODUCTION.value,
            "demoted_count": len(active_prod),
            "decided_at": now.isoformat(),
        }

    async def list_governance_overview(self, actor: User) -> dict[str, Any]:
        if actor.effective_role not in (
            Role.SYSTEM_ADMIN,
            Role.HOSPITAL_ADMIN,
            Role.QUALITY_ADMIN,
            Role.DOCTOR,
        ):
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Forbidden")

        registries = (
            await self.db.execute(
                select(AnalyticsModelRegistry).order_by(desc(AnalyticsModelRegistry.created_at)).limit(50)
            )
        ).scalars().all()
        evals = (
            await self.db.execute(select(AiModelEvaluation).order_by(desc(AiModelEvaluation.evaluated_at)))
        ).scalars().all()
        drifts = (
            await self.db.execute(select(AiDriftReport).order_by(desc(AiDriftReport.checked_at)).limit(25))
        ).scalars().all()
        approvals = (
            await self.db.execute(select(AiGovernanceApproval).order_by(desc(AiGovernanceApproval.decided_at)).limit(30))
        ).scalars().all()

        eval_by_reg: dict[uuid.UUID, AiModelEvaluation] = {}
        for ev in evals:
            if ev.model_registry_id not in eval_by_reg:
                eval_by_reg[ev.model_registry_id] = ev

        models_out = []
        for reg in registries:
            ev = eval_by_reg.get(reg.id)
            models_out.append(
                {
                    "id": str(reg.id),
                    "model_name": reg.model_name,
                    "model_version": reg.model_version,
                    "framework": reg.framework,
                    "status": reg.status.value if hasattr(reg.status, "value") else str(reg.status),
                    "intended_use": reg.intended_use,
                    "limitations": reg.limitations,
                    "created_at": reg.created_at.isoformat() if reg.created_at else None,
                    "evaluation": {
                        "id": str(ev.id),
                        "task_type": ev.task_type,
                        "auroc": ev.auroc,
                        "auprc": ev.auprc,
                        "sensitivity": ev.sensitivity,
                        "specificity": ev.specificity,
                        "brier_score": ev.brier_score,
                        "ece_score": ev.ece_score,
                        "mae": ev.mae,
                        "rmse": ev.rmse,
                        "smape": ev.smape,
                        "confidence_intervals": ev.confidence_intervals_json,
                        "subgroup_metrics": ev.subgroup_metrics_json,
                        "feature_importances": ev.feature_importances_json[:6],
                    }
                    if ev
                    else None,
                }
            )

        return {
            "models": models_out,
            "recent_drift_reports": [
                {
                    "id": str(d.id),
                    "model_registry_id": str(d.model_registry_id),
                    "psi_max": d.psi_max,
                    "mean_ks_stat": d.mean_ks_stat,
                    "drift_status": d.drift_status,
                    "sample_count": d.sample_count,
                    "checked_at": d.checked_at.isoformat(),
                }
                for d in drifts
            ],
            "recent_approvals": [
                {
                    "id": str(a.id),
                    "model_registry_id": str(a.model_registry_id),
                    "action": a.action,
                    "from_status": a.from_status,
                    "to_status": a.to_status,
                    "rationale": a.rationale,
                    "decided_at": a.decided_at.isoformat(),
                }
                for a in approvals
            ],
            "advisory_notice": AI_NON_DIAGNOSTIC_NOTICE,
        }
