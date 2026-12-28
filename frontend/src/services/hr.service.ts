import { authApi } from "@/lib/api";
import { doctorService, type DoctorProfileData } from "./doctor.service";
import { hospitalService } from "./hospital.service";
import { adminService, type AuditLogItem } from "./admin.service";
import type { Doctor, DoctorDetail, HospitalDepartment } from "@/types";

export interface StaffMember {
  id: string;
  fullName: string;
  role: "DOCTOR" | "NURSE" | "CLINICAL_STAFF" | "HOSPITAL_ADMIN" | "STAFF";
  specialty?: string;
  department?: string;
  hospitalId?: string;
  hospitalName?: string;
  qualification?: string;
  registrationNumber?: string;
  licenseNumber?: string;
  licenseExpiry?: string;
  employeeCode?: string;
  experienceYears?: number;
  verificationStatus: "VERIFIED" | "PENDING_VERIFICATION" | "UNVERIFIED";
  credentialStatus: "VALID" | "EXPIRING_SOON" | "EXPIRED" | "NOT_CONNECTED" | "PENDING_VERIFICATION";
  isActive: boolean;
}

export interface StaffDetail extends StaffMember {
  userId?: string;
  email?: string;
  languages?: string;
  bio?: string;
  consultationFee?: number | null;
  consultationModes?: string;
  workStartHour?: number;
  workEndHour?: number;
  licenseNumber?: string;
  licenseAuthority?: string;
  licenseExpiry?: string;
  certifications: Array<{
    id: string;
    name: string;
    issuingAuthority: string;
    issueDate?: string;
    expiryDate?: string;
    status: "VALID" | "EXPIRED" | "STAGED";
  }>;
}

export interface HRSummaryMetrics {
  totalStaffCount: number;
  doctorsCount: number;
  nursingStaffCount: number;
  departmentsCount: number;
  hospitalsCount: number;
  verifiedCredentialsCount: number;
  pendingVerificationCount: number;
  expiringCredentialsCount: number;
  inactiveStaffCount: number;
  disclaimer: string;
}

export interface StaffComplianceOverview {
  totalRosteredStaff: number;
  credentialVerificationRate: number; // Percentage
  hospitalAffiliationRate: number; // Percentage
  verifiedLicensesCount: number;
  pendingCouncilAudits: number;
  disclaimer: string;
}

