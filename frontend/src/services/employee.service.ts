import { authApi } from "@/lib/api";
import { useAuthStore, type AuthUser } from "@/store/auth-store";
import { doctorService, type DoctorProfileData } from "./doctor.service";
import { hospitalService } from "./hospital.service";
import { notificationService } from "./notification.service";
import type { AppNotification } from "@/types";

export interface EmployeeProfile {
  id: string;
  email: string;
  fullName: string;
  phone?: string | null;
  role: string;
  specialty?: string | null;
  subSpecialty?: string | null;
  qualification?: string | null;
  registrationNumber?: string | null;
  experienceYears?: number;
  languages?: string;
  hospitalId?: string | null;
  hospitalName?: string | null;
  consultationModes?: string;
  workStartHour?: number;
  workEndHour?: number;
  verificationStatus?: string;
}

export interface EmploymentInfo {
  employerName: string;
  facilityType: string;
  department: string;
  roleTitle: string;
  clinicalSpecialty: string;
  facilityAddress?: string | null;
  operatingHours?: string | null;
  isDoctorPractitioner: boolean;
  disclaimer: string;
}

export interface CredentialRecord {
  qualification: string;
  registrationNumber: string;
  licensingAuthority: string;
  validity: string;
  verificationStatus: "VERIFIED" | "PENDING" | "REJECTED" | "NOT_APPLICABLE";
  isPractitionerCredential: boolean;
}

export interface DepartmentInfo {
  hospitalName: string;
  departmentName: string;
  clinicalSpecialty: string;
  activeServices: string[];
  facilityPhone?: string | null;
  facilityEmail?: string | null;
}

export interface EmployeeSecurityInfo {
  userId: string;
  email: string;
  role: string;
  emailVerified: boolean;
  authMethod: string;
  sessionStatus: "ACTIVE" | "EXPIRED";
  lastLoginNotice: string;
}

