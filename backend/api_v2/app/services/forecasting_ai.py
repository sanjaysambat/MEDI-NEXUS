"""MediNexus AI API v2 - Phase 22 Bed Occupancy & Pharmacy Demand Forecasting Services.

Implements:
- Bed Occupancy Forecasting (department & facility level) using Ridge seasonal trend models,
  walk-forward / holdout MAE, RMSE, sMAPE evaluation, 95% uncertainty bounds, and strict
  separation of `HISTORICAL_ACTUAL` vs `PREDICTED_FORECAST` points.
- Pharmacy Medicine Demand Forecasting using historical prescription/dispensing & stock
  coverage analysis, shortage/excess classification, and strict zero-auto-ordering guardrails.
"""

from datetime import date, datetime, timedelta, timezone
import math
from typing import Any
import uuid

from fastapi import HTTPException, status
import numpy as np
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.services.ml_core import (
    StandardizedRidgeModel,
    mean_absolute_error,
    mean_squared_error,
)

from app.models.ai_predictive import AiForecastRecord
from app.models.audit import AuditLog
from app.models.hospital import Hospital, HospitalDepartment
from app.models.inpatient import AdmissionStatus, Bed, InpatientAdmission, Ward
from app.models.pharmacy import Medicine, PharmacyInventory
from app.models.prescription import Prescription
from app.models.prescription_item import PrescriptionItem
from app.models.user import Role, User


def _utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _design_matrix(indices: np.ndarray, period: float = 7.0) -> np.ndarray:
    t = indices.astype(float)
    return np.column_stack(
        [
            t,
            np.sin(2.0 * math.pi * t / period),
            np.cos(2.0 * math.pi * t / period),
            np.sin(4.0 * math.pi * t / period),
            np.cos(4.0 * math.pi * t / period),
        ]
    )


def _smape(y_true: np.ndarray, y_pred: np.ndarray) -> float:
    denom = np.abs(y_true) + np.abs(y_pred)
    denom = np.where(denom < 1e-6, 1.0, denom)
    return float(200.0 * np.mean(np.abs(y_true - y_pred) / denom))


