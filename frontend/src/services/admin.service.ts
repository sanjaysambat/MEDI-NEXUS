import { authApi } from "@/lib/api";

export interface SystemSummary {
  role: string;
  user_id: string;
  system_summary?: {
    total_users: number;
    active_users: number;
    total_appointments: number;
    total_prescriptions: number;
    total_telemedicine_sessions: number;
    total_insurance_claims: number;
    total_clinical_alerts: number;
    total_notifications: number;
  };
  disclaimer?: string;
}

export interface SystemHealthData {
  status: string;
  api_version: string;
  database_connected: boolean;
  migration_baseline: string;
  subsystems: Record<string, string>;
  checked_at: string;
}

export interface AuditLogItem {
  id: string;
  action: string;
  entity_type: string;
  entity_id: string | null;
  user_id: string | null;
  ip_address: string | null;
  user_agent: string | null;
  created_at: string;
}

export interface AuditAnalyticsResponse {
  items: AuditLogItem[];
  total: number;
  limit: number;
  offset: number;
}

export interface AppointmentAnalytics {
  total: number;
  pending: number;
  confirmed: number;
  completed: number;
  cancelled: number;
  telemedicine: number;
  in_person: number;
  by_status: Record<string, number>;
  by_type: Record<string, number>;
  date_from?: string | null;
  date_to?: string | null;
}

export interface PrescriptionAnalytics {
  total_prescriptions: number;
  active: number;
  dispensed: number;
  cancelled: number;
  expired: number;
  by_status: Record<string, number>;
  date_from?: string | null;
  date_to?: string | null;
}

export interface LaboratoryAnalytics {
  orders_total: number;
  orders_by_status: Record<string, number>;
  reports_total: number;
  reports_by_status: Record<string, number>;
  date_from?: string | null;
  date_to?: string | null;
}

export interface ClinicalAIAnalytics {
  total_alerts: number;
  active_alerts: number;
  acknowledged_alerts: number;
  resolved_alerts: number;
  alerts_by_category: Record<string, number>;
  alerts_by_severity: Record<string, number>;
  high_priority_alerts: number;
  disclaimer: string;
  date_from?: string | null;
  date_to?: string | null;
}

export interface InsuranceAnalytics {
  total_claims: number;
  claims_by_status: Record<string, number>;
  total_claimed_amount: number;
  pre_authorizations_total: number;
  pre_authorizations_by_status: Record<string, number>;
  date_from?: string | null;
  date_to?: string | null;
}

export interface EmergencyAnalytics {
  emergency_info_records: number;
  active_access_grants: number;
  expired_access_grants: number;
  total_ambulances: number;
  available_ambulances: number;
  total_blood_banks: number;
  blood_units_available: number;
  disclaimer: string;
  date_from?: string | null;
  date_to?: string | null;
}

export interface NotificationAnalytics {
  total_notifications: number;
  unread_notifications: number;
  read_notifications: number;
  notifications_by_type: Record<string, number>;
  notifications_by_channel: Record<string, number>;
  delivery_disposition: Record<string, string>;
  date_from?: string | null;
  date_to?: string | null;
}

export interface LivenessResponse {
  status: string;
  service: string;
  timestamp: string;
}

export interface ReadinessResponse {
  status: string;
  database: string;
  service: string;
  timestamp: string;
}

export interface HealthReportResponse {
  status: string;
  service: string;
  version: string;
  timestamp: string;
  dependencies: Record<string, { status: string; latency_ms?: number; details?: Record<string, unknown> }>;
}

export interface ABDMGatewayStatusResponse {
  status: string;
  mode: string;
  bridge_id?: string;
  endpoints_available?: string[];
  disclaimer: string;
}

export interface FHIRValidationResponse {
  valid: boolean;
  issues: Array<{ severity: string; code: string; details: string }>;
}

export interface ConsentRecord {
  id: string;
  patient_id: string;
  doctor_id?: string | null;
  consent_type: string;
  status: string;
  valid_until: string;
  created_at: string;
}

