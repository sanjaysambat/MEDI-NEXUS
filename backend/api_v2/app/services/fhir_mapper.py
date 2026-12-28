"""MediNexus AI API v2 - FHIR R4 Resource Mapper & Structural Validator.

Transforms MediNexus PostgreSQL models into standard-compliant FHIR R4 representations
with zero schema drift and deterministic output.
Performs strict structural validation without clinical database mutation.
"""

from datetime import date, datetime, timezone
import re
from typing import Any
import uuid

from app.models.appointment import Appointment, AppointmentStatus
from app.models.consent import Consent
from app.models.diagnostic_report import LabResult, MedicalReport
from app.models.doctor import DoctorProfile, VerificationStatus
from app.models.hospital import Hospital
from app.models.medical_record import MedicalRecord
from app.models.patient import PatientProfile
from app.models.prescription import Prescription
from app.models.user import User
from app.schemas.interoperability import (
    FHIRResourceType,
    FHIRValidationIssue,
    FHIRValidationResponse,
    STANDARD_INTEROPERABILITY_DISCLAIMER,
)


class FHIRResourceMapper:
    """Deterministic mapper converting internal domain models to FHIR R4 structures."""

    @staticmethod
    def _iso_datetime(dt: datetime | None) -> str | None:
        """Standardize datetime to UTC ISO-8601 string."""
        if not dt:
            return None
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.isoformat()

    @staticmethod
    def _iso_date(d: date | datetime | None) -> str | None:
        """Standardize date to YYYY-MM-DD string."""
        if not d:
            return None
        if isinstance(d, datetime):
            return d.date().isoformat()
        return d.isoformat()

    # -------------------------------------------------------------------------
    # 1. Patient Mapping
    # -------------------------------------------------------------------------

    @classmethod
    def map_patient(
        cls, patient_profile: PatientProfile, user: User | None = None
    ) -> dict[str, Any]:
        """Map PatientProfile and User models to FHIR Patient resource."""
        telecom: list[dict[str, Any]] = []
        name_entry: dict[str, Any] = {
            "use": "official",
            "text": user.full_name if (user and user.full_name) else "Patient",
        }
        if user and user.full_name:
            parts = user.full_name.split()
            if len(parts) > 1:
                name_entry["family"] = parts[-1]
                name_entry["given"] = parts[:-1]
            else:
                name_entry["given"] = parts

        if user and user.phone:
            telecom.append({"system": "phone", "value": user.phone, "use": "mobile"})
        if user and user.email:
            telecom.append({"system": "email", "value": user.email, "use": "home"})

        address: list[dict[str, Any]] = []
        if any([patient_profile.address, patient_profile.city, patient_profile.state, patient_profile.country]):
            address_entry: dict[str, Any] = {"use": "home"}
            if patient_profile.address:
                address_entry["line"] = [patient_profile.address]
            if patient_profile.city:
                address_entry["city"] = patient_profile.city
            if patient_profile.state:
                address_entry["state"] = patient_profile.state
            if patient_profile.country:
                address_entry["country"] = patient_profile.country
            address.append(address_entry)

        # Standardize gender to FHIR vocabulary (male | female | other | unknown)
        gender_raw = (patient_profile.gender or "").strip().lower()
        if gender_raw in {"male", "m"}:
            gender = "male"
        elif gender_raw in {"female", "f"}:
            gender = "female"
        elif gender_raw in {"other", "o"}:
            gender = "other"
        else:
            gender = "unknown"

        return {
            "resourceType": "Patient",
            "id": str(patient_profile.id),
            "identifier": [
                {
                    "system": "https://medinexus.org/fhir/patient",
                    "value": str(patient_profile.id),
                }
            ],
            "active": user.is_active if user else True,
            "name": [name_entry],
            "telecom": telecom,
            "gender": gender,
            "birthDate": cls._iso_date(patient_profile.date_of_birth),
            "address": address,
        }

    # -------------------------------------------------------------------------
    # 2. Practitioner Mapping
    # -------------------------------------------------------------------------

    @classmethod
    def map_practitioner(
        cls, doctor_profile: DoctorProfile, user: User | None = None
    ) -> dict[str, Any]:
        """Map DoctorProfile and User models to FHIR Practitioner resource."""
        full_name = user.full_name if (user and user.full_name) else "Physician"
        qualifications: list[dict[str, Any]] = []
        if doctor_profile.qualification:
            qualifications.append(
                {
                    "code": {
                        "coding": [{"code": doctor_profile.qualification}],
                        "text": doctor_profile.qualification,
                    }
                }
            )

        identifiers: list[dict[str, Any]] = [
            {
                "system": "https://medinexus.org/fhir/practitioner",
                "value": str(doctor_profile.id),
            }
        ]
        if doctor_profile.registration_number:
            identifiers.append(
                {
                    "system": "https://nmc.org.in/medical-council-registration",
                    "value": doctor_profile.registration_number,
                }
            )

        return {
            "resourceType": "Practitioner",
            "id": str(doctor_profile.id),
            "identifier": identifiers,
            "active": doctor_profile.verification == VerificationStatus.VERIFIED,
            "name": [
                {
                    "use": "official",
                    "text": full_name if full_name.startswith("Dr.") else f"Dr. {full_name}",
                    "prefix": ["Dr."],
                }
            ],
            "qualification": qualifications,
        }

    # -------------------------------------------------------------------------
    # 3. Organization Mapping
    # -------------------------------------------------------------------------

    @classmethod
    def map_organization(cls, hospital: Hospital) -> dict[str, Any]:
        """Map Hospital model to FHIR Organization resource."""
        telecom: list[dict[str, Any]] = []
        if hospital.contact_phone:
            telecom.append({"system": "phone", "value": hospital.contact_phone, "use": "work"})
        if hospital.contact_email:
            telecom.append({"system": "email", "value": hospital.contact_email, "use": "work"})

        address: list[dict[str, Any]] = []
        if any([hospital.address, hospital.city, hospital.state, hospital.postal_code]):
            addr_entry: dict[str, Any] = {"use": "work"}
            if hospital.address:
                addr_entry["line"] = [hospital.address]
            if hospital.city:
                addr_entry["city"] = hospital.city
            if hospital.state:
                addr_entry["state"] = hospital.state
            if hospital.postal_code:
                addr_entry["postalCode"] = hospital.postal_code
            address.append(addr_entry)

        return {
            "resourceType": "Organization",
            "id": str(hospital.id),
            "identifier": [
                {
                    "system": "https://medinexus.org/fhir/organization",
                    "value": str(hospital.id),
                }
            ],
            "active": hospital.is_active,
            "name": hospital.name,
            "telecom": telecom,
            "address": address,
        }

    # -------------------------------------------------------------------------
    # 4. Appointment Mapping
    # -------------------------------------------------------------------------

    @classmethod
    def map_appointment(
        cls,
        appointment: Appointment,
        patient_profile_id: uuid.UUID,
        doctor_profile_id: uuid.UUID,
    ) -> dict[str, Any]:
        """Map Appointment model to FHIR Appointment resource."""
        status_map = {
            AppointmentStatus.PENDING: "proposed",
            AppointmentStatus.CONFIRMED: "booked",
            AppointmentStatus.CHECKED_IN: "arrived",
            AppointmentStatus.IN_PROGRESS: "arrived",
            AppointmentStatus.COMPLETED: "fulfilled",
            AppointmentStatus.CANCELLED: "cancelled",
            AppointmentStatus.NO_SHOW: "noshow",
            AppointmentStatus.RESCHEDULED: "booked",
        }
        fhir_status = status_map.get(appointment.status, "booked")

        return {
            "resourceType": "Appointment",
            "id": str(appointment.id),
            "status": fhir_status,
            "serviceType": [
                {
                    "coding": [{"code": appointment.appointment_type}],
                    "text": appointment.appointment_type,
                }
            ],
            "start": cls._iso_datetime(appointment.start_time),
            "end": cls._iso_datetime(appointment.end_time),
            "participant": [
                {
                    "actor": {"reference": f"Patient/{patient_profile_id}"},
                    "status": "accepted",
                },
                {
                    "actor": {"reference": f"Practitioner/{doctor_profile_id}"},
                    "status": "accepted",
                },
            ],
            "description": appointment.reason or "Clinical Consultation",
        }

    # -------------------------------------------------------------------------
    # 5. Observation Mapping
    # -------------------------------------------------------------------------

    @classmethod
    def map_observation(
        cls,
        record: MedicalRecord | LabResult,
        patient_profile_id: uuid.UUID,
    ) -> dict[str, Any]:
        """Map MedicalRecord or LabResult model to FHIR Observation resource."""
        if isinstance(record, LabResult):
            return {
                "resourceType": "Observation",
                "id": str(record.id),
                "status": "final" if record.status == "verified" else "preliminary",
                "category": [
                    {
                        "coding": [
                            {
                                "system": "http://terminology.hl7.org/CodeSystem/observation-category",
                                "code": "laboratory",
                                "display": "Laboratory",
                            }
                        ]
                    }
                ],
                "code": {"text": "Diagnostic Test Parameter"},
                "subject": {"reference": f"Patient/{patient_profile_id}"},
                "valueString": record.result_value,
                "referenceRange": [{"text": record.reference_range}] if record.reference_range else [],
                "effectiveDateTime": cls._iso_datetime(record.created_at),
            }
        else:
            return {
                "resourceType": "Observation",
                "id": str(record.id),
                "status": "final",
                "category": [
                    {
                        "coding": [
                            {
                                "system": "http://terminology.hl7.org/CodeSystem/observation-category",
                                "code": "exam",
                                "display": "Exam",
                            }
                        ]
                    }
                ],
                "code": {"text": record.title},
                "subject": {"reference": f"Patient/{patient_profile_id}"},
                "valueString": record.description or record.clinical_notes,
                "effectiveDateTime": cls._iso_datetime(record.created_at),
            }

    # -------------------------------------------------------------------------
    # 6. DiagnosticReport Mapping
    # -------------------------------------------------------------------------

    @classmethod
    def map_diagnostic_report(
        cls, report: MedicalReport, patient_profile_id: uuid.UUID
    ) -> dict[str, Any]:
        """Map MedicalReport model to FHIR DiagnosticReport resource."""
        performers: list[dict[str, Any]] = []
        if report.doctor_id:
            performers.append({"reference": f"Practitioner/{report.doctor_id}"})

        return {
            "resourceType": "DiagnosticReport",
            "id": str(report.id),
            "status": "final" if report.status in {"completed", "verified"} else "preliminary",
            "category": [
                {
                    "coding": [
                        {
                            "system": "http://terminology.hl7.org/CodeSystem/v2-0074",
                            "code": "LAB",
                            "display": "Laboratory",
                        }
                    ]
                }
            ],
            "code": {"text": report.report_type},
            "subject": {"reference": f"Patient/{patient_profile_id}"},
            "performer": performers,
            "conclusion": report.report_text,
            "issued": cls._iso_datetime(report.created_at),
        }

    # -------------------------------------------------------------------------
    # 7. MedicationRequest Mapping
    # -------------------------------------------------------------------------

    @classmethod
    def map_medication_request(
        cls, prescription: Prescription, patient_profile_id: uuid.UUID
    ) -> dict[str, Any]:
        """Map Prescription model to FHIR MedicationRequest resource."""
        dosage_instructions: list[dict[str, Any]] = []
        item_text_list: list[str] = []

        if hasattr(prescription, "items") and prescription.items:
            for it in prescription.items:
                med_name = (
                    it.medicine.name
                    if hasattr(it, "medicine") and it.medicine
                    else "Prescribed Medication"
                )
                item_text_list.append(med_name)
                dosage_instructions.append(
                    {
                        "text": f"{med_name}: {it.dosage or ''} {it.frequency or ''} for {it.duration or ''}".strip(),
                        "route": {"text": it.route} if it.route else None,
                        "patientInstruction": it.instructions,
                    }
                )

        med_text = ", ".join(item_text_list) if item_text_list else (prescription.notes or "Prescription Order")

        return {
            "resourceType": "MedicationRequest",
            "id": str(prescription.id),
            "status": "active" if prescription.status == "active" else "completed",
            "intent": "order",
            "medicationCodeableConcept": {"text": med_text},
            "subject": {"reference": f"Patient/{patient_profile_id}"},
            "requester": {"reference": f"Practitioner/{prescription.doctor_id}"},
            "dosageInstruction": dosage_instructions,
            "authoredOn": cls._iso_datetime(prescription.issued_at or prescription.created_at),
        }

    # -------------------------------------------------------------------------
    # 8. Encounter Mapping
    # -------------------------------------------------------------------------

    @classmethod
    def map_encounter(
        cls, record: MedicalRecord | Appointment, patient_profile_id: uuid.UUID
    ) -> dict[str, Any]:
        """Map MedicalRecord or Appointment model to FHIR Encounter resource."""
        if isinstance(record, Appointment):
            practitioners = [{"individual": {"reference": f"Practitioner/{record.doctor_id}"}}]
            period = {
                "start": cls._iso_datetime(record.start_time),
                "end": cls._iso_datetime(record.end_time),
            }
            reasons = [{"text": record.reason or "Clinical Consultation"}]
            status = "finished" if record.status == AppointmentStatus.COMPLETED else "in-progress"
            rec_id = str(record.id)
        else:
            practitioners = []
            if record.doctor_id:
                practitioners.append({"individual": {"reference": f"Practitioner/{record.doctor_id}"}})
            period = {
                "start": cls._iso_datetime(record.created_at),
                "end": cls._iso_datetime(record.updated_at),
            }
            reasons = [{"text": record.title}]
            if record.diagnosis_notes:
                reasons.append({"text": record.diagnosis_notes})
            status = "finished"
            rec_id = str(record.id)

        return {
            "resourceType": "Encounter",
            "id": rec_id,
            "status": status,
            "class": {
                "system": "http://terminology.hl7.org/CodeSystem/v3-ActCode",
                "code": "AMB",
                "display": "ambulatory",
            },
            "subject": {"reference": f"Patient/{patient_profile_id}"},
            "participant": practitioners,
            "period": period,
            "reasonCode": reasons,
        }

    # -------------------------------------------------------------------------
    # 9. Consent Mapping
    # -------------------------------------------------------------------------

    @classmethod
    def map_consent(cls, consent: Consent, patient_profile_id: uuid.UUID) -> dict[str, Any]:
        """Map Consent model to FHIR Consent resource."""
        is_active = bool(consent.granted and consent.revoked_at is None)
        return {
            "resourceType": "Consent",
            "id": str(consent.id),
            "status": "active" if is_active else "inactive",
            "scope": {
                "coding": [
                    {
                        "system": "http://terminology.hl7.org/CodeSystem/consentscope",
                        "code": "patient-privacy",
                        "display": "Privacy Consent",
                    }
                ]
            },
            "category": [{"text": consent.consent_type}],
            "patient": {"reference": f"Patient/{patient_profile_id}"},
            "dateTime": cls._iso_datetime(consent.granted_at or consent.created_at),
            "provision": {
                "type": "permit" if consent.granted else "deny",
                "period": {
                    "start": cls._iso_datetime(consent.granted_at),
                    "end": cls._iso_datetime(consent.revoked_at),
                },
            },
        }

    @classmethod
    def _build_meta(
        cls, *, version: int | str = 1, last_updated: datetime | None = None
    ) -> dict[str, Any]:
        meta: dict[str, Any] = {
            "versionId": str(version),
            "profile": ["http://hl7.org/fhir/StructureDefinition/DomainResource"],
        }
        if last_updated is not None:
            meta["lastUpdated"] = cls._iso_datetime(last_updated)
        return meta

    # -------------------------------------------------------------------------
    # 9b. CarePlan Mapping (Phase 21)
    # -------------------------------------------------------------------------

    @classmethod
    def map_care_plan(cls, care_plan: Any, patient_profile_id: uuid.UUID) -> dict[str, Any]:
        """Map ClinicalCarePlan and its CarePlanItems to FHIR R4 CarePlan resource."""
        status_map = {
            "DRAFT": "draft",
            "ACTIVE": "active",
            "ON_HOLD": "on-hold",
            "COMPLETED": "completed",
            "CANCELLED": "revoked",
        }
        raw_status = str(getattr(care_plan, "status", "ACTIVE")).upper()
        activities = []
        for itm in (getattr(care_plan, "items", None) or []):
            activities.append(
                {
                    "detail": {
                        "kind": "Task",
                        "code": {"text": getattr(itm, "title", "Care Plan Activity")},
                        "status": "completed" if str(getattr(itm, "status", "")).upper() == "COMPLETED" else "in-progress",
                        "description": getattr(itm, "description", None) or getattr(itm, "clinical_goal", None),
                    }
                }
            )
        return {
            "resourceType": "CarePlan",
            "id": str(care_plan.id),
            "meta": cls._build_meta(
                version=getattr(care_plan, "version", 1),
                last_updated=getattr(care_plan, "updated_at", None),
            ),
            "status": status_map.get(raw_status, "active"),
            "intent": "plan",
            "title": getattr(care_plan, "title", "Multidisciplinary Care Plan"),
            "description": getattr(care_plan, "clinical_summary", None) or getattr(care_plan, "summary", None),
            "subject": {"reference": f"Patient/{patient_profile_id}"},
            "period": {
                "start": cls._iso_date(getattr(care_plan, "start_date", None)),
                "end": cls._iso_date(getattr(care_plan, "review_date", None) or getattr(care_plan, "target_review_date", None)),
            },
            "activity": activities,
        }

    # -------------------------------------------------------------------------
    # 10. Bundle Mapping
    # -------------------------------------------------------------------------

    @classmethod
    def map_bundle(
        cls, resources: list[dict[str, Any]], bundle_id: str | None = None
    ) -> dict[str, Any]:
        """Package multiple FHIR resources into a deterministic FHIR Bundle."""
        bid = bundle_id or str(uuid.uuid4())
        entries: list[dict[str, Any]] = []
        for r in resources:
            rid = r.get("id", str(uuid.uuid4()))
            rtype = r.get("resourceType", "Resource")
            entries.append(
                {
                    "fullUrl": f"urn:uuid:{rid}",
                    "resource": r,
                }
            )

        return {
            "resourceType": "Bundle",
            "id": bid,
            "type": "collection",
            "total": len(entries),
            "entry": entries,
        }

    # -------------------------------------------------------------------------
    # Structural Validator
    # -------------------------------------------------------------------------

    @classmethod
    def validate_resource(cls, resource: Any) -> FHIRValidationResponse:
        """Perform strict structural validation on a candidate FHIR resource.
        
        Zero clinical database mutation is performed.
        """
        issues: list[FHIRValidationIssue] = []

        if not isinstance(resource, dict):
            return FHIRValidationResponse(
                valid=False,
                resource_type="Unknown",
                resource_id=None,
                status="REJECTED",
                issues=[
                    FHIRValidationIssue(
                        severity="error",
                        code="invalid-json",
                        diagnostics="Resource payload must be a JSON object",
                        location=["/"],
                    )
                ],
                disclaimer=STANDARD_INTEROPERABILITY_DISCLAIMER,
            )

        resource_type = resource.get("resourceType")
        supported_types = {t.value for t in FHIRResourceType}

        if not resource_type or resource_type not in supported_types:
            issues.append(
                FHIRValidationIssue(
                    severity="error",
                    code="invalid-resource-type",
                    diagnostics=f"resourceType is required and must be one of: {sorted(list(supported_types))}",
                    location=["/resourceType"],
                )
            )
            return FHIRValidationResponse(
                valid=False,
                resource_type=str(resource_type or "Unknown"),
                resource_id=resource.get("id"),
                status="REJECTED",
                issues=issues,
                disclaimer=STANDARD_INTEROPERABILITY_DISCLAIMER,
            )

        resource_id = resource.get("id")
        if not resource_id or not isinstance(resource_id, str):
            issues.append(
                FHIRValidationIssue(
                    severity="error",
                    code="missing-id",
                    diagnostics="Resource must have a valid non-empty string identifier ('id')",
                    location=["/id"],
                )
            )
        elif len(resource_id) > 64 or not re.match(r"^[A-Za-z0-9\-\.]+$", resource_id):
            issues.append(
                FHIRValidationIssue(
                    severity="error",
                    code="invalid-id-format",
                    diagnostics="Resource 'id' must contain only alphanumeric characters, dashes, or dots (max 64 chars)",
                    location=["/id"],
                )
            )

        # Reference validation helper
        def _check_reference(ref_val: Any, loc: str) -> None:
            if isinstance(ref_val, dict) and "reference" in ref_val:
                ref_str = ref_val["reference"]
                if not isinstance(ref_str, str) or "/" not in ref_str:
                    issues.append(
                        FHIRValidationIssue(
                            severity="error",
                            code="malformed-reference",
                            diagnostics=f"Reference '{ref_str}' is malformed; expected '<ResourceType>/<id>'",
                            location=[loc],
                        )
                    )
                else:
                    parts = ref_str.split("/", 1)
                    if parts[0] not in supported_types:
                        issues.append(
                            FHIRValidationIssue(
                                severity="warning",
                                code="unknown-target-type",
                                diagnostics=f"Reference target type '{parts[0]}' is not a standard recognized profile",
                                location=[loc],
                            )
                        )

        # Resource specific structural checks
        if resource_type == "Patient":
            if "name" in resource and not isinstance(resource["name"], list):
                issues.append(
                    FHIRValidationIssue(
                        severity="error",
                        code="invalid-field",
                        diagnostics="'name' must be an array of HumanName objects",
                        location=["/name"],
                    )
                )
            if "birthDate" in resource and resource["birthDate"] is not None:
                if not re.match(r"^\d{4}-\d{2}-\d{2}$", str(resource["birthDate"])):
                    issues.append(
                        FHIRValidationIssue(
                            severity="error",
                            code="invalid-date",
                            diagnostics="'birthDate' must follow format YYYY-MM-DD",
                            location=["/birthDate"],
                        )
                    )
            if "gender" in resource and resource["gender"] is not None:
                if resource["gender"] not in {"male", "female", "other", "unknown"}:
                    issues.append(
                        FHIRValidationIssue(
                            severity="error",
                            code="invalid-gender",
                            diagnostics="'gender' must be one of: male, female, other, unknown",
                            location=["/gender"],
                        )
                    )

        elif resource_type == "Practitioner":
            if "name" in resource and not isinstance(resource["name"], list):
                issues.append(
                    FHIRValidationIssue(
                        severity="error",
                        code="invalid-field",
                        diagnostics="'name' must be an array of HumanName objects",
                        location=["/name"],
                    )
                )

        elif resource_type == "Organization":
            if not resource.get("name"):
                issues.append(
                    FHIRValidationIssue(
                        severity="error",
                        code="missing-field",
                        diagnostics="'name' is required for Organization",
                        location=["/name"],
                    )
                )

        elif resource_type == "Appointment":
            valid_statuses = {
                "proposed", "pending", "booked", "arrived", "fulfilled",
                "cancelled", "noshow", "entered-in-error", "checked-in", "waitlist",
            }
            if resource.get("status") not in valid_statuses:
                issues.append(
                    FHIRValidationIssue(
                        severity="error",
                        code="invalid-status",
                        diagnostics=f"Appointment status '{resource.get('status')}' must be one of {sorted(list(valid_statuses))}",
                        location=["/status"],
                    )
                )
            participants = resource.get("participant", [])
            if not isinstance(participants, list) or len(participants) == 0:
                issues.append(
                    FHIRValidationIssue(
                        severity="error",
                        code="missing-participant",
                        diagnostics="Appointment must specify at least one participant",
                        location=["/participant"],
                    )
                )
            for idx, part in enumerate(participants):
                _check_reference(part.get("actor"), f"/participant/{idx}/actor")

        elif resource_type == "Observation":
            if not resource.get("status"):
                issues.append(
                    FHIRValidationIssue(
                        severity="error",
                        code="missing-field",
                        diagnostics="'status' is required for Observation",
                        location=["/status"],
                    )
                )
            if not resource.get("code"):
                issues.append(
                    FHIRValidationIssue(
                        severity="error",
                        code="missing-field",
                        diagnostics="'code' is required for Observation",
                        location=["/code"],
                    )
                )
            _check_reference(resource.get("subject"), "/subject")

        elif resource_type == "DiagnosticReport":
            if not resource.get("status"):
                issues.append(
                    FHIRValidationIssue(
                        severity="error",
                        code="missing-field",
                        diagnostics="'status' is required for DiagnosticReport",
                        location=["/status"],
                    )
                )
            if not resource.get("code"):
                issues.append(
                    FHIRValidationIssue(
                        severity="error",
                        code="missing-field",
                        diagnostics="'code' is required for DiagnosticReport",
                        location=["/code"],
                    )
                )
            _check_reference(resource.get("subject"), "/subject")

        elif resource_type == "MedicationRequest":
            if not resource.get("status"):
                issues.append(
                    FHIRValidationIssue(
                        severity="error",
                        code="missing-field",
                        diagnostics="'status' is required for MedicationRequest",
                        location=["/status"],
                    )
                )
            if not resource.get("intent"):
                issues.append(
                    FHIRValidationIssue(
                        severity="error",
                        code="missing-field",
                        diagnostics="'intent' is required for MedicationRequest",
                        location=["/intent"],
                    )
                )
            _check_reference(resource.get("subject"), "/subject")
            _check_reference(resource.get("requester"), "/requester")

        elif resource_type == "Encounter":
            if not resource.get("status"):
                issues.append(
                    FHIRValidationIssue(
                        severity="error",
                        code="missing-field",
                        diagnostics="'status' is required for Encounter",
                        location=["/status"],
                    )
                )
            _check_reference(resource.get("subject"), "/subject")

        elif resource_type == "Consent":
            if not resource.get("status"):
                issues.append(
                    FHIRValidationIssue(
                        severity="error",
                        code="missing-field",
                        diagnostics="'status' is required for Consent",
                        location=["/status"],
                    )
                )
            _check_reference(resource.get("patient"), "/patient")

        elif resource_type == "CarePlan":
            valid_cp_statuses = {"draft", "active", "on-hold", "revoked", "completed", "entered-in-error", "unknown"}
            if resource.get("status") not in valid_cp_statuses:
                issues.append(
                    FHIRValidationIssue(
                        severity="error",
                        code="invalid-status",
                        diagnostics=f"CarePlan status '{resource.get('status')}' must be one of {sorted(valid_cp_statuses)}",
                        location=["/status"],
                    )
                )
            if not resource.get("intent"):
                issues.append(
                    FHIRValidationIssue(
                        severity="error",
                        code="missing-field",
                        diagnostics="'intent' is required for CarePlan",
                        location=["/intent"],
                    )
                )
            if not resource.get("subject"):
                issues.append(
                    FHIRValidationIssue(
                        severity="error",
                        code="missing-field",
                        diagnostics="'subject' Patient reference is required for CarePlan",
                        location=["/subject"],
                    )
                )
            _check_reference(resource.get("subject"), "/subject")

        elif resource_type == "Bundle":
            entries = resource.get("entry")
            if entries is not None and not isinstance(entries, list):
                issues.append(
                    FHIRValidationIssue(
                        severity="error",
                        code="invalid-field",
                        diagnostics="'entry' must be an array of BundleEntry objects",
                        location=["/entry"],
                    )
                )

        has_errors = any(i.severity == "error" for i in issues)
        return FHIRValidationResponse(
            valid=not has_errors,
            resource_type=resource_type,
            resource_id=resource.get("id"),
            status="ACCEPTED" if not has_errors else "REJECTED",
            issues=issues,
            disclaimer=STANDARD_INTEROPERABILITY_DISCLAIMER,
        )
