export interface Doctor {
  id: string;
  name: string;
  specialty: string;
  experienceYears: number;
  hospital: string;
  available: boolean;
  nextSlot: string | null;
  rating: number;
  mode: "In-person" | "Video" | "Both";
}
export interface Hospital {
  id: string;
  name: string;
  type: "GOVERNMENT" | "PRIVATE";
  distanceKm: number | null;
  emergency: boolean;
  departments: string[];
  facilities: string[];
  insurance: string[];
}
export interface Appointment { id: string; doctorId: string; doctorName: string; patientId?: string; patientUserId?: string; patientName?: string; date: string; time: string; status: AppointmentStatusType; reason?: string | null; appointmentType?: string }
export interface Metric { label: string; value: string; delta?: string; tone?: "info" | "warn" | "ok" | "danger" }
export interface Point { name: string; value: number; value2?: number }

// Extended Doctor with all backend fields
export interface DoctorDetail {
  id: string;
  name: string;
  specialty: string;
  subSpecialty?: string;
  experienceYears: number;
  qualification?: string;
  registrationNumber?: string;
  hospital?: string;
  hospitalId?: string;
  languages: string;
  bio?: string;
  consultationFee?: number;
  consultationModes: string;
  verification: string;
  workStartHour: number;
  workEndHour: number;
  slotMinutes: number;
  available: boolean;
}

export type AppointmentType = "CONSULTATION" | "FOLLOW_UP" | "TELEMEDICINE";
export type AppointmentStatusType = "PENDING" | "CONFIRMED" | "CHECKED_IN" | "IN_PROGRESS" | "COMPLETED" | "CANCELLED" | "NO_SHOW" | "RESCHEDULED";

export interface AppointmentDetail {
  id: string;
  doctorId: string;
  doctorName: string;
  patientId?: string;
  patientUserId?: string;
  patientName?: string;
  date: string;
  time: string;
  endTime?: string;
  status: AppointmentStatusType;
  appointmentType: string;
  reason?: string;
  patientNotes?: string;
  doctorNotes?: string;
}

export interface TimeSlot {
  time: string;
  available: boolean;
}

export interface DoctorSchedule {
  id: string;
  dayOfWeek: number;
  startTime: string;
  endTime: string;
  slotDuration: number;
  isAvailable: boolean;
}

export interface ScheduleException {
  id: string;
  exceptionDate: string;
  reason: string;
  exceptionType: string;
  startTime?: string;
  endTime?: string;
  isAvailable: boolean;
}

export interface HospitalDetail {
  id: string;
  name: string;
  type: "GOVERNMENT" | "PRIVATE";
  description?: string;
  address?: string;
  city?: string;
  state?: string;
  postalCode?: string;
  phone?: string;
  email?: string;
  website?: string;
  latitude?: number;
  longitude?: number;
  distanceKm?: number;
  emergency: boolean;
  ambulanceAvailable: boolean;
  operatingHours?: string;
  verification: string;
  departments: string[];
  facilities: string[];
  insurancePartners: string[];
  departmentCount: number;
  doctorCount: number;
  serviceCount: number;
}

export interface HospitalDepartment {
  id: string;
  name: string;
  description?: string;
  headDoctorId?: string;
  isActive: boolean;
}

export interface HospitalServiceItem {
  id: string;
  serviceType: string;
  name: string;
  description?: string;
  isActive: boolean;
}

export interface AppNotification {
  id: string;
  type: string;
  title: string;
  message: string;
  isRead: boolean;
  createdAt: string;
}
