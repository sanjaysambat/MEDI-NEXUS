"""MediNexus AI API v2 - API v1 Router.

Provides root endpoint for /api/v1/ and mounts domain-specific routers.
"""

from fastapi import APIRouter

from app.api.v1.admin import router as admin_router
from app.api.v1.analytics import router as analytics_router
from app.api.v1.appointments import router as appointments_router
from app.api.v1.auth import router as auth_router
from app.api.v1.clinical_ai import router as clinical_ai_router
from app.api.v1.consents import router as consents_router
from app.api.v1.diagnostics import router as diagnostics_router
from app.api.v1.digital_twin import router as digital_twin_router
from app.api.v1.doctors import router as doctors_router
from app.api.v1.documents import router as documents_router
from app.api.v1.ehr import router as ehr_router
from app.api.v1.emergency import router as emergency_router
from app.api.v1.employee import router as employee_router
from app.api.v1.government import router as government_router
from app.api.v1.health import router as health_router
from app.api.v1.hospitals import router as hospitals_router
from app.api.v1.hr import router as hr_router
from app.api.v1.imaging import router as imaging_router
from app.api.v1.inpatient import router as inpatient_router
from app.api.v1.insurance import router as insurance_router
from app.api.v1.interoperability import router as interoperability_router
from app.api.v1.laboratory import router as laboratory_router
from app.api.v1.medical_ai import router as medical_ai_router
from app.api.v1.medical_records import router as medical_records_router
from app.api.v1.notifications import router as notifications_router
from app.api.v1.patients import router as patients_router
from app.api.v1.pharmacy import router as pharmacy_router
from app.api.v1.prescriptions import router as prescriptions_router
from app.api.v1.quality import router as quality_router
from app.api.v1.signaling import router as signaling_router
from app.api.v1.telemedicine import router as telemedicine_router
from app.api.v1.vitals import router as vitals_router
from app.api.v1.ai_assistant import router as ai_assistant_router
from app.api.v1.emar import router as emar_router
from app.api.v1.clinical_coding import router as clinical_coding_router
from app.api.v1.care_plans import router as care_plans_router
from app.api.v1.billing import router as billing_router
from app.api.v1.critical_values import router as critical_values_router
from app.api.v1.ot import router as ot_router
from app.api.v1.opd_queue import router as opd_queue_router
from app.api.v1.procurement import router as procurement_router
from app.api.v1.workforce import router as workforce_router
from app.api.v1.denials import router as denials_router
from app.api.v1.surveillance import router as surveillance_router
from app.api.v1.integrations import router as integrations_router
from app.api.v1.predictive_ai import router as predictive_ai_router

api_router = APIRouter()

# Mount authentication router
api_router.include_router(auth_router, prefix="/auth", tags=["Auth"])

# Mount patient domain router
api_router.include_router(patients_router, prefix="/patients", tags=["Patients"])

# Mount doctor domain router
api_router.include_router(doctors_router, prefix="/doctors", tags=["Doctors"])

# Mount appointments domain router
api_router.include_router(appointments_router, prefix="/appointments", tags=["Appointments"])

# Mount prescriptions domain router
api_router.include_router(prescriptions_router, prefix="/prescriptions", tags=["Prescriptions"])

# Mount pharmacy domain router
api_router.include_router(pharmacy_router, prefix="/pharmacy", tags=["Pharmacy"])

# Mount laboratories domain router
api_router.include_router(laboratory_router, prefix="/laboratories", tags=["Laboratories"])
api_router.include_router(laboratory_router, prefix="/laboratory", tags=["Laboratory"])

# Mount diagnostics domain router
api_router.include_router(diagnostics_router, prefix="/diagnostics", tags=["Diagnostics & Lab Orders"])
api_router.include_router(diagnostics_router, prefix="/laboratory", tags=["Laboratory Diagnostics Alias"])

# Mount EHR domain router
api_router.include_router(ehr_router, prefix="/ehr", tags=["Electronic Health Record (EHR)"])

# Mount medical records domain router
api_router.include_router(medical_records_router, prefix="/medical-records", tags=["Medical Records"])

# Mount Clinical AI & Decision Support router
api_router.include_router(clinical_ai_router, prefix="/clinical-ai", tags=["Clinical AI & Decision Support"])

# Mount Insurance & Claims Processing router
api_router.include_router(insurance_router, prefix="/insurance", tags=["Insurance & Claims Processing"])

# Mount Emergency & Critical Care Coordination router
api_router.include_router(emergency_router, prefix="/emergency", tags=["Emergency & Critical Care"])

# Mount Hospitals & Healthcare Facilities router
api_router.include_router(hospitals_router, prefix="/hospitals", tags=["Hospitals & Healthcare Facilities"])

# Mount Inpatient Care, Wards, Beds & Admissions router
api_router.include_router(inpatient_router, prefix="/inpatient", tags=["Inpatient Care & Bed Management"])

# Mount Government Healthcare & Public Schemes router
api_router.include_router(government_router, prefix="/government", tags=["Government Healthcare & Schemes"])

