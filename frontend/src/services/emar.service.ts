import { authApi } from "@/lib/api";

export type EmarStatus =
  | "SCHEDULED"
  | "ADMINISTERED"
  | "WITHHELD"
  | "REFUSED"
  | "MISSED"
  | "DELAYED";

export type MedicationRoute =
  | "ORAL"
  | "IV"
  | "IM"
  | "SC"
  | "TOPICAL"
  | "INHALATION"
  | "SUBLINGUAL"
  | "OPHTHALMIC"
  | "OTIC"
  | "RECTAL"
  | "TRANSDERMAL"
  | "NASAL"
  | "OTHER";

export interface EmarAdministration {
  id: string;
  patientId?: string;
  patient_id?: string;
  hospitalId?: string | null;
  hospital_id?: string | null;
  prescriptionId?: string;
  prescription_id?: string;
  prescriptionItemId?: string | null;
  prescription_item_id?: string | null;
  medicineId?: string;
  medicine_id?: string;
  medicineName?: string | null;
  medicine_name?: string | null;
  admissionId?: string | null;
  medicalRecordId?: string | null;
  dose: string;
  route: string;
  scheduledFor?: string;
  scheduled_for?: string;
  administeredAt?: string | null;
  administered_at?: string | null;
  status: string;
  safetyCheckStatus?: string;
  safety_check_status?: string;
  safetyWarnings?: Array<Record<string, any>> | null;
  safety_warnings?: Array<Record<string, any>> | null;
  allergyOverrideReason?: string | null;
  clinicalNotes?: string | null;
  holdOrRefusalReason?: string | null;
  version: number;
  createdAt?: string;
}

export interface EmarSafetyCheckResult {
  emarId?: string;
  emar_id?: string;
  patientId?: string;
  medicineId?: string;
  medicineName?: string;
  medicine_name?: string;
  safeToAdminister?: boolean;
  safe_to_administer?: boolean;
  requiresOverrideJustification?: boolean;
  requires_override_justification?: boolean;
  knownAllergies?: string[];
  known_allergies?: string[];
  warnings: Array<{
    category: string;
    severity: string;
    title: string;
    detail: string;
    recommendation: string;
  }>;
  checkedAt?: string;
  disclaimer: string;
}

export const emarService = {
  list: async (params?: {
    patientId?: string;
    prescriptionId?: string;
    status?: string;
    limit?: number;
  }): Promise<EmarAdministration[]> => {
    const q = new URLSearchParams();
    if (params?.patientId) q.set("patient_id", params.patientId);
    if (params?.prescriptionId) q.set("prescription_id", params.prescriptionId);
    if (params?.status && params.status !== "ALL") q.set("status", params.status);
    if (params?.limit != null) q.set("limit", String(params.limit));
    const qs = q.toString();
    const res = await authApi<EmarAdministration[]>(`/api/v1/emar${qs ? `?${qs}` : ""}`);
    return Array.isArray(res) ? res : [];
  },

  schedule: async (payload: {
    patientId: string;
    prescriptionId: string;
    prescriptionItemId?: string | null;
    medicineId: string;
    hospitalId?: string | null;
    admissionId?: string | null;
    dose: string;
    route: MedicationRoute;
    scheduledFor: string;
    clinicalNotes?: string;
  }): Promise<EmarAdministration> => {
    return authApi<EmarAdministration>("/api/v1/emar/schedules", {
      method: "POST",
      body: JSON.stringify({
        patient_id: payload.patientId,
        prescription_id: payload.prescriptionId,
        prescription_item_id: payload.prescriptionItemId ?? null,
        medicine_id: payload.medicineId,
        hospital_id: payload.hospitalId ?? null,
        admission_id: payload.admissionId ?? null,
        dose: payload.dose,
        route: payload.route,
        scheduled_for: payload.scheduledFor,
        clinical_notes: payload.clinicalNotes || null,
      }),
    });
  },

  runSafetyCheck: async (emarId: string): Promise<EmarSafetyCheckResult> => {
    return authApi<EmarSafetyCheckResult>(`/api/v1/emar/${emarId}/safety-check`, {
      method: "POST",
    });
  },

  recordAdministration: async (
    emarId: string,
    payload: {
      status: Exclude<EmarStatus, "SCHEDULED">;
      administeredAt?: string;
      dose?: string;
      route?: MedicationRoute;
      holdOrRefusalReason?: string;
      clinicalNotes?: string;
      overrideAllergyOrInteractionAlert?: boolean;
      allergyOverrideReason?: string;
      idempotencyKey?: string;
      expectedVersion?: number;
    },
  ): Promise<EmarAdministration> => {
    return authApi<EmarAdministration>(`/api/v1/emar/${emarId}/administer`, {
      method: "POST",
      body: JSON.stringify({
        status: payload.status,
        administered_at: payload.administeredAt ?? null,
        dose: payload.dose ?? null,
        route: payload.route ?? null,
        hold_or_refusal_reason: payload.holdOrRefusalReason ?? null,
        clinical_notes: payload.clinicalNotes ?? null,
        override_allergy_or_interaction_alert: Boolean(payload.overrideAllergyOrInteractionAlert),
        allergy_override_reason: payload.allergyOverrideReason ?? null,
        idempotency_key: payload.idempotencyKey ?? null,
        expected_version: payload.expectedVersion ?? null,
      }),
    });
  },
};
