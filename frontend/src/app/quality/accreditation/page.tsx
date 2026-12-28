"use client";

import { useEffect, useState } from "react";
import {
  Award,
  CheckCircle2,
  AlertTriangle,
  Info,
  ShieldCheck,
  Building2,
  Clock,
  ShieldAlert,
} from "lucide-react";
import {
  qualityService,
  type AccreditationDomainReadiness,
} from "@/services/quality.service";

export default function QualityAccreditationPage() {
  const [domains, setDomains] = useState<AccreditationDomainReadiness[]>([]);

  useEffect(() => {
    setDomains(qualityService.getAccreditationReadiness());
  }, []);

  const nabhDomains = domains.filter((d) => d.standardFramework === "NABH");
  const jciDomains = domains.filter((d) => d.standardFramework === "JCI");

  const accreditationDisclaimer = qualityService.getAccreditationDisclaimer();

  return (
    <div className="space-y-6">
      {/* ── Page Header ── */}
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4 border-b border-slate-800 pb-4">
        <div>
          <div className="flex items-center gap-2">
            <Award className="h-6 w-6 text-amber-400" />
            <h1 className="text-xl sm:text-2xl font-black text-white tracking-tight">
              Institutional Accreditation Readiness Monitoring
            </h1>
          </div>
          <p className="text-sm text-slate-400 mt-1">
            Internal evaluation framework aligned with NABH (5th Edition) and JCI (8th Edition) healthcare standards.
          </p>
        </div>
      </div>

      {/* ── Mandatory Regulatory Disclaimer ── */}
      <div className="p-4 rounded-xl bg-slate-950 border border-slate-800 space-y-2 text-xs text-slate-400">
        <div className="flex items-center gap-2 text-amber-400 font-bold">
          <ShieldAlert className="h-4 w-4 shrink-0" />
          <span>Accreditation Boundary & Truthful Governance Notice</span>
        </div>
        <p className="text-slate-300 leading-relaxed font-medium">
          {accreditationDisclaimer}
        </p>
        <p className="text-[11px] text-slate-500">
          This dashboard provides self-assessment capability mapping. Official NABH or JCI accreditation requires independent external on-site peer survey, formal committee adjudication, and official certificate issuance.
        </p>
      </div>

      {/* ── Section 1: NABH Standards Alignment ── */}
      <div className="space-y-4">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2">
            <ShieldCheck className="h-5 w-5 text-teal-400" />
            <h2 className="text-base font-bold text-white">
              NABH 5th Edition Standards Readiness
            </h2>
          </div>
          <span className="text-xs text-slate-400">National Accreditation Board for Hospitals</span>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
          {nabhDomains.map((d, idx) => (
            <div
              key={idx}
              className="bg-slate-800/70 border border-slate-700/60 rounded-2xl p-5 hover:border-slate-600 transition-all flex flex-col justify-between space-y-3"
            >
              <div>
                <div className="flex items-start justify-between gap-2 mb-2">
                  <h3 className="font-bold text-white text-xs leading-snug">{d.domain}</h3>
                  <span
                    className={`text-[9px] font-bold px-2 py-0.5 rounded border uppercase shrink-0 ${
                      d.readinessStatus === "EVIDENCE_AVAILABLE"
                        ? "bg-teal-950/60 text-teal-300 border-teal-800/60"
                        : d.readinessStatus === "INTERNAL_MONITORING"
                          ? "bg-sky-950/60 text-sky-300 border-sky-800/60"
                          : "bg-slate-900 text-slate-400 border-slate-800"
                    }`}
                  >
                    {d.readinessStatus.replace(/_/g, " ")}
                  </span>
                </div>
                <p className="text-xs text-slate-400">{d.description}</p>
              </div>

              <div className="pt-2 border-t border-slate-700/40 flex items-center justify-between text-[11px] text-slate-500">
                <span>Evidence Items: {d.evidenceItemsCount}</span>
                <span>Open Gaps: {d.actionItemsCount}</span>
              </div>
            </div>
          ))}
        </div>
      </div>

      {/* ── Section 2: JCI Standards Alignment ── */}
      <div className="space-y-4 pt-4">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2">
            <Award className="h-5 w-5 text-amber-400" />
            <h2 className="text-base font-bold text-white">
              JCI 8th Edition International Standards Readiness
            </h2>
          </div>
          <span className="text-xs text-slate-400">Joint Commission International</span>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          {jciDomains.map((d, idx) => (
            <div
              key={idx}
              className="bg-slate-800/70 border border-slate-700/60 rounded-2xl p-5 hover:border-slate-600 transition-all flex flex-col justify-between space-y-3"
            >
              <div>
                <div className="flex items-start justify-between gap-2 mb-2">
                  <h3 className="font-bold text-white text-xs leading-snug">{d.domain}</h3>
                  <span
                    className={`text-[9px] font-bold px-2 py-0.5 rounded border uppercase shrink-0 ${
                      d.readinessStatus === "EVIDENCE_AVAILABLE"
                        ? "bg-teal-950/60 text-teal-300 border-teal-800/60"
                        : d.readinessStatus === "INTERNAL_MONITORING"
                          ? "bg-sky-950/60 text-sky-300 border-sky-800/60"
                          : "bg-slate-900 text-slate-400 border-slate-800"
                    }`}
                  >
                    {d.readinessStatus.replace(/_/g, " ")}
                  </span>
                </div>
                <p className="text-xs text-slate-400">{d.description}</p>
              </div>

              <div className="pt-2 border-t border-slate-700/40 flex items-center justify-between text-[11px] text-slate-500">
                <span>Evidence Items: {d.evidenceItemsCount}</span>
                <span>Open Gaps: {d.actionItemsCount}</span>
              </div>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
