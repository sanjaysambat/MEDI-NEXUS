"use client";

import { useEffect, useState, useCallback } from "react";
import {
  ShieldCheck,
  CheckCircle2,
  AlertTriangle,
  RefreshCw,
  Activity,
  Layers,
  Clock,
  HardDrive,
  FileCheck,
} from "lucide-react";
import {
  radiologyService,
  type RadiologyMetrics,
  type RadiologyQualityMetric,
} from "@/services/radiology.service";

export default function RadiologyQualityPage() {
  const [metrics, setMetrics] = useState<RadiologyQualityMetric[]>([]);
  const [liveStats, setLiveStats] = useState<RadiologyMetrics | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  const loadMetrics = useCallback(async () => {
    setLoading(true);
    setLoadError(null);
    try {
      const qm = radiologyService.getQualityMetrics();
      setMetrics(qm);
      const stats = await radiologyService.getDashboardMetrics();
      setLiveStats(stats);
    } catch (err: any) {
      setLoadError(err?.message || "Failed to load live imaging volume metrics.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadMetrics();
  }, [loadMetrics]);

  return (
    <div className="space-y-6">
      {/* ── Page Header ── */}
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
          <div>
            <h1 className="text-2xl font-bold tracking-tight text-slate-900 sm:text-3xl">
              Quality Assurance &amp; Radiation Safety Policy
            </h1>
            <p className="mt-1 text-sm text-slate-600">
              Reference regulatory benchmarks (AERB / ICRP) and encrypted storage policy checks. Live RIS dosimetry telemetry is not connected; cards below reflect reference standards.
            </p>
          </div>

        <button
          onClick={() => void loadMetrics()}
          disabled={loading}
          className="inline-flex items-center gap-2 rounded-xl border border-slate-200 bg-white px-4 py-2 text-sm font-semibold text-slate-700 shadow-sm hover:bg-slate-50 transition-colors disabled:opacity-50"
        >
          <RefreshCw className={`h-4 w-4 ${loading ? "animate-spin" : ""}`} />
          Refresh Benchmarks
        </button>
      </div>

      {loadError && (
        <div role="alert" className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-xs font-semibold text-rose-800">
          {loadError}
        </div>
      )}

      {liveStats && (
        <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
          <div className="rounded-2xl border border-slate-200 bg-white p-4 shadow-xs">
            <span className="text-[11px] font-bold uppercase text-slate-400">Persisted Studies</span>
            <p className="text-2xl font-black text-slate-900 mt-1">{liveStats.totalStudies}</p>
          </div>
          <div className="rounded-2xl border border-slate-200 bg-white p-4 shadow-xs">
            <span className="text-[11px] font-bold uppercase text-slate-400">Clinician Verified</span>
            <p className="text-2xl font-black text-emerald-700 mt-1">{liveStats.completedStudies}</p>
          </div>
          <div className="rounded-2xl border border-slate-200 bg-white p-4 shadow-xs">
            <span className="text-[11px] font-bold uppercase text-slate-400">Awaiting Interpretation</span>
            <p className="text-2xl font-black text-amber-700 mt-1">
              {liveStats.pendingInterpretation + liveStats.awaitingVerification}
            </p>
          </div>
        </div>
      )}

      {/* ── Quality Metric Cards Grid ── */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
        {metrics.map((m) => (
          <div
            key={m.id}
            className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm space-y-3"
          >
            <div className="flex items-center justify-between">
              <span className="rounded-md bg-slate-100 px-2 py-0.5 text-[10px] font-bold uppercase tracking-wider text-slate-700">
                {m.category.replace("_", " ")}
              </span>
              <span className="inline-flex items-center gap-1 rounded-full bg-emerald-100 px-2.5 py-0.5 text-xs font-semibold text-emerald-800">
                <CheckCircle2 className="h-3.5 w-3.5" />
                {m.status}
              </span>
            </div>

            <div>
              <h3 className="text-base font-bold text-slate-900">{m.metricName}</h3>
              <p className="mt-1 text-xs text-slate-600 leading-relaxed">
                {m.description}
              </p>
            </div>

            <div className="grid grid-cols-2 gap-3 pt-3 border-t border-slate-100 text-xs">
              <div className="rounded-xl bg-slate-50 p-2.5">
                <span className="text-[10px] font-semibold text-slate-400 uppercase">Regulatory Benchmark</span>
                <p className="font-bold text-slate-800 mt-0.5">{m.benchmark}</p>
              </div>
              <div className="rounded-xl bg-emerald-50/60 p-2.5">
                <span className="text-[10px] font-semibold text-emerald-700 uppercase">Observed Facility Metric</span>
                <p className="font-bold text-emerald-900 mt-0.5">{m.currentObserved}</p>
              </div>
            </div>
          </div>
        ))}
      </div>

      {/* ── Regulatory Compliance Policy Notice ── */}
      <div className="rounded-2xl border border-slate-200 bg-slate-50/70 p-5">
        <div className="flex items-start gap-3">
          <ShieldCheck className="h-5 w-5 text-slate-700 mt-0.5 shrink-0" />
          <div className="space-y-1 text-xs text-slate-600">
            <h4 className="font-semibold text-slate-900">
              Quality Assurance & Radiation Safety Compliance Policy
            </h4>
            <p>
              Diagnostic radiology and imaging protocols conform to AERB and ICRP radiation safety regulations. All exposure factors and radiation output telemetry are verified by certified medical physicists. Quality assurance discrepancy audits are performed continuously to uphold diagnostic accuracy.
            </p>
          </div>
        </div>
      </div>
    </div>
  );
}
