/**
 * Centralized Role and Dashboard Routing Configuration for MediNexus AI.
 * 
 * Single source of truth for:
 * - System-wide confirmed RBAC roles
 * - Role-to-dashboard mappings
 * - Protected route prefixes and permission sets
 * - Route-level access authorization checks
 */

export const AUTH_ROLES = [
  "PATIENT",
  "DOCTOR",
  "HOSPITAL_ADMIN",
  "LAB_ADMIN",
  "PHARMACY_ADMIN",
  "INSURANCE_AGENT",
  "SYSTEM_ADMIN",
] as const;

export type AuthRole = (typeof AUTH_ROLES)[number];
export const FRONTEND_ONLY_ROLES = [
  "NURSE",
  "RADIOLOGIST",
  "PARAMEDIC",
  "HR_ADMIN",
  "QUALITY_ADMIN",
] as const;
export type FrontendOnlyRole = (typeof FRONTEND_ONLY_ROLES)[number];
export const EXPANDED_BACKEND_ROLES = FRONTEND_ONLY_ROLES;
export const ALL_BACKEND_ROLES = [...AUTH_ROLES, ...EXPANDED_BACKEND_ROLES] as const;
export type BackendRole = (typeof ALL_BACKEND_ROLES)[number];
export type AppRole = BackendRole;

export const LOGIN_ROUTE = "/login";
export const UNAUTHORIZED_ROUTE = "/unauthorized";
export const NURSE_DASHBOARD_ROUTE = "/nurse/dashboard";
export const RADIOLOGY_DASHBOARD_ROUTE = "/radiology/dashboard";
export const PARAMEDIC_DASHBOARD_ROUTE = "/paramedic/dashboard";
export const HR_DASHBOARD_ROUTE = "/hr/dashboard";
export const QUALITY_DASHBOARD_ROUTE = "/quality/dashboard";
export const EMPLOYEE_DASHBOARD_ROUTE = "/employee/dashboard";

/**
 * Canonical default dashboard entry points per role.
 * Standardized direction:
 * PATIENT        -> /patient
 * DOCTOR         -> /doctor
 * HOSPITAL_ADMIN -> /hospital
 * LAB_ADMIN      -> /laboratory
 * PHARMACY_ADMIN -> /pharmacy
 * INSURANCE_AGENT-> /insurance
 * SYSTEM_ADMIN   -> /admin
 */
export const ROLE_DEFAULT_DASHBOARD: Record<AuthRole, string> = {
  PATIENT: "/patient",
  DOCTOR: "/doctor",
  HOSPITAL_ADMIN: "/hospital",
  LAB_ADMIN: "/laboratory",
  PHARMACY_ADMIN: "/pharmacy",
  INSURANCE_AGENT: "/insurance",
  SYSTEM_ADMIN: "/admin",
};

export const AUTHORIZED_ROLE_DEFAULT_DASHBOARD: Record<BackendRole, string> = {
  ...ROLE_DEFAULT_DASHBOARD,
  NURSE: NURSE_DASHBOARD_ROUTE,
  RADIOLOGIST: RADIOLOGY_DASHBOARD_ROUTE,
  PARAMEDIC: PARAMEDIC_DASHBOARD_ROUTE,
  HR_ADMIN: HR_DASHBOARD_ROUTE,
  QUALITY_ADMIN: QUALITY_DASHBOARD_ROUTE,
};

/**
 * Granular permissions for dashboard route hierarchies.
 * Evaluated in order: more specific sub-paths take precedence over parent prefixes.
 */
export interface RoutePermission {
  prefix: string;
  allowedRoles: readonly (AuthRole | "NURSE" | "RADIOLOGIST" | "PARAMEDIC" | "HR_ADMIN" | "QUALITY_ADMIN")[];
  description: string;
}

