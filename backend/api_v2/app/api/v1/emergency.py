"""MediNexus AI API v2 - Emergency & Critical Care Coordination Router.

Provides secure REST endpoints for:
- Patient emergency clinical safety profile and ranked emergency contacts
- Audited break-glass emergency clinician access with rate limiting and 15-minute TTL
- Emergency hospital discovery with geospatial proximity calculations
- Verified ambulance service directory with staleness tracking and CAD dispatch disclaimer
- Blood bank and component availability directory with freshness checks
- Administrative resource registration and inventory updates
- Operational emergency summary metrics
"""

import uuid

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import get_current_user, require_roles
from app.db.session import get_db
from app.models.user import Role, User
from app.schemas.emergency import (
    AmbulanceResourceIn,
    AmbulanceResourceListResponse,
    AmbulanceResourceOut,
    AmbulanceResourcePatch,
    BloodAvailabilityIn,
    BloodAvailabilityOut,
    BloodBankIn,
    BloodBankListResponse,
    BloodBankOut,
    BreakGlassRequest,
    EmergencyAccessGrantOut,
    EmergencyAccessProfileOut,
    EmergencyHospitalListResponse,
    EmergencyProfileOut,
    EmergencyProfileUpdate,
    EmergencySummaryOut,
)
from app.services.emergency import EmergencyService
from app.schemas.emergency_field import (
    FieldAssessmentCreateIn,
    FieldAssessmentOut,
    FieldAssessmentUpdateIn,
    FieldTriageReassessIn,
    FieldVitalsRecordIn,
    FieldVitalsWithAlertsOut,
    HandoverAcknowledgeIn,
    HandoverCreateIn,
    HandoverRejectIn,
    HandoverUpdateIn,
    HospitalHandoverOut,
    PatientEmergencyFieldSummaryOut,
)
from app.services.emergency_field import EmergencyFieldService

router = APIRouter()


# ---------------------------------------------------------------------------
# 1. Emergency Hospitals Discovery
# ---------------------------------------------------------------------------


