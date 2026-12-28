import { authApi } from "@/lib/api";

export interface CriticalThreshold {
  id: string;
  labTestId?: string | null;
  testCode?: string | null;
  parameterName?: string;
  parameter_name?: string;
  unit: string;
  criticalLow?: number | null;
  critical_low?: number | null;
  criticalHigh?: number | null;
  critical_high?: number | null;
  criticalQualitativeValues?: string[] | null;
  referenceStandard?: string;
  reference_standard?: string;
  escalationSlaMinutes?: number;
  escalation_sla_minutes?: number;
  isActive?: boolean;
}

export interface LabCriticalAlert {
  id: string;
  labOrderId?: string;
  lab_order_id?: string;
  labResultId?: string;
  patientId?: string;
  parameterName?: string;
  parameter_name?: string;
  observedValue?: string;
  observed_value?: string;
  unit?: string | null;
  triggerDirection?: string;
  trigger_direction?: string;
  severity: string;
  status: string;
  escalationLevel?: number;
  escalation_level?: number;
  notificationAttempts?: number;
  notification_attempts?: number;
  notificationDeliveryStatus?: string;
  notification_delivery_status?: string;
  lastNotificationError?: string | null;
  detectedAt?: string;
  detected_at?: string;
  acknowledgedAt?: string | null;
  acknowledged_at?: string | null;
  acknowledgementNotes?: string | null;
  resolvedAt?: string | null;
  resolved_at?: string | null;
  resolutionEvidence?: string | null;
}

export const criticalValueService = {
  listThresholds: async (): Promise<CriticalThreshold[]> => {
    const res = await authApi<CriticalThreshold[]>("/api/v1/critical-values/thresholds");
    return Array.isArray(res) ? res : [];
  },

  createThreshold: async (payload: {
    labTestId?: string | null;
    testCode?: string;
    parameterName: string;
    unit: string;
    criticalLow?: number | null;
    criticalHigh?: number | null;
    criticalQualitativeValues?: string[];
    referenceStandard: string;
    escalationSlaMinutes?: number;
  }): Promise<CriticalThreshold> => {
    return authApi<CriticalThreshold>("/api/v1/critical-values/thresholds", {
      method: "POST",
      body: JSON.stringify({
        lab_test_id: payload.labTestId ?? null,
        test_code: payload.testCode || null,
        parameter_name: payload.parameterName,
        unit: payload.unit,
        critical_low: payload.criticalLow ?? null,
        critical_high: payload.criticalHigh ?? null,
        critical_qualitative_values: payload.criticalQualitativeValues ?? null,
        reference_standard: payload.referenceStandard,
        escalation_sla_minutes: payload.escalationSlaMinutes ?? 15,
      }),
    });
  },

  evaluateOrder: async (orderId: string): Promise<LabCriticalAlert[]> => {
    const res = await authApi<LabCriticalAlert[]>(
      `/api/v1/critical-values/evaluate/${orderId}`,
      { method: "POST" },
    );
    return Array.isArray(res) ? res : [];
  },

  listAlerts: async (params?: { status?: string; orderId?: string }): Promise<LabCriticalAlert[]> => {
    const q = new URLSearchParams();
    if (params?.status && params.status !== "ALL") q.set("status", params.status);
    if (params?.orderId) q.set("order_id", params.orderId);
    const qs = q.toString();
    const res = await authApi<LabCriticalAlert[]>(`/api/v1/critical-values/alerts${qs ? `?${qs}` : ""}`);
    return Array.isArray(res) ? res : [];
  },

  retryNotification: async (alertId: string): Promise<LabCriticalAlert> => {
    return authApi<LabCriticalAlert>(
      `/api/v1/critical-values/alerts/${alertId}/retry-notification`,
      { method: "POST" },
    );
  },

  escalateAlert: async (alertId: string, escalationReason: string): Promise<LabCriticalAlert> => {
    return authApi<LabCriticalAlert>(`/api/v1/critical-values/alerts/${alertId}/escalate`, {
      method: "POST",
      body: JSON.stringify({ escalation_reason: escalationReason }),
    });
  },

  acknowledgeAlert: async (
    alertId: string,
    acknowledgementNotes: string,
  ): Promise<LabCriticalAlert> => {
    return authApi<LabCriticalAlert>(`/api/v1/critical-values/alerts/${alertId}/acknowledge`, {
      method: "POST",
      body: JSON.stringify({ acknowledgement_notes: acknowledgementNotes }),
    });
  },

  resolveAlert: async (alertId: string, resolutionEvidence: string): Promise<LabCriticalAlert> => {
    return authApi<LabCriticalAlert>(`/api/v1/critical-values/alerts/${alertId}/resolve`, {
      method: "POST",
      body: JSON.stringify({ resolution_evidence: resolutionEvidence }),
    });
  },
};
