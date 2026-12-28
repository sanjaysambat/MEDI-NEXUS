"use client";

import { use, useEffect, useState } from "react";
import Link from "next/link";
import {
  ClipboardList,
  ArrowLeft,
  CheckCircle2,
  Clock,
  AlertTriangle,
  Building2,
  UserCheck,
  ShieldCheck,
  Lock,
  FileText,
} from "lucide-react";
import {
  qualityService,
  type ClinicalAuditItem,
} from "@/services/quality.service";

export default function QualityAuditDetailPage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const resolvedParams = use(params);
  const auditId = resolvedParams.id;

  const [audit, setAudit] = useState<ClinicalAuditItem | null>(null);
  const [loading, setLoading] = useState(true);
  const [updating, setUpdating] = useState(false);
  const [actionMsg, setActionMsg] = useState<string | null>(null);
  const [actionErr, setActionErr] = useState<string | null>(null);

  const reloadAudit = async () => {
    setLoading(true);
    try {
      const item = await qualityService.getAuditById(auditId);
      setAudit(item);
    } catch {
      setAudit(null);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void reloadAudit();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [auditId]);

  const handleStatusChange = async (nextStatus: "OPEN" | "IN_PROGRESS" | "PENDING_REVIEW" | "COMPLETED") => {
    if (!audit) return;
    setUpdating(true);
    setActionErr(null);
    setActionMsg(null);
    try {
      await qualityService.updatePersistedAudit(audit.id, { status: nextStatus });
      setActionMsg(`Audit status updated to ${nextStatus}.`);
      await reloadAudit();
    } catch (err: any) {
      setActionErr(err?.message || "Unable to update quality audit.");
    } finally {
      setUpdating(false);
    }
  };

  if (loading) {
    return (
      <div className="p-12 text-center text-slate-400">
        <div className="animate-spin h-8 w-8 border-2 border-teal-500 border-t-transparent rounded-full mx-auto mb-3" />
        <p className="text-xs">Loading clinical audit findings...</p>
      </div>
    );
  }

  if (!audit) {
    return (
      <div className="bg-slate-800/40 rounded-2xl p-12 border border-dashed border-slate-800 text-center space-y-3">
        <ClipboardList className="h-12 w-12 text-slate-600 mx-auto" />
        <h3 className="text-base font-bold text-slate-300">Clinical audit record not found</h3>
        <p className="text-xs text-slate-500 max-w-md mx-auto">
          The requested clinical audit report could not be located in the quality registry.
        </p>
        <Link
          href="/quality/audits"
          className="inline-flex items-center gap-1.5 bg-slate-800 text-slate-300 hover:text-white px-4 py-2 rounded-xl text-xs font-semibold"
        >
          <ArrowLeft className="h-3.5 w-3.5" />
          <span>Back to Clinical Audits</span>
        </Link>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      {/* ── Top Bar with Back Button ── */}
      <div className="flex items-center justify-between border-b border-slate-800 pb-4">
        <Link
          href="/quality/audits"
          className="inline-flex items-center gap-1.5 text-xs text-slate-400 hover:text-white font-semibold transition-colors"
        >
          <ArrowLeft className="h-4 w-4" />
          <span>Back to Clinical Audits</span>
        </Link>

        <div className="flex flex-wrap items-center gap-2">
          {audit.status !== "COMPLETED" && (
            <button
              type="button"
              disabled={updating}
              onClick={() => void handleStatusChange("COMPLETED")}
              className="rounded-xl bg-teal-600 hover:bg-teal-500 text-white px-3 py-1.5 text-xs font-bold disabled:opacity-50"
            >
              Mark Completed
            </button>
          )}
          <span
            className={`text-xs font-bold px-3 py-1 rounded-xl border flex items-center gap-1.5 ${
              audit.status === "COMPLETED"
                ? "bg-teal-950/70 text-teal-300 border-teal-800/80"
                : "bg-amber-950/70 text-amber-300 border-amber-800/80"
            }`}
          >
            <CheckCircle2 className="h-3.5 w-3.5" />
            <span>{audit.status}</span>
          </span>
        </div>
      </div>

      {actionErr && (
        <div role="alert" className="rounded-xl border border-rose-800 bg-rose-950/60 p-3 text-xs text-rose-200">
          {actionErr}
        </div>
      )}
      {actionMsg && (
        <div role="status" className="rounded-xl border border-teal-800 bg-teal-950/60 p-3 text-xs text-teal-200">
          {actionMsg}
        </div>
      )}

      {/* ── Header Card ── */}
      <div className="bg-slate-800/90 rounded-2xl p-6 border border-slate-700/60 shadow-xl space-y-2">
        <div className="flex flex-wrap items-center gap-2">
          <span className="font-mono text-xs font-bold text-teal-400 bg-teal-950 px-2.5 py-1 rounded-lg border border-teal-800">
            {audit.id}
          </span>
          <span className="font-bold text-xs bg-slate-700 text-slate-300 px-2 py-0.5 rounded">
            {audit.category}
          </span>
        </div>

        <h1 className="text-xl sm:text-2xl font-black text-white tracking-tight">
          {audit.title}
        </h1>

        <div className="flex flex-wrap items-center gap-4 text-xs text-slate-400 pt-1">
          <span>Clinical Department: <strong className="text-slate-200">{audit.department}</strong></span>
          <span>•</span>
          <span>Lead Auditor: <strong className="text-slate-200">{audit.auditorName}</strong></span>
          <span>•</span>
          <span>Audit Date: <strong className="text-slate-200">{audit.auditDate}</strong></span>
        </div>
      </div>

      {/* ── Audit Findings & Evidence ── */}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-5">
        {/* Findings Summary */}
        <div className="bg-slate-800/70 rounded-2xl p-5 border border-slate-700/50 space-y-3">
          <h2 className="font-bold text-white text-sm flex items-center gap-2 border-b border-slate-700/40 pb-2">
            <FileText className="h-4 w-4 text-teal-400" />
            Audit Findings & Observations
          </h2>
          <p className="text-xs text-slate-300 leading-relaxed">
            {audit.findingsSummary}
          </p>

          <div className="pt-2 text-xs text-slate-400">
            <span className="block text-[11px] font-bold text-slate-400 mb-1">
              Corrective Action Required:
            </span>
            <span
              className={`inline-block px-2.5 py-1 rounded text-xs font-bold ${
                audit.correctiveActionRequired
                  ? "bg-amber-950 text-amber-400 border border-amber-800"
                  : "bg-teal-950 text-teal-300 border border-teal-800"
              }`}
            >
              {audit.correctiveActionRequired ? "ACTION PLAN REQUIRED" : "NO CORRECTIVE ACTION REQUIRED"}
            </span>
          </div>
        </div>

        {/* Audit Evidence & Scope */}
        <div className="bg-slate-800/70 rounded-2xl p-5 border border-slate-700/50 space-y-3">
          <h2 className="font-bold text-white text-sm flex items-center gap-2 border-b border-slate-700/40 pb-2">
            <ShieldCheck className="h-4 w-4 text-teal-400" />
            Evaluation Scope & Subsystem Evidence
          </h2>
          <div className="space-y-2 text-xs text-slate-300">
            <div className="p-3 bg-slate-900/60 rounded-xl border border-slate-800">
              <span className="font-bold block text-white mb-0.5">Verification Source:</span>
              <span className="text-slate-400">PostgreSQL Clinical Quality Audit Registry (/api/v1/quality/audits).</span>
            </div>
            <div className="p-3 bg-slate-900/60 rounded-xl border border-slate-800">
              <span className="font-bold block text-white mb-0.5">Clinical Standards Alignment:</span>
              <span className="text-slate-400">NABH Clinical Governance & JCI Quality & Patient Safety (QPS).</span>
            </div>
          </div>
        </div>
      </div>

      {/* ── Security / PHI Minimization Notice ── */}
      <div className="p-4 rounded-xl bg-slate-950 border border-slate-800 text-xs text-slate-400 flex flex-col sm:flex-row items-start sm:items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <Lock className="h-4 w-4 text-teal-400 shrink-0" />
          <span>Zero Credentials / PHI Minimization: Personal credentials, password hashes, and unauthorized medical encounter notes are strictly excluded from audit evaluation reports.</span>
        </div>
        <span className="text-[11px] text-slate-500 font-mono">
          Clinical Audit Governance Bound
        </span>
      </div>
    </div>
  );
}
