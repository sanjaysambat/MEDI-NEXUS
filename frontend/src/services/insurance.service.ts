import { authApi } from "@/lib/api";

type ApiResult<T> = { success: boolean; data: T; message: string };
type PageResult<T> = {
  success: boolean;
  data: T[];
  meta: { page: number; limit: number; total: number };
};

export interface InsuranceProvider {
  id: string;
  name: string;
  code: string | null;
  phone: string | null;
  email: string | null;
  website: string | null;
  supportInformation: string | null;
  verificationStatus: string;
}

export interface InsuranceCoverage {
  hospitalization?: boolean | null;
  diagnostics?: boolean | null;
  emergencyCare?: boolean | null;
  surgery?: boolean | null;
  outpatientCare?: boolean | null;
  pharmacy?: boolean | null;
  roomCoverage?: string | null;
  exclusions: string[];
  waitingPeriods: string[];
}

export interface InsurancePolicy {
  id: string;
  patientId?: string | null;
  providerId: string;
  providerName: string;
  policyNumberReference: string;
  policyType: string;
  startDate: string;
  endDate: string | null;
  status: string;
  eligibilityStatus: "ACTIVE" | "INACTIVE" | "EXPIRED" | "PENDING_VERIFICATION" | "UNKNOWN";
  eligibilitySource: string;
  coverageSummary: string | null;
  coverageDetails: InsuranceCoverage | null;
}

export interface InsurancePatientRef {
  id: string;
  fullName: string;
  city?: string | null;
  maskedEmail?: string | null;
}

export interface InsuranceClaim {
  id: string;
  patientId?: string | null;
  claimReference: string;
  policyId: string;
  providerName: string;
  hospitalId: string | null;
  claimType: "CASHLESS" | "REIMBURSEMENT" | "PHARMACY";
  serviceDate: string;
  amount: string | null;
  status: string;
  description: string | null;
  submittedAt: string | null;
  createdAt: string;
  updatedAt: string;
  decisionSource: "PLATFORM_RECORDED";
  documentAttachmentAvailable: false;
  documentChecklist: Array<{
    documentType: string;
    label: string;
    platformSuggested: boolean;
    attached: false;
  }>;
}

export interface InsurancePreauthorization {
  id: string;
  patientId?: string | null;
  requestReference: string;
  policyId: string;
  providerName: string;
  hospitalId: string;
  hospitalName: string;
  doctorId: string | null;
  serviceDate: string;
  amount: string | null;
  status: string;
  description: string | null;
  submittedAt: string | null;
  createdAt: string;
  updatedAt: string;
  decisionSource: "PLATFORM_RECORDED";
  documentAttachmentAvailable: false;
}

export interface InsuranceTimelineEvent {
  id: string;
  eventType: string;
  status: string;
  message: string;
  createdAt: string;
}

export interface InsuranceSummary {
  activePolicies: number;
  totalClaims: number;
  pendingClaims: number;
  pendingPreauthorizations: number;
  expiringPolicies: number;
}

function unwrapItems<T>(res: any): T[] {
  const arr = res?.items ?? res?.data ?? (Array.isArray(res) ? res : []);
  return Array.isArray(arr) ? arr : [];
}

function normalizeProvider(p: any): InsuranceProvider {
  return {
    id: String(p.id),
    name: p.name,
    code: p.code ?? null,
    phone: p.phone ?? null,
    email: p.email ?? null,
    website: p.website ?? null,
    supportInformation: p.support_information ?? p.supportInformation ?? null,
    verificationStatus: p.verification_status ?? p.verificationStatus ?? "UNVERIFIED",
  };
}

function normalizePolicy(p: any): InsurancePolicy {
  return {
    id: String(p.id),
    patientId: p.patient_id ?? p.patientId ?? null,
    providerId: String(p.provider_id ?? p.providerId ?? ""),
    providerName: p.provider_name ?? p.providerName ?? "Insurance Provider",
    policyNumberReference: p.policy_number_reference ?? p.policyNumberReference ?? "",
    policyType: p.policy_type ?? p.policyType ?? "",
    startDate: p.start_date ?? p.startDate ?? "",
    endDate: p.end_date ?? p.endDate ?? null,
    status: p.status ?? "ACTIVE",
    eligibilityStatus: p.eligibility_status ?? p.eligibilityStatus ?? "UNKNOWN",
    eligibilitySource: p.eligibility_source ?? p.eligibilitySource ?? "PLATFORM_RECORDED",
    coverageSummary: p.coverage_summary ?? p.coverageSummary ?? null,
    coverageDetails: p.coverage_details ?? p.coverageDetails ?? null,
  };
}

