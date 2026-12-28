"use client";

import { useEffect, useState } from "react";
import {
  HeartHandshake,
  AlertTriangle,
  Info,
  ShieldAlert,
  CheckCircle2,
  AlertOctagon,
  Inbox,
  Pill,
  Lock,
} from "lucide-react";
import {
  qualityService,
} from "@/services/quality.service";
import {
  adminService,
  type SystemSummary,
} from "@/services/admin.service";

export default function QualityPatientSafetyPage() {
  const [summary, setSummary] = useState<SystemSummary | null>(null);
  const [loading, setLoading] = useState(true);

  const patientSafetyNotice = qualityService.getPatientSafetyNotice();

  useEffect(() => {
    async function loadData() {
      setLoading(true);
      try {
        const data = await adminService.getSystemSummary();
        setSummary(data);
      } catch {
        setSummary(null);
      } finally {
        setLoading(false);
      }
    }
    loadData();
  }, []);

  const totalAlerts = summary?.system_summary?.total_clinical_alerts ?? 0;

  return (
    <div className="space-y-6">
      {/* ── Page Header ── */}
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4 border-b border-slate-800 pb-4">
        <div>
          <div className="flex items-center gap-2">
            <HeartHandshake className="h-6 w-6 text-emerald-400" />
            <h1 className="text-xl sm:text-2xl font-black text-white tracking-tight">
              Patient Safety & Clinical Risk Governance
            </h1>
          </div>
          <p className="text-sm text-slate-400 mt-1">
            Institutional patient safety indicators, medication safety evaluation metrics, and clinical risk alert monitoring.
          </p>
        </div>
      </div>

      {/* ── Boundary Notice ── */}
      <div className="p-3.5 rounded-xl bg-slate-950 border border-slate-800 flex items-center gap-3 text-xs text-slate-400">
        <Info className="h-5 w-5 shrink-0 text-amber-400" />
        <span>{patientSafetyNotice}</span>
      </div>

      {/* ── Patient Safety Core Measures ── */}
      <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
        <div className="bg-slate-800/80 rounded-2xl p-5 border border-slate-700/60 shadow-lg space-y-1">
          <span className="text-[10px] font-bold uppercase tracking-wider text-slate-400">
            Clinical AI Safety Alerts
          </span>
          <p className="text-3xl font-black text-amber-400">{totalAlerts}</p>
          <span className="text-xs text-slate-500">Evaluated contraindications & warnings</span>
        </div>

        <div className="bg-slate-800/80 rounded-2xl p-5 border border-slate-700/60 shadow-lg space-y-1">
          <span className="text-[10px] font-bold uppercase tracking-wider text-slate-400">
            Medication Safety Check Control
          </span>
          <p className="text-2xl font-black text-emerald-400">Enforced</p>
          <span className="text-xs text-slate-500">Pre-submission API validation (rate N/A)</span>
        </div>

        <div className="bg-slate-800/80 rounded-2xl p-5 border border-slate-700/60 shadow-lg space-y-1">
          <span className="text-[10px] font-bold uppercase tracking-wider text-slate-400">
            Emergency Break-Glass Logging
          </span>
          <p className="text-2xl font-black text-teal-400">Enforced</p>
          <span className="text-xs text-slate-500">Mandatory clinical justification (rate N/A)</span>
        </div>
      </div>

      {/* ── Active Patient Safety Controls ── */}
      <div className="bg-slate-800/70 rounded-2xl p-6 border border-slate-700/60 space-y-4">
        <h2 className="text-sm font-bold text-white flex items-center gap-2">
          <CheckCircle2 className="h-4 w-4 text-emerald-400" />
          Active Patient Safety Controls (International Patient Safety Goals — IPSG)
        </h2>

        <div className="space-y-3 text-xs">
          <div className="p-4 bg-slate-900/60 border border-slate-800 rounded-xl flex items-center justify-between">
            <div className="space-y-0.5">
              <span className="font-bold text-white block">Goal 1: Positive Patient Identification</span>
              <span className="text-slate-400">Unique UUID and verified national health identifier binding across all clinical orders.</span>
            </div>
            <span className="text-emerald-400 font-bold bg-emerald-950/60 border border-emerald-800/60 px-2.5 py-1 rounded-lg">
              ACTIVE
            </span>
          </div>

          <div className="p-4 bg-slate-900/60 border border-slate-800 rounded-xl flex items-center justify-between">
            <div className="space-y-0.5">
              <span className="font-bold text-white block">Goal 2: High-Alert Medication Safety Checks</span>
              <span className="text-slate-400">Pre-prescription drug-allergy and drug-drug interaction alerts via Clinical AI.</span>
            </div>
            <span className="text-emerald-400 font-bold bg-emerald-950/60 border border-emerald-800/60 px-2.5 py-1 rounded-lg">
              ACTIVE
            </span>
          </div>

          <div className="p-4 bg-slate-900/60 border border-slate-800 rounded-xl flex items-center justify-between">
            <div className="space-y-0.5">
              <span className="font-bold text-white block">Goal 3: Standardized SBAR Clinical Handover</span>
              <span className="text-slate-400">Structured pre-hospital to receiving emergency department communication protocol.</span>
            </div>
            <span className="text-emerald-400 font-bold bg-emerald-950/60 border border-emerald-800/60 px-2.5 py-1 rounded-lg">
              ACTIVE
            </span>
          </div>
        </div>
      </div>
    </div>
  );
}
