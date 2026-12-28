"use client";

import { useEffect, useState } from "react";
import {
  CheckCircle2,
  ShieldAlert,
  AlertTriangle,
  Info,
  ShieldCheck,
  Building2,
  Award,
  Users,
  Clock,
} from "lucide-react";
import {
  hrService,
  type StaffComplianceOverview,
} from "@/services/hr.service";

export default function HrCompliancePage() {
  const [compliance, setCompliance] = useState<StaffComplianceOverview>({
    totalRosteredStaff: 0,
    credentialVerificationRate: 0,
    hospitalAffiliationRate: 0,
    verifiedLicensesCount: 0,
    pendingCouncilAudits: 0,
    disclaimer: "",
  });
  const [loading, setLoading] = useState(true);

  const complianceNotice = hrService.getComplianceNotice();

  useEffect(() => {
    async function loadCompliance() {
      setLoading(true);
      try {
        const data = await hrService.getComplianceOverview();
        setCompliance(data);
      } catch {
        // Fallback
      } finally {
        setLoading(false);
      }
    }
    loadCompliance();
  }, []);

  return (
    <div className="space-y-6">
      {/* ── Page Header ── */}
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4 border-b border-slate-800 pb-4">
        <div>
          <div className="flex items-center gap-2">
            <CheckCircle2 className="h-6 w-6 text-emerald-400" />
            <h1 className="text-xl sm:text-2xl font-black text-white tracking-tight">
              Clinical Workforce Compliance & Audit Readiness
            </h1>
          </div>
          <p className="text-sm text-slate-400 mt-1">
            Institutional verification metrics, licensing status, and regulatory credentialing posture across healthcare facilities.
          </p>
        </div>
      </div>

      {/* ── Regulatory Disclaimer ── */}
      <div className="p-3.5 rounded-xl bg-slate-950 border border-slate-800 flex items-center gap-3 text-xs text-slate-400">
        <Info className="h-5 w-5 shrink-0 text-emerald-400" />
        <span>{complianceNotice}</span>
      </div>

      {/* ── Compliance Key Performance Indicators ── */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <div className="bg-slate-800/80 rounded-2xl p-5 border border-slate-700/60 shadow-lg space-y-1">
          <span className="text-[10px] font-bold uppercase tracking-wider text-slate-400">
            Rostered Personnel
          </span>
          <p className="text-3xl font-black text-white">{compliance.totalRosteredStaff}</p>
          <span className="text-xs text-slate-500">Active medical roster</span>
        </div>

        <div className="bg-slate-800/80 rounded-2xl p-5 border border-slate-700/60 shadow-lg space-y-1">
          <span className="text-[10px] font-bold uppercase tracking-wider text-slate-400">
            Council Verification Rate
          </span>
          <p className="text-3xl font-black text-emerald-400">
            {compliance.credentialVerificationRate}%
          </p>
          <span className="text-xs text-slate-500">Medical council verified</span>
        </div>

        <div className="bg-slate-800/80 rounded-2xl p-5 border border-slate-700/60 shadow-lg space-y-1">
          <span className="text-[10px] font-bold uppercase tracking-wider text-slate-400">
            Facility Affiliation Rate
          </span>
          <p className="text-3xl font-black text-sky-400">
            {compliance.hospitalAffiliationRate}%
          </p>
          <span className="text-xs text-slate-500">Hospital roster bound</span>
        </div>

        <div className="bg-slate-800/80 rounded-2xl p-5 border border-slate-700/60 shadow-lg space-y-1">
          <span className="text-[10px] font-bold uppercase tracking-wider text-slate-400">
            Pending Council Audits
          </span>
          <p className="text-3xl font-black text-amber-400">
            {compliance.pendingCouncilAudits}
          </p>
          <span className="text-xs text-slate-500">Awaiting documentation</span>
        </div>
      </div>

      {/* ── Compliance Verification Ledger ── */}
      <div className="bg-slate-800/70 rounded-2xl p-6 border border-slate-700/60 space-y-4">
        <h2 className="text-sm font-bold text-white flex items-center gap-2">
          <ShieldCheck className="h-4 w-4 text-emerald-400" />
          Standardized Compliance Audit Controls
        </h2>

        <div className="space-y-3 text-xs">
          <div className="p-4 bg-slate-900/60 border border-slate-800 rounded-xl flex items-center justify-between">
            <div>
              <span className="font-bold text-white block">Medical Council License Check</span>
              <span className="text-slate-400">Verification of practitioner state council registration number.</span>
            </div>
            <span className="text-emerald-400 font-bold bg-emerald-950/60 border border-emerald-800/60 px-2.5 py-1 rounded-lg">
              ENFORCED
            </span>
          </div>

          <div className="p-4 bg-slate-900/60 border border-slate-800 rounded-xl flex items-center justify-between">
            <div>
              <span className="font-bold text-white block">Hospital Department Assignment</span>
              <span className="text-slate-400">Clinician binding to accredited clinical service departments.</span>
            </div>
            <span className="text-emerald-400 font-bold bg-emerald-950/60 border border-emerald-800/60 px-2.5 py-1 rounded-lg">
              ENFORCED
            </span>
          </div>

          <div className="p-4 bg-slate-900/60 border border-slate-800 rounded-xl flex items-center justify-between">
            <div>
              <span className="font-bold text-white block">Automated Primary Source Verification (PSV)</span>
              <span className="text-slate-400">Real-time direct API bridge to National Medical Commission (NMC).</span>
            </div>
            <span className="text-amber-400 font-bold bg-amber-950/60 border border-amber-800/60 px-2.5 py-1 rounded-lg">
              STAGED / DEFERRED
            </span>
          </div>
        </div>
      </div>
    </div>
  );
}