@router.get(
    "/hospitals",
    response_model=EmergencyHospitalListResponse,
    summary="Discover emergency hospital facilities",
    description="Returns accredited healthcare facilities offering active emergency services with distance calculations.",
)
async def list_emergency_hospitals(
    page: int = Query(1, ge=1, description="Page number"),
    limit: int = Query(20, ge=1, le=100, description="Items per page"),
    search: str | None = Query(None, description="Search by hospital name, city, or address"),
    city: str | None = Query(None, description="Filter by city"),
    state: str | None = Query(None, description="Filter by state"),
    department: str | None = Query(None, description="Filter by department / specialty"),
    latitude: float | None = Query(None, ge=-90.0, le=90.0, description="Client latitude for proximity calculation"),
    longitude: float | None = Query(None, ge=-180.0, le=180.0, description="Client longitude for proximity calculation"),
    radius_km: float | None = Query(None, gt=0.0, description="Maximum distance radius in kilometers"),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> EmergencyHospitalListResponse:
    service = EmergencyService(db)
    return await service.hospitals(
        page=page,
        limit=limit,
        search=search,
        city=city,
        state=state,
        department=department,
        latitude=latitude,
        longitude=longitude,
        radius_km=radius_km,
    )


# ---------------------------------------------------------------------------
# 2. Ambulance Resource Directory
# ---------------------------------------------------------------------------


@router.get(
    "/ambulances",
    response_model=AmbulanceResourceListResponse,
    summary="Search ambulance services directory",
    description="Returns verified ambulance service providers with staleness tracking and official dispatch notices.",
)
async def list_ambulances(
    page: int = Query(1, ge=1, description="Page number"),
    limit: int = Query(20, ge=1, le=100, description="Items per page"),
    city: str | None = Query(None, description="Filter by city"),
    service_type: str | None = Query(None, description="Filter by ALS / BLS / Critical Care"),
    availability_status: str | None = Query(None, description="Filter by availability status"),
    latitude: float | None = Query(None, ge=-90.0, le=90.0, description="Client latitude for proximity"),
    longitude: float | None = Query(None, ge=-180.0, le=180.0, description="Client longitude for proximity"),
    radius_km: float | None = Query(None, gt=0.0, description="Maximum radius in kilometers"),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> AmbulanceResourceListResponse:
    service = EmergencyService(db)
    return await service.ambulances(
        page=page,
        limit=limit,
        city=city,
        service_type=service_type,
        availability_status=availability_status,
        latitude=latitude,
        longitude=longitude,
        radius_km=radius_km,
    )


# ---------------------------------------------------------------------------
# 3. Blood Bank Directory & Availability
# ---------------------------------------------------------------------------


@router.get(
    "/blood-banks",
    response_model=BloodBankListResponse,
    summary="Discover blood banks and component inventory",
    description="Returns accredited blood banks with matching component availability and freshness tracking.",
)
async def list_blood_banks(
    page: int = Query(1, ge=1, description="Page number"),
    limit: int = Query(20, ge=1, le=100, description="Items per page"),
    city: str | None = Query(None, description="Filter by city"),
    blood_group: str | None = Query(None, description="Filter by blood group (e.g. O+, A-)"),
    component_type: str | None = Query(None, description="Filter by component (e.g. Packed RBC, Platelets)"),
    availability_status: str | None = Query(None, description="Filter by availability status"),
    latitude: float | None = Query(None, ge=-90.0, le=90.0, description="Client latitude for proximity"),
    longitude: float | None = Query(None, ge=-180.0, le=180.0, description="Client longitude for proximity"),
    radius_km: float | None = Query(None, gt=0.0, description="Maximum radius in kilometers"),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> BloodBankListResponse:
    service = EmergencyService(db)
    return await service.blood_banks(
        page=page,
        limit=limit,
        city=city,
        blood_group=blood_group,
        component_type=component_type,
        availability_status=availability_status,
        latitude=latitude,
        longitude=longitude,
        radius_km=radius_km,
    )


@router.get(
    "/blood-banks/{bank_id}/availability",
    response_model=list[BloodAvailabilityOut],
    summary="Get blood bank component inventory",
    description="Returns component inventory and staleness markers for a specific blood bank facility.",
)
async def get_blood_bank_availability(
    bank_id: uuid.UUID,
    blood_group: str | None = Query(None, description="Filter by blood group"),
    component_type: str | None = Query(None, description="Filter by component type"),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[BloodAvailabilityOut]:
    service = EmergencyService(db)
    return await service.blood_bank_availability(
        bank_id=bank_id,
        blood_group=blood_group,
        component_type=component_type,
    )


# ---------------------------------------------------------------------------
# 4. Patient Emergency Profile
# ---------------------------------------------------------------------------


@router.get(
    "/profile",
    response_model=EmergencyProfileOut,
    summary="Get patient emergency safety profile",
    description="Returns allergies, medications, major conditions, blood group, and ranked emergency contacts.",
)
async def get_emergency_profile(
    patient_id: uuid.UUID | None = Query(None, description="Target patient UUID (required for non-patient users)"),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> EmergencyProfileOut:
    service = EmergencyService(db)
    return await service.get_emergency_profile(user=current_user, patient_id=patient_id)


@router.post(
    "/profile",
    response_model=EmergencyProfileOut,
    summary="Create or replace patient emergency safety profile",
    description="Registers emergency clinical info and ranked emergency contacts (priorities 1-5).",
)
async def create_or_replace_emergency_profile(
    data: EmergencyProfileUpdate,
    patient_id: uuid.UUID | None = Query(None, description="Target patient profile UUID (Admin only)"),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> EmergencyProfileOut:
    service = EmergencyService(db)
    return await service.update_emergency_profile(user=current_user, data=data, patient_id=patient_id)


@router.patch(
    "/profile",
    response_model=EmergencyProfileOut,
    summary="Update patient emergency safety profile",
    description="Partially updates emergency clinical safety info and contacts.",
)
async def patch_emergency_profile(
    data: EmergencyProfileUpdate,
    patient_id: uuid.UUID | None = Query(None, description="Target patient profile UUID (Admin only)"),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> EmergencyProfileOut:
    service = EmergencyService(db)
    return await service.update_emergency_profile(user=current_user, data=data, patient_id=patient_id)


# ---------------------------------------------------------------------------
# 5. Break-Glass Emergency Access
# ---------------------------------------------------------------------------


@router.post(
    "/access",
    response_model=EmergencyAccessGrantOut,
    status_code=status.HTTP_201_CREATED,
    summary="Request break-glass emergency profile access",
    description="Grants verified clinicians a 15-minute emergency access grant with mandatory clinical justification and rate limits.",
)
async def request_break_glass_access(
    data: BreakGlassRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> EmergencyAccessGrantOut:
    service = EmergencyService(db)
    return await service.create_break_glass_grant(user=current_user, data=data)


@router.get(
    "/access/{grant_id}/profile",
    response_model=EmergencyAccessProfileOut,
    summary="Access emergency profile via break-glass grant",
    description="Returns the target patient's minimal emergency clinical profile. Masks personal emergency notes. Audited under HIPAA.",
)
async def get_emergency_access_profile(
    grant_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> EmergencyAccessProfileOut:
    service = EmergencyService(db)
    return await service.emergency_access_profile(user=current_user, grant_id=grant_id)


@router.post(
    "/access/{grant_id}/revoke",
    response_model=EmergencyAccessGrantOut,
    summary="Revoke break-glass emergency access grant",
    description="Immediately revokes an active emergency access grant. Can be initiated by the patient, the clinician, or an admin.",
)
async def revoke_emergency_access(
    grant_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> EmergencyAccessGrantOut:
    service = EmergencyService(db)
    return await service.revoke_emergency_access(user=current_user, grant_id=grant_id)


@router.get(
    "/access/grants",
    response_model=list[EmergencyAccessGrantOut],
    summary="List emergency access grants",
    description="Returns emergency access grants for the authenticated patient or requesting clinician.",
)
async def list_emergency_grants(
    patient_id: uuid.UUID | None = Query(None, description="Filter by patient UUID (Clinician/Admin only)"),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[EmergencyAccessGrantOut]:
    service = EmergencyService(db)
    return await service.list_grants(user=current_user, patient_id=patient_id)


# ---------------------------------------------------------------------------
# 6. Admin Resource Management
# ---------------------------------------------------------------------------


@router.post(
    "/admin/ambulances",
    response_model=AmbulanceResourceOut,
    status_code=status.HTTP_201_CREATED,
    summary="Register ambulance resource (Admin only)",
    description="Registers an ambulance service resource into the emergency directory.",
)
async def create_ambulance_resource(
    data: AmbulanceResourceIn,
    current_user: User = Depends(require_roles(Role.SYSTEM_ADMIN)),
    db: AsyncSession = Depends(get_db),
) -> AmbulanceResourceOut:
    service = EmergencyService(db)
    return await service.create_ambulance(user=current_user, data=data)


@router.get(
    "/admin/ambulances",
    response_model=AmbulanceResourceListResponse,
    summary="List all ambulance resources (Admin only)",
    description="Lists all ambulance service resources across all verification and active states.",
)
async def list_admin_ambulances(
    page: int = Query(1, ge=1),
    limit: int = Query(50, ge=1, le=100),
    current_user: User = Depends(require_roles(Role.SYSTEM_ADMIN)),
    db: AsyncSession = Depends(get_db),
) -> AmbulanceResourceListResponse:
    service = EmergencyService(db)
    return await service.admin_ambulances(page=page, limit=limit)


@router.patch(
    "/admin/ambulances/{resource_id}",
    response_model=AmbulanceResourceOut,
    summary="Update ambulance resource (Admin only)",
    description="Updates verification status, availability status, and contact details for an ambulance resource.",
)
async def update_ambulance_resource(
    resource_id: uuid.UUID,
    data: AmbulanceResourcePatch,
    current_user: User = Depends(require_roles(Role.SYSTEM_ADMIN)),
    db: AsyncSession = Depends(get_db),
) -> AmbulanceResourceOut:
    service = EmergencyService(db)
    return await service.update_ambulance(user=current_user, resource_id=resource_id, data=data)


@router.post(
    "/admin/blood-banks",
    response_model=BloodBankOut,
    status_code=status.HTTP_201_CREATED,
    summary="Register blood bank facility (Admin only)",
    description="Registers an accredited blood bank facility into the directory.",
)
async def create_blood_bank_facility(
    data: BloodBankIn,
    current_user: User = Depends(require_roles(Role.SYSTEM_ADMIN)),
    db: AsyncSession = Depends(get_db),
) -> BloodBankOut:
    service = EmergencyService(db)
    return await service.create_blood_bank(user=current_user, data=data)


@router.get(
    "/admin/blood-banks",
    response_model=BloodBankListResponse,
    summary="List all blood banks (Admin only)",
    description="Lists all blood banks across verification states.",
)
async def list_admin_blood_banks(
    page: int = Query(1, ge=1),
    limit: int = Query(50, ge=1, le=100),
    current_user: User = Depends(require_roles(Role.SYSTEM_ADMIN)),
    db: AsyncSession = Depends(get_db),
) -> BloodBankListResponse:
    service = EmergencyService(db)
    return await service.admin_blood_banks(page=page, limit=limit)


@router.post(
    "/admin/blood-banks/{bank_id}/availability",
    response_model=BloodAvailabilityOut,
    summary="Update blood bank component inventory (Admin/Hospital Admin)",
    description="Records or updates component inventory levels for a blood bank facility.",
)
async def update_blood_component_availability(
    bank_id: uuid.UUID,
    data: BloodAvailabilityIn,
    current_user: User = Depends(require_roles(Role.SYSTEM_ADMIN, Role.HOSPITAL_ADMIN)),
    db: AsyncSession = Depends(get_db),
) -> BloodAvailabilityOut:
    service = EmergencyService(db)
    return await service.update_blood_availability(user=current_user, bank_id=bank_id, data=data)


# ---------------------------------------------------------------------------
# 7. Operational Summary
# ---------------------------------------------------------------------------


@router.get(
    "/summary",
    response_model=EmergencySummaryOut,
    summary="Get emergency coordination operational summary",
    description="Returns aggregate counts of active emergency hospitals, verified ambulances, blood banks, and active grants.",
)
async def get_emergency_summary(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> EmergencySummaryOut:
    service = EmergencyService(db)
    return await service.emergency_summary(user=current_user)


# ---------------------------------------------------------------------------
# 8. Task 24: Paramedic Field Assessments, Triage Reassessment & Handovers
# ---------------------------------------------------------------------------


@router.post(
    "/field-assessments",
    response_model=FieldAssessmentOut,
    status_code=status.HTTP_201_CREATED,
    summary="Create emergency field assessment draft",
    description="Creates a persisted pre-hospital emergency field assessment with initial ESI 1-5 & ABCDE/AVPU triage snapshot.",
)
async def create_field_assessment(
    data: FieldAssessmentCreateIn,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> FieldAssessmentOut:
    service = EmergencyFieldService(db)
    return await service.create_field_assessment(user=current_user, data=data)


@router.get(
    "/field-assessments",
    response_model=list[FieldAssessmentOut],
    summary="List authorized emergency field assessments",
    description="Lists field assessments scoped to authoring paramedic, receiving hospital staff, or system admin.",
)
async def list_field_assessments(
    status_filter: str | None = Query(None, alias="status", description="Optional status filter: DRAFT or SUBMITTED"),
    patient_id: uuid.UUID | None = Query(None, description="Filter by target patient ID"),
    limit: int = Query(50, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[FieldAssessmentOut]:
    service = EmergencyFieldService(db)
    return await service.list_field_assessments(
        user=current_user,
        status_filter=status_filter,
        patient_id=patient_id,
        limit=limit,
    )


@router.get(
    "/field-assessments/{assessment_id}",
    response_model=FieldAssessmentOut,
    summary="Get emergency field assessment details",
    description="Returns full field assessment, complete triage reassessment history, field vitals, and hospital handovers.",
)
async def get_field_assessment(
    assessment_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> FieldAssessmentOut:
    service = EmergencyFieldService(db)
    return await service.get_field_assessment(user=current_user, assessment_id=assessment_id)


@router.patch(
    "/field-assessments/{assessment_id}",
    response_model=FieldAssessmentOut,
    summary="Update draft emergency field assessment",
    description="Updates clinical assessment fields while assessment status is DRAFT.",
)
async def update_field_assessment(
    assessment_id: uuid.UUID,
    data: FieldAssessmentUpdateIn,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> FieldAssessmentOut:
    service = EmergencyFieldService(db)
    return await service.update_field_assessment(user=current_user, assessment_id=assessment_id, data=data)


@router.post(
    "/field-assessments/{assessment_id}/reassess",
    response_model=FieldAssessmentOut,
    summary="Record structured triage reassessment",
    description="Appends an immutable ESI 1-5 & ABCDE/AVPU triage reassessment revision preserving all prior triage records.",
)
async def reassess_field_triage(
    assessment_id: uuid.UUID,
    data: FieldTriageReassessIn,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> FieldAssessmentOut:
    service = EmergencyFieldService(db)
    return await service.reassess_triage(user=current_user, assessment_id=assessment_id, data=data)


@router.post(
    "/field-assessments/{assessment_id}/vitals",
    response_model=FieldVitalsWithAlertsOut,
    status_code=status.HTTP_201_CREATED,
    summary="Record field physiological vitals",
    description="Persists physiological vitals in Task 21 patient_vitals storage linked to this field assessment and returns alert flags.",
)
async def record_field_vitals(
    assessment_id: uuid.UUID,
    data: FieldVitalsRecordIn,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> FieldVitalsWithAlertsOut:
    service = EmergencyFieldService(db)
    return await service.record_field_vitals(user=current_user, assessment_id=assessment_id, data=data)


@router.get(
    "/field-assessments/{assessment_id}/vitals",
    response_model=FieldVitalsWithAlertsOut,
    summary="Get field vitals linked to assessment",
    description="Retrieves patient_vitals observations recorded during this emergency assessment.",
)
async def get_field_vitals(
    assessment_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> FieldVitalsWithAlertsOut:
    service = EmergencyFieldService(db)
    return await service.get_field_vitals(user=current_user, assessment_id=assessment_id)


@router.post(
    "/field-assessments/{assessment_id}/submit",
    response_model=FieldAssessmentOut,
    summary="Submit validated field emergency assessment",
    description="Validates required clinical fields, finalizes assessment, and links identified patient assessment to EHR.",
)
async def submit_field_assessment(
    assessment_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> FieldAssessmentOut:
    service = EmergencyFieldService(db)
    return await service.submit_field_assessment(user=current_user, assessment_id=assessment_id)


@router.post(
    "/handovers",
    response_model=HospitalHandoverOut,
    status_code=status.HTTP_201_CREATED,
    summary="Create hospital SBAR handover draft",
    description="Initializes a persisted SBAR hospital handover record linked to an emergency field assessment.",
)
async def create_hospital_handover(
    data: HandoverCreateIn,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> HospitalHandoverOut:
    service = EmergencyFieldService(db)
    return await service.create_handover(user=current_user, data=data)


@router.get(
    "/handovers",
    response_model=list[HospitalHandoverOut],
    summary="List authored SBAR hospital handovers",
    description="Lists SBAR handovers created by the authenticated emergency provider (or all for system admin).",
)
async def list_authored_handovers(
    status_filter: str | None = Query(None, alias="status", description="Filter by DRAFT, SUBMITTED, ACKNOWLEDGED, REJECTED"),
    limit: int = Query(50, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[HospitalHandoverOut]:
    service = EmergencyFieldService(db)
    return await service.list_handovers(user=current_user, status_filter=status_filter, limit=limit)


@router.get(
    "/handovers/incoming",
    response_model=list[HospitalHandoverOut],
    summary="List hospital incoming ED handovers",
    description="Returns submitted, acknowledged, and rejected handovers scoped strictly to the receiving hospital.",
)
async def list_incoming_hospital_handovers(
    hospital_id: uuid.UUID | None = Query(None, description="Optional hospital ID filter (must match user's hospital scope)"),
    status_filter: str | None = Query(None, alias="status", description="Filter by SUBMITTED, ACKNOWLEDGED, or REJECTED"),
    limit: int = Query(50, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[HospitalHandoverOut]:
    service = EmergencyFieldService(db)
    return await service.list_incoming_hospital_handovers(
        user=current_user,
        hospital_id=hospital_id,
        status_filter=status_filter,
        limit=limit,
    )


@router.get(
    "/handovers/{handover_id}",
    response_model=HospitalHandoverOut,
    summary="Get hospital SBAR handover details",
    description="Retrieves full SBAR handover payload and immutable transition event history.",
)
async def get_hospital_handover(
    handover_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> HospitalHandoverOut:
    service = EmergencyFieldService(db)
    return await service.get_handover(user=current_user, handover_id=handover_id)


@router.patch(
    "/handovers/{handover_id}",
    response_model=HospitalHandoverOut,
    summary="Update draft hospital SBAR handover",
    description="Updates SBAR fields while handover status is DRAFT; submitted handovers are immutable.",
)
async def update_hospital_handover(
    handover_id: uuid.UUID,
    data: HandoverUpdateIn,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> HospitalHandoverOut:
    service = EmergencyFieldService(db)
    return await service.update_handover_draft(user=current_user, handover_id=handover_id, data=data)


@router.post(
    "/handovers/{handover_id}/submit",
    response_model=HospitalHandoverOut,
    summary="Submit SBAR handover to receiving hospital queue",
    description="Transitions DRAFT handover to SUBMITTED and notifies authorized clinicians at the receiving hospital.",
)
async def submit_hospital_handover(
    handover_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> HospitalHandoverOut:
    service = EmergencyFieldService(db)
    return await service.submit_handover(user=current_user, handover_id=handover_id)


@router.post(
    "/handovers/{handover_id}/acknowledge",
    response_model=HospitalHandoverOut,
    summary="Acknowledge incoming SBAR handover (Receiving Hospital)",
    description="Authorized receiving hospital doctor or administrator acknowledges receipt and links record to EHR.",
)
async def acknowledge_hospital_handover(
    handover_id: uuid.UUID,
    data: HandoverAcknowledgeIn,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> HospitalHandoverOut:
    service = EmergencyFieldService(db)
    return await service.acknowledge_handover(user=current_user, handover_id=handover_id, data=data)


@router.post(
    "/handovers/{handover_id}/reject",
    response_model=HospitalHandoverOut,
    summary="Reject / request clarification for handover (Receiving Hospital)",
    description="Authorized receiving hospital doctor or administrator rejects handover with a mandatory clinical reason.",
)
async def reject_hospital_handover(
    handover_id: uuid.UUID,
    data: HandoverRejectIn,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> HospitalHandoverOut:
    service = EmergencyFieldService(db)
    return await service.reject_handover(user=current_user, handover_id=handover_id, data=data)


@router.get(
    "/patients/{patient_id}/lookup",
    summary="Lookup minimal patient identity for emergency triage / paramedic verification",
    description="Audited prehospital patient identification endpoint prior to break-glass clinical access.",
)
async def lookup_patient_for_emergency(
    patient_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    service = EmergencyFieldService(db)
    return await service.lookup_patient_for_emergency(user=current_user, patient_id=patient_id)


@router.get(
    "/patients/{patient_id}/field-records",
    response_model=PatientEmergencyFieldSummaryOut,
    summary="Get submitted emergency field assessments and handovers for patient",
    description="Returns finalized emergency field assessments and handovers accessible to authorized patient or clinician.",
)
async def get_patient_emergency_field_records(
    patient_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> PatientEmergencyFieldSummaryOut:
    service = EmergencyFieldService(db)
    return await service.get_patient_emergency_field_records(user=current_user, patient_id=patient_id)
