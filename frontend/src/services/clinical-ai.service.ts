import { authApi } from "@/lib/api";

export interface ClinicalRuleResult {
  rule_id: string;
  rule_name: string;
  severity: "INFO" | "LOW" | "MEDIUM" | "HIGH" | "CRITICAL";
  status: string;
  message: string;
  rationale: string;
  source_context?: string | null;
  affected_entity?: string | null;
  recommendation_type: string;
  generated_at?: string;
}

export interface DrugInteractionItem {
  drug_a: string;
  drug_b: string;
  severity: "INFO" | "LOW" | "MEDIUM" | "HIGH" | "CRITICAL";
  interaction_type: string;
  description: string;
  clinical_recommendation: string;
  evidence_level?: string;
  data_source?: string;
}

export interface MedicationSafetyCheckIn {
  patient_id: string;
  medications: string[];
  appointment_id?: string;
  clinical_notes?: string;
}

export interface MedicationSafetyCheckOut {
  patient_id: string;
  screened_medications: string[];
  known_allergies: string[];
  active_prescriptions_count: number;
  allergy_alerts: ClinicalRuleResult[];
  duplicate_therapy_alerts: ClinicalRuleResult[];
  interactions: DrugInteractionItem[];
  overall_safety_status: "SAFE" | "WARNING" | "CONTRAINDICATED" | "REQUIRES_REVIEW";
  clinician_review_required: boolean;
  disclaimer: string;
  evaluated_at?: string;
}

export interface DrugInteractionCheckIn {
  medications: string[];
  patient_id?: string;
}

export interface DrugInteractionCheckOut {
  screened_medications: string[];
  interactions_found: DrugInteractionItem[];
  has_critical_interaction: boolean;
  has_insufficient_data: boolean;
  deferred_data_notice?: string | null;
  disclaimer: string;
  evaluated_at?: string;
}

export interface ClinicalAlertOut {
  id: string;
  patient_id: string;
  alert_type: string;
  severity: string;
  title: string;
  message: string;
  is_active: boolean;
  created_at?: string;
}

export const clinicalAiService = {
  /**
   * Screen proposed medications against patient allergy records, active therapies, and age guidelines.
   * Endpoint: POST /api/v1/clinical-ai/medication-check
   */
  checkMedicationSafety: async (payload: MedicationSafetyCheckIn): Promise<MedicationSafetyCheckOut> => {
    const body: Record<string, any> = {
      patient_id: payload.patient_id,
      medications: payload.medications,
    };
    if (payload.appointment_id) body.appointment_id = payload.appointment_id;
    if (payload.clinical_notes) body.clinical_notes = payload.clinical_notes;

    const res = await authApi<any>("/api/v1/clinical-ai/medication-check", {
      method: "POST",
      body: JSON.stringify(body),
    });
    return (res.data ?? res) as MedicationSafetyCheckOut;
  },

  /**
   * Pairwise drug-drug interaction screening for 2 or more medications.
   * Endpoint: POST /api/v1/clinical-ai/interaction-check
   */
  checkDrugInteractions: async (payload: DrugInteractionCheckIn): Promise<DrugInteractionCheckOut> => {
    const body: Record<string, any> = {
      medications: payload.medications,
    };
    if (payload.patient_id) body.patient_id = payload.patient_id;

    const res = await authApi<any>("/api/v1/clinical-ai/interaction-check", {
      method: "POST",
      body: JSON.stringify(body),
    });
    return (res.data ?? res) as DrugInteractionCheckOut;
  },

  /**
   * Retrieve active clinical intelligence alerts for an authorized patient profile.
   * Endpoint: GET /api/v1/clinical-ai/alerts/{patient_id}
   */
  getPatientAlerts: async (patientId: string): Promise<ClinicalAlertOut[]> => {
    const res = await authApi<any>(`/api/v1/clinical-ai/alerts/${patientId}`);
    return (res.items ?? res.data ?? (Array.isArray(res) ? res : [])) as ClinicalAlertOut[];
  },
};
