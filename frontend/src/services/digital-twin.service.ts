import { authApi } from "@/lib/api";

type ApiResult<T> = { success: boolean; data: T; message: string };

export interface DigitalTwinSummary {
  patientId: string;
  status: "HEALTHY" | "MONITORING" | "AT_RISK" | "INSUFFICIENT_DATA";
  decisionSupportOnly: boolean;
  disclaimer: string;
  evidenceSources: Record<string, number>;
  riskSummary: Array<{
    model_name: string;
    model_status: string;
    risk_category: string;
    confidence: number | null;
    prediction_timestamp: string;
  }>;
  agents: Array<{ name: string; status: string; summary: string }>;
  worldModel: {
    careTrajectory: string;
    confidence: string;
    safetyGate: string;
  };
}

export interface DigitalTwinScenario {
  simulationOnly: boolean;
  patientId: string;
  scenarios: Array<{
    name: string;
    description: string;
    alertLevel: string;
    safetyGuard: string;
    requiresClinicalReview: boolean;
    simulationOnly: boolean;
  }>;
  disclaimer: string;
}

export const digitalTwinService = {
  summary: async () =>
    (await authApi<ApiResult<DigitalTwinSummary>>("/api/v1/digital-twin/patient/me/summary")).data,

  simulate: async (scenario: "FOLLOW_UP" | "ESCALATION") =>
    (
      await authApi<ApiResult<DigitalTwinScenario>>(
        "/api/v1/digital-twin/patient/me/scenarios",
        { method: "POST", body: JSON.stringify({ scenario }) },
      )
    ).data,
};