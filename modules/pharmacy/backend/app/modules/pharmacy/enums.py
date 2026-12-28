import enum


class MedicineStatus(str, enum.Enum):
    """Used for both catalog status and inventory availability."""
    AVAILABLE = "AVAILABLE"
    LIMITED = "LIMITED"
    UNAVAILABLE = "UNAVAILABLE"
    DISCONTINUED = "DISCONTINUED"


class PrescriptionStatus(str, enum.Enum):
    ACTIVE = "ACTIVE"
    COMPLETED = "COMPLETED"
    EXPIRED = "EXPIRED"
    CANCELLED = "CANCELLED"


class PharmacyType(str, enum.Enum):
    RETAIL = "RETAIL"
    HOSPITAL = "HOSPITAL"
    ONLINE = "ONLINE"


class AuditAction(str, enum.Enum):
    PRESCRIPTION_CREATED = "PRESCRIPTION_CREATED"
    PRESCRIPTION_VIEWED = "PRESCRIPTION_VIEWED"
    PRESCRIPTION_UPDATED = "PRESCRIPTION_UPDATED"
    MEDICATION_VIEWED = "MEDICATION_VIEWED"
    MEDICATION_UPDATED = "MEDICATION_UPDATED"
    INVENTORY_UPDATED = "INVENTORY_UPDATED"
    PHARMACY_PROFILE_UPDATED = "PHARMACY_PROFILE_UPDATED"


class NotificationEvent(str, enum.Enum):
    PRESCRIPTION_CREATED = "PRESCRIPTION_CREATED"
    PRESCRIPTION_UPDATED = "PRESCRIPTION_UPDATED"
    PRESCRIPTION_EXPIRED = "PRESCRIPTION_EXPIRED"
    MEDICATION_REMINDER = "MEDICATION_REMINDER"


# Patient-facing labels: patients never see stock numbers.
AVAILABILITY_LABELS = {
    MedicineStatus.AVAILABLE: "Available",
    MedicineStatus.LIMITED: "Limited Availability",
    MedicineStatus.UNAVAILABLE: "Currently Unavailable",
    MedicineStatus.DISCONTINUED: "Currently Unavailable",
}
