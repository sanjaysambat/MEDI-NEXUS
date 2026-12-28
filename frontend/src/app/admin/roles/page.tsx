"use client";

import { useMemo } from "react";
import {
  KeyRound,
  ShieldCheck,
  Lock,
  Layers,
  CheckCircle2,
  AlertTriangle,
  Info,
} from "lucide-react";
import {
  AUTH_ROLES,
  ROLE_DEFAULT_DASHBOARD,
  DASHBOARD_ROUTE_PERMISSIONS,
  type AuthRole,
} from "@/constants/roles";

interface RoleMetadata {
  role: AuthRole;
  title: string;
  tier: "Super Administrator" | "Clinical Professional" | "Facility Administrator" | "Operational Partner" | "Consumer / Patient";
  description: string;
  defaultPath: string;
  allowedPrefixes: string[];
}

export default function AdminRolesGovernancePage() {
  const roleCatalog: RoleMetadata[] = useMemo(
    () => [
      {
        role: "SYSTEM_ADMIN",
        title: "Platform Super Administrator",
        tier: "Super Administrator",
        description: "Full platform governance, security monitoring, multi-tenant audits, and cross-domain operational intelligence.",
        defaultPath: ROLE_DEFAULT_DASHBOARD.SYSTEM_ADMIN,
        allowedPrefixes: ["/admin", "/hospital", "/pharmacy", "/laboratory", "/insurance", "/emergency-clinician", "/government"],
      },
      {
        role: "DOCTOR",
        title: "Licensed Medical Practitioner",
        tier: "Clinical Professional",
        description: "Clinical patient records inspection, e-prescription authoring, diagnostic lab ordering, and telemedicine consultations.",
        defaultPath: ROLE_DEFAULT_DASHBOARD.DOCTOR,
        allowedPrefixes: ["/doctor", "/emergency-clinician"],
      },
      {
        role: "HOSPITAL_ADMIN",
        title: "Hospital Facility Administrator",
        tier: "Facility Administrator",
        description: "Hospital department hierarchies, bed management, physician affiliations, ambulances, and blood bank reserves.",
        defaultPath: ROLE_DEFAULT_DASHBOARD.HOSPITAL_ADMIN,
        allowedPrefixes: ["/hospital"],
      },
      {
        role: "LAB_ADMIN",
        title: "Diagnostic Laboratory Administrator",
        tier: "Facility Administrator",
        description: "Specimen intake, diagnostic test catalogs, automated analyzer result entry, and laboratory report verification.",
        defaultPath: ROLE_DEFAULT_DASHBOARD.LAB_ADMIN,
        allowedPrefixes: ["/laboratory"],
      },
      {
        role: "PHARMACY_ADMIN",
        title: "Licensed Dispensary Administrator",
        tier: "Facility Administrator",
        description: "Prescription fulfillment, dispensary stock audits, controlled substances monitoring, and drug inventory levels.",
        defaultPath: ROLE_DEFAULT_DASHBOARD.PHARMACY_ADMIN,
        allowedPrefixes: ["/pharmacy"],
      },
      {
        role: "INSURANCE_AGENT",
        title: "Insurance Claims Adjudicator",
        tier: "Operational Partner",
        description: "Coverage verification, prior-authorizations adjudication, claims review, and payment determination.",
        defaultPath: ROLE_DEFAULT_DASHBOARD.INSURANCE_AGENT,
        allowedPrefixes: ["/insurance", "/insurance/agent"],
      },
      {
        role: "PATIENT",
        title: "Healthcare Consumer / Patient",
        tier: "Consumer / Patient",
        description: "Personal health timeline, appointment booking, prescription access, test reports, and consent grant management.",
        defaultPath: ROLE_DEFAULT_DASHBOARD.PATIENT,
        allowedPrefixes: ["/patient"],
      },
    ],
    [],
  );

  return (
    <div className="space-y-6">
      {/* Header */}
      <div>
        <div className="inline-flex items-center gap-1.5 rounded-full bg-indigo-50 px-3 py-1 text-xs font-semibold text-indigo-800 border border-indigo-200">
          <KeyRound className="h-3.5 w-3.5 text-indigo-600" />
          Access Control Matrix
        </div>
        <h1 className="mt-2 text-2xl font-bold tracking-tight text-slate-900">
          Role & Access Control Governance
        </h1>
        <p className="mt-1 text-sm text-slate-500">
          Strict zero-trust RBAC architecture, privilege boundaries, and route permission rules.
        </p>
      </div>

      {/* Role Catalog Cards */}
      <div>
        <h2 className="text-base font-bold text-slate-900 mb-3">7 Canonical Platform Roles</h2>
        <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
          {roleCatalog.map((item) => (
            <div
              key={item.role}
              className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs flex flex-col justify-between"
            >
              <div>
                <div className="flex items-center justify-between">
                  <div className="flex items-center gap-2">
                    <span className="rounded-lg bg-indigo-50 p-2 text-indigo-700 border border-indigo-200">
                      <Lock className="h-4 w-4" />
                    </span>
                    <div>
                      <h3 className="text-sm font-bold text-slate-900">{item.title}</h3>
                      <span className="text-[11px] font-mono text-slate-500">{item.role}</span>
                    </div>
                  </div>
                  <span className="rounded-full bg-slate-100 px-2.5 py-0.5 text-[11px] font-semibold text-slate-700">
                    {item.tier}
                  </span>
                </div>

                <p className="mt-3 text-xs text-slate-600 leading-relaxed">
                  {item.description}
                </p>
              </div>

              <div className="mt-4 pt-3 border-t border-slate-100 space-y-2">
                <div className="flex items-center justify-between text-xs">
                  <span className="text-slate-500">Default Route:</span>
                  <span className="font-mono font-semibold text-sky-700">{item.defaultPath}</span>
                </div>
                <div className="text-xs">
                  <span className="text-slate-500">Authorized Route Prefixes:</span>
                  <div className="mt-1 flex flex-wrap gap-1">
                    {item.allowedPrefixes.map((p) => (
                      <span
                        key={p}
                        className="rounded-md bg-slate-100 px-2 py-0.5 text-[10px] font-mono text-slate-700"
                      >
                        {p}
                      </span>
                    ))}
                  </div>
                </div>
              </div>
            </div>
          ))}
        </div>
      </div>

      {/* Route Permission Catalog Table */}
      <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-xs space-y-4">
        <div>
          <h2 className="text-base font-bold text-slate-900">Registered Route Boundary Rules</h2>
          <p className="text-xs text-slate-500">
            Next.js edge middleware and client shell RBAC guards enforce these exact route permission configurations.
          </p>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead>
              <tr className="border-b border-slate-200 bg-slate-50/70 text-slate-600 font-semibold">
                <th className="py-3 px-4">Route Prefix</th>
                <th className="py-3 px-4">Allowed Roles</th>
                <th className="py-3 px-4">Description</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 font-mono">
              {DASHBOARD_ROUTE_PERMISSIONS.map((perm) => (
                <tr key={perm.prefix} className="hover:bg-slate-50/60 transition font-sans">
                  <td className="py-3 px-4 font-mono font-semibold text-slate-900">
                    {perm.prefix}
                  </td>
                  <td className="py-3 px-4">
                    <div className="flex flex-wrap gap-1">
                      {perm.allowedRoles.map((r) => (
                        <span
                          key={r}
                          className="rounded-md bg-indigo-50 border border-indigo-200 px-1.5 py-0.5 text-[10px] font-mono font-semibold text-indigo-700"
                        >
                          {r}
                        </span>
                      ))}
                    </div>
                  </td>
                  <td className="py-3 px-4 text-xs text-slate-600 font-sans">
                    {perm.description}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      {/* Security Architecture Principle */}
      <div className="rounded-xl border border-slate-200 bg-slate-50 p-4 text-xs text-slate-600 space-y-1">
        <p className="font-semibold text-slate-800">Zero-Trust Security & Anti-IDOR Enforcement:</p>
        <p className="leading-relaxed text-slate-500">
          The MediNexus AI backend rejects any request where the caller does not possess the requisite role claim in the cryptographically signed JWT. Route rules are evaluated in precedence order, guaranteeing that non-authorized roles are bounced to `/unauthorized` or `/login`.
        </p>
      </div>
    </div>
  );
}