export const hrService = {
  /**
   * Aggregates real operational metrics across hospitals and clinical rosters.
   */
  getDashboardMetrics: async (): Promise<HRSummaryMetrics> => {
    try {
      const [persistedRes, doctors, hospitals] = await Promise.allSettled([
        hrService.listPersistedStaff({ limit: 100 }),
        doctorService.list({ page: 1 }),
        hospitalService.list({ limit: 100 }),
      ]);

      const hrItems = persistedRes.status === "fulfilled" ? persistedRes.value.items || [] : [];
      const docList = doctors.status === "fulfilled" ? doctors.value : [];
      const hospList = hospitals.status === "fulfilled" ? hospitals.value : [];
      const verifiedDocs = docList.filter((d: any) => d.verification === "VERIFIED");
      const verifiedHr = hrItems.filter((s) => s.verificationStatus === "VERIFIED");
      const nursingCount = hrItems.filter((s) => /nurse/i.test(s.roleTitle)).length;
      const totalCount = hrItems.length + docList.length;
      const verifiedTotal = verifiedHr.length + verifiedDocs.length;

      return {
        totalStaffCount: totalCount,
        doctorsCount: docList.length,
        nursingStaffCount: nursingCount,
        departmentsCount: hospList.reduce((acc, h) => acc + (h.departments?.length || 0), 0),
        hospitalsCount: hospList.length,
        verifiedCredentialsCount: verifiedTotal,
        pendingVerificationCount: Math.max(0, totalCount - verifiedTotal),
        expiringCredentialsCount: hrItems.filter((s) => s.verificationStatus === "EXPIRED").length,
        inactiveStaffCount: hrItems.filter((s) => s.employmentStatus === "INACTIVE").length,
        disclaimer:
          "Operational metrics aggregated from persisted HR staff records (/api/v1/hr/staff), registered practitioners, and accredited healthcare facility directories.",
      };
    } catch {
      return {
        totalStaffCount: 0,
        doctorsCount: 0,
        nursingStaffCount: 0,
        departmentsCount: 0,
        hospitalsCount: 0,
        verifiedCredentialsCount: 0,
        pendingVerificationCount: 0,
        expiringCredentialsCount: 0,
        inactiveStaffCount: 0,
        disclaimer: "Telemetry loaded with fallback defaults.",
      };
    }
  },

  /**
   * Searchable staff directory combining medical practitioners and hospital clinical staff.
   */
  listStaff: async (params?: {
    search?: string;
    role?: string;
    hospitalId?: string;
    specialty?: string;
  }): Promise<StaffMember[]> => {
    try {
      const [persistedRes, doctorsRes] = await Promise.allSettled([
        hrService.listPersistedStaff({
          search: params?.search,
          department: params?.specialty,
          limit: 100,
        }),
        doctorService.list({
          search: params?.search,
          hospitalId: params?.hospitalId,
          specialty: params?.specialty,
        }),
      ]);

      const hrItems = persistedRes.status === "fulfilled" ? persistedRes.value.items || [] : [];
      const mappedHr: StaffMember[] = hrItems.map((row) => ({
        id: String(row.id),
        fullName: row.fullName,
        role: /nurse/i.test(row.roleTitle)
          ? "NURSE"
          : /admin/i.test(row.roleTitle)
          ? "HOSPITAL_ADMIN"
          : /doctor|physician/i.test(row.roleTitle)
          ? "DOCTOR"
          : "STAFF",
        specialty: row.roleTitle,
        department: row.department,
        hospitalName: "Affiliated Facility",
        registrationNumber: row.licenseNumber || undefined,
        licenseNumber: row.licenseNumber || undefined,
        licenseExpiry: row.licenseExpiry || undefined,
        employeeCode: row.employeeCode,
        verificationStatus:
          row.verificationStatus === "VERIFIED"
            ? "VERIFIED"
            : row.verificationStatus === "EXPIRED"
            ? "UNVERIFIED"
            : "PENDING_VERIFICATION",
        credentialStatus:
          row.verificationStatus === "VERIFIED"
            ? "VALID"
            : row.verificationStatus === "EXPIRED"
            ? "EXPIRED"
            : "PENDING_VERIFICATION",
        isActive: row.employmentStatus === "ACTIVE",
      }));

      const doctors = doctorsRes.status === "fulfilled" ? doctorsRes.value : [];
      const mappedDocs: StaffMember[] = doctors.map((doc: any): StaffMember => ({
        id: String(doc.id),
        fullName: doc.fullName || doc.full_name || "Practitioner",
        role: "DOCTOR",
        specialty: doc.specialty || undefined,
        department: doc.specialty || undefined,
        hospitalId: doc.hospitalId || doc.hospital_id || undefined,
        hospitalName: doc.hospitalName || doc.hospital_name || undefined,
        qualification: doc.qualification || undefined,
        registrationNumber: doc.registrationNumber || doc.registration_number || undefined,
        licenseNumber: doc.registrationNumber || doc.registration_number || undefined,
        experienceYears: doc.experienceYears ?? doc.experience_years ?? undefined,
        verificationStatus: doc.verification === "VERIFIED" ? "VERIFIED" : "PENDING_VERIFICATION",
        credentialStatus: doc.verification === "VERIFIED" ? "VALID" : "PENDING_VERIFICATION",
        isActive: true,
      }));

      return [...mappedHr, ...mappedDocs];
    } catch {
      return [];
    }
  },

  /**
   * Retrieves detailed staff profile by ID (persisted HR record first, then doctor registry).
   */
  getStaffById: async (id: string): Promise<StaffDetail | null> => {
    try {
      const hrRow = await authApi<any>(`/api/v1/hr/staff/${id}`).catch(() => null);
      if (hrRow && hrRow.id) {
        const verStatus = hrRow.verificationStatus === "VERIFIED"
          ? "VERIFIED"
          : hrRow.verificationStatus === "EXPIRED"
          ? "UNVERIFIED"
          : "PENDING_VERIFICATION";
        return {
          id: String(hrRow.id),
          userId: hrRow.userId ? String(hrRow.userId) : undefined,
          employeeCode: hrRow.employeeCode,
          fullName: hrRow.fullName,
          role: /nurse/i.test(hrRow.roleTitle || "") ? "NURSE" : "STAFF",
          specialty: hrRow.roleTitle || undefined,
          department: hrRow.department || undefined,
          hospitalId: hrRow.hospitalId ? String(hrRow.hospitalId) : undefined,
          hospitalName: undefined,
          registrationNumber: hrRow.licenseNumber || undefined,
          licenseNumber: hrRow.licenseNumber || undefined,
          licenseExpiry: hrRow.licenseExpiry || undefined,
          verificationStatus: verStatus,
          credentialStatus:
            hrRow.verificationStatus === "VERIFIED"
              ? "VALID"
              : hrRow.verificationStatus === "EXPIRED"
              ? "EXPIRED"
              : "PENDING_VERIFICATION",
          isActive: hrRow.employmentStatus === "ACTIVE",
          email: hrRow.email || undefined,
          certifications: [],
        };
      }

      const doc = await doctorService.getById(id);
      if (!doc) return null;

      const d = doc as any;
      const isVerified = d.verification === "VERIFIED";
      const regNum = d.registrationNumber || d.registration_number || undefined;

      return {
        id: String(d.id),
        userId: String(d.userId || d.user_id || "") || undefined,
        fullName: d.fullName || d.full_name || "Practitioner",
        role: "DOCTOR",
        specialty: d.specialty || undefined,
        department: d.specialty || undefined,
        hospitalId: d.hospitalId || d.hospital_id || undefined,
        hospitalName: d.hospitalName || d.hospital_name || undefined,
        qualification: d.qualification || undefined,
        registrationNumber: regNum,
        experienceYears: d.experienceYears ?? d.experience_years ?? undefined,
        verificationStatus: isVerified ? "VERIFIED" : "PENDING_VERIFICATION",
        credentialStatus: isVerified ? "VALID" : "PENDING_VERIFICATION",
        isActive: true,
        email: d.email || undefined,
        languages: d.languages || undefined,
        bio: d.bio || undefined,
        consultationFee: d.consultationFee ?? d.consultation_fee ?? null,
        consultationModes: d.consultationModes || d.consultation_modes || undefined,
        workStartHour: d.workStartHour ?? d.work_start_hour ?? undefined,
        workEndHour: d.workEndHour ?? d.work_end_hour ?? undefined,
        licenseNumber: regNum,
        licenseAuthority: undefined,
        licenseExpiry: undefined,
        certifications: [],
      };
    } catch {
      return null;
    }
  },

  /**
   * Retrieves clinical departments across registered hospital facilities.
   */
  getDepartments: async (): Promise<HospitalDepartment[]> => {
    try {
      const hospitals = await hospitalService.list({ limit: 10 });
      if (hospitals.length === 0) return [];

      const depts = await hospitalService.getDepartments(hospitals[0].id);
      return depts || [];
    } catch {
      return [];
    }
  },

  /**
   * Retrieves compliance metrics derived from active rosters.
   */
  getComplianceOverview: async (): Promise<StaffComplianceOverview> => {
    try {
      const [persistedRes, doctorsRes] = await Promise.allSettled([
        hrService.listPersistedStaff({ limit: 100 }),
        doctorService.list({ page: 1 }),
      ]);
      const hrItems = persistedRes.status === "fulfilled" ? persistedRes.value.items || [] : [];
      const doctors = doctorsRes.status === "fulfilled" ? doctorsRes.value : [];
      const total = hrItems.length + doctors.length;
      const verifiedDocs = doctors.filter((d: any) => d.verification === "VERIFIED").length;
      const verifiedHr = hrItems.filter((s) => s.verificationStatus === "VERIFIED").length;
      const verified = verifiedDocs + verifiedHr;
      const affiliatedDocs = doctors.filter((d) => (d as any).hospitalId || (d as any).hospital_id).length;
      const affiliatedHr = hrItems.filter((s: any) => Boolean(s.hospitalId)).length;
      const affiliated = affiliatedDocs + affiliatedHr;

      const verificationRate = total > 0 ? Math.round((verified / total) * 100) : 0;
      const affiliationRate = total > 0 ? Math.round((affiliated / total) * 100) : 0;

      return {
        totalRosteredStaff: total,
        credentialVerificationRate: verificationRate,
        hospitalAffiliationRate: affiliationRate,
        verifiedLicensesCount: verified,
        pendingCouncilAudits: Math.max(0, total - verified),
        disclaimer:
          "Compliance rates computed strictly from persisted HR staff records and registered medical practitioner verification states.",
      };
    } catch {
      return {
        totalRosteredStaff: 0,
        credentialVerificationRate: 0,
        hospitalAffiliationRate: 0,
        verifiedLicensesCount: 0,
        pendingCouncilAudits: 0,
        disclaimer: "Compliance metrics unavailable.",
      };
    }
  },

  /**
   * Queries persisted HR staff directory records with search, filtering, and pagination.
   */
  listPersistedStaff: async (params?: {
    search?: string;
    department?: string;
    employmentStatus?: string;
    verificationStatus?: string;
    page?: number;
    limit?: number;
  }): Promise<{
    items: Array<{
      id: string;
      employeeCode: string;
      fullName: string;
      email: string;
      phone?: string | null;
      roleTitle: string;
      department: string;
      employmentStatus: string;
      licenseNumber?: string | null;
      licenseExpiry?: string | null;
      verificationStatus: string;
    }>;
    meta: { page: number; limit: number; total: number };
  }> => {
    const query = new URLSearchParams();
    if (params?.search) query.set("search", params.search);
    if (params?.department) query.set("department", params.department);
    if (params?.employmentStatus) query.set("employment_status", params.employmentStatus);
    if (params?.verificationStatus) query.set("verification_status", params.verificationStatus);
    if (params?.page) query.set("page", String(params.page));
    if (params?.limit) query.set("limit", String(params.limit));
    const qs = query.toString();
    return await authApi(qs ? `/api/v1/hr/staff?${qs}` : "/api/v1/hr/staff");
  },

  createPersistedStaff: async (payload: {
    employeeCode: string;
    fullName: string;
    email: string;
    phone?: string;
    roleTitle: string;
    department: string;
    employmentStatus?: "ACTIVE" | "ON_LEAVE" | "INACTIVE";
    licenseNumber?: string;
    licenseExpiry?: string;
    verificationStatus?: "VERIFIED" | "PENDING" | "EXPIRED";
  }) => {
    return await authApi<any>("/api/v1/hr/staff", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },

  updatePersistedStaff: async (
    staffId: string,
    payload: Partial<{
      fullName: string;
      email: string;
      phone: string;
      roleTitle: string;
      department: string;
      employmentStatus: "ACTIVE" | "ON_LEAVE" | "INACTIVE";
      licenseNumber: string;
      licenseExpiry: string;
      verificationStatus: "VERIFIED" | "PENDING" | "EXPIRED";
    }>
  ) => {
    return await authApi<any>(`/api/v1/hr/staff/${staffId}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    });
  },

  deletePersistedStaff: async (staffId: string): Promise<void> => {
    await authApi<void>(`/api/v1/hr/staff/${staffId}`, {
      method: "DELETE",
    });
  },

  /**
   * Queries HR-relevant security audit logs.
   */
  getAuditLogs: async (params?: { limit?: number; offset?: number }): Promise<AuditLogItem[]> => {
    try {
      const res = await adminService.getAuditLogs({
        limit: params?.limit || 20,
        offset: params?.offset || 0,
      });
      return res.items || [];
    } catch {
      return [];
    }
  },

  /**
   * Truthful boundary notices.
   */
  getCredentialNotice: (): string => {
    return "Credential backend integration: Not Connected. Dedicated credential repository and automated primary-source verification (PSV) require future backend/schema approval.";
  },

  getLicenseNotice: (): string => {
    return "License tracking backend: Not Connected. Real-time external medical council registry integration is deferred and requires future backend/schema approval.";
  },

  getCertificationNotice: (): string => {
    return "Certification tracking backend: Not Connected. Board certification verification and Continuing Medical Education (CME) tracking are staged for future schema integration.";
  },

  getComplianceNotice: (): string => {
    return "Compliance monitoring is for internal administrative governance only. Does not replace accredited healthcare facility regulatory audits.";
  },

  getClinicalSafetyDisclaimer: (): string => {
    return "Administrative monitoring tool only. Credential verification status does not constitute a clinical decision.";
  },
};
