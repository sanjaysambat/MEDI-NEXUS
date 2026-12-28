"use client";

import {
  FolderLock,
  Info,
  ShieldAlert,
  Inbox,
  FileText,
  CheckCircle2,
  Clock,
} from "lucide-react";
import {
  qualityService,
} from "@/services/quality.service";

export default function QualityEvidencePage() {
  const evidenceNotice = qualityService.getEvidenceRepositoryNotice();

  const evidenceCategories = [
    { name: "Clinical Protocols & Clinical Practice Guidelines (CPGs)", status: "DOCUMENTED_INTERNALLY" },
    { name: "Medication Formulary & High-Alert Drug Policies", status: "DOCUMENTED_INTERNALLY" },
    { name: "Informed Consent & Patient Rights Charter", status: "DOCUMENTED_INTERNALLY" },
    { name: "Emergency Response & Code Blue Activation SOPs", status: "DOCUMENTED_INTERNALLY" },
    { name: "Infection Prevention & Barrier Precaution Guidelines", status: "STAGED_FOR_UPLOAD" },
    { name: "Diagnostic Laboratory Quality Manual & Calibrations", status: "DOCUMENTED_INTERNALLY" },
  ];

  return (
    <div className="space-y-6">
      {/* ── Page Header ── */}
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4 border-b border-slate-800 pb-4">
        <div>
          <div className="flex items-center gap-2">
            <FolderLock className="h-6 w-6 text-amber-400" />
            <h1 className="text-xl sm:text-2xl font-black text-white tracking-tight">
              Accreditation Evidence Repository & Documentation Vault
            </h1>
          </div>
          <p className="text-sm text-slate-400 mt-1">
            Institutional standard operating procedures (SOPs), clinical guidelines, and statutory healthcare documents.
          </p>
        </div>
      </div>

      {/* ── Truthful Boundary Notice ── */}
      <div className="p-3.5 rounded-xl bg-slate-950 border border-slate-800 flex items-center gap-3 text-xs text-slate-400">
        <Info className="h-5 w-5 shrink-0 text-amber-400" />
        <span>{evidenceNotice}</span>
      </div>

      {/* ── Empty State ── */}
      <div className="bg-slate-800/40 rounded-2xl p-12 border border-dashed border-slate-800 text-center space-y-3">
        <Inbox className="h-12 w-12 text-slate-600 mx-auto" />
        <h3 className="text-base font-bold text-slate-300">
          No uploaded evidence documents on file
        </h3>
        <p className="text-xs text-slate-500 max-w-lg mx-auto">
          The persistent document storage vault for accreditation PDF proofs is marked as Not Connected pending future cloud/blob storage integration.
        </p>
      </div>

      {/* ── Statutory Documentation Readiness Checklist ── */}
      <div className="bg-slate-800/70 rounded-2xl p-6 border border-slate-700/60 space-y-4">
        <h2 className="text-sm font-bold text-white flex items-center gap-2">
          <FileText className="h-4 w-4 text-amber-400" />
          Accreditation Documentation Readiness Checklist (NABH / JCI)
        </h2>

        <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
          {evidenceCategories.map((item, idx) => (
            <div
              key={idx}
              className="p-3.5 bg-slate-900/60 border border-slate-800 rounded-xl flex items-center justify-between text-xs"
            >
              <span className="font-medium text-slate-200">{item.name}</span>
              <span
                className={`text-[10px] font-bold px-2 py-0.5 rounded ${
                  item.status === "DOCUMENTED_INTERNALLY"
                    ? "bg-teal-950 text-teal-300 border border-teal-800"
                    : "bg-amber-950 text-amber-400 border border-amber-800"
                }`}
              >
                {item.status}
              </span>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
