import { authApi } from "@/lib/api";

export type TerminologySystemKey = "ICD10" | "SNOMED_CT" | "LOINC";
export type CodedEntityType =
  | "DIAGNOSIS"
  | "PROCEDURE"
  | "OBSERVATION"
  | "LAB_TEST"
  | "LAB_RESULT";

export interface TerminologyCodeSystem {
  id: string;
  systemKey?: TerminologySystemKey;
  system_key?: TerminologySystemKey;
  systemUri?: string;
  system_uri?: string;
  name: string;
  version: string;
  publisher: string;
  licenseRequired?: boolean;
  license_required?: boolean;
  datasetStatus?: string;
  dataset_status?: string;
  licenseNotice?: string;
  license_notice?: string;
  importedConceptCount?: number;
  imported_concept_count?: number;
}

export interface TerminologyConcept {
  id: string;
  codeSystemId?: string;
  systemKey?: TerminologySystemKey;
  system_key?: TerminologySystemKey;
  code: string;
  version: string;
  display: string;
  conceptDomain?: CodedEntityType;
  sourceReference?: string;
  isActive?: boolean;
}

export interface ClinicalCodeLink {
  id: string;
  patientId?: string | null;
  entityType?: CodedEntityType;
  entity_type?: CodedEntityType;
  entityId?: string;
  entity_id?: string;
  systemKey?: TerminologySystemKey;
  system_key?: TerminologySystemKey;
  systemUri?: string;
  system_uri?: string;
  code: string;
  codeVersion?: string;
  code_version?: string;
  display: string;
  verificationStatus?: string;
  verification_status?: string;
  createdAt?: string;
}

export const clinicalCodingService = {
  listSystems: async (): Promise<TerminologyCodeSystem[]> => {
    const res = await authApi<TerminologyCodeSystem[]>("/api/v1/clinical-coding/systems");
    return Array.isArray(res) ? res : [];
  },

  searchConcepts: async (params?: {
    systemKey?: TerminologySystemKey;
    conceptDomain?: CodedEntityType;
    query?: string;
    limit?: number;
  }): Promise<{
    items: TerminologyConcept[];
    total: number;
    licenseNotices: Array<Record<string, string>>;
  }> => {
    const q = new URLSearchParams();
    if (params?.systemKey) q.set("system_key", params.systemKey);
    if (params?.conceptDomain) q.set("concept_domain", params.conceptDomain);
    if (params?.query) q.set("query", params.query);
    if (params?.limit != null) q.set("limit", String(params.limit));
    const qs = q.toString();
    const res = await authApi<any>(`/api/v1/clinical-coding/concepts${qs ? `?${qs}` : ""}`);
    return {
      items: Array.isArray(res?.items) ? res.items : [],
      total: Number(res?.total ?? 0),
      licenseNotices: res?.licenseNotices ?? res?.license_notices ?? [],
    };
  },

  importConcept: async (payload: {
    systemKey: TerminologySystemKey;
    code: string;
    version: string;
    display: string;
    conceptDomain: CodedEntityType;
    sourceReference: string;
  }): Promise<TerminologyConcept> => {
    return authApi<TerminologyConcept>("/api/v1/clinical-coding/concepts", {
      method: "POST",
      body: JSON.stringify({
        system_key: payload.systemKey,
        code: payload.code,
        version: payload.version,
        display: payload.display,
        concept_domain: payload.conceptDomain,
        source_reference: payload.sourceReference,
      }),
    });
  },

  listLinks: async (params?: {
    patientId?: string;
    entityType?: CodedEntityType;
    entityId?: string;
    systemKey?: TerminologySystemKey;
  }): Promise<ClinicalCodeLink[]> => {
    const q = new URLSearchParams();
    if (params?.patientId) q.set("patient_id", params.patientId);
    if (params?.entityType) q.set("entity_type", params.entityType);
    if (params?.entityId) q.set("entity_id", params.entityId);
    if (params?.systemKey) q.set("system_key", params.systemKey);
    const qs = q.toString();
    const res = await authApi<ClinicalCodeLink[]>(`/api/v1/clinical-coding/links${qs ? `?${qs}` : ""}`);
    return Array.isArray(res) ? res : [];
  },

  linkCode: async (payload: {
    entityType: CodedEntityType;
    entityId: string;
    systemKey: TerminologySystemKey;
    code: string;
    codeVersion?: string;
    display: string;
  }): Promise<ClinicalCodeLink> => {
    return authApi<ClinicalCodeLink>("/api/v1/clinical-coding/links", {
      method: "POST",
      body: JSON.stringify({
        entity_type: payload.entityType,
        entity_id: payload.entityId,
        system_key: payload.systemKey,
        code: payload.code,
        code_version: payload.codeVersion || null,
        display: payload.display,
      }),
    });
  },

  deleteLink: async (linkId: string): Promise<void> => {
    await authApi(`/api/v1/clinical-coding/links/${linkId}`, { method: "DELETE" });
  },
};
