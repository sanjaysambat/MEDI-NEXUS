"""MediNexus AI API v2 - Vitals Data Validation and Serialization Schemas.

Enforces strict clinical validation rules, physiological boundary screening,
provenance tracking, and time-series history responses.
"""

from datetime import datetime
import enum
from typing import Any
import uuid

from pydantic import BaseModel, ConfigDict, Field, model_validator
from pydantic.alias_generators import to_camel


class CamelModel(BaseModel):
    """Base model with camelCase serialization and snake_case population support."""

    model_config = ConfigDict(
        alias_generator=to_camel,
        populate_by_name=True,
        from_attributes=True,
    )


class VitalsSourceEnum(str, enum.Enum):
    """Permitted provenance sources for vital measurements."""

    MANUAL = "MANUAL"
    DEVICE = "DEVICE"
    IMPORT = "IMPORT"


class VitalsCreate(CamelModel):
    """Payload for recording a timestamped physiological vitals observation."""

    patient_id: uuid.UUID = Field(..., description="Target patient identifier")
    recorded_at: datetime | None = Field(
        None,
        description="Clinical observation timestamp. Defaults to UTC now if omitted.",
    )
    hospital_id: uuid.UUID | None = Field(None, description="Associated healthcare facility")
    inpatient_admission_id: uuid.UUID | None = Field(None, description="Associated inpatient admission encounter")
    admission_id: uuid.UUID | None = Field(None, description="Alias for inpatient_admission_id")
    encounter_id: uuid.UUID | None = Field(None, description="Associated outpatient encounter or appointment")
    source: VitalsSourceEnum = Field(VitalsSourceEnum.MANUAL, description="Ingestion origin")

    # Core measurements with support for standard and suffixed property names
    temperature: float | None = Field(None, description="Body temperature in Celsius")
    temperature_c: float | None = Field(None, description="Alias for temperature")
    heart_rate: int | None = Field(None, description="Heart rate in beats per minute")
    heart_rate_bpm: int | None = Field(None, description="Alias for heart_rate")
    respiratory_rate: int | None = Field(None, description="Respiratory rate in breaths per minute")
    respiratory_rate_bpm: int | None = Field(None, description="Alias for respiratory_rate")
    systolic_bp: int | None = Field(None, description="Systolic blood pressure in mmHg")
    systolic_bp_mmhg: int | None = Field(None, description="Alias for systolic_bp")
    diastolic_bp: int | None = Field(None, description="Diastolic blood pressure in mmHg")
    diastolic_bp_mmhg: int | None = Field(None, description="Alias for diastolic_bp")
    spo2: float | None = Field(None, description="Oxygen saturation percentage (SpO2)")
    spo2_percent: float | None = Field(None, description="Alias for spo2")
    weight: float | None = Field(None, description="Body weight in kilograms")
    weight_kg: float | None = Field(None, description="Alias for weight")
    height: float | None = Field(None, description="Body height in centimeters")
    height_cm: float | None = Field(None, description="Alias for height")
    blood_glucose: float | None = Field(None, description="Blood glucose concentration in mg/dL")
    blood_glucose_mg_dl: float | None = Field(None, description="Alias for blood_glucose")

    # Unit descriptors
    temperature_unit: str = Field("C", description="Temperature unit (C, F)")
    blood_pressure_unit: str = Field("mmHg", description="Blood pressure unit")
    weight_unit: str = Field("kg", description="Weight unit")
    glucose_unit: str = Field("mg/dL", description="Glucose concentration unit")
    notes: str | None = Field(None, max_length=2000, description="Clinician observation notes")

    @model_validator(mode="before")
    @classmethod
    def normalize_aliases_and_validate(cls, data: Any) -> Any:
        if not isinstance(data, dict):
            return data

        # Map camelCase to snake_case in dictionary if present
        field_mappings = {
            "patientId": "patient_id",
            "recordedAt": "recorded_at",
            "hospitalId": "hospital_id",
            "inpatientAdmissionId": "inpatient_admission_id",
            "admissionId": "admission_id",
            "encounterId": "encounter_id",
            "temperatureC": "temperature_c",
            "heartRateBpm": "heart_rate_bpm",
            "respiratoryRateBpm": "respiratory_rate_bpm",
            "systolicBpMmhg": "systolic_bp_mmhg",
            "diastolicBpMmhg": "diastolic_bp_mmhg",
            "spo2Percent": "spo2_percent",
            "weightKg": "weight_kg",
            "heightCm": "height_cm",
            "bloodGlucoseMgDl": "blood_glucose_mg_dl",
            "temperatureUnit": "temperature_unit",
            "bloodPressureUnit": "blood_pressure_unit",
            "weightUnit": "weight_unit",
            "glucoseUnit": "glucose_unit",
        }
        for camel, snake in field_mappings.items():
            if camel in data and snake not in data:
                data[snake] = data[camel]

        # Normalize admission_id -> inpatient_admission_id
        if data.get("inpatient_admission_id") is None and data.get("admission_id") is not None:
            data["inpatient_admission_id"] = data["admission_id"]
        elif data.get("admission_id") is None and data.get("inpatient_admission_id") is not None:
            data["admission_id"] = data["inpatient_admission_id"]

        # Normalize measurement aliases
        if data.get("temperature") is None and data.get("temperature_c") is not None:
            data["temperature"] = data["temperature_c"]
        elif data.get("temperature_c") is None and data.get("temperature") is not None:
            data["temperature_c"] = data["temperature"]

        if data.get("heart_rate") is None and data.get("heart_rate_bpm") is not None:
            data["heart_rate"] = data["heart_rate_bpm"]
        elif data.get("heart_rate_bpm") is None and data.get("heart_rate") is not None:
            data["heart_rate_bpm"] = data["heart_rate"]

        if data.get("respiratory_rate") is None and data.get("respiratory_rate_bpm") is not None:
            data["respiratory_rate"] = data["respiratory_rate_bpm"]
        elif data.get("respiratory_rate_bpm") is None and data.get("respiratory_rate") is not None:
            data["respiratory_rate_bpm"] = data["respiratory_rate"]

        if data.get("systolic_bp") is None and data.get("systolic_bp_mmhg") is not None:
            data["systolic_bp"] = data["systolic_bp_mmhg"]
        elif data.get("systolic_bp_mmhg") is None and data.get("systolic_bp") is not None:
            data["systolic_bp_mmhg"] = data["systolic_bp"]

        if data.get("diastolic_bp") is None and data.get("diastolic_bp_mmhg") is not None:
            data["diastolic_bp"] = data["diastolic_bp_mmhg"]
        elif data.get("diastolic_bp_mmhg") is None and data.get("diastolic_bp") is not None:
            data["diastolic_bp_mmhg"] = data["diastolic_bp"]

        if data.get("spo2") is None and data.get("spo2_percent") is not None:
            data["spo2"] = data["spo2_percent"]
        elif data.get("spo2_percent") is None and data.get("spo2") is not None:
            data["spo2_percent"] = data["spo2"]

        if data.get("weight") is None and data.get("weight_kg") is not None:
            data["weight"] = data["weight_kg"]
        elif data.get("weight_kg") is None and data.get("weight") is not None:
            data["weight_kg"] = data["weight"]

        if data.get("height") is None and data.get("height_cm") is not None:
            data["height"] = data["height_cm"]
        elif data.get("height_cm") is None and data.get("height") is not None:
            data["height_cm"] = data["height"]

        if data.get("blood_glucose") is None and data.get("blood_glucose_mg_dl") is not None:
            data["blood_glucose"] = data["blood_glucose_mg_dl"]
        elif data.get("blood_glucose_mg_dl") is None and data.get("blood_glucose") is not None:
            data["blood_glucose_mg_dl"] = data["blood_glucose"]

        # Validate physiological boundaries
        temp = data.get("temperature")
        if temp is not None:
            if not (30.0 <= float(temp) <= 45.0):
                raise ValueError(f"Temperature {temp}°C is outside valid physiological boundary [30.0, 45.0]")

        hr = data.get("heart_rate")
        if hr is not None:
            if not (20 <= int(hr) <= 300):
                raise ValueError(f"Heart rate {hr} bpm is outside valid physiological boundary [20, 300]")

        rr = data.get("respiratory_rate")
        if rr is not None:
            if not (4 <= int(rr) <= 80):
                raise ValueError(f"Respiratory rate {rr} bpm is outside valid physiological boundary [4, 80]")

        sys_bp = data.get("systolic_bp")
        if sys_bp is not None:
            if not (40 <= int(sys_bp) <= 300):
                raise ValueError(f"Systolic BP {sys_bp} mmHg is outside valid boundary [40, 300]")

        dia_bp = data.get("diastolic_bp")
        if dia_bp is not None:
            if not (20 <= int(dia_bp) <= 200):
                raise ValueError(f"Diastolic BP {dia_bp} mmHg is outside valid boundary [20, 200]")

        if sys_bp is not None and dia_bp is not None:
            if int(sys_bp) <= int(dia_bp):
                raise ValueError("Systolic blood pressure must be greater than diastolic")

        spo2 = data.get("spo2")
        if spo2 is not None:
            if not (50.0 <= float(spo2) <= 100.0):
                raise ValueError(f"SpO2 {spo2}% is outside valid physiological boundary [50.0, 100.0]")

        w = data.get("weight")
        if w is not None:
            if not (0.5 <= float(w) <= 500.0):
                raise ValueError(f"Weight {w} kg is outside valid clinical boundary [0.5, 500.0]")

        h = data.get("height")
        if h is not None:
            if not (20.0 <= float(h) <= 300.0):
                raise ValueError(f"Height {h} cm is outside valid clinical boundary [20.0, 300.0]")

        bg = data.get("blood_glucose")
        if bg is not None:
            if not (10.0 <= float(bg) <= 1000.0):
                raise ValueError(f"Blood glucose {bg} mg/dL is outside valid clinical boundary [10.0, 1000.0]")

        # Ensure at least one observation field is populated
        measurable_fields = [temp, hr, rr, sys_bp, dia_bp, spo2, w, h, bg, data.get("notes")]
        if not any(f is not None for f in measurable_fields):
            raise ValueError("At least one physiological measurement must be provided")

        return data


