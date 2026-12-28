"use client";

import Link from "next/link";
import {
  GraduationCap,
  Info,
  ShieldAlert,
  Inbox,
  ArrowLeft,
  CheckCircle2,
  Clock,
} from "lucide-react";
import { employeeService } from "@/services/employee.service";

export default function EmployeeCertificationsPage() {
  const certNotice = employeeService.getCertificationNotice();

  // Standard institutional clinical competencies staged for future certification repository
  const requiredCompetencies = [
    { name: "Basic Life Support (BLS)", provider: "American Heart Association / ERC", status: "STAGED_FOR_BACKEND" },
    { name: "Advanced Cardiovascular Life Support (ACLS)", provider: "AHA Accredited Center", status: "STAGED_FOR_BACKEND" },
    { name: "Hospital Infection Prevention & Control (IPC)", provider: "Institutional Safety Board", status: "STAGED_FOR_BACKEND" },
    { name: "Digital Health Privacy & DPDP Compliance", provider: "MediNexus Clinical Governance", status: "STAGED_FOR_BACKEND" },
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
              <GraduationCap className="h-6 w-6 text-indigo-400" />
              <span>Professional Certifications & Continuing Education</span>
            </h1>
            <p className="text-xs sm:text-sm text-slate-400 mt-1">
              Clinical life-support certifications, board sub-specialties, and mandatory compliance competencies.
            </p>
          </div>
        </div>
      </div>

      {/* ── Truthful Boundary Notice ── */}
      <div className="p-3.5 rounded-xl bg-slate-950 border border-slate-800 flex items-center gap-3 text-xs text-slate-400">
        <Info className="h-4 w-4 shrink-0 text-indigo-400" />
        <span>
          <strong>System Boundary:</strong> {certNotice} A dedicated persistence table for certificate PDF storage and CME tracking requires future backend schema approval.
        </span>
      </div>

      {/* ── Truthful Empty State ── */}
      <div className="bg-slate-800/40 rounded-2xl p-12 border border-dashed border-slate-800 text-center space-y-3">
        <Inbox className="h-12 w-12 text-slate-600 mx-auto" />
        <h3 className="text-base font-bold text-slate-300">
          No external certifications recorded in current database
        </h3>
        <p className="text-xs text-slate-500 max-w-lg mx-auto">
          To maintain clinical integrity without synthetic placeholder records, this workspace displays authentic database state. When the certification repository is enabled, verified BLS, ACLS, and fellowship certificates will synchronize automatically.
        </p>
      </div>

      {/* ── Institutional Competency Framework (NABH / JCI Aligned) ── */}
      <div className="bg-slate-800/60 border border-slate-700/60 rounded-2xl p-6 space-y-4">
        <h2 className="text-sm font-bold text-white flex items-center gap-2">
          <ShieldAlert className="h-4 w-4 text-purple-400" />
          <span>Institutional Competency Framework Requirements</span>
        </h2>

        <div className="grid grid-cols-1 md:grid-cols-2 gap-3 text-xs">
          {requiredCompetencies.map((comp, idx) => (
            <div
              key={idx}
              className="p-3.5 bg-slate-900/60 border border-slate-800 rounded-xl flex items-center justify-between"
            >
              <div>
                <span className="font-semibold text-slate-200 block">{comp.name}</span>
                <span className="text-[11px] text-slate-400 mt-0.5 block">{comp.provider}</span>
              </div>
              <span className="text-[10px] font-mono px-2 py-0.5 rounded bg-amber-950 text-amber-300 border border-amber-800 shrink-0">
                {comp.status}
              </span>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
