import { authApi } from "@/lib/api";
import type { Prescription, Medicine } from "./pharmacy.service";

export type { Prescription, PrescriptionItem, Medicine } from "./pharmacy.service";

export interface PrescriptionFilterParams {
  patientId?: string;
  status?: string;
  page?: number;
  pageSize?: number;
}

export interface CreatePrescriptionItemPayload {
  medicineId: string;
  dosage?: string;
  frequency?: string;
  duration?: string;
  route?: string;
  instructions?: string;
}

export interface CreatePrescriptionPayload {
  patientId: string;
  appointmentId?: string;
  notes?: string;
  expiresAt?: string;
  items: CreatePrescriptionItemPayload[];
}

export const prescriptionService = {
  /**
   * List prescriptions for the authenticated caller (strictly scoped by role & ownership).
   * Endpoint: GET /api/v1/prescriptions
   */
  list: async (params?: PrescriptionFilterParams): Promise<Prescription[]> => {
    const q = new URLSearchParams();
    if (params?.patientId) q.set("patient_id", params.patientId);
    if (params?.status) q.set("status", params.status);
    if (params?.page) q.set("page", String(params.page));
    if (params?.pageSize) q.set("page_size", String(params.pageSize));
    const qs = q.toString();

    const res = await authApi<any>(`/api/v1/prescriptions${qs ? `?${qs}` : ""}`);
    return (res.items ?? res.data ?? (Array.isArray(res) ? res : [])) as Prescription[];
  },

  /**
   * Get single prescription detail with medication items by ID.
   * Endpoint: GET /api/v1/prescriptions/{prescriptionId}
   */
  getById: async (prescriptionId: string): Promise<Prescription> => {
    const res = await authApi<any>(`/api/v1/prescriptions/${prescriptionId}`);
    return (res.data ?? res) as Prescription;
  },

  /**
   * Search formulary medications catalogue from API v2.
   * Endpoint: GET /api/v1/prescriptions/medicines/catalogue
   */
  listMedicines: async (params?: { search?: string; skip?: number; limit?: number }): Promise<Medicine[]> => {
    const q = new URLSearchParams();
    if (params?.search) q.set("search", params.search);
    if (params?.skip != null) q.set("skip", String(params.skip));
    if (params?.limit != null) q.set("limit", String(params.limit));
    const qs = q.toString();

    const res = await authApi<any>(`/api/v1/prescriptions/medicines/catalogue${qs ? `?${qs}` : ""}`);
    return (res.items ?? res.data ?? (Array.isArray(res) ? res : [])) as Medicine[];
  },

  /**
   * Issue a digital prescription strictly bound to the authenticated doctor.
   * Endpoint: POST /api/v1/prescriptions
   */
  create: async (payload: CreatePrescriptionPayload): Promise<Prescription> => {
    const body: Record<string, any> = {
      patient_id: payload.patientId,
      items: payload.items.map((item) => {
        const itemRecord: Record<string, any> = {
          medicine_id: item.medicineId,
        };
        if (item.dosage) itemRecord.dosage = item.dosage;
        if (item.frequency) itemRecord.frequency = item.frequency;
        if (item.duration) itemRecord.duration = item.duration;
        if (item.route) itemRecord.route = item.route;
        if (item.instructions) itemRecord.instructions = item.instructions;
        return itemRecord;
      }),
    };

    if (payload.appointmentId) body.appointment_id = payload.appointmentId;
    if (payload.notes) body.notes = payload.notes;
    if (payload.expiresAt) body.expires_at = payload.expiresAt;

    const res = await authApi<any>("/api/v1/prescriptions", {
      method: "POST",
      body: JSON.stringify(body),
    });
    return (res.data ?? res) as Prescription;
  },

  /**
   * Verify digital cryptographic token.
   * Endpoint: POST /api/v1/prescriptions/verify-token
   */
  verifyToken: async (token: string): Promise<Prescription> => {
    const res = await authApi<any>("/api/v1/prescriptions/verify-token", {
      method: "POST",
      body: JSON.stringify({ token }),
    });
    return (res.data ?? res) as Prescription;
  },
};