class VitalsResponse(CamelModel):
    """Serialized representation of a single persisted patient vitals observation."""

    id: uuid.UUID
    patient_id: uuid.UUID
    recorded_at: datetime
    recorded_by_user_id: uuid.UUID | None = None
    hospital_id: uuid.UUID | None = None
    inpatient_admission_id: uuid.UUID | None = None
    admission_id: uuid.UUID | None = None
    encounter_id: uuid.UUID | None = None
    source: str = "MANUAL"

    temperature: float | None = None
    temperature_c: float | None = None
    heart_rate: int | None = None
    heart_rate_bpm: int | None = None
    respiratory_rate: int | None = None
    respiratory_rate_bpm: int | None = None
    systolic_bp: int | None = None
    systolic_bp_mmhg: int | None = None
    diastolic_bp: int | None = None
    diastolic_bp_mmhg: int | None = None
    spo2: float | None = None
    spo2_percent: float | None = None
    weight: float | None = None
    weight_kg: float | None = None
    height: float | None = None
    height_cm: float | None = None
    blood_glucose: float | None = None
    blood_glucose_mg_dl: float | None = None

    temperature_unit: str = "C"
    blood_pressure_unit: str = "mmHg"
    weight_unit: str = "kg"
    glucose_unit: str = "mg/dL"
    notes: str | None = None

    created_at: datetime
    updated_at: datetime

    bmi: float | None = None
    blood_pressure_display: str | None = None

    @model_validator(mode="before")
    @classmethod
    def populate_computed_fields(cls, data: Any) -> Any:
        if hasattr(data, "__dict__"):
            t = getattr(data, "temperature", None)
            hr = getattr(data, "heart_rate", None)
            rr = getattr(data, "respiratory_rate", None)
            sys_bp = getattr(data, "systolic_bp", None)
            dia_bp = getattr(data, "diastolic_bp", None)
            s2 = getattr(data, "spo2", None)
            w = getattr(data, "weight", None)
            h = getattr(data, "height", None)
            bg = getattr(data, "blood_glucose", None)
            adm = getattr(data, "inpatient_admission_id", None)

            bmi = None
            if w and h and h > 0:
                h_m = h / 100.0
                bmi = round(w / (h_m * h_m), 1)

            bp_disp = None
            if sys_bp is not None:
                bp_disp = f"{sys_bp}/{dia_bp} mmHg" if dia_bp is not None else f"{sys_bp} mmHg"

            return {
                "id": getattr(data, "id"),
                "patient_id": getattr(data, "patient_id"),
                "recorded_at": getattr(data, "recorded_at"),
                "recorded_by_user_id": getattr(data, "recorded_by_user_id", None),
                "hospital_id": getattr(data, "hospital_id", None),
                "inpatient_admission_id": adm,
                "admission_id": adm,
                "encounter_id": getattr(data, "encounter_id", None),
                "source": getattr(data, "source", "MANUAL"),
                "temperature": t,
                "temperature_c": t,
                "heart_rate": hr,
                "heart_rate_bpm": hr,
                "respiratory_rate": rr,
                "respiratory_rate_bpm": rr,
                "systolic_bp": sys_bp,
                "systolic_bp_mmhg": sys_bp,
                "diastolic_bp": dia_bp,
                "diastolic_bp_mmhg": dia_bp,
                "spo2": s2,
                "spo2_percent": s2,
                "weight": w,
                "weight_kg": w,
                "height": h,
                "height_cm": h,
                "blood_glucose": bg,
                "blood_glucose_mg_dl": bg,
                "temperature_unit": getattr(data, "temperature_unit", "C"),
                "blood_pressure_unit": getattr(data, "blood_pressure_unit", "mmHg"),
                "weight_unit": getattr(data, "weight_unit", "kg"),
                "glucose_unit": getattr(data, "glucose_unit", "mg/dL"),
                "notes": getattr(data, "notes", None),
                "created_at": getattr(data, "created_at"),
                "updated_at": getattr(data, "updated_at"),
                "bmi": bmi,
                "blood_pressure_display": bp_disp,
            }
        return data


class VitalsHistoryResponse(CamelModel):
    """Paginated collection of chronological vitals observations for a patient."""

    patient_id: uuid.UUID
    total_records: int
    items: list[VitalsResponse]
    device_integration_status: str = Field(
        "Not Connected",
        description="Truthful device connection indicator. Live streaming is not simulated.",
    )
