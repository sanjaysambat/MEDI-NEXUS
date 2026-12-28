import uuid
from datetime import date, datetime

from pydantic import Field

from app.models.appointment import AppointmentStatus
from app.schemas.common import CamelModel


class DoctorOut(CamelModel):
    id: uuid.UUID
    name: str
    specialty: str
    experience_years: int
    hospital: str | None = None
    available: bool
    next_slot: str | None = None
    verification: str


class DoctorProfileIn(CamelModel):
    specialty: str = Field(min_length=2, max_length=100)
    qualification: str | None = None
    registration_number: str | None = None
    experience_years: int = Field(0, ge=0, le=70)
    languages: str = ""
    hospital_id: uuid.UUID | None = None


class HospitalIn(CamelModel):
    name: str = Field(min_length=2, max_length=200)
    type: str = Field(pattern="^(GOVERNMENT|PRIVATE)$")
    address: str | None = None
    latitude: float | None = Field(None, ge=-90, le=90)
    longitude: float | None = Field(None, ge=-180, le=180)
    emergency: bool = False
    departments: list[str] = []
    phone: str | None = None


class HospitalOut(CamelModel):
    id: uuid.UUID
    name: str
    type: str
    distance_km: float | None = None
    emergency: bool
    departments: list[str]


class PatientIn(CamelModel):
    date_of_birth: date | None = None
    gender: str | None = None
    blood_group: str | None = Field(None, pattern="^(A|B|AB|O)[+-]$")


class PatientOut(PatientIn):
    full_name: str
    email: str


class AppointmentIn(CamelModel):
    doctor_id: uuid.UUID
    start_time: datetime  # ISO-8601; aware values are converted to UTC
    reason: str | None = Field(None, max_length=500)
    appointment_type: str = "CONSULTATION"
    patient_notes: str | None = Field(None, max_length=1000)


class AppointmentPatch(CamelModel):
    status: AppointmentStatus


class AppointmentOut(CamelModel):
    id: uuid.UUID
    doctor_id: uuid.UUID
    doctor_name: str
    date: str
    time: str
    status: AppointmentStatus
    reason: str | None = None


# --- Doctor schemas ---

class DoctorDetailOut(CamelModel):
    id: uuid.UUID
    name: str
    specialty: str
    sub_specialty: str | None = None
    experience_years: int
    qualification: str | None = None
    registration_number: str | None = None
    hospital: str | None = None
    hospital_id: uuid.UUID | None = None
    languages: str = ""
    bio: str | None = None
    consultation_fee: float | None = None
    consultation_modes: str = "In-person"
    verification: str
    work_start_hour: int = 9
    work_end_hour: int = 17
    slot_minutes: int = 30
    available: bool = True


class DoctorScheduleIn(CamelModel):
    id: uuid.UUID | None = None
    day_of_week: int = Field(ge=0, le=6)
    start_time: str = Field(pattern=r"^\d{2}:\d{2}$")
    end_time: str = Field(pattern=r"^\d{2}:\d{2}$")
    slot_duration: int = Field(30, ge=10, le=120)
    is_available: bool = True


class DoctorScheduleOut(CamelModel):
    id: uuid.UUID
    day_of_week: int
    start_time: str
    end_time: str
    slot_duration: int
    is_available: bool


class ScheduleExceptionIn(CamelModel):
    exception_date: date
    reason: str = Field(default="", max_length=255)
    exception_type: str = Field(default="leave", max_length=30)
    start_time: str | None = None
    end_time: str | None = None
    is_available: bool = False


class ScheduleExceptionOut(CamelModel):
    id: uuid.UUID
    exception_date: date
    reason: str
    exception_type: str
    start_time: str | None = None
    end_time: str | None = None
    is_available: bool


class AvailableSlotOut(CamelModel):
    time: str  # "HH:MM"
    available: bool = True


# --- Extended Appointment schemas ---

class AppointmentDetailOut(CamelModel):
    id: uuid.UUID
    doctor_id: uuid.UUID
    doctor_name: str
    patient_user_id: uuid.UUID | None = None
    date: str
    time: str
    end_time: str | None = None
    status: AppointmentStatus
    appointment_type: str = "CONSULTATION"
    reason: str | None = None
    patient_notes: str | None = None
    doctor_notes: str | None = None  # only visible to doctor


class AppointmentRescheduleIn(CamelModel):
    new_start_time: datetime
    reason: str | None = Field(None, max_length=500)


class AppointmentCompleteIn(CamelModel):
    doctor_notes: str | None = Field(None, max_length=2000)


# --- Hospital schemas ---

class HospitalDetailOut(CamelModel):
    id: uuid.UUID
    name: str
    type: str
    description: str | None = None
    address: str | None = None
    city: str | None = None
    state: str | None = None
    postal_code: str | None = None
    phone: str | None = None
    email: str | None = None
    website: str | None = None
    latitude: float | None = None
    longitude: float | None = None
    emergency: bool = False
    ambulance_available: bool = False
    operating_hours: str | None = None
    verification: str = "PENDING"
    departments: list[str] = []
    facilities: list[str] = []
    insurance_partners: list[str] = []
    distance_km: float | None = None
    department_count: int = 0
    doctor_count: int = 0
    service_count: int = 0


class HospitalDepartmentIn(CamelModel):
    name: str = Field(min_length=2, max_length=120)
    description: str | None = None
    head_doctor_id: uuid.UUID | None = None


class HospitalDepartmentOut(CamelModel):
    id: uuid.UUID
    name: str
    description: str | None = None
    head_doctor_id: uuid.UUID | None = None
    is_active: bool = True


class HospitalServiceIn(CamelModel):
    service_type: str = Field(min_length=2, max_length=60)
    name: str = Field(min_length=2, max_length=200)
    description: str | None = None


class HospitalServiceOut(CamelModel):
    id: uuid.UUID
    service_type: str
    name: str
    description: str | None = None
    is_active: bool = True


class HospitalUpdateIn(CamelModel):
    name: str = Field(min_length=2, max_length=200)
    type: str = Field(pattern=r"^(GOVERNMENT|PRIVATE)$")
    description: str | None = None
    address: str | None = None
    city: str | None = None
    state: str | None = None
    postal_code: str | None = None
    latitude: float | None = Field(None, ge=-90, le=90)
    longitude: float | None = Field(None, ge=-180, le=180)
    emergency: bool = False
    ambulance_available: bool = False
    departments: list[str] = []
    phone: str | None = None
    email: str | None = None
    website: str | None = None
    operating_hours: str | None = None
    facilities: list[str] = []
    insurance_partners: list[str] = []


# --- Notification ---

class NotificationOut(CamelModel):
    id: uuid.UUID
    type: str
    title: str
    message: str
    is_read: bool
    created_at: datetime
