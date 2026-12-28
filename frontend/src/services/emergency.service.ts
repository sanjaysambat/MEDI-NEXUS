import { api, authApi } from "@/lib/api";

type ApiResult<T> = { success: boolean; data: T; message: string };
type PageResult<T> = {
  success: boolean;
  data: T[];
  meta: { page: number; limit: number; total: number };
};

export interface EmergencyHospital {
  id: string;
  name: string;
  distanceKm: number | null;
  address: string | null;
  city: string | null;
  state: string | null;
  phone: string | null;
  emergencyAvailable: true;
  departments: string[];
  services: string[];
  verificationStatus: "VERIFIED";
}

export interface AmbulanceResource {
  id: string;
  providerName: string;
  serviceType: string;
  contactPhone: string | null;
  officialReferenceUrl: string | null;
  coverageArea: string | null;
  city: string | null;
  state: string | null;
  distanceKm: number | null;
  availabilityStatus: "AVAILABLE" | "UNAVAILABLE" | "UNKNOWN" | "STALE";
  availabilityUpdatedAt: string | null;
  verificationStatus: string;
  activeStatus: boolean;
  dispatchIntegrationAvailable: false;
}

export interface BloodAvailability {
  bloodGroup: string;
  componentType: string;
  availabilityStatus: "AVAILABLE" | "UNAVAILABLE" | "UNKNOWN" | "STALE";
  availabilityUpdatedAt: string;
  verificationStatus: string;
}

export interface BloodBank {
  bank: {
    id: string;
    name: string;
    hospitalId: string | null;
    address: string | null;
    city: string | null;
    state: string | null;
    phone: string | null;
    officialReferenceUrl: string | null;
    distanceKm: number | null;
    verificationStatus: string;
    activeStatus: boolean;
  };
  availability: BloodAvailability[];
}

export interface EmergencyContact {
  id?: string;
  name: string;
  relationship?: string | null;
  phone: string;
  priority: number;
}

export interface EmergencyProfile {
  patient_id?: string;
  patientId?: string;
  patient_name?: string | null;
  patientName: string | null;
  blood_group?: string | null;
  bloodGroup: string | null;
  allergies: string | null;
  current_medications?: string | null;
  currentMedications: string | null;
  major_conditions?: string | null;
  majorConditions: string | null;
  emergency_notes?: string | null;
  emergencyNotes: string | null;
  contacts: EmergencyContact[];
  source?: string;
  last_updated_at?: string | null;
  lastUpdatedAt?: string | null;
}

export interface EmergencyGrant {
  id: string;
  patient_id?: string;
  patientId?: string;
  actor_user_id?: string;
  actorUserId?: string;
  reason?: string;
  scope: string;
  expires_at?: string;
  expiresAt?: string;
  revoked_at?: string | null;
  revokedAt?: string | null;
  active: boolean;
  created_at?: string;
  createdAt?: string;
}

export interface EmergencySummary {
  emergency_hospitals_count: number;
  verified_ambulance_services_count: number;
  verified_blood_banks_count: number;
  active_emergency_grants_count: number;
  has_emergency_profile: boolean;
  disclaimer: string;
}

export interface EmergencyAccessProfile {
  grant: EmergencyGrant;
  profile: EmergencyProfile;
}

