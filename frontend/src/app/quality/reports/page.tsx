"use client";

import { useEffect, useState } from "react";
import {
  FileBarChart2,
  Info,
  Download,
  RefreshCw,
} from "lucide-react";
import { qualityService } from "@/services/quality.service";

export default function QualityReportsPage() {
  const exportNotice = qualityService.getReportExportNotice();
  const [counts, setCounts] = useState({
    audits: 0,
    completedAudits: 0,
    capaTotal: 0,
    capaOpen: 0,
    indicators: 0,
    alerts: 0,
  });
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [rawSnapshot, setRawSnapshot] = useState<Record<string, unknown> | null>(null);

  const loadGovernanceSummary = async () => {
    setLoading(true);
    setLoadError(null);
    try {
      const [metrics, auditsRes, capaRes, indRes] = await Promise.all([
        qualityService.getDashboardMetrics(),
        qualityService.listPersistedAudits({ page: 1, limit: 100 }),
        qualityService.listCapaItems({ page: 1, limit: 100 }),
        qualityService.listPersistedIndicators({ page: 1, limit: 100 }),
      ]);
      setCounts({
        audits: metrics.totalClinicalAudits,
        completedAudits: metrics.completedAuditsCount,
        capaTotal: capaRes.meta?.total ?? capaRes.items.length,
        capaOpen: metrics.pendingCorrectiveActionsCount,
        indicators: metrics.qualityIndicatorsCount,
        alerts: metrics.patientSafetyAlertsCount,
      });
      setRawSnapshot({
        generatedAt: new Date().toISOString(),
        metrics,
        audits: auditsRes.items,
        correctiveActions: capaRes.items,
        indicators: indRes.items,
      });
    } catch (err: any) {
      setLoadError(err?.message || "Failed to load governance telemetry from PostgreSQL.");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void loadGovernanceSummary();
  }, []);

  const handleJsonExport = () => {
    if (!rawSnapshot) return;
    const blob = new Blob([JSON.stringify(rawSnapshot, null, 2)], { type: "application/json" });
    const url = window.URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `medinexus-quality-report-${new Date().toISOString().slice(0, 10)}.json`;
    document.body.appendChild(a);
    a.click();
    a.remove();
    window.URL.revokeObjectURL(url);
  };

  const reportItems = [
    {
      title: `Clinical Audit Summary (${counts.audits} total / ${counts.completedAudits} completed)`,
      period: "Live /api/v1/quality/audits",
      scope: "Medication safety, clinical documentation completeness, and consent governance.",
      status: "PERSISTED_LIVE",
    },
    {
      title: `CAPA Remediation Summary (${counts.capaTotal} total / ${counts.capaOpen} open)`,
      period: "Live /api/v1/quality/corrective-actions",
      scope: "Corrective & preventive action status tracking and closure accountability.",
      status: "PERSISTED_LIVE",
    },
    {
      title: `Quality Benchmark Register (${counts.indicators} persisted indicators)`,
      period: "Live /api/v1/quality/indicators",
      scope: "Institutional clinical quality targets alongside NABH / JCI readiness alignment.",
      status: "PERSISTED_LIVE",
    },
    {
      title: `Safety Alerts & Emergency Audit Stream (${counts.alerts} safety alerts)`,
      period: "Live /api/v1/analytics/audit",
      scope: "Emergency access grant justification audit trail and revocation log.",
      status: "PERSISTED_LIVE",
    },
  ];

  return (
    <div className="space-y-6">
      {/* ── Page Header ── */}
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4 border-b border-slate-800 pb-4">
        <div>
          <div className="flex items-center gap-2">
            <FileBarChart2 className="h-6 w-6 text-teal-400" />
            <h1 className="text-xl sm:text-2xl font-black text-white tracking-tight">
              Clinical Quality &amp; Statutory Regulatory Reports
            </h1>
          </div>
          <p className="text-sm text-slate-400 mt-1">
            Standardized governance reports derived from authentic PostgreSQL telemetry and institutional audit programs.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={() => void loadGovernanceSummary()}
            disabled={loading}
            className="inline-flex items-center gap-1.5 rounded-xl border border-slate-700 bg-slate-800 px-3.5 py-2 text-xs font-bold text-slate-200 hover:bg-slate-700"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} />
            Refresh Data
          </button>
          <button
            type="button"
            disabled={!rawSnapshot}
            onClick={handleJsonExport}
            className="inline-flex items-center gap-1.5 rounded-xl bg-teal-600 hover:bg-teal-500 text-white px-3.5 py-2 text-xs font-bold disabled:opacity-50"
          >
            <Download className="h-3.5 w-3.5" />
            Export JSON Register
          </button>
        </div>
      </div>

      {/* ── Truthful Export Boundary Notice ── */}
      <div className="p-3.5 rounded-xl bg-slate-950 border border-slate-800 flex items-center gap-3 text-xs text-slate-400">
        <Info className="h-5 w-5 shrink-0 text-amber-400" />
        <span>
          {exportNotice} Structured JSON register download reflects live PostgreSQL records; automated statutory PDF compilation remains staged.
        </span>
      </div>

      {loadError && (
        <div role="alert" className="rounded-xl border border-rose-800 bg-rose-950/60 p-3 text-xs text-rose-200">
          {loadError}
        </div>
      )}

      {/* ── Report List ── */}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
        {reportItems.map((r, idx) => (
          <div
            key={idx}
            className="bg-slate-800/70 border border-slate-700/60 rounded-2xl p-5 hover:border-slate-600 transition-all flex flex-col justify-between space-y-3"
          >
            <div>
              <div className="flex items-start justify-between gap-2 mb-1">
                <h3 className="font-bold text-white text-sm">{r.title}</h3>
                <span className="text-[10px] font-mono text-slate-400 bg-slate-900 px-2 py-0.5 rounded border border-slate-700">
                  {r.period}
                </span>
              </div>
              <p className="text-xs text-slate-400 mt-1">{r.scope}</p>
            </div>

            <div className="pt-3 border-t border-slate-700/40 flex items-center justify-between text-xs">
              <span className="text-[11px] font-bold text-teal-300 bg-teal-950/60 border border-teal-800/70 px-2 py-0.5 rounded">
                {r.status}
              </span>

              <button
                type="button"
                disabled
                className="inline-flex items-center gap-1.5 bg-slate-900 text-slate-500 cursor-not-allowed text-xs font-semibold px-3 py-1.5 rounded-xl border border-slate-800"
              >
                <Download className="h-3 w-3" />
                <span>Export PDF (Not Implemented)</span>
              </button>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}
