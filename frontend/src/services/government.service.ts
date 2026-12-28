import { authApi } from "@/lib/api";

type ApiResult<T> = { success: boolean; data: T; message: string };
type PageResult<T> = {
  success: boolean;
  data: T[];
  meta: { page: number; limit: number; total: number };
};

export interface EligibilityCriterion {
  label: string;
  inputType: "number" | "text" | "boolean";
  minimum?: number | null;
  maximum?: number | null;
  allowedValues?: Array<string | number | boolean> | null;
}

export interface SchemeDocumentRequirement {
  name: string;
  officiallyRequired: boolean;
  sourceReference?: string | null;
}

export interface GovernmentScheme {
  id: string;
  name: string;
  description: string | null;
  eligibility: string | null;
  benefits: string | null;
  category: string | null;
  targetGroup: string | null;
  stateOrRegion: string | null;
  officialReferenceUrl: string | null;
  verificationStatus: "VERIFIED" | "NEEDS_REVIEW" | "OUTDATED" | "UNVERIFIED";
  lastVerifiedAt: string | null;
  effectiveDate: string | null;
  eligibilityRules: Record<string, EligibilityCriterion> | null;
  requiredDocuments: SchemeDocumentRequirement[];
  applicationGuidance: string | null;
  schemeStatus: string;
  version: number;
}

export interface GovernmentResource {
  id: string;
  title: string;
  category: string;
  description: string | null;
  officialReferenceUrl: string | null;
  sourceName: string | null;
  lastVerifiedAt: string | null;
  verificationStatus: GovernmentScheme["verificationStatus"];
  activeStatus: boolean;
}

export interface GovernmentHospital {
  id: string;
  name: string;
  type: string;
  distanceKm: number | null;
  emergency: boolean;
  departments: string[];
}

export interface EligibilityResult {
  result:
    | "POTENTIALLY_ELIGIBLE"
    | "MORE_INFORMATION_NEEDED"
    | "NOT_MATCHED"
    | "RULES_NOT_CONFIGURED";
  explanations: string[];
  officialVerificationRequired: true;
  inputsStored: false;
}

export interface SchemeInput {
  name: string;
  description?: string;
  eligibility?: string;
  benefits?: string;
  category?: string;
  targetGroup?: string;
  stateOrRegion?: string;
  officialReferenceUrl?: string;
  verificationStatus: GovernmentScheme["verificationStatus"];
  lastVerifiedAt?: string;
  effectiveDate?: string;
  eligibilityRules?: Record<string, EligibilityCriterion>;
  requiredDocuments: SchemeDocumentRequirement[];
  applicationGuidance?: string;
  schemeStatus: "ACTIVE" | "INACTIVE";
  expectedVersion?: number;
}

export interface ResourceInput {
  title: string;
  category: string;
  description?: string;
  officialReferenceUrl?: string;
  sourceName?: string;
  lastVerifiedAt?: string;
  verificationStatus: GovernmentScheme["verificationStatus"];
  activeStatus: boolean;
}

export const governmentService = {
  schemes: async (params: {
    page?: number;
    limit?: number;
    search?: string;
    category?: string;
    region?: string;
    targetGroup?: string;
    includeInactive?: boolean;
  } = {}) => {
    const query = new URLSearchParams();
    const names: Record<string, string> = {
      targetGroup: "target_group",
      includeInactive: "include_inactive",
    };
    Object.entries(params).forEach(([key, value]) => {
      if (value !== undefined && value !== "") query.set(names[key] ?? key, String(value));
    });
    return (
      await authApi<PageResult<GovernmentScheme>>(
        `/api/v1/government/schemes?${query.toString()}`,
      )
    );
  },
  scheme: async (id: string) =>
    (
      await authApi<ApiResult<GovernmentScheme>>(
        `/api/v1/government/schemes/${id}`,
      )
    ).data,
  revisions: async (id: string) =>
    (
      await authApi<
        ApiResult<
          Array<{
            version: number;
            effectiveDate: string | null;
            snapshot: Record<string, unknown>;
            createdAt: string;
          }>
        >
      >(`/api/v1/government/schemes/${id}/revisions`)
    ).data,
  checkEligibility: async (id: string, inputs: Record<string, string | number | boolean>) =>
    (
      await authApi<ApiResult<EligibilityResult>>(
        `/api/v1/government/schemes/${id}/eligibility-check`,
        { method: "POST", body: JSON.stringify({ inputs }) },
      )
    ).data,
  hospitals: async (params: {
    page?: number;
    limit?: number;
    search?: string;
    city?: string;
    state?: string;
    departmentOrService?: string;
    emergency?: boolean;
    latitude?: number;
    longitude?: number;
  } = {}) => {
    const query = new URLSearchParams();
    const names: Record<string, string> = { departmentOrService: "department_or_service" };
    Object.entries(params).forEach(([key, value]) => {
      if (value !== undefined && value !== "") query.set(names[key] ?? key, String(value));
    });
    return (
      await authApi<PageResult<GovernmentHospital>>(
        `/api/v1/government/hospitals?${query.toString()}`,
      )
    );
  },
  resources: async (params: {
    page?: number;
    limit?: number;
    category?: string;
    search?: string;
    includeInactive?: boolean;
  } = {}) => {
    const query = new URLSearchParams();
    const names: Record<string, string> = { includeInactive: "include_inactive" };
    Object.entries(params).forEach(([key, value]) => {
      if (value !== undefined && value !== "") query.set(names[key] ?? key, String(value));
    });
    return (
      await authApi<PageResult<GovernmentResource>>(
        `/api/v1/government/resources?${query.toString()}`,
      )
    );
  },
  createScheme: async (data: SchemeInput) =>
    (
      await authApi<ApiResult<GovernmentScheme>>(
        "/api/v1/government/admin/schemes",
        { method: "POST", body: JSON.stringify(data) },
      )
    ).data,
  updateScheme: async (id: string, data: SchemeInput) =>
    (
      await authApi<ApiResult<GovernmentScheme>>(
        `/api/v1/government/admin/schemes/${id}`,
        { method: "PUT", body: JSON.stringify(data) },
      )
    ).data,
  updateSchemeVerification: async (
    id: string,
    verificationStatus: GovernmentScheme["verificationStatus"],
    lastVerifiedAt?: string,
  ) =>
    (
      await authApi<ApiResult<GovernmentScheme>>(
        `/api/v1/government/admin/schemes/${id}/verification`,
        {
          method: "PATCH",
          body: JSON.stringify({ verificationStatus, lastVerifiedAt }),
        },
      )
    ).data,
  createResource: async (data: ResourceInput) =>
    (
      await authApi<ApiResult<GovernmentResource>>(
        "/api/v1/government/admin/resources",
        { method: "POST", body: JSON.stringify(data) },
      )
    ).data,
  updateResource: async (id: string, data: ResourceInput) =>
    (
      await authApi<ApiResult<GovernmentResource>>(
        `/api/v1/government/admin/resources/${id}`,
        { method: "PUT", body: JSON.stringify(data) },
      )
    ).data,
  categories: async () =>
    (
      await authApi<{ success: boolean; data: string[]; categories: string[]; message: string }>(
        "/api/v1/government/categories",
      )
    ).data,
};