function normalizeClaim(c: any): InsuranceClaim {
  return {
    ...c,
    id: String(c.id),
    patientId: c.patient_id ?? c.patientId ?? null,
    claimReference: c.claim_reference ?? c.claimReference ?? "",
    policyId: String(c.policy_id ?? c.policyId ?? ""),
    providerName: c.provider_name ?? c.providerName ?? "Insurance Provider",
    hospitalId: c.hospital_id ?? c.hospitalId ?? null,
    claimType: c.claim_type ?? c.claimType ?? "REIMBURSEMENT",
    serviceDate: c.service_date ?? c.serviceDate ?? "",
    amount: c.amount != null ? String(c.amount) : null,
    status: c.status ?? "DRAFT",
    description: c.description ?? null,
    submittedAt: c.submitted_at ?? c.submittedAt ?? null,
    createdAt: c.created_at ?? c.createdAt ?? "",
    updatedAt: c.updated_at ?? c.updatedAt ?? "",
    decisionSource: "PLATFORM_RECORDED",
    documentAttachmentAvailable: false,
    documentChecklist: Array.isArray(c.documentChecklist) ? c.documentChecklist : [],
  };
}

function normalizePreauth(p: any): InsurancePreauthorization {
  return {
    ...p,
    id: String(p.id),
    patientId: p.patient_id ?? p.patientId ?? null,
    requestReference: p.request_reference ?? p.requestReference ?? "",
    policyId: String(p.policy_id ?? p.policyId ?? ""),
    providerName: p.provider_name ?? p.providerName ?? "Insurance Provider",
    hospitalId: String(p.hospital_id ?? p.hospitalId ?? ""),
    hospitalName: p.hospital_name ?? p.hospitalName ?? "Hospital",
    doctorId: p.doctor_id ?? p.doctorId ?? null,
    serviceDate: p.service_date ?? p.serviceDate ?? "",
    amount: p.amount != null ? String(p.amount) : null,
    status: p.status ?? "DRAFT",
    description: p.description ?? null,
    submittedAt: p.submitted_at ?? p.submittedAt ?? null,
    createdAt: p.created_at ?? p.createdAt ?? "",
    updatedAt: p.updated_at ?? p.updatedAt ?? "",
    decisionSource: "PLATFORM_RECORDED",
    documentAttachmentAvailable: false,
  };
}

