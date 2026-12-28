import { api, authApi } from "@/lib/api";
import type { Doctor, DoctorDetail, TimeSlot } from "@/types";

export interface DoctorProfileData {
  id: string;
  userId: string;
  fullName: string;
  specialty: string;
  subSpecialty?: string | null;
  qualification?: string | null;
  registrationNumber?: string | null;
  experienceYears: number;
  languages: string;
  bio?: string | null;
  consultationFee?: number | null;
  consultationModes: string;
  verification: string;
  workStartHour: number;
  workEndHour: number;
  slotMinutes: number;
  hospitalId?: string | null;
  hospitalName?: string | null;
}

const normalizeDoctorProfile = (d: any): DoctorProfileData => {
  return {
    id: String(d.id),
    userId: String(d.user_id || d.userId || ""),
    fullName: d.full_name || d.fullName || "Practitioner",
    specialty: d.specialty || "General Medicine",
    subSpecialty: d.sub_specialty || d.subSpecialty || null,
    qualification: d.qualification || null,
    registrationNumber: d.registration_number || d.registrationNumber || null,
    experienceYears: d.experience_years ?? d.experienceYears ?? 0,
    languages: d.languages || "English",
    bio: d.bio || null,
    consultationFee: d.consultation_fee ?? d.consultationFee ?? null,
    consultationModes: d.consultation_modes || d.consultationModes || "In-person",
    verification: d.verification || "VERIFIED",
    workStartHour: d.work_start_hour ?? d.workStartHour ?? 9,
    workEndHour: d.work_end_hour ?? d.workEndHour ?? 17,
    slotMinutes: d.slot_minutes ?? d.slotMinutes ?? 30,
    hospitalId: d.hospital_id || d.hospitalId || null,
    hospitalName: d.hospital_name || d.hospitalName || null,
  };
};

export const doctorService = {
  /**
   * Public discovery directory for practitioners
   */
  list: async (params?: {
    page?: number;
    search?: string;
    specialty?: string;
    consultationMode?: string;
    hospitalId?: string;
  }): Promise<Doctor[]> => {
    const q = new URLSearchParams();
    if (params?.page) q.set("page", String(params.page));
    if (params?.search) q.set("search", params.search);
    if (params?.specialty) q.set("specialty", params.specialty);
    if (params?.consultationMode) q.set("consultation_modes", params.consultationMode);
    if (params?.hospitalId) q.set("hospital_id", params.hospitalId);
    const qs = q.toString();
    const res = await api<any>(`/api/v1/doctors${qs ? `?${qs}` : ""}`);
    return (res.items ?? res.data ?? res) as Doctor[];
  },

  /**
   * Public doctor details by ID
   */
  getById: async (id: string): Promise<DoctorDetail> => {
    const res = await api<any>(`/api/v1/doctors/${id}`);
    return (res.data ?? res) as DoctorDetail;
  },

  /**
   * Authenticated doctor profile retrieval
   */
  getOwnProfile: async (): Promise<DoctorProfileData> => {
    const res = await authApi<any>("/api/v1/doctors/profile");
    return normalizeDoctorProfile(res.data ?? res);
  },

  /**
   * Authenticated doctor updates permitted profile and scheduling fields
   */
  updateOwnProfile: async (data: Partial<{
    specialty: string;
    subSpecialty: string;
    qualification: string;
    registrationNumber: string;
    experienceYears: number;
    languages: string;
    bio: string;
    consultationFee: number;
    consultationModes: string;
    workStartHour: number;
    workEndHour: number;
    slotMinutes: number;
  }>): Promise<DoctorProfileData> => {
    const payload: Record<string, any> = {};
    if (data.specialty !== undefined) payload.specialty = data.specialty;
    if (data.subSpecialty !== undefined) payload.sub_specialty = data.subSpecialty;
    if (data.qualification !== undefined) payload.qualification = data.qualification;
    if (data.registrationNumber !== undefined) payload.registration_number = data.registrationNumber;
    if (data.experienceYears !== undefined) payload.experience_years = data.experienceYears;
    if (data.languages !== undefined) payload.languages = data.languages;
    if (data.bio !== undefined) payload.bio = data.bio;
    if (data.consultationFee !== undefined) payload.consultation_fee = data.consultationFee;
    if (data.consultationModes !== undefined) payload.consultation_modes = data.consultationModes;
    if (data.workStartHour !== undefined) payload.work_start_hour = data.workStartHour;
    if (data.workEndHour !== undefined) payload.work_end_hour = data.workEndHour;
    if (data.slotMinutes !== undefined) payload.slot_minutes = data.slotMinutes;

    const res = await authApi<any>("/api/v1/doctors/profile", {
      method: "PATCH",
      body: JSON.stringify(payload),
    });
    return normalizeDoctorProfile(res.data ?? res);
  },

  /**
   * Schedule slot availability for a doctor on a specific date
   */
  getAvailability: async (id: string, date: string): Promise<TimeSlot[]> => {
    const res = await api<any>(
      `/api/v1/appointments/doctors/${id}/availability?date=${date}`
    );
    return (res.available_slots ?? res.data ?? res) as TimeSlot[];
  },
};
