"use client";

import { useEffect, useState } from "react";
import {
  Activity,
  CheckCircle2,
  AlertTriangle,
  Info,
  Clock,
  ShieldCheck,
  Building2,
  Plus,
  Trash2,
  X,
} from "lucide-react";
import {
  qualityService,
  type QualityIndicator,
} from "@/services/quality.service";

export default function QualityIndicatorsPage() {
  const [indicators, setIndicators] = useState<QualityIndicator[]>([]);
  const [persistedIndicators, setPersistedIndicators] = useState<
    Array<{
      id: string;
      name: string;
      category: string;
      currentValue?: string | null;
      benchmarkTarget: string;
      status: string;
      isMeasured: boolean;
      notes?: string | null;
    }>
  >([]);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [showCreateForm, setShowCreateForm] = useState(false);
  const [saving, setSaving] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);
  const [indForm, setIndForm] = useState({
    name: "",
    category: "PATIENT_SAFETY",
    currentValue: "",
    benchmarkTarget: ">= 95%",
    status: "MONITORED" as "MONITORED" | "MEETING_TARGET" | "REQUIRES_REVIEW",
    isMeasured: true,
    notes: "",
  });

  const loadPersistedIndicators = async () => {
    setLoadError(null);
    try {
      const res = await qualityService.listPersistedIndicators({ page: 1, limit: 50 });
      setPersistedIndicators(Array.isArray(res?.items) ? res.items : []);
    } catch (err: any) {
      setLoadError(err?.message || "Unable to fetch persisted quality indicators.");
    }
  };

  useEffect(() => {
    setIndicators(qualityService.getQualityIndicators());
    void loadPersistedIndicators();
  }, []);

  const handleCreateIndicator = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    setFormError(null);
    try {
      await qualityService.createPersistedIndicator({
        name: indForm.name.trim(),
        category: indForm.category.trim(),
        currentValue: indForm.currentValue.trim() || undefined,
        benchmarkTarget: indForm.benchmarkTarget.trim(),
        status: indForm.status,
        isMeasured: indForm.isMeasured,
        notes: indForm.notes.trim() || undefined,
      });
      setShowCreateForm(false);
      setIndForm({
        name: "",
        category: "PATIENT_SAFETY",
        currentValue: "",
        benchmarkTarget: ">= 95%",
        status: "MONITORED",
        isMeasured: true,
        notes: "",
      });
      await loadPersistedIndicators();
    } catch (err: any) {
      setFormError(err?.message || "Failed to persist quality indicator.");
    } finally {
      setSaving(false);
    }
  };

  const handleDeleteIndicator = async (id: string, name: string) => {
    if (!window.confirm(`Delete persisted quality indicator "${name}"?`)) return;
    try {
      await qualityService.deletePersistedIndicator(id);
      await loadPersistedIndicators();
    } catch (err: any) {
      setLoadError(err?.message || "Failed to delete indicator.");
    }
  };

  const handleToggleIndicatorStatus = async (id: string, currentStatus: string) => {
    const nextStatus = currentStatus === "MEETING_TARGET" ? "MONITORED" : "MEETING_TARGET";
    try {
      await qualityService.updatePersistedIndicator(id, { status: nextStatus });
      await loadPersistedIndicators();
    } catch (err: any) {
      setLoadError(err?.message || "Failed to update indicator status.");
    }
  };

  const realKpis = indicators.filter((i) => i.isRealSystemKpi);
  const accreditationIndicators = indicators.filter((i) => !i.isRealSystemKpi);

  return (
    <div className="space-y-6">
      {/* ── Page Header ── */}
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4 border-b border-slate-800 pb-4">
        <div>
          <div className="flex items-center gap-2">
            <Activity className="h-6 w-6 text-sky-400" />
            <h1 className="text-xl sm:text-2xl font-black text-white tracking-tight">
              Clinical Quality Indicators & Performance Metrics
            </h1>
          </div>
          <p className="text-sm text-slate-400 mt-1">
            Standardized institutional quality measures with strict separation between operational system telemetry and accreditation indicators.
          </p>
        </div>

        <button
          type="button"
          onClick={() => {
            setFormError(null);
            setShowCreateForm((v) => !v);
          }}
          className="inline-flex items-center gap-1.5 rounded-xl bg-sky-600 hover:bg-sky-500 text-white font-bold text-xs px-4 py-2.5 min-h-[40px]"
        >
          {showCreateForm ? <X className="h-4 w-4" /> : <Plus className="h-4 w-4" />}
          <span>{showCreateForm ? "Close Form" : "New Quality Indicator"}</span>
        </button>
      </div>

      {showCreateForm && (
        <form onSubmit={handleCreateIndicator} className="bg-slate-800/80 rounded-2xl p-5 border border-slate-700/60 space-y-3 text-xs">
          {formError && (
            <div role="alert" className="rounded-lg border border-rose-700 bg-rose-950/60 p-2.5 text-rose-200">
              {formError}
            </div>
          )}
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
            <input
              aria-label="Indicator name"
              required
              minLength={2}
              value={indForm.name}
              onChange={(e) => setIndForm({ ...indForm, name: e.target.value })}
              placeholder="Indicator Name *"
              className="rounded-xl bg-slate-900 border border-slate-700 px-3 py-2 text-white"
            />
            <input
              aria-label="Category"
              required
              value={indForm.category}
              onChange={(e) => setIndForm({ ...indForm, category: e.target.value })}
              placeholder="Category *"
              className="rounded-xl bg-slate-900 border border-slate-700 px-3 py-2 text-white"
            />
            <input
              aria-label="Current measured value"
              value={indForm.currentValue}
              onChange={(e) => setIndForm({ ...indForm, currentValue: e.target.value })}
              placeholder="Observed Value (e.g. 98.4%)"
              className="rounded-xl bg-slate-900 border border-slate-700 px-3 py-2 text-white"
            />
            <input
              aria-label="Benchmark target"
              required
              value={indForm.benchmarkTarget}
              onChange={(e) => setIndForm({ ...indForm, benchmarkTarget: e.target.value })}
              placeholder="Benchmark Target *"
              className="rounded-xl bg-slate-900 border border-slate-700 px-3 py-2 text-white"
            />
          </div>
          <button
            type="submit"
            disabled={saving}
            className="rounded-xl bg-sky-600 hover:bg-sky-500 text-white font-bold px-4 py-2 disabled:opacity-50"
          >
            {saving ? "Persisting..." : "Persist Quality Indicator"}
          </button>
        </form>
      )}

      {/* ── Policy Disclosure Banner ── */}
      <div className="p-3.5 rounded-xl bg-slate-950 border border-slate-800 flex items-center gap-3 text-xs text-slate-400">
        <Info className="h-5 w-5 shrink-0 text-sky-400" />
        <span>
          Persisted indicators load from PostgreSQL (`/api/v1/quality/indicators`); unmeasured accreditation readiness baselines are clearly labeled as unavailable.
        </span>
      </div>

      {loadError && (
        <div role="alert" className="rounded-xl border border-rose-800 bg-rose-950/60 p-3 text-xs text-rose-200">
          {loadError}
        </div>
      )}

      {persistedIndicators.length > 0 && (
        <div className="space-y-3">
          <h2 className="text-base font-bold text-white">
            Persisted Facility Quality Indicators ({persistedIndicators.length})
          </h2>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            {persistedIndicators.map((ind) => (
              <div
                key={ind.id}
                className="bg-slate-800/80 border border-slate-700/60 rounded-2xl p-5 space-y-2"
              >
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <span className="text-[10px] font-mono text-sky-400 bg-sky-950/60 border border-sky-800/60 px-2 py-0.5 rounded">
                      {ind.category}
                    </span>
                    <h3 className="font-bold text-white text-sm mt-1">{ind.name}</h3>
                  </div>
                  <span className="text-xs font-mono font-bold bg-slate-900 text-slate-200 border border-slate-700 px-2.5 py-1 rounded-lg">
                    Target: {ind.benchmarkTarget}
                  </span>
                </div>
                <div className="flex items-center justify-between pt-1">
                  <span className="text-xl font-black text-emerald-400">
                    {ind.currentValue || "Not yet measured"}
                  </span>
                  <span className="text-[10px] font-bold bg-slate-900 text-slate-300 border border-slate-700 px-2 py-0.5 rounded">
                    {ind.status}
                  </span>
                </div>
                {ind.notes && <p className="text-[11px] text-slate-400">{ind.notes}</p>}
                <div className="pt-2 border-t border-slate-700/40 flex items-center justify-end gap-2">
                  <button
                    type="button"
                    onClick={() => void handleToggleIndicatorStatus(ind.id, ind.status)}
                    className="rounded-lg border border-sky-800/70 bg-sky-950/60 px-2.5 py-1 text-[11px] font-semibold text-sky-300 hover:bg-sky-900/60"
                  >
                    {ind.status === "MEETING_TARGET" ? "Set Monitored" : "Mark Meeting Target"}
                  </button>
                  <button
                    type="button"
                    onClick={() => void handleDeleteIndicator(ind.id, ind.name)}
                    className="inline-flex items-center gap-1 rounded-lg border border-rose-800/70 bg-rose-950/60 px-2.5 py-1 text-[11px] font-semibold text-rose-300 hover:bg-rose-900/60"
                  >
                    <Trash2 className="h-3 w-3" /> Delete
                  </button>
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* ── Section 1: Real System KPIs ── */}
      <div className="space-y-3">
        <div className="flex items-center gap-2">
          <ShieldCheck className="h-5 w-5 text-emerald-400" />
          <h2 className="text-base font-bold text-white">
            Operational System KPIs (Verified Platform Telemetry)
          </h2>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          {realKpis.map((kpi) => (
            <div
              key={kpi.id}
              className="bg-slate-800/70 border border-slate-700/60 rounded-2xl p-5 hover:border-slate-600 transition-all space-y-3"
            >
              <div className="flex items-start justify-between gap-2">
                <div>
                  <span className="text-[10px] font-mono text-emerald-400 bg-emerald-950/60 border border-emerald-800/60 px-2 py-0.5 rounded">
                    {kpi.category}
                  </span>
                  <h3 className="font-bold text-white text-sm mt-1">{kpi.name}</h3>
                </div>
                <span className="text-xs font-mono font-bold bg-slate-900 text-slate-200 border border-slate-700 px-2.5 py-1 rounded-lg">
                  Target: {kpi.benchmarkTarget}
                </span>
              </div>

              <div className="flex items-center justify-between pt-1">
                <span className="text-2xl font-black text-emerald-400">{kpi.currentValue}</span>
                <span className="text-[10px] font-bold bg-emerald-950 text-emerald-300 border border-emerald-800 px-2 py-0.5 rounded">
                  {kpi.status}
                </span>
              </div>

              <p className="text-[11px] text-slate-400 border-t border-slate-700/40 pt-2">
                {kpi.disclaimer}
              </p>
            </div>
          ))}
        </div>
      </div>

      {/* ── Section 2: Accreditation Readiness Indicators ── */}
      <div className="space-y-3 pt-4">
        <div className="flex items-center gap-2">
          <Clock className="h-5 w-5 text-amber-400" />
          <h2 className="text-base font-bold text-white">
            Accreditation Readiness Indicators (NABH / JCI)
          </h2>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
          {accreditationIndicators.map((ind) => (
            <div
              key={ind.id}
              className="bg-slate-800/50 border border-slate-700/50 rounded-2xl p-5 space-y-3"
            >
              <div className="flex items-start justify-between gap-2">
                <div>
                  <span className="text-[10px] font-mono text-amber-400 bg-amber-950/60 border border-amber-800/60 px-2 py-0.5 rounded">
                    {ind.category}
                  </span>
                  <h3 className="font-bold text-white text-sm mt-1">{ind.name}</h3>
                </div>
              </div>

              <div className="flex items-center justify-between pt-1">
                <span className="text-lg font-bold text-amber-400/90">{ind.currentValue}</span>
                <span className="text-[10px] font-bold bg-slate-900 text-slate-400 border border-slate-800 px-2 py-0.5 rounded">
                  Benchmark: {ind.benchmarkTarget}
                </span>
              </div>

              <p className="text-[11px] text-slate-500 border-t border-slate-700/40 pt-2">
                {ind.disclaimer}
              </p>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
