import { authApi } from "@/lib/api";

export interface ModelEvaluationSummary {
  id: string;
  task_type: string;
  auroc?: number | null;
  auprc?: number | null;
  sensitivity?: number | null;
  specificity?: number | null;
  brier_score?: number | null;
  ece_score?: number | null;
  mae?: number | null;
  rmse?: number | null;
  smape?: number | null;
  confidence_intervals?: Record<string, unknown>;
  subgroup_metrics?: Record<string, unknown>;
  feature_importances?: Array<{
    feature: string;
    standardized_weight: number;
    abs_importance: number;
  }>;
}

export interface RegisteredPredictiveModel {
  id: string;
  model_name: string;
  model_version: string;
  framework: string;
  status: string;
  intended_use: string;
  limitations?: string | null;
  created_at?: string | null;
  evaluation?: ModelEvaluationSummary | null;
}

export interface DriftReportItem {
  id: string;
  model_registry_id: string;
  psi_max: number;
  mean_ks_stat: number;
  drift_status: "NOMINAL" | "WARNING" | "DRIFT_DETECTED";
  sample_count: number;
  checked_at: string;
}

export interface GovernanceApprovalItem {
  id: string;
  model_registry_id: string;
  action: string;
  from_status: string;
  to_status: string;
  rationale: string;
  decided_at: string;
}

export interface GovernanceOverviewResponse {
  models: RegisteredPredictiveModel[];
  recent_drift_reports: DriftReportItem[];
  recent_approvals: GovernanceApprovalItem[];
  advisory_notice: string;
}

export interface ForecastPoint {
  date: string;
  predicted_occupied_beds?: number;
  predicted_units?: number;
  lower_95: number;
  upper_95: number;
  is_prediction: boolean;
  data_label: string;
}

export interface BedForecastResponse {
  forecast_id: string;
  department: string;
  total_configured_beds: number;
  horizon_days: number;
  history_mode: string;
  capacity_status: string;
  evaluation_metrics: { mae: number; rmse: number; smape: number };
  forecast: ForecastPoint[];
  advisory_only: boolean;
  disclaimer: string;
}

export interface PharmacyForecastResponse {
  forecast_id: string;
  target_medicine: string;
  current_stock_units: number;
  horizon_days: number;
  history_mode: string;
  cumulative_predicted_demand: number;
  days_of_stock_cover: number;
  stock_status: "OK" | "SHORTAGE_RISK" | "EXCESS_RISK";
  advisory_reorder_suggestion_units: number;
  auto_order_created: boolean;
  advisory_only: boolean;
  evaluation_metrics: { mae: number; rmse: number; smape: number };
  forecast: ForecastPoint[];
  disclaimer: string;
}

export const predictiveAiService = {
  getGovernanceOverview: async (): Promise<GovernanceOverviewResponse> => {
    const res = await authApi<{ data: GovernanceOverviewResponse }>("/api/v1/predictive-ai/models/governance");
    return res.data;
  },

  trainModel: async (payload: {
    model_name:
      | "deterioration_risk"
      | "readmission_risk"
      | "length_of_stay_days"
      | "clinical_risk_stratification";
    model_version: string;
    sample_size?: number;
    seed?: number;
    notes?: string;
  }) => {
    const res = await authApi<{ data: unknown }>("/api/v1/predictive-ai/models/train", {
      method: "POST",
      body: JSON.stringify(payload),
    });
    return res.data;
  },

  transitionModelStatus: async (
    registryId: string,
    payload: { target_status: "STAGING" | "PRODUCTION" | "RETIRED"; rationale: string }
  ) => {
    const res = await authApi<{ data: unknown }>(`/api/v1/predictive-ai/models/${registryId}/transition`, {
      method: "POST",
      body: JSON.stringify(payload),
    });
    return res.data;
  },

  rollbackModel: async (
    modelName: string,
    payload: { target_version: string; rationale: string }
  ) => {
    const res = await authApi<{ data: unknown }>(`/api/v1/predictive-ai/models/${modelName}/rollback`, {
      method: "POST",
      body: JSON.stringify(payload),
    });
    return res.data;
  },

  forecastBeds: async (payload: {
    hospital_id?: string;
    department?: string;
    horizon_days?: number;
  }): Promise<BedForecastResponse> => {
    const res = await authApi<{ data: BedForecastResponse }>("/api/v1/predictive-ai/forecast/beds", {
      method: "POST",
      body: JSON.stringify(payload),
    });
    return res.data;
  },

  forecastPharmacyDemand: async (payload: {
    medicine_id?: string;
    medicine_name?: string;
    horizon_days?: number;
  }): Promise<PharmacyForecastResponse> => {
    const res = await authApi<{ data: PharmacyForecastResponse }>("/api/v1/predictive-ai/forecast/pharmacy", {
      method: "POST",
      body: JSON.stringify(payload),
    });
    return res.data;
  },

  verifyDocumentEntities: async (
    documentId: string,
    payload: {
      decisions: Array<{ entity_id: string; decision: "VERIFIED" | "REJECTED" }>;
      commit_to_medical_record?: boolean;
      clinical_notes?: string;
    }
  ) => {
    const res = await authApi<{ data: unknown }>(`/api/v1/predictive-ai/documents/${documentId}/entities/verify`, {
      method: "POST",
      body: JSON.stringify(payload),
    });
    return res.data;
  },
};
