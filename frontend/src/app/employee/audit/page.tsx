"use client";

import Link from "next/link";
import {
  History,
  ShieldAlert,
  Info,
  Lock,
  ArrowLeft,
  CheckCircle2,
  Clock,
} from "lucide-react";
import { employeeService } from "@/services/employee.service";
import { useAuthStore } from "@/store/auth-store";

export default function EmployeeAuditPage() {
  const auditNotice = employeeService.getPersonalAuditNotice();
  const session = useAuthStore((s) => s.session);
  const user = session?.user;

  // Permissible self-audited account events known from current session lifecycle
  const selfSessionEvents = [
    {
      action: "SESSION_AUTHENTICATED",
      entity: "USER_SESSION",
      description: "Successful JWT bearer authentication into MediNexus Workforce Portal",
      timestamp: "Active Session",
      status: "AUTHENTICATED",
    },
    {
      action: "SELF_PROFILE_ACCESSED",
      entity: "EMPLOYEE_PROFILE",
      description: "Self-service workforce profile viewed by authenticated account holder",
      timestamp: "Current Session",
      status: "PERMITTED",
    },
  ];

  return (
    <div className="space-y-6">
      {/* ── Breadcrumb & Header ── */}
      <div className="space-y-2 border-b border-slate-800 pb-4">
        <Link
          href="/employee/dashboard"
          className="text-xs text-indigo-400 hover:text-indigo-300 flex items-center gap-1 font-medium"
        >
          <ArrowLeft className="h-3 w-3" />
          <span>Back to Workforce Dashboard</span>
        </Link>
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2">
          <div>
            <h1 className="text-xl sm:text-2xl font-black text-white tracking-tight flex items-center gap-2">
              <History className="h-6 w-6 text-indigo-400" />
              <span>Personal Account Audit Activity</span>
            </h1>
            <p className="text-xs sm:text-sm text-slate-400 mt-1">
              Account-level authentication events, self-service access records, and privacy safeguards.
            </p>
          </div>
        </div>
      </div>

      {/* ── Truthful API Boundary Notice ── */}
      <div className="p-3.5 rounded-xl bg-slate-950 border border-slate-800 flex items-center gap-3 text-xs text-slate-400">
        <Info className="h-4 w-4 shrink-0 text-indigo-400" />
        <span>
          <strong>Backend Architecture Constraint:</strong> {auditNotice} To protect institutional patient privacy and colleague confidentiality, system-wide compliance logs are restricted to Super Admin and Quality Admin. Insecure client-side filtering of full database logs is strictly forbidden.
        </span>
      </div>

      {/* ── Privacy Guarantee ── */}
      <div className="p-4 rounded-xl bg-slate-900 border border-slate-800 text-xs text-slate-300 space-y-2">
        <div className="font-semibold text-slate-100 flex items-center gap-1.5">
          <Lock className="h-4 w-4 text-emerald-400" />
          <span>Anti-IDOR and Colleague Privacy Protection</span>
        </div>
        <p className="text-slate-400 leading-relaxed">
          Employee Self-Service isolates your account activity. You cannot view the activity logs of other employees, clinical encounters of unrelated patients, or administrative system interventions.
        </p>
      </div>

      {/* ── Authenticated User Session Events ── */}
      <div className="bg-slate-800/60 border border-slate-700/60 rounded-2xl p-6 space-y-4">
        <div className="flex items-center justify-between border-b border-slate-700 pb-3">
          <h2 className="text-sm font-bold text-white flex items-center gap-2">
            <Clock className="h-4 w-4 text-indigo-400" />
            <span>Permissible Account Session Activity</span>
          </h2>
          <span className="text-[11px] font-mono text-slate-400">
            User ID: {user?.id ? `${user.id.slice(0, 8)}...` : "Authenticated"}
          </span>
        </div>

        <div className="space-y-3">
          {selfSessionEvents.map((evt, idx) => (
            <div
              key={idx}
              className="p-3.5 bg-slate-900/60 border border-slate-800 rounded-xl flex flex-col sm:flex-row sm:items-center justify-between gap-2 text-xs"
            >
              <div className="space-y-0.5">
                <div className="flex items-center gap-2">
                  <span className="font-mono font-bold text-indigo-300 text-[11px]">
                    {evt.action}
                  </span>
                  <span className="text-[10px] text-slate-500 font-mono">
                    [{evt.entity}]
                  </span>
                </div>
                <p className="text-slate-300 text-xs">{evt.description}</p>
              </div>

              <div className="flex items-center gap-2 text-[11px] text-slate-400 sm:self-center shrink-0">
                <span>{evt.timestamp}</span>
                <span className="px-2 py-0.5 rounded text-[10px] font-bold bg-emerald-950 text-emerald-300 border border-emerald-800">
                  {evt.status}
                </span>
              </div>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