export const emergencyService = {
  hospitals: async (params: {
    page?: number;
    limit?: number;
    search?: string;
    city?: string;
    state?: string;
    department?: string;
    latitude?: number;
    longitude?: number;
    radiusKm?: number;
  }) => {
    const query = new URLSearchParams();
    const names: Record<string, string> = { radiusKm: "radius_km" };
    Object.entries(params).forEach(([key, value]) => {
      if (value !== undefined && value !== "") query.set(names[key] ?? key, String(value));
    });
    return authApi<PageResult<EmergencyHospital>>(`/api/v1/emergency/hospitals?${query}`);
  },

  ambulances: async (params: {
    page?: number;
    limit?: number;
    city?: string;
    serviceType?: string;
    availabilityStatus?: string;
    latitude?: number;
    longitude?: number;
    radiusKm?: number;
  }) => {
    const query = new URLSearchParams();
    const names: Record<string, string> = {
      serviceType: "service_type",
      availabilityStatus: "availability_status",
      radiusKm: "radius_km",
    };
    Object.entries(params).forEach(([key, value]) => {
      if (value !== undefined && value !== "") query.set(names[key] ?? key, String(value));
    });
    return authApi<PageResult<AmbulanceResource>>(`/api/v1/emergency/ambulances?${query}`);
  },

  bloodBanks: async (params: {
    page?: number;
    limit?: number;
    city?: string;
    bloodGroup?: string;
    componentType?: string;
    availabilityStatus?: string;
    latitude?: number;
    longitude?: number;
    radiusKm?: number;
  }) => {
    const query = new URLSearchParams();
    const names: Record<string, string> = {
      bloodGroup: "blood_group",
      componentType: "component_type",
      availabilityStatus: "availability_status",
      radiusKm: "radius_km",
    };
    Object.entries(params).forEach(([key, value]) => {
      if (value !== undefined && value !== "") query.set(names[key] ?? key, String(value));
    });
    return authApi<PageResult<BloodBank>>(`/api/v1/emergency/blood-banks?${query}`);
  },

  ownProfile: async () =>
    (await authApi<ApiResult<EmergencyProfile>>("/api/v1/emergency/profile")).data,

  updateOwnProfile: async (data: Omit<EmergencyProfile, "patientName" | "source" | "lastUpdatedAt">) =>
    (
      await authApi<ApiResult<EmergencyProfile>>("/api/v1/emergency/profile", {
        method: "PATCH",
        body: JSON.stringify(data),
      })
    ).data,

  grantAccess: async (patientId: string, reason: string): Promise<EmergencyGrant> => {
    const res = await authApi<ApiResult<EmergencyGrant> | EmergencyGrant>("/api/v1/emergency/access", {
      method: "POST",
      body: JSON.stringify({ patient_id: patientId, reason }),
    });
    return ((res as any).data ?? res) as EmergencyGrant;
  },

  accessProfile: async (grantId: string): Promise<EmergencyAccessProfile> => {
    const res = await authApi<ApiResult<EmergencyAccessProfile> | EmergencyAccessProfile>(
      `/api/v1/emergency/access/${grantId}/profile`
    );
    return ((res as any).data ?? res) as EmergencyAccessProfile;
  },

  revokeAccess: async (grantId: string): Promise<EmergencyGrant> => {
    const res = await authApi<ApiResult<EmergencyGrant> | EmergencyGrant>(
      `/api/v1/emergency/access/${grantId}/revoke`,
      { method: "POST" }
    );
    return ((res as any).data ?? res) as EmergencyGrant;
  },

  listGrants: async (patientId?: string): Promise<EmergencyGrant[]> => {
    const q = patientId ? `?patient_id=${encodeURIComponent(patientId)}` : "";
    const res = await authApi<ApiResult<EmergencyGrant[]> | EmergencyGrant[]>(`/api/v1/emergency/access/grants${q}`);
    const items = (res as any).data ?? res;
    return Array.isArray(items) ? items : [];
  },

  createAmbulance: async (data: Record<string, unknown>) =>
    authApi<ApiResult<AmbulanceResource>>("/api/v1/emergency/admin/ambulances", {
      method: "POST",
      body: JSON.stringify(data),
    }),

  adminAmbulances: async () =>
    authApi<PageResult<AmbulanceResource>>("/api/v1/emergency/admin/ambulances?limit=100"),

  updateAmbulance: async (id: string, data: Record<string, unknown>) =>
    authApi<ApiResult<AmbulanceResource>>(`/api/v1/emergency/admin/ambulances/${id}`, {
      method: "PATCH",
      body: JSON.stringify(data),
    }),

  createBloodBank: async (data: Record<string, unknown>) =>
    authApi<ApiResult<BloodBank["bank"]>>("/api/v1/emergency/admin/blood-banks", {
      method: "POST",
      body: JSON.stringify(data),
    }),

  adminBloodBanks: async () =>
    authApi<PageResult<BloodBank["bank"]>>("/api/v1/emergency/admin/blood-banks?limit=100"),

  updateBloodAvailability: async (bankId: string, data: Record<string, unknown>) =>
    authApi<ApiResult<BloodAvailability>>(
      `/api/v1/emergency/admin/blood-banks/${bankId}/availability`,
      { method: "POST", body: JSON.stringify(data) },
    ),

  summary: async () =>
    (await authApi<ApiResult<EmergencySummary>>("/api/v1/emergency/summary")).data,

  listFieldAssessments: async (params?: { status?: string; patientId?: string; limit?: number }): Promise<any[]> => {
    const query = new URLSearchParams();
    if (params?.status) query.set("status", params.status);
    if (params?.patientId) query.set("patient_id", params.patientId);
    if (params?.limit != null) query.set("limit", String(params.limit));
    const qs = query.toString();
    const res = await authApi<any>(`/api/v1/emergency/field-assessments${qs ? `?${qs}` : ""}`);
    const items = res?.items ?? res?.data ?? res;
    return Array.isArray(items) ? items : [];
  },

  createFieldAssessment: async (payload: {
    patient_id?: string;
    unidentified_patient_label?: string;
    break_glass_grant_id?: string;
    presenting_complaint?: string;
    esi_level: number;
    triage_rationale?: string;
    clinical_notes?: string;
    airway_status?: "PATENT" | "MAINTAINABLE" | "OBSTRUCTED";
    breathing_status?: "NORMAL" | "LABORED" | "APNEIC" | "WHEEZING";
    circulation_status?: "NORMAL_PULSE" | "WEAK_RAPID" | "ABSENT_RADIAL";
    consciousness_avpu?: "ALERT" | "VOICE" | "PAIN" | "UNRESPONSIVE";
    bleeding_trauma?: "NONE" | "CONTROLLED" | "SEVERE_HEMORRHAGE" | "POLYTRAUMA";
  }): Promise<any> => {
    const res = await authApi<any>("/api/v1/emergency/field-assessments", {
      method: "POST",
      body: JSON.stringify(payload),
    });
    return res?.data ?? res;
  },

  reassessFieldTriage: async (
    assessmentId: string,
    payload: {
      esi_level: number;
      airway_status: "PATENT" | "MAINTAINABLE" | "OBSTRUCTED";
      breathing_status: "NORMAL" | "LABORED" | "APNEIC" | "WHEEZING";
      circulation_status: "NORMAL_PULSE" | "WEAK_RAPID" | "ABSENT_RADIAL";
      consciousness_avpu: "ALERT" | "VOICE" | "PAIN" | "UNRESPONSIVE";
      bleeding_trauma: "NONE" | "CONTROLLED" | "SEVERE_HEMORRHAGE" | "POLYTRAUMA";
      triage_rationale: string;
    },
  ): Promise<any> => {
    const res = await authApi<any>(`/api/v1/emergency/field-assessments/${assessmentId}/reassess`, {
      method: "POST",
      body: JSON.stringify(payload),
    });
    return res?.data ?? res;
  },

  submitFieldAssessment: async (assessmentId: string): Promise<any> => {
    const res = await authApi<any>(`/api/v1/emergency/field-assessments/${assessmentId}/submit`, {
      method: "POST",
    });
    return res?.data ?? res;
  },

  listIncomingHandovers: async (): Promise<any[]> => {
    const res = await authApi<any>("/api/v1/emergency/handovers/incoming");
    const items = res?.items ?? res?.data ?? res;
    return Array.isArray(items) ? items : [];
  },

  acknowledgeIncomingHandover: async (
    handoverId: string,
    payload: { receiving_clinician_name?: string; acknowledgement_notes?: string },
  ): Promise<any> => {
    const res = await authApi<any>(`/api/v1/emergency/handovers/${handoverId}/acknowledge`, {
      method: "POST",
      body: JSON.stringify(payload),
    });
    return res?.data ?? res;
  },

  rejectIncomingHandover: async (
    handoverId: string,
    payload: { rejection_reason: string },
  ): Promise<any> => {
    const res = await authApi<any>(`/api/v1/emergency/handovers/${handoverId}/reject`, {
      method: "POST",
      body: JSON.stringify(payload),
    });
    return res?.data ?? res;
  },
};