export const DASHBOARD_ROUTE_PERMISSIONS: RoutePermission[] = [
  // Employee Self-Service / Workforce Portal - Authenticated healthcare employees & clinical staff
  {
    prefix: "/employee",
    allowedRoles: [
      "DOCTOR",
      "HOSPITAL_ADMIN",
      "LAB_ADMIN",
      "PHARMACY_ADMIN",
      "INSURANCE_AGENT",
      "SYSTEM_ADMIN",
      "NURSE",
      "RADIOLOGIST",
      "PARAMEDIC",
      "HR_ADMIN",
      "QUALITY_ADMIN",
    ],
    description: "Employee Self-Service / Workforce Portal",
  },
  // Clinical Audit & Regulatory Accreditation Workspace - QUALITY_ADMIN and SYSTEM_ADMIN
  {
    prefix: "/quality",
    allowedRoles: ["QUALITY_ADMIN", "SYSTEM_ADMIN"],
    description: "Clinical Audit & Regulatory Accreditation Workspace",
  },
  // HR & Clinical Staff Directory Workspace - HR_ADMIN and SYSTEM_ADMIN
  {
    prefix: "/hr",
    allowedRoles: ["HR_ADMIN", "SYSTEM_ADMIN"],
    description: "HR & Clinical Staff Directory Workspace",
  },
  // Super Admin Portal - SYSTEM_ADMIN only
  {
    prefix: "/admin",
    allowedRoles: ["SYSTEM_ADMIN"],
    description: "Super Admin Platform Governance",
  },
  // Emergency Paramedic Mobile Field Triage - PARAMEDIC and SYSTEM_ADMIN
  {
    prefix: "/paramedic",
    allowedRoles: ["PARAMEDIC", "SYSTEM_ADMIN"],
    description: "Emergency / Paramedic Mobile Field Triage",
  },
  // Radiology & Diagnostic Imaging Workspace - RADIOLOGIST and SYSTEM_ADMIN
  {
    prefix: "/radiology",
    allowedRoles: ["RADIOLOGIST", "SYSTEM_ADMIN"],
    description: "Radiology & Diagnostic Imaging Workspace",
  },
  // Nurse & Clinical Staff Workspace - NURSE and SYSTEM_ADMIN
  {
    prefix: "/nurse",
    allowedRoles: ["NURSE", "SYSTEM_ADMIN"],
    description: "Nurse & Clinical Staff Workspace",
  },
  // Doctor Portal - DOCTOR only
  {
    prefix: "/doctor",
    allowedRoles: ["DOCTOR"],
    description: "Doctor Clinical Workspace",
  },
  // Emergency & Critical Care Clinician Workspace - DOCTOR and SYSTEM_ADMIN
  {
    prefix: "/emergency-clinician",
    allowedRoles: ["DOCTOR", "SYSTEM_ADMIN"],
    description: "Emergency & Critical Care Clinician Workspace",
  },
  // Emergency Administration - HOSPITAL_ADMIN and SYSTEM_ADMIN
  {
    prefix: "/emergency/admin",
    allowedRoles: ["HOSPITAL_ADMIN", "SYSTEM_ADMIN"],
    description: "Emergency Operations Administration",
  },
  // Telemedicine Consultation Room - PATIENT and DOCTOR
  {
    prefix: "/consultation",
    allowedRoles: ["PATIENT", "DOCTOR"],
    description: "Telemedicine Live Consultation Room",
  },
  // Hospital Administrator Portal - HOSPITAL_ADMIN and SYSTEM_ADMIN
  {
    prefix: "/hospital",
    allowedRoles: ["HOSPITAL_ADMIN", "SYSTEM_ADMIN"],
    description: "Hospital Operations & Administration",
  },
  // Laboratory Portal - LAB_ADMIN and SYSTEM_ADMIN
  {
    prefix: "/laboratory",
    allowedRoles: ["LAB_ADMIN", "SYSTEM_ADMIN"],
    description: "Laboratory Diagnostic Operations",
  },
  // Pharmacy Portal - PHARMACY_ADMIN and SYSTEM_ADMIN
  {
    prefix: "/pharmacy",
    allowedRoles: ["PHARMACY_ADMIN", "SYSTEM_ADMIN"],
    description: "Pharmacy Dispensing & Inventory",
  },
  // Insurance Operations & Claims Adjudication Workspaces - INSURANCE_AGENT and SYSTEM_ADMIN
  {
    prefix: "/insurance/agent",
    allowedRoles: ["INSURANCE_AGENT", "SYSTEM_ADMIN"],
    description: "Insurance Claims Adjudication Queue",
  },
  {
    prefix: "/insurance/dashboard",
    allowedRoles: ["INSURANCE_AGENT", "SYSTEM_ADMIN"],
    description: "Insurance Operational Dashboard",
  },
  {
    prefix: "/insurance/providers",
    allowedRoles: ["INSURANCE_AGENT", "SYSTEM_ADMIN"],
    description: "Insurance Provider Directory",
  },
  {
    prefix: "/insurance/policies",
    allowedRoles: ["INSURANCE_AGENT", "SYSTEM_ADMIN"],
    description: "Insurance Policies Management",
  },
  {
    prefix: "/insurance/claims",
    allowedRoles: ["INSURANCE_AGENT", "SYSTEM_ADMIN"],
    description: "Insurance Claims Processing & Review",
  },
  {
    prefix: "/insurance/pre-authorizations",
    allowedRoles: ["INSURANCE_AGENT", "SYSTEM_ADMIN"],
    description: "Prior Authorization Adjudication",
  },
  {
    prefix: "/insurance/evidence",
    allowedRoles: ["INSURANCE_AGENT", "SYSTEM_ADMIN"],
    description: "Clinical Claim Evidence Workspace",
  },
  {
    prefix: "/insurance/reports",
    allowedRoles: ["INSURANCE_AGENT", "SYSTEM_ADMIN"],
    description: "Insurance Analytics & Compliance Reporting",
  },
  {
    prefix: "/insurance/denials",
    allowedRoles: ["INSURANCE_AGENT", "HOSPITAL_ADMIN", "SYSTEM_ADMIN"],
    description: "Insurance Denial Classification, Appeals & Recovery Analytics",
  },
  // General Insurance Portal - INSURANCE_AGENT, SYSTEM_ADMIN, and PATIENT (for patient view)
  {
    prefix: "/insurance",
    allowedRoles: ["INSURANCE_AGENT", "SYSTEM_ADMIN", "PATIENT"],
    description: "Insurance Overview & Claims Management",
  },
  // Patient Portal - PATIENT only
  {
    prefix: "/patient",
    allowedRoles: ["PATIENT"],
    description: "Patient Health Record & Self-Service Portal",
  },
  // Government Healthcare Administration - SYSTEM_ADMIN only
  {
    prefix: "/government/admin",
    allowedRoles: ["SYSTEM_ADMIN"],
    description: "Government Scheme Catalog Administration",
  },
  {
    prefix: "/government/dashboard",
    allowedRoles: ["SYSTEM_ADMIN"],
    description: "Government Healthcare Administrative Dashboard",
  },
  {
    prefix: "/government/applications",
    allowedRoles: ["SYSTEM_ADMIN"],
    description: "Government Scheme Applications Workspace",
  },
  {
    prefix: "/government/beneficiaries",
    allowedRoles: ["SYSTEM_ADMIN"],
    description: "Government Beneficiary Registry Workspace",
  },
  {
    prefix: "/government/documents",
    allowedRoles: ["SYSTEM_ADMIN"],
    description: "Government Scheme Document Requirements Workspace",
  },
  {
    prefix: "/government/reports",
    allowedRoles: ["SYSTEM_ADMIN"],
    description: "Government Healthcare Reports & Analytics",
  },
  {
    prefix: "/government/surveillance",
    allowedRoles: ["SYSTEM_ADMIN", "HOSPITAL_ADMIN", "QUALITY_ADMIN"],
    description: "De-Identified Disease Surveillance & Population Health Reporting",
  },
  // Government Healthcare Information Hub - SYSTEM_ADMIN and PATIENT
  {
    prefix: "/government",
    allowedRoles: ["SYSTEM_ADMIN", "PATIENT"],
    description: "Government Healthcare Information Hub",
  },
];

