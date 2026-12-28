import { authApi } from "@/lib/api";

export type CarePlanStatus =
  | "DRAFT"
  | "ACTIVE"
  | "ON_HOLD"
  | "COMPLETED"
  | "CLOSED"
  | "CANCELLED";

export type CarePlanItemType = "GOAL" | "INTERVENTION";
export type CarePlanItemStatus =
  | "PLANNED"
  | "IN_PROGRESS"
  | "ACHIEVED"
  | "MET"
  | "NOT_MET"
  | "DISCONTINUED";

export interface CarePlanItem {
  id: string;
  carePlanId?: string;
  itemType?: CarePlanItemType;
  item_type?: CarePlanItemType;
  title: string;
  description?: string | null;
  responsibleUserId?: string | null;
  responsibleRole?: string | null;
  responsible_role?: string | null;
  targetDate?: string | null;
  target_date?: string | null;
  status: CarePlanItemStatus;
  outcomeNotes?: string | null;
  outcome_notes?: string | null;
  completedAt?: string | null;
}

export interface ClinicalCarePlan {
  id: string;
  patientId?: string;
  patient_id?: string;
  hospitalId?: string | null;
  leadDoctorId?: string | null;
  title: string;
  clinicalSummary?: string | null;
  clinical_summary?: string | null;
  primaryDiagnosisCode?: string | null;
  primary_diagnosis_code?: string | null;
  status: CarePlanStatus;
  priority: string;
  startDate?: string;
  start_date?: string;
  reviewDate?: string | null;
  review_date?: string | null;
  closedAt?: string | null;
  outcomeSummary?: string | null;
  outcome_summary?: string | null;
  version: number;
  items: CarePlanItem[];
  createdAt?: string;
  updatedAt?: string;
}

export const carePlanService = {
  list: async (params?: { patientId?: string; status?: string }): Promise<ClinicalCarePlan[]> => {
    const q = new URLSearchParams();
    if (params?.patientId) q.set("patient_id", params.patientId);
    if (params?.status && params.status !== "ALL") q.set("status", params.status);
    const qs = q.toString();
    const res = await authApi<ClinicalCarePlan[]>(`/api/v1/care-plans${qs ? `?${qs}` : ""}`);
    return Array.isArray(res) ? res : [];
  },

  create: async (payload: {
    patientId: string;
    hospitalId?: string | null;
    title: string;
    clinicalSummary?: string;
    primaryDiagnosisCode?: string;
    priority?: string;
    startDate: string;
    reviewDate?: string;
    items?: Array<{
      itemType: CarePlanItemType;
      title: string;
      description?: string;
      responsibleRole?: string;
      targetDate?: string;
    }>;
  }): Promise<ClinicalCarePlan> => {
    return authApi<ClinicalCarePlan>("/api/v1/care-plans", {
      method: "POST",
      body: JSON.stringify({
        patient_id: payload.patientId,
        hospital_id: payload.hospitalId ?? null,
        title: payload.title,
        clinical_summary: payload.clinicalSummary ?? null,
        primary_diagnosis_code: payload.primaryDiagnosisCode || null,
        priority: payload.priority || "ROUTINE",
        start_date: payload.startDate,
        review_date: payload.reviewDate || null,
        items: (payload.items ?? []).map((it) => ({
          item_type: it.itemType,
          title: it.title,
          description: it.description ?? null,
          responsible_role: it.responsibleRole || null,
          target_date: it.targetDate || null,
        })),
      }),
    });
  },

  addItem: async (
    planId: string,
    payload: {
      itemType: CarePlanItemType;
      title: string;
      description?: string;
      responsibleRole?: string;
      targetDate?: string;
    },
  ): Promise<CarePlanItem> => {
    return authApi<CarePlanItem>(`/api/v1/care-plans/${planId}/items`, {
      method: "POST",
      body: JSON.stringify({
        item_type: payload.itemType,
        title: payload.title,
        description: payload.description ?? null,
        responsible_role: payload.responsibleRole || null,
        target_date: payload.targetDate || null,
      }),
    });
  },

  updateItem: async (
    planId: string,
    itemId: string,
    payload: {
      status?: CarePlanItemStatus;
      outcomeNotes?: string;
    },
  ): Promise<CarePlanItem> => {
    return authApi<CarePlanItem>(`/api/v1/care-plans/${planId}/items/${itemId}`, {
      method: "PATCH",
      body: JSON.stringify({
        status: payload.status ?? null,
        outcome_notes: payload.outcomeNotes ?? null,
      }),
    });
  },

  close: async (
    planId: string,
    payload: { outcomeSummary: string; finalStatus?: "CLOSED" | "COMPLETED" | "CANCELLED" },
  ): Promise<ClinicalCarePlan> => {
    return authApi<ClinicalCarePlan>(`/api/v1/care-plans/${planId}/close`, {
      method: "POST",
      body: JSON.stringify({
        outcome_summary: payload.outcomeSummary,
        final_status: payload.finalStatus ?? "CLOSED",
      }),
    });
  },
};
