import { authApi } from "@/lib/api";

type ApiResponse<T> = { success: boolean; data: T; message?: string };

export interface MedicalRecord {
  id: string;
  patientId: string;
  doctorId?: string | null;
  doctorName?: string | null;
  hospitalId?: string | null;
  appointmentId?: string | null;
  recordType: string;
  title: string;
  description?: string | null;
  diagnosisNotes?: string | null;
  clinicalNotes?: string | null;
  aiGenerated: boolean;
  authoredByClinician: boolean;
  createdAt?: string | null;
  updatedAt?: string | null;
}

export interface CreateMedicalRecordPayload {
  patientId: string;
  appointmentId?: string | null;
  recordType?: string;
  title: string;
  description?: string | null;
  diagnosisNotes?: string | null;
  clinicalNotes?: string | null;
}

export interface UpdateMedicalRecordPayload {
  title?: string;
  recordType?: string;
  description?: string;
  diagnosisNotes?: string;
  clinicalNotes?: string;
}

const normalizeRecord = (r: any): MedicalRecord => ({
  id: String(r.id),
  patientId: String(r.patient_id || r.patientId || ""),
  doctorId: r.doctor_id || r.doctorId ? String(r.doctor_id || r.doctorId) : null,
  doctorName: r.doctor_name || r.doctorName || null,
  hospitalId: r.hospital_id || r.hospitalId ? String(r.hospital_id || r.hospitalId) : null,
  appointmentId: r.appointment_id || r.appointmentId ? String(r.appointment_id || r.appointmentId) : null,
  recordType: r.record_type || r.recordType || "clinical",
  title: r.title || "Clinical Record",
  description: r.description || null,
  diagnosisNotes: r.diagnosis_notes || r.diagnosisNotes || null,
  clinicalNotes: r.clinical_notes || r.clinicalNotes || null,
  aiGenerated: Boolean(r.ai_generated ?? r.aiGenerated ?? false),
  authoredByClinician: Boolean(r.authored_by_clinician ?? r.authoredByClinician ?? true),
  createdAt: r.created_at || r.createdAt || null,
  updatedAt: r.updated_at || r.updatedAt || null,
});

export const medicalRecordService = {
  /**
   * List clinical medical records for the authenticated patient or authorized clinician.
   */
  list: async (params?: { patientId?: string; recordType?: string; skip?: number; limit?: number }): Promise<MedicalRecord[]> => {
    const searchParams = new URLSearchParams();
    if (params?.patientId) searchParams.append("patient_id", params.patientId);
    if (params?.recordType) searchParams.append("record_type", params.recordType);
    if (params?.skip != null) searchParams.append("skip", String(params.skip));
    if (params?.limit != null) searchParams.append("limit", String(params.limit));
    const qs = searchParams.toString();
    const res = await authApi<any>(`/api/v1/medical-records${qs ? `?${qs}` : ""}`);
    const rawItems = (res.items ?? res.data ?? (Array.isArray(res) ? res : [])) as any[];
    return rawItems.map(normalizeRecord);
  },

  /**
   * Retrieve a specific clinical medical record by ID.
   */
  get: async (recordId: string): Promise<MedicalRecord> => {
    const res = await authApi<any>(`/api/v1/medical-records/${recordId}`);
    return normalizeRecord(res.data ?? res);
  },

  /**
   * Clinician creates a new structured medical record.
   */
  create: async (payload: CreateMedicalRecordPayload): Promise<MedicalRecord> => {
    const body: Record<string, any> = {
      patient_id: payload.patientId,
      title: payload.title,
      record_type: payload.recordType || "clinical",
    };
    if (payload.appointmentId) body.appointment_id = payload.appointmentId;
    if (payload.description) body.description = payload.description;
    if (payload.diagnosisNotes) body.diagnosis_notes = payload.diagnosisNotes;
    if (payload.clinicalNotes) body.clinical_notes = payload.clinicalNotes;

    const res = await authApi<any>("/api/v1/medical-records", {
      method: "POST",
      body: JSON.stringify(body),
    });
    return normalizeRecord(res.data ?? res);
  },

  /**
   * Authoring clinician updates a medical record.
   */
  update: async (recordId: string, payload: UpdateMedicalRecordPayload): Promise<MedicalRecord> => {
    const body: Record<string, any> = {};
    if (payload.title !== undefined) body.title = payload.title;
    if (payload.recordType !== undefined) body.record_type = payload.recordType;
    if (payload.description !== undefined) body.description = payload.description;
    if (payload.diagnosisNotes !== undefined) body.diagnosis_notes = payload.diagnosisNotes;
    if (payload.clinicalNotes !== undefined) body.clinical_notes = payload.clinicalNotes;

    const res = await authApi<any>(`/api/v1/medical-records/${recordId}`, {
      method: "PATCH",
      body: JSON.stringify(body),
    });
    return normalizeRecord(res.data ?? res);
  },
};
