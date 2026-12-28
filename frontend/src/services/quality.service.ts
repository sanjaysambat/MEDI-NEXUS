import { authApi } from "@/lib/api";
import { adminService, type AuditLogItem } from "./admin.service";
import { doctorService } from "./doctor.service";
import { hospitalService } from "./hospital.service";

export interface QualityDashboardMetrics {
  totalClinicalAudits: number;
  openAuditsCount: number;
  completedAuditsCount: number;
  pendingCorrectiveActionsCount: number;
  patientSafetyAlertsCount: number;
  qualityIndicatorsCount: number;
  disclaimer: string;
}

export interface ClinicalAuditItem {
  id: string;
  title: string;
  category:
    | "MEDICATION_SAFETY"
    | "DOCUMENTATION_QUALITY"
    | "INFECTION_PREVENTION"
    | "EMERGENCY_CARE"
    | "LABORATORY_QUALITY"
    | "PATIENT_IDENTIFICATION"
    | "CONSENT_GOVERNANCE";
  department: string;
  auditorName: string;
  auditDate: string;
  status: "COMPLETED" | "IN_PROGRESS" | "PENDING_REVIEW";
  findingsSummary: string;
  correctiveActionRequired: boolean;
}

export interface QualityIndicator {
  id: string;
  name: string;
  category: string;
  currentValue: string | number;
  benchmarkTarget: string;
  status: "MEETING_BENCHMARK" | "REQUIRES_MONITORING" | "DATA_UNAVAILABLE";
  isRealSystemKpi: boolean;
  disclaimer: string;
}

export interface AccreditationDomainReadiness {
  domain: string;
  standardFramework: "NABH" | "JCI";
  description: string;
  readinessStatus: "EVIDENCE_AVAILABLE" | "EVIDENCE_MISSING" | "INTERNAL_MONITORING" | "NOT_CONNECTED";
  evidenceItemsCount: number;
  actionItemsCount: number;
}

