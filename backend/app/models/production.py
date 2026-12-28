"""
MediNexus AI - Production Models Facade & Backward Compatibility Layer.
Re-exports canonical models from their respective domain modules without duplicate table declarations.
"""
from app.models.clinical import (
    Consent,
    LabOrder,
    LabResult,
    LabTest,
    LaboratoryRecord,
    MedicalRecord,
    MedicalReport,
    Medicine,
    Pharmacy,
    PharmacyInventory,
    Prescription,
    PrescriptionItem,
    XRayRecord,
)
from app.models.government import (
    GovernmentHealthResource,
    GovernmentScheme,
    GovernmentSchemeRevision,
)
from app.models.ai_knowledge import (
    AIConversation,
    AIMessage,
)
from app.models.medical_ai import (
    MedicalDocument,
)
from app.models.profiles import (
    DoctorProfile,
    DoctorProfile as DoctorRecord,
    Hospital,
    Hospital as HospitalRecord,
    PatientProfile,
    PatientProfile as PatientRecord,
)
from app.models.hospital_ext import (
    HospitalDepartment,
    HospitalDepartment as Department,
)
from app.models.emergency import (
    EmergencyContact,
    EmergencyPatientInfo,
    EmergencyPatientInfo as EmergencyProfile,
)
from app.models.user import (
    Role,
    Role as RoleName,
    RoleCatalog,
    UserRoleAssociation,
)


# Legacy prototype stubs retained for import safety
class AIAnalysisResult:
    pass


class AIPrediction:
    pass


class DoctorHospitalAssignment:
    pass
