"use client";

import {
  Bug,
  Info,
  ShieldAlert,
  AlertTriangle,
  Inbox,
  CheckCircle2,
} from "lucide-react";
import {
  qualityService,
} from "@/services/quality.service";

export default function QualityInfectionControlPage() {
  const infectionNotice = qualityService.getInfectionControlNotice();

  return (
    <div className="space-y-6">
      {/* ── Page Header ── */}
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4 border-b border-slate-800 pb-4">
        <div>
          <div className="flex items-center gap-2">
            <Bug className="h-6 w-6 text-purple-400" />
            <h1 className="text-xl sm:text-2xl font-black text-white tracking-tight">
              Hospital Infection Control & Epidemiological Surveillance
            </h1>
          </div>
          <p className="text-sm text-slate-400 mt-1">
            Institutional infection prevention protocols, barrier precaution monitoring, and sterilization assurance.
          </p>
        </div>
      </div>

      {/* ── Truthful Boundary Notice ── */}
      <div className="p-3.5 rounded-xl bg-slate-950 border border-slate-800 flex items-center gap-3 text-xs text-slate-400">
        <Info className="h-5 w-5 shrink-0 text-purple-400" />
        <span>{infectionNotice}</span>
      </div>

      {/* ── Empty State ── */}
      <div className="bg-slate-800/40 rounded-2xl p-12 border border-dashed border-slate-800 text-center space-y-3">
        <Inbox className="h-12 w-12 text-slate-600 mx-auto" />
        <h3 className="text-base font-bold text-slate-300">
          No infection-control surveillance records available
        </h3>
        <p className="text-xs text-slate-500 max-w-lg mx-auto">
          The current database does not support active microbial surveillance or automated healthcare-associated infection (HAI) tracking. To uphold clinical truthfulness, this module is labeled as Not Connected pending future backend integration.
        </p>
      </div>

      {/* ── Institutional Protocol Standards ── */}
      <div className="bg-slate-800/70 rounded-2xl p-6 border border-slate-700/60 space-y-4">
        <h2 className="text-sm font-bold text-white flex items-center gap-2">
          <ShieldAlert className="h-4 w-4 text-purple-400" />
          Accreditation Infection-Control Surveillance Standards (NABH HIC / JCI PCI)
        </h2>

        <div className="space-y-2 text-xs text-slate-300">
          <div className="p-3 bg-slate-900/60 border border-slate-800 rounded-xl flex items-center justify-between">
            <span>Hand Hygiene Compliance Direct Observation Audits</span>
            <span className="text-slate-400 font-mono">Manual Protocol Enforced</span>
          </div>
          <div className="p-3 bg-slate-900/60 border border-slate-800 rounded-xl flex items-center justify-between">
            <span>Central Line-Associated Bloodstream Infection (CLABSI) Tracking</span>
            <span className="text-amber-400 font-mono">Backend Integration Staged</span>
          </div>
          <div className="p-3 bg-slate-900/60 border border-slate-800 rounded-xl flex items-center justify-between">
            <span>Catheter-Associated Urinary Tract Infection (CAUTI) Tracking</span>
            <span className="text-amber-400 font-mono">Backend Integration Staged</span>
          </div>
          <div className="p-3 bg-slate-900/60 border border-slate-800 rounded-xl flex items-center justify-between">
            <span>CSSD Autoclave Biological & Chemical Indicator Verification</span>
            <span className="text-slate-400 font-mono">Physical Log Maintained</span>
          </div>
        </div>
      </div>
    </div>
  );
}