# Mount Medical Imaging & Radiology router
api_router.include_router(imaging_router, prefix="/imaging", tags=["Medical Imaging & Radiology"])
api_router.include_router(imaging_router, prefix="/xray", tags=["X-Ray Analysis Alias"])

# Mount Medical AI & Document Processing router
api_router.include_router(medical_ai_router, prefix="/medical-ai", tags=["Medical AI & Document Processing"])

# Mount Telemedicine & Secure Real-Time Communication router
api_router.include_router(telemedicine_router, prefix="/telemedicine", tags=["Telemedicine & Secure Communication"])
api_router.include_router(signaling_router, prefix="", tags=["Telemedicine WebRTC Signaling"])

# Mount Notifications, Communication & Event Delivery router
api_router.include_router(notifications_router, prefix="/notifications", tags=["Notifications & Communication"])

# Mount Analytics, Audit & Operational Intelligence router
api_router.include_router(analytics_router, prefix="/analytics", tags=["Analytics & Operational Intelligence"])

# Mount Patient Consent, Governance & Regulatory Compliance router (canonical + singular backward-compatible alias)
api_router.include_router(consents_router, prefix="/consents", tags=["Patient Consent & Governance"])
api_router.include_router(consents_router, prefix="/consent", tags=["Patient Consent (Alias)"])

# Mount Phase 6 Encrypted Medical Document Vault router
api_router.include_router(documents_router, prefix="/documents", tags=["Encrypted Medical Document Vault"])

# Mount Interoperability, External Data Exchange & ABDM-Ready router
api_router.include_router(
    interoperability_router,
    prefix="/interoperability",
    tags=["Interoperability & Data Exchange"],
)

# Mount Observability, Health & Reliability router
api_router.include_router(health_router)

# Mount Dedicated Patient Vitals Time-Series & Nurse Ingestion router
api_router.include_router(vitals_router, prefix="/vitals", tags=["Patient Vitals & Nurse Ingestion"])

# Mount Local Ollama Conversational AI Assistant & pgvector RAG Knowledge router
api_router.include_router(ai_assistant_router, prefix="/ai", tags=["Local AI Assistant & RAG"])

# Mount Read-Only Patient Digital Twin router
api_router.include_router(digital_twin_router, prefix="/digital-twin", tags=["Patient Digital Twin"])

# Mount Enterprise HR Admin, Employee Self-Service, Clinical Quality & Super Admin IAM routers
api_router.include_router(hr_router, prefix="/hr", tags=["HR Workforce & Credentialing"])
api_router.include_router(employee_router, prefix="/employee", tags=["Employee Self-Service"])
api_router.include_router(quality_router, prefix="/quality", tags=["Clinical Quality & CAPA"])
api_router.include_router(admin_router, prefix="/admin", tags=["Super Admin User IAM Governance"])

# Mount Phase 19 Core Clinical HMS routers (eMAR, Coding, Care Plans, Billing RCM, Critical Values)
api_router.include_router(emar_router, prefix="/emar", tags=["Electronic Medication Administration Record (eMAR)"])
api_router.include_router(clinical_coding_router, prefix="/clinical-coding", tags=["Structured Clinical Coding (ICD-10 / SNOMED CT / LOINC)"])
api_router.include_router(care_plans_router, prefix="/care-plans", tags=["Multidisciplinary Clinical Care Plans"])
api_router.include_router(billing_router, prefix="/billing", tags=["Billing & Revenue Cycle Management (RCM)"])
api_router.include_router(critical_values_router, prefix="/critical-values", tags=["Laboratory Critical Value Escalation"])

# Mount Phase 20 Hospital Operations & Workforce Management routers
api_router.include_router(ot_router, prefix="/ot", tags=["Operation Theatre Management"])
api_router.include_router(opd_queue_router, prefix="/opd-queue", tags=["OPD Queue Management"])
api_router.include_router(procurement_router, prefix="/procurement", tags=["Central Procurement & Inventory Integration"])
api_router.include_router(workforce_router, prefix="/workforce", tags=["HR Workforce & Payroll Management"])
api_router.include_router(denials_router, prefix="/denials", tags=["Insurance Denial Management"])
api_router.include_router(surveillance_router, prefix="/surveillance", tags=["Disease Surveillance (De-Identified)"])

# Mount Phase 21 Enterprise Integration, Jobs, HL7, DICOMweb & Observability router
api_router.include_router(integrations_router, prefix="/integrations", tags=["Enterprise Integrations, HL7, DICOMweb & Jobs"])

# Mount Phase 22 Predictive AI, Forecasting, Document Intelligence & Governance router
api_router.include_router(predictive_ai_router, prefix="/predictive-ai", tags=["Predictive AI, Forecasting & ML Governance"])




@api_router.get(
    "/",
    summary="API v1 Base Endpoint",
    description="Returns the current operational status of the MediNexus API v1 router.",
    response_model=dict[str, str],
)
async def api_v1_root() -> dict[str, str]:
    """Root endpoint for API v1."""
    return {
        "message": "MediNexus API v1",
        "status": "active",
    }