export const adminService = {
  getSystemSummary: async (): Promise<SystemSummary> => {
    const res = await authApi<SystemSummary>("/api/v1/analytics/summary");
    return res;
  },

  getSystemHealth: async (): Promise<SystemHealthData> => {
    const res = await authApi<SystemHealthData>("/api/v1/analytics/system-health");
    return res;
  },

  getAuditLogs: async (params?: {
    action?: string;
    entity_type?: string;
    limit?: number;
    offset?: number;
    date_from?: string;
    date_to?: string;
  }): Promise<AuditAnalyticsResponse> => {
    const query = new URLSearchParams();
    if (params?.limit) query.set("limit", String(params.limit));
    if (params?.offset) query.set("offset", String(params.offset));
    if (params?.action) query.set("action", params.action);
    if (params?.entity_type) query.set("entity_type", params.entity_type);
    if (params?.date_from) query.set("date_from", params.date_from);
    if (params?.date_to) query.set("date_to", params.date_to);

    const qs = query.toString();
    const endpoint = qs ? `/api/v1/analytics/audit?${qs}` : "/api/v1/analytics/audit";
    const res = await authApi<AuditAnalyticsResponse>(endpoint);
    return res;
  },

  getAppointmentAnalytics: async (params?: {
    date_from?: string;
    date_to?: string;
  }): Promise<AppointmentAnalytics> => {
    const query = new URLSearchParams();
    if (params?.date_from) query.set("date_from", params.date_from);
    if (params?.date_to) query.set("date_to", params.date_to);
    const qs = query.toString();
    return await authApi<AppointmentAnalytics>(qs ? `/api/v1/analytics/appointments?${qs}` : "/api/v1/analytics/appointments");
  },

  getPrescriptionAnalytics: async (params?: {
    date_from?: string;
    date_to?: string;
  }): Promise<PrescriptionAnalytics> => {
    const query = new URLSearchParams();
    if (params?.date_from) query.set("date_from", params.date_from);
    if (params?.date_to) query.set("date_to", params.date_to);
    const qs = query.toString();
    return await authApi<PrescriptionAnalytics>(qs ? `/api/v1/analytics/prescriptions?${qs}` : "/api/v1/analytics/prescriptions");
  },

  getLaboratoryAnalytics: async (params?: {
    date_from?: string;
    date_to?: string;
  }): Promise<LaboratoryAnalytics> => {
    const query = new URLSearchParams();
    if (params?.date_from) query.set("date_from", params.date_from);
    if (params?.date_to) query.set("date_to", params.date_to);
    const qs = query.toString();
    return await authApi<LaboratoryAnalytics>(qs ? `/api/v1/analytics/laboratory?${qs}` : "/api/v1/analytics/laboratory");
  },

  getClinicalAIAnalytics: async (params?: {
    date_from?: string;
    date_to?: string;
  }): Promise<ClinicalAIAnalytics> => {
    const query = new URLSearchParams();
    if (params?.date_from) query.set("date_from", params.date_from);
    if (params?.date_to) query.set("date_to", params.date_to);
    const qs = query.toString();
    return await authApi<ClinicalAIAnalytics>(qs ? `/api/v1/analytics/clinical-ai?${qs}` : "/api/v1/analytics/clinical-ai");
  },

  getInsuranceAnalytics: async (params?: {
    date_from?: string;
    date_to?: string;
  }): Promise<InsuranceAnalytics> => {
    const query = new URLSearchParams();
    if (params?.date_from) query.set("date_from", params.date_from);
    if (params?.date_to) query.set("date_to", params.date_to);
    const qs = query.toString();
    return await authApi<InsuranceAnalytics>(qs ? `/api/v1/analytics/insurance?${qs}` : "/api/v1/analytics/insurance");
  },

  getEmergencyAnalytics: async (params?: {
    date_from?: string;
    date_to?: string;
  }): Promise<EmergencyAnalytics> => {
    const query = new URLSearchParams();
    if (params?.date_from) query.set("date_from", params.date_from);
    if (params?.date_to) query.set("date_to", params.date_to);
    const qs = query.toString();
    return await authApi<EmergencyAnalytics>(qs ? `/api/v1/analytics/emergency?${qs}` : "/api/v1/analytics/emergency");
  },

  getNotificationAnalytics: async (params?: {
    date_from?: string;
    date_to?: string;
  }): Promise<NotificationAnalytics> => {
    const query = new URLSearchParams();
    if (params?.date_from) query.set("date_from", params.date_from);
    if (params?.date_to) query.set("date_to", params.date_to);
    const qs = query.toString();
    return await authApi<NotificationAnalytics>(qs ? `/api/v1/analytics/notifications?${qs}` : "/api/v1/analytics/notifications");
  },

  getLivenessProbe: async (): Promise<LivenessResponse> => {
    return await authApi<LivenessResponse>("/api/v1/health/live");
  },

  getReadinessProbe: async (): Promise<ReadinessResponse> => {
    return await authApi<ReadinessResponse>("/api/v1/health/ready");
  },

  getOperationalHealthReport: async (): Promise<HealthReportResponse> => {
    return await authApi<HealthReportResponse>("/api/v1/health");
  },

  getHealthMetrics: async (): Promise<{
    provider: string;
    external_integration: string;
    timestamp: string;
    uptime_seconds: number;
    requests_total: number;
    status_code_distribution: Record<string, number>;
    http_methods: Record<string, number>;
    latency_summary_ms: { count: number; avg_ms: number; min_ms: number; max_ms: number };
    security_metrics: {
      auth_failures_total: number;
      authz_denials_total: number;
      rate_limit_events_total: number;
    };
    reliability_metrics: {
      database_errors_total: number;
      domain_errors_total: number;
      slow_requests_total: number;
    };
  }> => {
    return await authApi("/api/v1/metrics");
  },

  getAbdmStatus: async (): Promise<ABDMGatewayStatusResponse> => {
    return await authApi<ABDMGatewayStatusResponse>("/api/v1/interoperability/abdm/status");
  },

  validateFhirResource: async (resource: Record<string, unknown>): Promise<FHIRValidationResponse> => {
    return await authApi<FHIRValidationResponse>("/api/v1/interoperability/validate", {
      method: "POST",
      body: JSON.stringify({ resource }),
    });
  },

  getConsents: async (params?: {
    active_only?: boolean;
    consent_type?: string;
    page?: number;
    limit?: number;
  }): Promise<{ items: ConsentRecord[]; total: number }> => {
    const query = new URLSearchParams();
    if (params?.active_only !== undefined) query.set("active_only", String(params.active_only));
    if (params?.consent_type) query.set("consent_type", params.consent_type);
    if (params?.page) query.set("page", String(params.page));
    if (params?.limit) query.set("limit", String(params.limit));
    const qs = query.toString();
    const res = await authApi<any>(qs ? `/api/v1/consents?${qs}` : "/api/v1/consents");
    const items = res.items || res.data || (Array.isArray(res) ? res : []);
    const total = res.total ?? items.length;
    return { items, total };
  },

  getConsentHistory: async (): Promise<{ items: ConsentRecord[]; total: number }> => {
    const res = await authApi<any>("/api/v1/consents/history");
    const items = res.items || res.data || (Array.isArray(res) ? res : []);
    const total = res.total ?? items.length;
    return { items, total };
  },

  listPlatformUsers: async (params?: {
    search?: string;
    role?: string;
    is_active?: boolean;
    page?: number;
    limit?: number;
  }): Promise<{
    items: Array<{
      id: string;
      email: string;
      fullName: string;
      phone?: string | null;
      role: string;
      isActive: boolean;
      emailVerified: boolean;
      failedLogins: number;
      lockedUntil: string | null;
      hospitalId?: string | null;
      insuranceProviderId?: string | null;
      pharmacyId?: string | null;
      createdAt: string;
    }>;
    meta: { page: number; limit: number; total: number };
  }> => {
    const query = new URLSearchParams();
    if (params?.search) query.set("search", params.search);
    if (params?.role) query.set("role", params.role);
    if (params?.is_active !== undefined) query.set("is_active", String(params.is_active));
    if (params?.page) query.set("page", String(params.page));
    if (params?.limit) query.set("limit", String(params.limit));
    const qs = query.toString();
    return await authApi(qs ? `/api/v1/admin/users?${qs}` : "/api/v1/admin/users");
  },

  createPlatformUser: async (payload: {
    email: string;
    password: string;
    fullName: string;
    phone?: string;
    role: string;
    isActive?: boolean;
    emailVerified?: boolean;
    hospitalId?: string;
    insuranceProviderId?: string;
    pharmacyId?: string;
  }) => {
    return await authApi<any>("/api/v1/admin/users", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },

  updatePlatformUser: async (
    userId: string,
    payload: {
      fullName?: string;
      phone?: string;
      role?: string;
      isActive?: boolean;
      emailVerified?: boolean;
      resetLockout?: boolean;
      hospitalId?: string;
      insuranceProviderId?: string;
      pharmacyId?: string;
    }
  ) => {
    return await authApi<any>(`/api/v1/admin/users/${userId}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    });
  },

  assignUserFacilityOwnership: async (
    userId: string,
    payload: {
      hospitalId?: string;
      insuranceProviderId?: string;
      pharmacyId?: string;
      department?: string;
      roleTitle?: string;
      licenseNumber?: string;
    }
  ) => {
    return await authApi<any>(`/api/v1/admin/users/${userId}/assignments`, {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },

  deletePlatformUser: async (userId: string): Promise<void> => {
    await authApi<void>(`/api/v1/admin/users/${userId}`, { method: "DELETE" });
  },
};