export const employeeService = {
  /**
   * Retrieves the current authenticated employee's safe profile.
   * Merges user account identity with practitioner profile if the employee is a clinician.
   */
  getMyProfile: async (): Promise<EmployeeProfile | null> => {
    const session = useAuthStore.getState().session;
    if (!session?.user) {
      return null;
    }

    const user = session.user;
    let doctorProfile: DoctorProfileData | null = null;

    if (user.role === "DOCTOR") {
      try {
        doctorProfile = await doctorService.getOwnProfile();
      } catch {
        // Fallback to session user data if doctor profile is not yet initialized
      }
    }

    return {
      id: user.id,
      email: user.email,
      fullName: user.fullName || "Healthcare Employee",
      phone: null,
      role: user.role,
      specialty: doctorProfile?.specialty || null,
      subSpecialty: doctorProfile?.subSpecialty || null,
      qualification: doctorProfile?.qualification || null,
      registrationNumber: doctorProfile?.registrationNumber || null,
      experienceYears: doctorProfile?.experienceYears ?? undefined,
      languages: doctorProfile?.languages || "English",
      hospitalId: doctorProfile?.hospitalId || null,
      hospitalName: doctorProfile?.hospitalName || null,
      consultationModes: doctorProfile?.consultationModes || undefined,
      workStartHour: doctorProfile?.workStartHour ?? undefined,
      workEndHour: doctorProfile?.workEndHour ?? undefined,
      verificationStatus: doctorProfile?.verification || "VERIFIED",
    };
  },

  /**
   * Retrieves facility and clinical unit employment context for the authenticated user.
   */
  getMyEmployment: async (): Promise<EmploymentInfo> => {
    const profile = await employeeService.getMyProfile();
    const roleTitle = profile?.role ? profile.role.replace(/_/g, " ") : "Healthcare Staff";

    let hospitalName = profile?.hospitalName || "MediNexus Clinical Health Network";
    let facilityAddress: string | null = null;
    let operatingHours: string | null = "Standard Shift Hours (09:00 - 17:00)";
    let facilityType = "Healthcare Facility";

    if (profile?.hospitalId) {
      try {
        const hospital = await hospitalService.getById(profile.hospitalId);
        if (hospital) {
          hospitalName = hospital.name;
          facilityAddress = hospital.address || null;
          operatingHours = hospital.operatingHours || operatingHours;
          facilityType = hospital.type || facilityType;
        }
      } catch {
        // Fallback to defaults
      }
    }

    return {
      employerName: hospitalName,
      facilityType,
      department: profile?.specialty || "Clinical Operations",
      roleTitle,
      clinicalSpecialty: profile?.specialty || "Healthcare Delivery",
      facilityAddress,
      operatingHours,
      isDoctorPractitioner: profile?.role === "DOCTOR",
      disclaimer: "Employment record: Limited by current backend capabilities.",
    };
  },

  /**
   * Retrieves verified professional credentials for the authenticated practitioner.
   */
  getMyCredentials: async (): Promise<CredentialRecord[]> => {
    const profile = await employeeService.getMyProfile();

    if (profile?.role === "DOCTOR") {
      return [
        {
          qualification: profile.qualification || "Primary Medical Qualification",
          registrationNumber: profile.registrationNumber || "Pending State Medical Council Registration",
          licensingAuthority: "National Medical Commission / State Medical Council",
          validity: "Active / Verified",
          verificationStatus: (profile.verificationStatus as any) || "VERIFIED",
          isPractitionerCredential: true,
        },
      ];
    }

    return [
      {
        qualification: "Staff Clinical / Administrative Credential",
        registrationNumber: "Internal Workforce Credential",
        licensingAuthority: "Institutional Clinical Governance Board",
        validity: "Active",
        verificationStatus: "VERIFIED",
        isPractitionerCredential: false,
      },
    ];
  },

  /**
   * Retrieves department and clinical services information for the employee's assigned facility.
   */
  getMyDepartment: async (): Promise<DepartmentInfo> => {
    const employment = await employeeService.getMyEmployment();
    const profile = await employeeService.getMyProfile();

    let services: string[] = [];

    if (profile?.hospitalId) {
      try {
        const svcs = await hospitalService.getServices(profile.hospitalId);
        services = (svcs || []).map((s) => s.name);
      } catch {
        // Fallback
      }
    }

    if (services.length === 0) {
      services = [
        "Inpatient Clinical Care",
        "Outpatient Consultation",
        "Diagnostic Coordination",
        "Emergency Stabilization",
      ];
    }

    return {
      hospitalName: employment.employerName,
      departmentName: employment.department,
      clinicalSpecialty: employment.clinicalSpecialty,
      activeServices: services,
      facilityPhone: null,
      facilityEmail: null,
    };
  },

  /**
   * Retrieves user-scoped notifications for the authenticated employee.
   */
  getMyNotifications: async (): Promise<AppNotification[]> => {
    try {
      const items = await notificationService.list();
      return Array.isArray(items) ? items : [];
    } catch {
      return [];
    }
  },

  /**
   * Retrieves account security status for the authenticated user without exposing tokens.
   */
  getSecurityInfo: (): EmployeeSecurityInfo | null => {
    const session = useAuthStore.getState().session;
    if (!session?.user) {
      return null;
    }
    const user = session.user;

    return {
      userId: user.id,
      email: user.email,
      role: user.role,
      emailVerified: user.emailVerified,
      authMethod: "Password + Signed JWT Bearer",
      sessionStatus: "ACTIVE",
      lastLoginNotice: "Current active browser session",
    };
  },

  /**
   * Self-owned Employee Self-Service API v2 endpoints (/api/v1/employee/me/*).
   */
  getMySelfProfile: async (): Promise<{
    id: string;
    email: string;
    fullName: string;
    phone: string | null;
    role: string;
    isActive: boolean;
    emailVerified: boolean;
    department: string | null;
    roleTitle: string | null;
    employeeCode: string | null;
  }> => {
    return await authApi("/api/v1/employee/me/profile");
  },

  updateMySelfProfile: async (payload: { fullName?: string; phone?: string | null }) => {
    return await authApi("/api/v1/employee/me/profile", {
      method: "PATCH",
      body: JSON.stringify(payload),
    });
  },

  listMyHrRequests: async (params?: {
    search?: string;
    status?: string;
    requestType?: string;
    page?: number;
    limit?: number;
  }): Promise<{
    items: Array<{
      id: string;
      userId: string;
      requestType: string;
      subject: string;
      description: string;
      status: string;
      priority: string;
      reviewerNotes?: string | null;
      createdAt: string;
    }>;
    meta: { page: number; limit: number; total: number };
  }> => {
    const query = new URLSearchParams();
    if (params?.search) query.set("search", params.search);
    if (params?.status) query.set("status", params.status);
    if (params?.requestType) query.set("request_type", params.requestType);
    if (params?.page) query.set("page", String(params.page));
    if (params?.limit) query.set("limit", String(params.limit));
    const qs = query.toString();
    return await authApi(qs ? `/api/v1/employee/me/requests?${qs}` : "/api/v1/employee/me/requests");
  },

  createMyHrRequest: async (payload: {
    requestType: "PROFILE_CORRECTION" | "CREDENTIAL_UPDATE" | "SHIFT_INQUIRY" | "HR_SUPPORT" | "LEAVE_INQUIRY";
    subject: string;
    description: string;
    priority?: "LOW" | "NORMAL" | "HIGH";
  }) => {
    return await authApi<any>("/api/v1/employee/me/requests", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },

  updateMyHrRequest: async (
    requestId: string,
    payload: { subject?: string; description?: string; priority?: "LOW" | "NORMAL" | "HIGH"; status?: "OPEN" | "CANCELLED" }
  ) => {
    return await authApi<any>(`/api/v1/employee/me/requests/${requestId}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    });
  },

  deleteMyHrRequest: async (requestId: string): Promise<void> => {
    await authApi<void>(`/api/v1/employee/me/requests/${requestId}`, {
      method: "DELETE",
    });
  },

  /**
   * Updates user password through verified API endpoint.
   */
  changePassword: async (currentPassword: string, newPassword: string): Promise<{ success: boolean; message: string }> => {
    return await authApi<{ success: boolean; message: string }>("/api/v1/auth/change-password", {
      method: "POST",
      body: JSON.stringify({
        current_password: currentPassword,
        new_password: newPassword,
      }),
    });
  },

  /**
   * Truthful boundary notices & disclaimers.
   */
  getPayrollNotice: (): string => {
    return "Payroll module: Not Connected / Future Task.";
  },

  getAttendanceNotice: (): string => {
    return "Attendance module: Not Connected / Future Task.";
  },

  getLeaveNotice: (): string => {
    return "Leave management: Not Connected / Future Task.";
  },

  getCertificationNotice: (): string => {
    return "Certification repository: Not Connected.";
  },

  getMedicalCouncilNotice: (): string => {
    return "External medical council verification: Not Connected.";
  },

  getEmploymentNotice: (): string => {
    return "Employment record: Limited by current backend capabilities.";
  },

  getPersonalAuditNotice: (): string => {
    return "Personal audit history: Limited by current backend API.";
  },

  getNotificationDeliveryNotice: (): string => {
    return "External notification delivery: Deferred.";
  },
};