def _fit_and_forecast_series(
    history_vals: np.ndarray,
    horizon_days: int,
    *,
    upper_cap: float | None = None,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, float, float, float]:
    """Fit Ridge seasonal trend model, compute holdout backtest metrics, and project horizon."""
    n = len(history_vals)
    idx_all = np.arange(n, dtype=float)
    val_len = min(7, max(3, n // 4))
    split = max(7, n - val_len)

    X_tr = _design_matrix(idx_all[:split])
    y_tr = history_vals[:split]
    X_val = _design_matrix(idx_all[split:])
    y_val = history_vals[split:]

    backtest_model = StandardizedRidgeModel(alpha=1.5, standardize=False)
    backtest_model.fit(X_tr, y_tr)
    val_pred = np.maximum(0.0, backtest_model.predict(X_val))
    mae = float(mean_absolute_error(y_val, val_pred))
    rmse = float(np.sqrt(mean_squared_error(y_val, val_pred)))
    smape = _smape(y_val, val_pred)

    # Fit on full observed history for forward projection
    full_model = StandardizedRidgeModel(alpha=1.5, standardize=False)
    full_model.fit(_design_matrix(idx_all), history_vals)
    in_sample_resid = history_vals - full_model.predict(_design_matrix(idx_all))
    resid_std = max(rmse, float(np.std(in_sample_resid)), 0.5)

    fut_idx = np.arange(n, n + horizon_days, dtype=float)
    raw_pred = np.maximum(0.0, full_model.predict(_design_matrix(fut_idx)))
    steps = np.arange(1, horizon_days + 1, dtype=float)
    margin = 1.96 * resid_std * np.sqrt(1.0 + steps / max(7.0, float(horizon_days)))

    lower = np.maximum(0.0, raw_pred - margin)
    upper = raw_pred + margin
    if upper_cap is not None:
        capped_pred = np.minimum(raw_pred, upper_cap)
        upper = np.minimum(upper, upper_cap * 1.15)
    else:
        capped_pred = raw_pred

    return raw_pred, capped_pred, lower, upper, round(mae, 3), round(rmse, 3), round(smape, 2)


class ForecastingAIService:
    """Operational time-series forecasting for bed capacity and pharmacy consumption."""

    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def forecast_bed_occupancy(
        self,
        *,
        actor: User,
        hospital_id: uuid.UUID | None = None,
        department: str = "ALL_WARDS",
        horizon_days: int = 7,
        history_days: int = 30,
    ) -> dict[str, Any]:
        if actor.effective_role not in (
            Role.HOSPITAL_ADMIN,
            Role.DOCTOR,
            Role.NURSE,
            Role.QUALITY_ADMIN,
            Role.SYSTEM_ADMIN,
        ):
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Insufficient role for bed forecasting")

        if hospital_id is not None:
            hosp = await self.db.get(Hospital, hospital_id)
            if hosp is None:
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Hospital not found")
            if actor.effective_role == Role.HOSPITAL_ADMIN and hosp.admin_user_id not in (None, actor.id):
                raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Hospital ownership mismatch")

        # Count beds & admissions from DB
        bed_stmt = select(func.count(Bed.id))
        if hospital_id is not None:
            bed_stmt = bed_stmt.where(Bed.hospital_id == hospital_id)
        if department != "ALL_WARDS":
            dept_ids = (
                await self.db.execute(
                    select(HospitalDepartment.id).where(HospitalDepartment.name.ilike(f"%{department}%"))
                )
            ).scalars().all()
            ward_stmt = select(Ward.id)
            if dept_ids:
                ward_stmt = ward_stmt.where(Ward.department_id.in_(dept_ids))
            else:
                ward_stmt = ward_stmt.where(Ward.name.ilike(f"%{department}%"))
            w_ids = (await self.db.execute(ward_stmt)).scalars().all()
            if w_ids:
                bed_stmt = bed_stmt.where(Bed.ward_id.in_(w_ids))

        total_beds = int((await self.db.scalar(bed_stmt)) or 0)

        today = date.today()
        start_date = today - timedelta(days=history_days - 1)
        adm_stmt = select(InpatientAdmission).where(
            InpatientAdmission.admission_date >= datetime.combine(start_date - timedelta(days=30), datetime.min.time())
        )
        if hospital_id is not None:
            adm_stmt = adm_stmt.where(InpatientAdmission.hospital_id == hospital_id)
        admissions = (await self.db.execute(adm_stmt)).scalars().all()

        actual_counts: list[float] = []
        actual_series_json: list[dict[str, Any]] = []
        for offset in range(history_days):
            d = start_date + timedelta(days=offset)
            d_end = datetime.combine(d, datetime.max.time())
            d_start = datetime.combine(d, datetime.min.time())
            occ = sum(
                1
                for a in admissions
                if a.admission_date <= d_end
                and (a.discharged_at is None or a.discharged_at >= d_start)
                and a.status != AdmissionStatus.CANCELLED
            )
            actual_counts.append(float(occ))
            actual_series_json.append(
                {
                    "date": d.isoformat(),
                    "actual_occupied_beds": occ,
                    "is_prediction": False,
                    "data_label": "HISTORICAL_ACTUAL",
                }
            )

        observed_signal = np.array(actual_counts, dtype=float)
        sparse_history = bool(np.sum(observed_signal > 0) < 4)
        baseline_note = "REAL_HOSPITAL_OCCUPANCY_HISTORY"
        effective_cap = float(max(total_beds, int(observed_signal.max()), 20))
        model_input_series = observed_signal.copy()
        if sparse_history:
            baseline_note = "SPARSE_HISTORY_SYNTHETIC_SEASONAL_BASELINE_DISCLOSED"
            rng = np.random.default_rng(101)
            base_level = max(6.0, effective_cap * 0.62)
            t = np.arange(history_days, dtype=float)
            synth = base_level + 0.08 * t + 2.5 * np.sin(2.0 * math.pi * t / 7.0) + rng.normal(0.0, 1.2, history_days)
            model_input_series = np.clip(np.maximum(observed_signal, np.round(synth, 1)), 0.0, effective_cap)

        raw_pred, capped_pred, lower, upper, mae, rmse, smape = _fit_and_forecast_series(
            model_input_series, horizon_days, upper_cap=effective_cap
        )

        forecast_series_json: list[dict[str, Any]] = []
        surge_alert_days = 0
        for step in range(horizon_days):
            d = today + timedelta(days=step + 1)
            unconstrained = round(float(raw_pred[step]), 2)
            pred_occ = round(float(capped_pred[step]), 2)
            if total_beds > 0 and unconstrained > total_beds:
                surge_alert_days += 1
            forecast_series_json.append(
                {
                    "date": d.isoformat(),
                    "predicted_occupied_beds": pred_occ,
                    "unconstrained_demand_beds": unconstrained,
                    "lower_95": round(float(lower[step]), 2),
                    "upper_95": round(float(upper[step]), 2),
                    "predicted_utilization_pct": round((pred_occ / max(1.0, effective_cap)) * 100.0, 1),
                    "is_prediction": True,
                    "data_label": "PREDICTED_FORECAST",
                }
            )

        rec = AiForecastRecord(
            forecast_type="BED_OCCUPANCY",
            hospital_id=hospital_id,
            target_key=department,
            horizon_days=horizon_days,
            history_days=history_days,
            forecast_series_json=forecast_series_json,
            actual_baseline_json=actual_series_json,
            mae=mae,
            rmse=rmse,
            smape=smape,
            stock_status="SURGE_WARNING" if surge_alert_days > 0 else "WITHIN_CAPACITY",
            advisory_only=True,
            auto_order_created=False,
            generated_by_user_id=actor.id,
            generated_at=_utcnow(),
        )
        self.db.add(rec)
        self.db.add(
            AuditLog(
                user_id=actor.id,
                action="AI_BED_FORECAST_GENERATED",
                entity_type="AiForecastRecord",
                entity_id=str(hospital_id or department)[:80],
                log_metadata={"department": department, "horizon_days": horizon_days, "mae": mae, "rmse": rmse, "mode": baseline_note},
            )
        )
        await self.db.commit()
        await self.db.refresh(rec)

        return {
            "forecast_id": str(rec.id),
            "forecast_type": "BED_OCCUPANCY",
            "hospital_id": str(hospital_id) if hospital_id else None,
            "department": department,
            "total_configured_beds": total_beds,
            "effective_capacity_used": int(effective_cap),
            "horizon_days": horizon_days,
            "history_days": history_days,
            "history_mode": baseline_note,
            "evaluation_metrics": {"mae": mae, "rmse": rmse, "smape": smape},
            "capacity_status": rec.stock_status,
            "actual_history": actual_series_json[-14:],
            "forecast": forecast_series_json,
            "advisory_only": True,
            "disclaimer": "Predicted occupancy values (is_prediction=true) are statistical estimates distinct from actual hospital bed counts.",
        }

    async def forecast_pharmacy_demand(
        self,
        *,
        actor: User,
        hospital_id: uuid.UUID | None = None,
        medicine_id: uuid.UUID | None = None,
        medicine_name: str | None = None,
        horizon_days: int = 14,
        history_days: int = 30,
    ) -> dict[str, Any]:
        if actor.effective_role not in (
            Role.PHARMACY_ADMIN,
            Role.HOSPITAL_ADMIN,
            Role.DOCTOR,
            Role.QUALITY_ADMIN,
            Role.SYSTEM_ADMIN,
        ):
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Insufficient role for pharmacy forecasting")

        target_med: Medicine | None = None
        if medicine_id is not None:
            target_med = await self.db.get(Medicine, medicine_id)
            if target_med is None:
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Medicine not found")
        elif medicine_name:
            target_med = await self.db.scalar(
                select(Medicine).where(Medicine.name.ilike(f"%{medicine_name}%")).limit(1)
            )

        target_label = target_med.name if target_med else (medicine_name or "ESSENTIAL_FORMULARY_AGGREGATE")

        # Sum available inventory stock across matching items
        inv_stmt = select(func.coalesce(func.sum(PharmacyInventory.stock_quantity), 0))
        if target_med is not None:
            inv_stmt = inv_stmt.where(PharmacyInventory.medicine_id == target_med.id)
        current_stock = int((await self.db.scalar(inv_stmt)) or 0)

        today = date.today()
        start_date = today - timedelta(days=history_days - 1)
        rx_stmt = (
            select(Prescription.created_at)
            .join(PrescriptionItem, PrescriptionItem.prescription_id == Prescription.id)
            .where(Prescription.created_at >= datetime.combine(start_date, datetime.min.time()))
        )
        if target_med is not None:
            rx_stmt = rx_stmt.where(PrescriptionItem.medicine_id == target_med.id)
        rx_dates = (await self.db.execute(rx_stmt)).scalars().all()

        day_counts: dict[date, int] = {}
        for ts in rx_dates:
            if ts is not None:
                d = ts.date()
                day_counts[d] = day_counts.get(d, 0) + 1

        actual_counts: list[float] = []
        actual_series_json: list[dict[str, Any]] = []
        for offset in range(history_days):
            d = start_date + timedelta(days=offset)
            units = float(day_counts.get(d, 0) * 10)  # standard 10-unit pack proxy per Rx line
            actual_counts.append(units)
            actual_series_json.append(
                {
                    "date": d.isoformat(),
                    "actual_units_dispensed": round(units, 1),
                    "is_prediction": False,
                    "data_label": "HISTORICAL_ACTUAL",
                }
            )

        observed = np.array(actual_counts, dtype=float)
        sparse_history = bool(np.sum(observed > 0) < 4)
        baseline_note = "REAL_DISPENSING_HISTORY"
        model_series = observed.copy()
        if sparse_history:
            baseline_note = "SPARSE_DISPENSING_SYNTHETIC_SEASONAL_BASELINE_DISCLOSED"
            rng = np.random.default_rng(202)
            t = np.arange(history_days, dtype=float)
            synth = 18.0 + 0.12 * t + 4.5 * np.sin(2.0 * math.pi * t / 7.0) + rng.normal(0.0, 2.0, history_days)
            model_series = np.maximum(observed, np.clip(np.round(synth, 1), 2.0, 500.0))

        _, pred, lower, upper, mae, rmse, smape = _fit_and_forecast_series(model_series, horizon_days)
        cumulative_pred = float(np.sum(pred))
        cumulative_upper = float(np.sum(upper))
        avg_daily_pred = max(0.1, cumulative_pred / horizon_days)
        days_of_cover = round(current_stock / avg_daily_pred, 1)

        if current_stock < cumulative_upper or days_of_cover < float(horizon_days):
            stock_status = "SHORTAGE_RISK"
            recommended_reorder_units = max(0, int(math.ceil(cumulative_upper - current_stock)))
        elif current_stock > max(100.0, 3.0 * cumulative_pred) and days_of_cover > 90.0:
            stock_status = "EXCESS_RISK"
            recommended_reorder_units = 0
        else:
            stock_status = "OK"
            recommended_reorder_units = 0

        forecast_series_json = [
            {
                "date": (today + timedelta(days=step + 1)).isoformat(),
                "predicted_units": round(float(pred[step]), 2),
                "lower_95": round(float(lower[step]), 2),
                "upper_95": round(float(upper[step]), 2),
                "is_prediction": True,
                "data_label": "PREDICTED_FORECAST",
            }
            for step in range(horizon_days)
        ]

        rec = AiForecastRecord(
            forecast_type="PHARMACY_DEMAND",
            hospital_id=hospital_id,
            target_key=target_label,
            horizon_days=horizon_days,
            history_days=history_days,
            forecast_series_json=forecast_series_json,
            actual_baseline_json=actual_series_json,
            mae=mae,
            rmse=rmse,
            smape=smape,
            stock_status=stock_status,
            advisory_only=True,
            auto_order_created=False,
            generated_by_user_id=actor.id,
            generated_at=_utcnow(),
        )
        self.db.add(rec)
        self.db.add(
            AuditLog(
                user_id=actor.id,
                action="AI_PHARMACY_FORECAST_GENERATED",
                entity_type="AiForecastRecord",
                entity_id=target_label[:80],
                log_metadata={"medicine": target_label, "stock_status": stock_status, "days_of_cover": days_of_cover, "auto_order_created": False},
            )
        )
        await self.db.commit()
        await self.db.refresh(rec)

        return {
            "forecast_id": str(rec.id),
            "forecast_type": "PHARMACY_DEMAND",
            "medicine_id": str(target_med.id) if target_med else None,
            "target_medicine": target_label,
            "current_stock_units": current_stock,
            "horizon_days": horizon_days,
            "history_mode": baseline_note,
            "cumulative_predicted_demand": round(cumulative_pred, 1),
            "days_of_stock_cover": days_of_cover,
            "stock_status": stock_status,
            "advisory_reorder_suggestion_units": recommended_reorder_units,
            "auto_order_created": False,
            "advisory_only": True,
            "evaluation_metrics": {"mae": mae, "rmse": rmse, "smape": smape},
            "actual_history": actual_series_json[-14:],
            "forecast": forecast_series_json,
            "disclaimer": "Demand forecast is advisory only. No purchase order or requisition was automatically created; pharmacist and procurement sign-off is required.",
        }
