import { authApi } from "@/lib/api";

export interface PatientProfileData {
  id?: string;
  userId?: string;
  fullName: string;
  email: string;
  phone?: string | null;
  dateOfBirth: string | null;
  gender: string | null;
  bloodGroup: string | null;
  city?: string | null;
  state?: string | null;
  emergencyNotes?: string | null;
  allergies?: string[];
  medicalHistory?: string[];
}

export interface PatientProfileUpdatePayload {
  dateOfBirth?: string | null;
  gender?: string | null;
  bloodGroup?: string | null;
  allergies?: string[];
  medicalHistory?: string[];
}

export const patientService = {
  getProfile: async (): Promise<PatientProfileData> => {
    const res = await authApi<any>("/api/v1/patients/profile");
    return (res.data ?? res) as PatientProfileData;
  },

  updateProfile: async (data: PatientProfileUpdatePayload): Promise<PatientProfileData> => {
    const res = await authApi<any>("/api/v1/patients/profile", {
      method: "PATCH",
      body: JSON.stringify(data),
    });
    return (res.data ?? res) as PatientProfileData;
  },

  list: async (): Promise<PatientProfileData[]> => {
    const res = await authApi<any>("/api/v1/patients");
    return (res.items ?? res.data ?? (Array.isArray(res) ? res : [])) as PatientProfileData[];
  },

  /**
   * Verified clinician inspects patient profile details by patient ID
   */
  getPatientById: async (patientId: string): Promise<PatientProfileData> => {
    const res = await authApi<any>(`/api/v1/patients/${patientId}`);
    const d = res.data ?? res;
    return {
      id: String(d.id),
      fullName: d.full_name || d.fullName || "Patient",
      email: d.email,
      dateOfBirth: d.date_of_birth || d.dateOfBirth || null,
      gender: d.gender || null,
      bloodGroup: d.blood_group || d.bloodGroup || null,
      allergies: d.allergies || [],
      medicalHistory: d.medical_history || d.medicalHistory || [],
    };
  },
};

