from app.models.ai_knowledge import (  # noqa: F401
    AIConversation,
    AIKnowledgeChunk,
    AIKnowledgeDocument,
    AIMessage,
)
from app.models.analytics import (  # noqa: F401
    AnalyticsAlert,
    AnalyticsModelRegistry,
    DataQualityAssessment,
    HealthTimelineEvent,
    PatientFeatureSnapshot,
    PatientRiskScore,
)
from app.models.appointment import Appointment  # noqa: F401
from app.models.audit import AuditLog  # noqa: F401
from app.models.base import Base  # noqa: F401
from app.models.clinical import (  # noqa: F401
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
from app.models.digital_twin import DigitalTwinScenarioRun, DigitalTwinSnapshot  # noqa: F401
from app.models.emergency import (  # noqa: F401
    AmbulanceService,
    BloodAvailability,
    BloodBank,
    EmergencyAccessGrant,
    EmergencyContact,
    EmergencyPatientInfo,
)
from app.models.government import (  # noqa: F401
    GovernmentHealthResource,
    GovernmentScheme,
    GovernmentSchemeRevision,
)
from app.models.hospital_ext import (  # noqa: F401
    HospitalDepartment,
    HospitalService,
)
from app.models.insurance import (  # noqa: F401
    InsuranceClaim,
    InsurancePolicy,
    InsurancePreAuthorization,
    InsuranceProvider,
    InsuranceWorkflowEvent,
)
from app.models.medical_ai import (  # noqa: F401
    MedicalAIEntity,
    MedicalAIJob,
    MedicalAIResult,
    MedicalAIReview,
    MedicalDocument,
    MedicalImageStudy,
    MedicalOCRResult,
)
from app.models.notification import Notification  # noqa: F401
from app.models.production import (  # noqa: F401
    AIAnalysisResult,
    AIPrediction,
    Department,
    DoctorHospitalAssignment,
    DoctorRecord,
    EmergencyProfile,
    HospitalRecord,
    PatientRecord,
    RoleName,
)
from app.models.profiles import DoctorProfile, Hospital, PatientProfile  # noqa: F401
from app.models.reference import ExternalRegistryProvenance, MedicalProcedure  # noqa: F401
from app.models.schedule import DoctorSchedule, DoctorScheduleException  # noqa: F401
from app.models.telemedicine import (  # noqa: F401
    TelemedicineClinicalNote,
    TelemedicineConversation,
    TelemedicineConversationParticipant,
    TelemedicineMessage,
    TelemedicineSession,
)
from app.models.user import RefreshToken, RoleCatalog, User, UserRoleAssociation  # noqa: F401