/**
 * Returns whether a given pathname belongs to any protected dashboard hierarchy.
 */
export function isProtectedDashboardRoute(pathname: string): boolean {
  const normalized = pathname.toLowerCase();
  return DASHBOARD_ROUTE_PERMISSIONS.some((rule) => {
    const p = rule.prefix.toLowerCase();
    return normalized === p || normalized.startsWith(`${p}/`);
  });
}

/**
 * Retrieves the required roles for a given pathname.
 * Returns null if the route is public / not protected by dashboard rules.
 */
export function getRequiredRolesForRoute(pathname: string): readonly (AuthRole | "NURSE" | "RADIOLOGIST" | "PARAMEDIC" | "HR_ADMIN" | "QUALITY_ADMIN")[] | null {
  const normalized = pathname.toLowerCase();
  for (const rule of DASHBOARD_ROUTE_PERMISSIONS) {
    const p = rule.prefix.toLowerCase();
    if (normalized === p || normalized.startsWith(`${p}/`)) {
      return rule.allowedRoles;
    }
  }
  return null;
}

/**
 * Returns whether a role literal belongs to the 7 baseline database RBAC roles.
 */
export function isCanonicalBackendRole(role?: string | null): role is AuthRole {
  if (!role) return false;
  const normalized = String(role).toUpperCase().trim();
  return (AUTH_ROLES as readonly string[]).includes(normalized);
}