export const qualityService = {
  /**
   * Aggregates real operational metrics across platform audit logs and clinical safety checks.
   */
  getDashboardMetrics: async (): Promise<QualityDashboardMetrics> => {
    try {
      const [auditsRes, capaRes, indRes, systemSummary] = await Promise.allSettled([
        qualityService.listPersistedAudits({ page: 1, limit: 100 }),
        qualityService.listCapaItems({ page: 1, limit: 100 }),
        qualityService.listPersistedIndicators({ page: 1, limit: 100 }),
        adminService.getSystemSummary(),
      ]);

      const audits = auditsRes.status === "fulfilled" ? auditsRes.value.items || [] : [];
      const capaItems = capaRes.status === "fulfilled" ? capaRes.value.items || [] : [];
      const indicators = indRes.status === "fulfilled" ? indRes.value.items || [] : [];
      const summary = systemSummary.status === "fulfilled" ? systemSummary.value : null;

      const totalAudits = auditsRes.status === "fulfilled" ? auditsRes.value.meta?.total ?? audits.length : 0;
      const openAudits = audits.filter((a) => a.status !== "COMPLETED").length;
      const completedAudits = audits.filter((a) => a.status === "COMPLETED").length;
      const pendingCapa = capaItems.filter((c) => c.status !== "VERIFIED_CLOSED").length;
      const safetyAlerts = summary?.system_summary?.total_clinical_alerts || 0;
      const totalIndicators = indRes.status === "fulfilled" ? indRes.value.meta?.total ?? indicators.length : 0;

      return {
        totalClinicalAudits: totalAudits,
        openAuditsCount: openAudits,
        completedAuditsCount: completedAudits,
        pendingCorrectiveActionsCount: pendingCapa,
        patientSafetyAlertsCount: safetyAlerts,
        qualityIndicatorsCount: totalIndicators,
        disclaimer:
          "Operational metrics aggregated from persisted /api/v1/quality/* records and clinical decision support telemetry.",
      };
    } catch {
      return {
        totalClinicalAudits: 0,
        openAuditsCount: 0,
        completedAuditsCount: 0,
        pendingCorrectiveActionsCount: 0,
        patientSafetyAlertsCount: 0,
        qualityIndicatorsCount: 0,
        disclaimer: "Quality telemetry unavailable.",
      };
    }
  },

  /**
   * Lists persisted clinical quality audits from PostgreSQL (/api/v1/quality/audits).
   */
  listClinicalAudits: async (params?: {
    category?: string;
    department?: string;
    status?: string;
  }): Promise<ClinicalAuditItem[]> => {
    const query = new URLSearchParams();
    if (params?.category) query.set("category", params.category);
    if (params?.department) query.set("department", params.department);
    if (params?.status) query.set("status", params.status);
    query.set("limit", "100");
    const res = await authApi<{ items: ClinicalAuditItem[] }>(`/api/v1/quality/audits?${query.toString()}`);
    return Array.isArray(res?.items) ? res.items : [];
  },

  /**
   * Retrieves single persisted clinical audit detail by ID.
   */
  getAuditById: async (id: string): Promise<ClinicalAuditItem | null> => {
    try {
      return await authApi<ClinicalAuditItem>(`/api/v1/quality/audits/${id}`);
    } catch {
      return null;
    }
  },

  /**
   * Evaluates Quality Indicators, separating real system KPIs from accreditation readiness indicators.
   */
  getQualityIndicators: (): QualityIndicator[] => {
    return [
      {
        id: "QI-REAL-01",
        name: "Prescription Pre-Submission Safety Check Coverage",
        category: "Clinical Safety",
        currentValue: "Policy Enforced (Live Rate N/A)",
        benchmarkTarget: "100%",
        status: "REQUIRES_MONITORING",
        isRealSystemKpi: true,
        disclaimer: "Safety validation control enforced in prescription API v2; live percentage rate requires a dedicated quality aggregation endpoint.",
      },
      {
        id: "QI-REAL-02",
        name: "Emergency Break-Glass Audit Trail Compliance",
        category: "Patient Privacy & Emergency Governance",
        currentValue: "Policy Enforced (Live Rate N/A)",
        benchmarkTarget: "100%",
        status: "REQUIRES_MONITORING",
        isRealSystemKpi: true,
        disclaimer: "Emergency override justification and expiration are enforced by API v2 audit logging; live compliance rate aggregation is not connected.",
      },
      {
        id: "QI-REAL-03",
        name: "Doctor Credential Verification Rate",
        category: "Workforce Credentialing",
        currentValue: "Policy Enforced (Live Rate N/A)",
        benchmarkTarget: "95%",
        status: "REQUIRES_MONITORING",
        isRealSystemKpi: true,
        disclaimer: "Doctor verification records are stored in doctor_profiles; aggregated quality KPI reporting is not connected yet.",
      },
      {
        id: "QI-REAL-04",
        name: "Diagnostic Pathology Sign-Off Adherence",
        category: "Diagnostic Quality",
        currentValue: "Policy Enforced (Live Rate N/A)",
        benchmarkTarget: "100%",
        status: "REQUIRES_MONITORING",
        isRealSystemKpi: true,
        disclaimer: "Lab verification is restricted to LAB_ADMIN/authorized clinicians; live sign-off rate metrics require a quality telemetry backend.",
      },
      {
        id: "QI-ACC-05",
        name: "Hospital Acquired Infection (HAI) Rate Tracking",
        category: "Accreditation Readiness (NABH / JCI)",
        currentValue: "Data Unavailable",
        benchmarkTarget: "< 1.5%",
        status: "DATA_UNAVAILABLE",
        isRealSystemKpi: false,
        disclaimer:
          "Infection surveillance database is not connected. Requires dedicated epidemiological tracking module.",
      },
      {
        id: "QI-ACC-06",
        name: "Patient Fall & Adverse Event Reporting Rate",
        category: "Accreditation Readiness (NABH / JCI)",
        currentValue: "Data Unavailable",
        benchmarkTarget: "100% Reported",
        status: "DATA_UNAVAILABLE",
        isRealSystemKpi: false,
        disclaimer:
          "Dedicated incident reporting repository is not connected in current schema.",
      },
      {
        id: "QI-ACC-07",
        name: "Hand Hygiene Compliance Monitoring Rate",
        category: "Accreditation Readiness (NABH / JCI)",
        currentValue: "Data Unavailable",
        benchmarkTarget: "> 90%",
        status: "DATA_UNAVAILABLE",
        isRealSystemKpi: false,
        disclaimer:
          "Direct observation hygiene recording requires future mobile audit workflow.",
      },
      {
        id: "QI-ACC-08",
        name: "SBAR Clinical Handover Pre-Notification Rate",
        category: "Care Continuity",
        currentValue: "Monitoring",
        benchmarkTarget: "> 95%",
        status: "REQUIRES_MONITORING",
        isRealSystemKpi: true,
        disclaimer:
          "SBAR pre-hospital pre-notification enabled in emergency paramedic workspace.",
      },
    ];
  },

  /**
   * Retrieves structured accreditation readiness domains for NABH and JCI.
   */
  getAccreditationReadiness: (): AccreditationDomainReadiness[] => {
    return [
      // NABH Readiness Domains
      {
        domain: "Access, Assessment and Continuity of Care (AAC)",
        standardFramework: "NABH",
        description: "Patient registration, clinical evaluation, and multidisciplinary referral protocols.",
        readinessStatus: "EVIDENCE_AVAILABLE",
        evidenceItemsCount: 4,
        actionItemsCount: 0,
      },
      {
        domain: "Care of Patients (COP)",
        standardFramework: "NABH",
        description: "Emergency care, critical care, and high-risk patient management procedures.",
        readinessStatus: "INTERNAL_MONITORING",
        evidenceItemsCount: 3,
        actionItemsCount: 1,
      },
      {
        domain: "Management of Medication (MOM)",
        standardFramework: "NABH",
        description: "Formulary control, dispensing verification, and medication safety checks.",
        readinessStatus: "EVIDENCE_AVAILABLE",
        evidenceItemsCount: 5,
        actionItemsCount: 0,
      },
      {
        domain: "Patient Rights and Education (PRE)",
        standardFramework: "NABH",
        description: "Informed consent governance, patient privacy, and health information protection.",
        readinessStatus: "EVIDENCE_AVAILABLE",
        evidenceItemsCount: 4,
        actionItemsCount: 0,
      },
      {
        domain: "Hospital Infection Control (HIC)",
        standardFramework: "NABH",
        description: "Surveillance of healthcare-associated infections and environmental hygiene.",
        readinessStatus: "NOT_CONNECTED",
        evidenceItemsCount: 0,
        actionItemsCount: 2,
      },
      {
        domain: "Continuous Quality Improvement (CQI)",
        standardFramework: "NABH",
        description: "Clinical audit program, adverse event tracking, and corrective actions.",
        readinessStatus: "INTERNAL_MONITORING",
        evidenceItemsCount: 2,
        actionItemsCount: 1,
      },

      // JCI Readiness Domains
      {
        domain: "International Patient Safety Goals (IPSG)",
        standardFramework: "JCI",
        description: "Correct patient identification, effective communication, high-alert medication safety.",
        readinessStatus: "INTERNAL_MONITORING",
        evidenceItemsCount: 4,
        actionItemsCount: 1,
      },
      {
        domain: "Prevention and Control of Infections (PCI)",
        standardFramework: "JCI",
        description: "Institutional infection risk reduction, sterilization monitoring, barrier precautions.",
        readinessStatus: "NOT_CONNECTED",
        evidenceItemsCount: 0,
        actionItemsCount: 2,
      },
      {
        domain: "Quality Improvement and Patient Safety (QPS)",
        standardFramework: "JCI",
        description: "Clinical indicators, root-cause analysis, and standardized safety audits.",
        readinessStatus: "INTERNAL_MONITORING",
        evidenceItemsCount: 3,
        actionItemsCount: 1,
      },
      {
        domain: "Management of Information (MOI)",
        standardFramework: "JCI",
        description: "Medical record integrity, data security, role-based confidentiality, and audit trails.",
        readinessStatus: "EVIDENCE_AVAILABLE",
        evidenceItemsCount: 5,
        actionItemsCount: 0,
      },
    ];
  },

  /**
   * Persisted Clinical Quality Audits, CAPA & Indicator CRUD (/api/v1/quality/*).
   */
  listPersistedAudits: async (params?: {
    search?: string;
    status?: string;
    department?: string;
    page?: number;
    limit?: number;
  }) => {
    const query = new URLSearchParams();
    if (params?.search) query.set("search", params.search);
    if (params?.status) query.set("status", params.status);
    if (params?.department) query.set("department", params.department);
    if (params?.page) query.set("page", String(params.page));
    if (params?.limit) query.set("limit", String(params.limit));
    const qs = query.toString();
    return await authApi<{ items: ClinicalAuditItem[]; meta: { page: number; limit: number; total: number } }>(
      qs ? `/api/v1/quality/audits?${qs}` : "/api/v1/quality/audits"
    );
  },

  createPersistedAudit: async (payload: {
    title: string;
    category: string;
    department: string;
    auditorName?: string;
    auditDate: string;
    status?: "OPEN" | "IN_PROGRESS" | "PENDING_REVIEW" | "COMPLETED";
    findingsSummary: string;
    correctiveActionRequired?: boolean;
  }) => {
    return await authApi<ClinicalAuditItem>("/api/v1/quality/audits", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },

  updatePersistedAudit: async (
    auditId: string,
    payload: Partial<{
      title: string;
      category: string;
      department: string;
      auditDate: string;
      status: "OPEN" | "IN_PROGRESS" | "PENDING_REVIEW" | "COMPLETED";
      findingsSummary: string;
      correctiveActionRequired: boolean;
    }>
  ) => {
    return await authApi<ClinicalAuditItem>(`/api/v1/quality/audits/${auditId}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    });
  },

  deletePersistedAudit: async (auditId: string): Promise<void> => {
    await authApi<void>(`/api/v1/quality/audits/${auditId}`, { method: "DELETE" });
  },

  listPersistedIndicators: async (params?: {
    search?: string;
    status?: string;
    page?: number;
    limit?: number;
  }) => {
    const query = new URLSearchParams();
    if (params?.search) query.set("search", params.search);
    if (params?.status) query.set("status", params.status);
    if (params?.page) query.set("page", String(params.page));
    if (params?.limit) query.set("limit", String(params.limit));
    const qs = query.toString();
    return await authApi<{
      items: Array<{
        id: string;
        name: string;
        category: string;
        currentValue?: string | null;
        benchmarkTarget: string;
        status: string;
        isMeasured: boolean;
        notes?: string | null;
      }>;
      meta: { page: number; limit: number; total: number };
    }>(qs ? `/api/v1/quality/indicators?${qs}` : "/api/v1/quality/indicators");
  },

  createPersistedIndicator: async (payload: {
    name: string;
    category: string;
    currentValue?: string;
    benchmarkTarget: string;
    status?: "MONITORED" | "MEETING_TARGET" | "REQUIRES_REVIEW";
    isMeasured?: boolean;
    notes?: string;
  }) => {
    return await authApi<any>("/api/v1/quality/indicators", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },

  updatePersistedIndicator: async (
    indicatorId: string,
    payload: Partial<{
      name: string;
      category: string;
      currentValue: string;
      benchmarkTarget: string;
      status: "MONITORED" | "MEETING_TARGET" | "REQUIRES_REVIEW";
      isMeasured: boolean;
      notes: string;
    }>
  ) => {
    return await authApi<any>(`/api/v1/quality/indicators/${indicatorId}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    });
  },

  deletePersistedIndicator: async (indicatorId: string): Promise<void> => {
    await authApi<void>(`/api/v1/quality/indicators/${indicatorId}`, { method: "DELETE" });
  },

  listCapaItems: async (params?: {
    search?: string;
    status?: string;
    priority?: string;
    page?: number;
    limit?: number;
  }) => {
    const query = new URLSearchParams();
    if (params?.search) query.set("search", params.search);
    if (params?.status) query.set("status", params.status);
    if (params?.priority) query.set("priority", params.priority);
    if (params?.page) query.set("page", String(params.page));
    if (params?.limit) query.set("limit", String(params.limit));
    const qs = query.toString();
    return await authApi<{
      items: Array<{
        id: string;
        auditId?: string | null;
        title: string;
        ownerName: string;
        dueDate: string;
        priority: string;
        status: string;
        closureNotes?: string | null;
      }>;
      meta: { page: number; limit: number; total: number };
    }>(qs ? `/api/v1/quality/corrective-actions?${qs}` : "/api/v1/quality/corrective-actions");
  },

  createCapaItem: async (payload: {
    title: string;
    ownerName: string;
    dueDate: string;
    priority?: "LOW" | "MEDIUM" | "HIGH" | "CRITICAL";
    status?: "OPEN" | "IN_PROGRESS" | "VERIFIED_CLOSED";
    closureNotes?: string;
  }) => {
    return await authApi<any>("/api/v1/quality/corrective-actions", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },

  updateCapaItem: async (
    actionId: string,
    payload: Partial<{
      title: string;
      ownerName: string;
      dueDate: string;
      priority: "LOW" | "MEDIUM" | "HIGH" | "CRITICAL";
      status: "OPEN" | "IN_PROGRESS" | "VERIFIED_CLOSED";
      closureNotes: string;
    }>
  ) => {
    return await authApi<any>(`/api/v1/quality/corrective-actions/${actionId}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    });
  },

  deleteCapaItem: async (actionId: string): Promise<void> => {
    await authApi<void>(`/api/v1/quality/corrective-actions/${actionId}`, { method: "DELETE" });
  },

  /**
   * Queries real system audit stream for administrative quality oversight.
   */
  getAuditTrail: async (params?: { limit?: number; offset?: number; action?: string }): Promise<AuditLogItem[]> => {
    try {
      const res = await adminService.getAuditLogs({
        limit: params?.limit || 20,
        offset: params?.offset || 0,
        action: params?.action,
      });
      return res.items || [];
    } catch {
      return [];
    }
  },

  /**
   * Truthful boundary notices & disclaimers.
   */
  getAccreditationDisclaimer: (): string => {
    return "Internal readiness monitoring only — not official accreditation assessment. MediNexus AI is not accredited or certified by NABH or JCI.";
  },

  getPatientSafetyNotice: (): string => {
    return "Patient safety event repository: Not Connected. Dedicated incident reporting requires future backend/schema approval.";
  },

  getInfectionControlNotice: (): string => {
    return "Clinical infection surveillance backend: Not Connected. Infection-control registry is deferred.";
  },

  getEvidenceRepositoryNotice: (): string => {
    return "Evidence repository: Not Connected. Centralized document vault requires future schema approval.";
  },

  getCorrectiveActionsNotice: (): string => {
    return "Corrective & Preventive Actions (CAPA) are persisted in PostgreSQL via /api/v1/quality/corrective-actions.";
  },

  getReportExportNotice: (): string => {
    return "Report export: Deferred.";
  },
};
