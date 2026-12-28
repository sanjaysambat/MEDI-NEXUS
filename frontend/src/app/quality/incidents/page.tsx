"use client";

import {
  AlertOctagon,
  AlertTriangle,
  Info,
  Inbox,
  ShieldCheck,
  Building2,
} from "lucide-react";
import {
  qualityService,
} from "@/services/quality.service";

export default function QualityIncidentsPage() {
  const patientSafetyNotice = qualityService.getPatientSafetyNotice();

  return (
    <div className="space-y-6">
      {/* ── Page Header ── */}
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4 border-b border-slate-800 pb-4">
        <div>
          <div className="flex items-center gap-2">
            <AlertOctagon className="h-6 w-6 text-rose-400" />
            <h1 className="text-xl sm:text-2xl font-black text-white tracking-tight">
              Clinical Incident & Adverse Event Governance
            </h1>
          </div>
          <p className="text-sm text-slate-400 mt-1">
            Tracking of patient safety events, adverse drug reactions, near misses, and sentinel event reporting.
          </p>
        </div>
      </div>

      {/* ── Truthful Boundary Notice ── */}
      <div className="p-3.5 rounded-xl bg-slate-950 border border-slate-800 flex items-center gap-3 text-xs text-slate-400">
        <Info className="h-5 w-5 shrink-0 text-amber-400" />
        <span>{patientSafetyNotice}</span>
      </div>

      {/* ── Empty State / Architecture Limitation ── */}
      <div className="bg-slate-800/40 rounded-2xl p-12 border border-dashed border-slate-800 text-center space-y-3">
        <Inbox className="h-12 w-12 text-slate-600 mx-auto" />
        <h3 className="text-base font-bold text-slate-300">
          No clinical incident records available
        </h3>
        <p className="text-xs text-slate-500 max-w-lg mx-auto">
          The current PostgreSQL backend does not contain a dedicated clinical incident or adverse event reporting table. To prevent data fabrication, incident logging is marked as Not Connected pending future schema approval.
        </p>
      </div>

      {/* ── Future Specification Card ── */}
      <div className="bg-slate-800/70 rounded-2xl p-6 border border-slate-700/60 space-y-3 text-xs">
        <h2 className="font-bold text-white text-sm">
          Required Backend Schema for Clinical Incident Reporting:
        </h2>
        <ul className="space-y-1.5 text-slate-400 list-disc list-inside">
          <li>Dedicated incident entity (ID, severity grade 1-5, incident date, reporter ID)</li>
          <li>Incident classification (Medication error, Fall, Diagnostic delay, Sentinel event)</li>
          <li>Root Cause Analysis (RCA) and Corrective & Preventive Action (CAPA) workflow linkage</li>
          <li>Confidential whistleblower protection and peer review privilege demarcation</li>
        </ul>
      </div>
    </div>
  );
}