export const insuranceService = {
  patients: async (search?: string): Promise<InsurancePatientRef[]> => {
    const q = search?.trim() ? `?search=${encodeURIComponent(search.trim())}` : "";
    const res = await authApi<any>(`/api/v1/insurance/patients${q}`);
    return unwrapItems<InsurancePatientRef>(res);
  },

  providers: async (): Promise<InsuranceProvider[]> => {
    const res = await authApi<any>("/api/v1/insurance/providers");
    return unwrapItems<any>(res).map(normalizeProvider);
  },

  policies: async (): Promise<InsurancePolicy[]> => {
    const res = await authApi<any>("/api/v1/insurance/policies");
    return unwrapItems<any>(res).map(normalizePolicy);
  },

  getPolicy: async (policyId: string): Promise<InsurancePolicy> => {
    const res = await authApi<any>(`/api/v1/insurance/policies/${policyId}`);
    return normalizePolicy(res.data ?? res);
  },

  createPolicy: async (data: {
    providerId: string;
    patientId?: string;
    policyNumber: string;
    policyType: string;
    startDate: string;
    endDate?: string;
    coverageSummary?: string;
    coverageDetails?: Partial<InsuranceCoverage>;
  }): Promise<InsurancePolicy> => {
    const body: Record<string, any> = {
      provider_id: data.providerId,
      policy_number: data.policyNumber.trim(),
      policy_type: data.policyType.trim(),
      start_date: data.startDate,
    };
    if (data.patientId?.trim()) body.patient_id = data.patientId.trim();
    if (data.endDate?.trim()) body.end_date = data.endDate.trim();
    if (data.coverageSummary?.trim()) body.coverage_summary = data.coverageSummary.trim();
    if (data.coverageDetails) body.coverage_details = data.coverageDetails;
    const res = await authApi<any>("/api/v1/insurance/policies", {
      method: "POST",
      body: JSON.stringify(body),
    });
    return normalizePolicy(res.data ?? res);
  },

  claims: async (): Promise<InsuranceClaim[]> => {
    const res = await authApi<any>("/api/v1/insurance/claims?page_size=50");
    return unwrapItems<any>(res).map(normalizeClaim);
  },

  getClaim: async (claimId: string): Promise<InsuranceClaim> => {
    const res = await authApi<any>(`/api/v1/insurance/claims/${claimId}`);
    return normalizeClaim(res.data ?? res);
  },

  createClaim: async (data: {
    policyId: string;
    patientId?: string;
    hospitalId?: string;
    claimType: InsuranceClaim["claimType"];
    serviceDate: string;
    amount?: string;
    description?: string;
  }): Promise<InsuranceClaim> => {
    const body: Record<string, any> = {
      policy_id: data.policyId,
      claim_type: data.claimType,
      service_date: data.serviceDate,
    };
    if (data.patientId?.trim()) body.patient_id = data.patientId.trim();
    if (data.hospitalId?.trim()) body.hospital_id = data.hospitalId.trim();
    if (data.amount?.trim()) body.amount = data.amount.trim();
    if (data.description?.trim()) body.description = data.description.trim();
    const res = await authApi<any>("/api/v1/insurance/claims", {
      method: "POST",
      body: JSON.stringify(body),
    });
    return normalizeClaim(res.data ?? res);
  },

  submitClaim: async (claimId: string): Promise<InsuranceClaim> => {
    const res = await authApi<any>(`/api/v1/insurance/claims/${claimId}/submit`, { method: "POST" });
    return normalizeClaim(res.data ?? res);
  },

  cancelDraftClaim: async (claimId: string): Promise<InsuranceClaim> => {
    const res = await authApi<any>(`/api/v1/insurance/claims/${claimId}/cancel`, { method: "POST" });
    return normalizeClaim(res.data ?? res);
  },

  claimTimeline: async (claimId: string): Promise<InsuranceTimelineEvent[]> => {
    const res = await authApi<any>(`/api/v1/insurance/claims/${claimId}/timeline`);
    return unwrapItems<InsuranceTimelineEvent>(res);
  },

  preauthorizations: async (): Promise<InsurancePreauthorization[]> => {
    const res = await authApi<any>("/api/v1/insurance/preauthorizations?page_size=50");
    return unwrapItems<any>(res).map(normalizePreauth);
  },

  getPreauthorization: async (requestId: string): Promise<InsurancePreauthorization> => {
    const res = await authApi<any>(`/api/v1/insurance/preauthorizations/${requestId}`);
    return normalizePreauth(res.data ?? res);
  },

  preauthorizationTimeline: async (requestId: string): Promise<InsuranceTimelineEvent[]> => {
    const res = await authApi<any>(`/api/v1/insurance/preauthorizations/${requestId}/timeline`);
    return unwrapItems<InsuranceTimelineEvent>(res);
  },

  checkEligibility: async (data: {
    patientId: string;
    policyId?: string;
    serviceType?: string;
    appointmentId?: string;
    serviceAmount?: number;
  }) => {
    const body: Record<string, any> = {
      patient_id: data.patientId,
      service_type: data.serviceType || "general",
    };
    if (data.policyId) body.policy_id = data.policyId;
    if (data.appointmentId) body.appointment_id = data.appointmentId;
    if (data.serviceAmount != null) body.service_amount = data.serviceAmount;
    const res = await authApi<any>("/api/v1/insurance/eligibility-check", {
      method: "POST",
      body: JSON.stringify(body),
    });
    return res.data ?? res;
  },

  createPreauthorization: async (data: {
    policyId: string;
    patientId?: string;
    hospitalId: string;
    serviceDate: string;
    amount?: string;
    description?: string;
  }): Promise<InsurancePreauthorization> => {
    const body: Record<string, any> = {
      policy_id: data.policyId,
      hospital_id: data.hospitalId,
      service_date: data.serviceDate,
    };
    if (data.patientId?.trim()) body.patient_id = data.patientId.trim();
    if (data.amount?.trim()) body.amount = data.amount.trim();
    if (data.description?.trim()) body.description = data.description.trim();
    const res = await authApi<any>("/api/v1/insurance/preauthorizations", {
      method: "POST",
      body: JSON.stringify(body),
    });
    return normalizePreauth(res.data ?? res);
  },

  submitPreauthorization: async (requestId: string): Promise<InsurancePreauthorization> => {
    const res = await authApi<any>(`/api/v1/insurance/preauthorizations/${requestId}/submit`, {
      method: "POST",
    });
    return normalizePreauth(res.data ?? res);
  },

  cancelDraftPreauthorization: async (requestId: string): Promise<InsurancePreauthorization> => {
    const res = await authApi<any>(`/api/v1/insurance/preauthorizations/${requestId}/cancel`, {
      method: "POST",
    });
    return normalizePreauth(res.data ?? res);
  },

  summary: async (): Promise<InsuranceSummary> => {
    const res = await authApi<any>("/api/v1/insurance/summary");
    const d = res.data ?? res;
    return {
      activePolicies: d.active_policies ?? d.activePolicies ?? 0,
      totalClaims: d.total_claims ?? d.totalClaims ?? 0,
      pendingClaims: d.pending_claims ?? d.pendingClaims ?? 0,
      pendingPreauthorizations: d.pending_preauthorizations ?? d.pendingPreauthorizations ?? 0,
      expiringPolicies: d.expiring_policies ?? d.expiringPolicies ?? 0,
    };
  },

  updateClaimStatus: async (claimId: string, status: string, message?: string): Promise<InsuranceClaim> => {
    const res = await authApi<any>(`/api/v1/insurance/claims/${claimId}/status`, {
      method: "PATCH",
      body: JSON.stringify({ status, message }),
    });
    return normalizeClaim(res.data ?? res);
  },

  updatePreauthorizationStatus: async (
    requestId: string,
    status: string,
    message?: string,
  ): Promise<InsurancePreauthorization> => {
    const res = await authApi<any>(`/api/v1/insurance/preauthorizations/${requestId}/status`, {
      method: "PATCH",
      body: JSON.stringify({ status, message }),
    });
    return normalizePreauth(res.data ?? res);
  },
};