/**
 * Returns whether a role literal belongs to any of the 12 backend-supported RBAC roles
 * (including NURSE, RADIOLOGIST, PARAMEDIC, HR_ADMIN, and QUALITY_ADMIN).
 */
export function isSupportedBackendRole(role?: string | null): role is BackendRole {
  if (!role) return false;
  const normalized = String(role).toUpperCase().trim();
  return (ALL_BACKEND_ROLES as readonly string[]).includes(normalized);
}

/**
 * Validates that a redirect target is a safe same-origin relative path.
 * Blocks protocol-relative URLs (`//evil.example`), backslashes, and schemes (`http:`, `javascript:`).
 */
export function sanitizeRedirectPath(
  rawRedirect: string | null | undefined,
  fallback: string = LOGIN_ROUTE,
): string {
  if (!rawRedirect) return fallback;
  const trimmed = rawRedirect.trim();
  if (!trimmed.startsWith("/")) return fallback;
  if (trimmed.startsWith("//") || trimmed.startsWith("/\\")) return fallback;
  if (/[\x00-\x1f\x7f\\]/.test(trimmed)) return fallback;
  if (/^\/+[a-zA-Z][a-zA-Z0-9+.-]*:/.test(trimmed)) return fallback;
  try {
    const parsed = new URL(trimmed, "http://localhost.invalid");
    if (parsed.origin !== "http://localhost.invalid") {
      return fallback;
    }
    return `${parsed.pathname}${parsed.search}${parsed.hash}`;
  } catch {
    return fallback;
  }
}

/**
 * Checks if a given role is authorized to access the specified pathname.
 */
export function isRoleAuthorizedForRoute(role: string | undefined | null, pathname: string): boolean {
  const allowed = getRequiredRolesForRoute(pathname);
  if (!allowed) {
    // Unrestricted / public route
    return true;
  }
  if (!role) {
    return false;
  }
  const normalizedRole = role.toUpperCase().trim();
  return (allowed as readonly string[]).includes(normalizedRole);
}

/**
 * Checks multi-role authorization across a user's backend-verified roles list and primary role.
 * When `allowFrontendOnlyRoles` is false, non-canonical frontend-only roles cannot authorize access.
 */
export function isRolesAuthorizedForRoute(
  roles: readonly string[] | undefined | null,
  primaryRole: string | undefined | null,
  pathname: string,
  options?: { allowFrontendOnlyRoles?: boolean; allowQaUnified?: boolean },
): boolean {
  const allowed = getRequiredRolesForRoute(pathname);
  if (!allowed) {
    return true;
  }
  const candidates = new Set<string>();
  if (primaryRole) candidates.add(String(primaryRole).toUpperCase().trim());
  if (Array.isArray(roles)) {
    for (const r of roles) {
      if (r) candidates.add(String(r).toUpperCase().trim());
    }
  }
  if (candidates.size === 0) return false;

  // Server-verified staging QA accounts can enter all protected dashboard workspaces
  if (options?.allowQaUnified) {
    return true;
  }

  const allowPreview = options?.allowFrontendOnlyRoles ?? false;
  for (const candidate of candidates) {
    if (!allowPreview && !isSupportedBackendRole(candidate)) {
      continue;
    }
    if ((allowed as readonly string[]).includes(candidate)) {
      return true;
    }
  }
  return false;
}

/**
 * Central function to resolve a user's role to their designated dashboard path.
 */
export function getRoleDefaultDashboard(role?: string | null): string {
  if (!role) {
    return ROLE_DEFAULT_DASHBOARD.PATIENT;
  }
  const normalized = role.toUpperCase().trim() as AuthRole;
  return ROLE_DEFAULT_DASHBOARD[normalized] ?? ROLE_DEFAULT_DASHBOARD.PATIENT;
}

/**
 * Canonical function to resolve any authenticated user role to their designated dashboard route.
 * Handles canonical roles, documented workspace preview roles, unauthenticated fallback (/login),
 * and FAILS CLOSED (/unauthorized) for unknown or unsupported roles.
 */
export function resolveDashboardRoute(role?: string | null): string {
  if (!role || !String(role).trim()) {
    return LOGIN_ROUTE;
  }
  const normalized = String(role).toUpperCase().trim();
  if (isSupportedBackendRole(normalized)) {
    return AUTHORIZED_ROLE_DEFAULT_DASHBOARD[normalized];
  }
  if (normalized === "CLINICAL_STAFF") {
    return NURSE_DASHBOARD_ROUTE;
  }
  if (normalized === "RADIOLOGY" || normalized === "RADIOLOGY_ADMIN") {
    return RADIOLOGY_DASHBOARD_ROUTE;
  }
  if (normalized === "EMS" || normalized === "EMERGENCY_PARAMEDIC") {
    return PARAMEDIC_DASHBOARD_ROUTE;
  }
  if (normalized === "HR" || normalized === "HR_MANAGER") {
    return HR_DASHBOARD_ROUTE;
  }
  if (normalized === "QUALITY" || normalized === "AUDITOR" || normalized === "ACCREDITATION_ADMIN") {
    return QUALITY_DASHBOARD_ROUTE;
  }
  if (normalized === "EMPLOYEE" || normalized === "STAFF") {
    return EMPLOYEE_DASHBOARD_ROUTE;
  }
  if (normalized === "GOVERNMENT" || normalized === "GOVERNMENT_OFFICER" || normalized === "GOVERNMENT_ADMIN") {
    return "/government/dashboard";
  }
  // Fail closed for unknown / unsupported role strings
  return UNAUTHORIZED_ROUTE;
}

/**
 * Resolves the authoritative post-login dashboard destination using backend-verified roles.
 * Fails closed to `/unauthorized` when no canonical backend role exists (unless `isDemo` is explicitly true).
 */
export function resolveAuthorizedDashboardRoute(
  roles: readonly string[] | undefined | null,
  primaryRole: string | undefined | null,
  options?: { isDemo?: boolean; qaUnified?: boolean; preferredPath?: string },
): string {
  const isDemo = Boolean(options?.isDemo);
  const candidates: string[] = [];
  if (primaryRole && primaryRole.trim()) {
    candidates.push(primaryRole.toUpperCase().trim());
  }
  if (Array.isArray(roles)) {
    for (const r of roles) {
      if (r && r.trim()) {
        const norm = r.toUpperCase().trim();
        if (!candidates.includes(norm)) candidates.push(norm);
      }
    }
  }
  if (candidates.length === 0) {
    return LOGIN_ROUTE;
  }

  if (options?.qaUnified && options?.preferredPath && isProtectedDashboardRoute(options.preferredPath)) {
    return sanitizeRedirectPath(options.preferredPath, ROLE_DEFAULT_DASHBOARD.SYSTEM_ADMIN);
  }

  for (const candidate of candidates) {
    if (isSupportedBackendRole(candidate)) {
      return AUTHORIZED_ROLE_DEFAULT_DASHBOARD[candidate];
    }
  }

  if (isDemo) {
    return resolveDashboardRoute(candidates[0]);
  }

  return UNAUTHORIZED_ROUTE;
}

