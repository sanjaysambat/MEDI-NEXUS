"use client";

import { useEffect, useState, useCallback } from "react";
import {
  Bot,
  ShieldCheck,
  AlertTriangle,
  RefreshCw,
  CheckCircle2,
  Sliders,
  Scale,
  Brain,
  Info,
  Activity,
  RotateCcw,
} from "lucide-react";
import { adminService, type ClinicalAIAnalytics } from "@/services/admin.service";
import {
  predictiveAiService,
  type GovernanceOverviewResponse,
  type BedForecastResponse,
  type PharmacyForecastResponse,
} from "@/services/predictive-ai.service";

export default function AdminAIGovernancePage() {
  const [analytics, setAnalytics] = useState<ClinicalAIAnalytics | null>(null);
  const [governance, setGovernance] = useState<GovernanceOverviewResponse | null>(null);
  const [bedForecast, setBedForecast] = useState<BedForecastResponse | null>(null);
  const [pharmacyForecast, setPharmacyForecast] = useState<PharmacyForecastResponse | null>(null);
  const [actionBusy, setActionBusy] = useState<string | null>(null);
  const [statusMessage, setStatusMessage] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  const loadData = useCallback(async () => {
    setLoading(true);
    try {
      const [res, govRes] = await Promise.all([
        adminService.getClinicalAIAnalytics(),
        predictiveAiService.getGovernanceOverview().catch(() => null),
      ]);
      setAnalytics(res);
      if (govRes) setGovernance(govRes);
    } catch {
      // error handled
    } finally {
      setLoading(false);
    }
  }, []);

  const handleTrainDefault = async (
    modelName:
      | "deterioration_risk"
      | "readmission_risk"
      | "length_of_stay_days"
      | "clinical_risk_stratification"
  ) => {
    setActionBusy(modelName);
    setStatusMessage(null);
    try {
      const ver = `1.0.${Date.now().toString().slice(-4)}`;
      await predictiveAiService.trainModel({ model_name: modelName, model_version: ver, sample_size: 300 });
      setStatusMessage(`Trained and evaluated ${modelName} v${ver} on seeded synthetic cohort.`);
      await loadData();
    } catch {
      setStatusMessage(`Failed to train ${modelName}. Check admin/quality permissions.`);
    } finally {
      setActionBusy(null);
    }
  };

  const handleTransition = async (registryId: string, targetStatus: "STAGING" | "PRODUCTION" | "RETIRED") => {
    setActionBusy(registryId);
    setStatusMessage(null);
    try {
      await predictiveAiService.transitionModelStatus(registryId, {
        target_status: targetStatus,
        rationale: `Governance workflow review promotion to ${targetStatus}.`,
      });
      setStatusMessage(`Transitioned model lifecycle state to ${targetStatus}.`);
      await loadData();
    } catch {
      setStatusMessage("Lifecycle transition rejected by governance policy.");
    } finally {
      setActionBusy(null);
    }
  };

  const handleRunForecasts = async () => {
    setActionBusy("forecasts");
    try {
      const [beds, pharma] = await Promise.all([
        predictiveAiService.forecastBeds({ department: "ALL_WARDS", horizon_days: 7 }),
        predictiveAiService.forecastPharmacyDemand({ horizon_days: 14 }),
      ]);
      setBedForecast(beds);
      setPharmacyForecast(pharma);
    } catch {
      setStatusMessage("Unable to compute operational forecast preview.");
    } finally {
      setActionBusy(null);
    }
  };

  useEffect(() => {
    loadData();
  }, [loadData]);

  const activeRules = [
    {
      name: "Drug-Drug Contraindication Screening",
      scope: "Pharmacology & Prescriptions",
      logic: "Deterministic pairwise interaction checks against high-risk pharmacological pairs",
      status: "Active & Enforced",
      regulatoryStandard: "CDSCO & WHO Essential Medicines",
    },
    {
      name: "Allergy Cross-Reactivity Filter",
      scope: "Patient Allergy Profile",
      logic: "Screens prescribed therapeutic classes against patient-reported penicillin, sulfa, and NSAID allergies",
      status: "Active & Enforced",
      regulatoryStandard: "Clinical Pharmacogenomics Implementation (CPIC)",
    },
    {
      name: "Pediatric & Geriatric Dose Range Warning",
      scope: "Dosage Optimization",
      logic: "Flags dosage limits exceeding safe thresholds for pediatric (<12y) and geriatric (>65y) cohorts",
      status: "Active & Enforced",
      regulatoryStandard: "British National Formulary (BNF) Guidelines",
    },
    {
      name: "Critical Care Sepsis & Vital Sign Red Flags",
      scope: "Emergency Triage",
      logic: "Detects systemic inflammatory response (SIRS) indicators and vital instability red flags",
      status: "Active & Enforced",
      regulatoryStandard: "Surviving Sepsis Campaign (SSC) 2024",
    },
  ];

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <div className="inline-flex items-center gap-1.5 rounded-full bg-fuchsia-50 px-3 py-1 text-xs font-semibold text-fuchsia-800 border border-fuchsia-200">
            <Bot className="h-3.5 w-3.5 text-fuchsia-600" />
            Algorithm & Decision Safety
          </div>
          <h1 className="mt-2 text-2xl font-bold tracking-tight text-slate-900">
            Clinical AI & Algorithm Governance
          </h1>
          <p className="mt-1 text-sm text-slate-500">
            Deterministic clinical decision-support rules, pharmacological safety filters, and algorithmic guardrails.
          </p>
        </div>

        <button
          onClick={loadData}
          disabled={loading}
          className="inline-flex items-center gap-1.5 rounded-xl border border-slate-200 bg-white px-3 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-50 transition shadow-xs disabled:opacity-50"
        >
          <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} />
          Refresh Guardrails
        </button>
      </div>

      {/* Aggregate AI Alert Telemetry (Real API Data) */}
      <div className="grid grid-cols-2 gap-4 sm:grid-cols-5">
        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
          <p className="text-xs font-semibold uppercase tracking-wider text-slate-500">Total Safety Alerts</p>
          <p className="mt-2 text-2xl font-bold text-slate-900">
            {analytics?.total_alerts ?? 0}
          </p>
          <p className="mt-1 text-xs text-slate-500">Rule evaluations triggered</p>
        </div>

        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
          <p className="text-xs font-semibold uppercase tracking-wider text-slate-500">Active Unresolved</p>
          <p className="mt-2 text-2xl font-bold text-amber-700">
            {analytics?.active_alerts ?? 0}
          </p>
          <p className="mt-1 text-xs text-slate-500">Pending doctor review</p>
        </div>

        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
          <p className="text-xs font-semibold uppercase tracking-wider text-slate-500">Acknowledged</p>
          <p className="mt-2 text-2xl font-bold text-sky-700">
            {analytics?.acknowledged_alerts ?? 0}
          </p>
          <p className="mt-1 text-xs text-slate-500">Clinician acknowledged</p>
        </div>

        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
          <p className="text-xs font-semibold uppercase tracking-wider text-slate-500">Resolved</p>
          <p className="mt-2 text-2xl font-bold text-emerald-700">
            {analytics?.resolved_alerts ?? 0}
          </p>
          <p className="mt-1 text-xs text-slate-500">Therapy adjusted</p>
        </div>

        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
          <p className="text-xs font-semibold uppercase tracking-wider text-slate-500">High Priority</p>
          <p className="mt-2 text-2xl font-bold text-rose-700">
            {analytics?.high_priority_alerts ?? 0}
          </p>
          <p className="mt-1 text-xs text-slate-500">Critical contraindications</p>
        </div>
      </div>

      {/* Deterministic Rule Registry Table */}
      <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs space-y-4">
        <div>
          <h2 className="text-base font-bold text-slate-900">Enforced Clinical Decision-Support Rules</h2>
          <p className="text-xs text-slate-500">
            Deterministic, verifiable clinical logic running in the active API v2 inference boundary.
          </p>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead>
              <tr className="border-b border-slate-200 bg-slate-50/70 text-slate-600 font-semibold">
                <th className="py-3 px-4">Rule Title</th>
                <th className="py-3 px-4">Clinical Domain</th>
                <th className="py-3 px-4">Evaluation Logic</th>
                <th className="py-3 px-4">Regulatory Guideline</th>
                <th className="py-3 px-4">Enforcement</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {activeRules.map((rule) => (
                <tr key={rule.name} className="hover:bg-slate-50/60 transition">
                  <td className="py-3 px-4">
                    <p className="font-semibold text-slate-900">{rule.name}</p>
                  </td>
                  <td className="py-3 px-4">
                    <span className="inline-flex items-center rounded-md bg-fuchsia-50 px-2 py-0.5 text-[11px] font-semibold text-fuchsia-800 border border-fuchsia-200">
                      {rule.scope}
                    </span>
                  </td>
                  <td className="py-3 px-4 text-slate-600 max-w-sm">{rule.logic}</td>
                  <td className="py-3 px-4 text-slate-700 font-medium">{rule.regulatoryStandard}</td>
                  <td className="py-3 px-4">
                    <span className="inline-flex items-center gap-1 font-semibold text-emerald-700">
                      <CheckCircle2 className="h-3.5 w-3.5 text-emerald-600" />
                      {rule.status}
                    </span>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      {/* Predictive ML Registry, Evaluations & Operational Forecasts (Phase 22) */}
      <div className="rounded-2xl border border-violet-200 bg-white p-5 shadow-xs space-y-4">
        <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
          <div>
            <div className="inline-flex items-center gap-1.5 text-xs font-semibold text-violet-700">
              <Brain className="h-4 w-4" />
              Predictive ML Governance &amp; Operational Forecasting
            </div>
            <h2 className="mt-1 text-base font-bold text-slate-900">
              Evaluated Risk Models, Calibration &amp; Drift Registry
            </h2>
            <p className="text-xs text-slate-500">
              Clinical risk &amp; demand forecasting models trained on versioned synthetic cohorts with AUROC/Brier/ECE/MAE telemetry.
            </p>
          </div>
          <div className="flex flex-wrap gap-2">
            <button
              type="button"
              onClick={() => handleTrainDefault("deterioration_risk")}
              disabled={actionBusy !== null}
              className="inline-flex items-center gap-1.5 rounded-xl bg-violet-600 px-3 py-2 text-xs font-semibold text-white hover:bg-violet-700 transition disabled:opacity-50"
            >
              <Sliders className="h-3.5 w-3.5" />
              Train Deterioration Model
            </button>
            <button
              type="button"
              onClick={handleRunForecasts}
              disabled={actionBusy !== null}
              className="inline-flex items-center gap-1.5 rounded-xl border border-violet-200 bg-violet-50 px-3 py-2 text-xs font-semibold text-violet-800 hover:bg-violet-100 transition disabled:opacity-50"
            >
              <Activity className="h-3.5 w-3.5" />
              Preview Bed &amp; Pharmacy Forecasts
            </button>
          </div>
        </div>

        {statusMessage && (
          <div className="rounded-lg border border-violet-200 bg-violet-50 px-3 py-2 text-xs font-medium text-violet-900 flex items-center gap-2">
            <Info className="h-4 w-4 shrink-0 text-violet-600" />
            <span>{statusMessage}</span>
          </div>
        )}

        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead>
              <tr className="border-b border-slate-200 bg-slate-50/70 text-slate-600 font-semibold">
                <th className="py-2.5 px-3">Model / Version</th>
                <th className="py-2.5 px-3">Lifecycle</th>
                <th className="py-2.5 px-3">Evaluation Metrics</th>
                <th className="py-2.5 px-3">Intended Advisory Use</th>
                <th className="py-2.5 px-3">Governance Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {(governance?.models ?? []).length === 0 ? (
                <tr>
                  <td colSpan={5} className="py-6 text-center text-slate-500">
                    No predictive ML models trained in this environment yet. Use Train Deterioration Model to evaluate a reproducible baseline.
                  </td>
                </tr>
              ) : (
                (governance?.models ?? []).map((m) => (
                  <tr key={m.id} className="hover:bg-slate-50/60">
                    <td className="py-2.5 px-3 font-semibold text-slate-900">
                      {m.model_name} <span className="text-violet-700">v{m.model_version}</span>
                    </td>
                    <td className="py-2.5 px-3">
                      <span className="inline-flex rounded-md bg-violet-50 px-2 py-0.5 text-[11px] font-semibold text-violet-800 border border-violet-200">
                        {m.status}
                      </span>
                    </td>
                    <td className="py-2.5 px-3 text-slate-600">
                      {m.evaluation ? (
                        m.evaluation.task_type === "REGRESSION" ? (
                          <span>MAE {m.evaluation.mae?.toFixed(2)}d / RMSE {m.evaluation.rmse?.toFixed(2)}d</span>
                        ) : (
                          <span>
                            AUROC {m.evaluation.auroc?.toFixed(3)} · Brier {m.evaluation.brier_score?.toFixed(3)} · ECE {m.evaluation.ece_score?.toFixed(3)}
                          </span>
                        )
                      ) : (
                        "Unverified"
                      )}
                    </td>
                    <td className="py-2.5 px-3 text-slate-600 max-w-xs">{m.intended_use}</td>
                    <td className="py-2.5 px-3">
                      <div className="flex flex-wrap gap-1.5">
                        {m.status === "PROTOTYPE" && (
                          <button
                            type="button"
                            onClick={() => handleTransition(m.id, "STAGING")}
                            disabled={actionBusy !== null}
                            className="rounded-lg border border-sky-200 bg-sky-50 px-2 py-1 text-[11px] font-semibold text-sky-800 hover:bg-sky-100"
                          >
                            Approve Staging
                          </button>
                        )}
                        {m.status === "STAGING" && (
                          <button
                            type="button"
                            onClick={() => handleTransition(m.id, "PRODUCTION")}
                            disabled={actionBusy !== null}
                            className="rounded-lg border border-emerald-200 bg-emerald-50 px-2 py-1 text-[11px] font-semibold text-emerald-800 hover:bg-emerald-100"
                          >
                            Promote Prod
                          </button>
                        )}
                        {m.status !== "RETIRED" && (
                          <button
                            type="button"
                            onClick={() => handleTransition(m.id, "RETIRED")}
                            disabled={actionBusy !== null}
                            className="inline-flex items-center gap-1 rounded-lg border border-slate-200 bg-white px-2 py-1 text-[11px] font-semibold text-slate-700 hover:bg-slate-50"
                          >
                            <RotateCcw className="h-3 w-3" />
                            Retire
                          </button>
                        )}
                      </div>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>

        {(bedForecast || pharmacyForecast) && (
          <div className="grid grid-cols-1 gap-4 pt-2 md:grid-cols-2">
            {bedForecast && (
              <div className="rounded-xl border border-violet-100 bg-violet-50/40 p-4 text-xs">
                <p className="font-bold text-slate-900">
                  Bed Occupancy Forecast ({bedForecast.department} · {bedForecast.horizon_days}d · ADVISORY)
                </p>
                <p className="mt-1 text-slate-600">
                  MAE {bedForecast.evaluation_metrics.mae} · RMSE {bedForecast.evaluation_metrics.rmse} · Status: {bedForecast.capacity_status}
                </p>
                <p className="mt-1 text-[11px] text-slate-500">{bedForecast.disclaimer}</p>
              </div>
            )}
            {pharmacyForecast && (
              <div className="rounded-xl border border-violet-100 bg-violet-50/40 p-4 text-xs">
                <p className="font-bold text-slate-900">
                  Pharmacy Demand Forecast ({pharmacyForecast.target_medicine} · ADVISORY)
                </p>
                <p className="mt-1 text-slate-600">
                  Cover: {pharmacyForecast.days_of_stock_cover}d · Status: {pharmacyForecast.stock_status} · Auto-PO: {String(pharmacyForecast.auto_order_created)}
                </p>
                <p className="mt-1 text-[11px] text-slate-500">{pharmacyForecast.disclaimer}</p>
              </div>
            )}
          </div>
        )}
      </div>

      {/* Mandatory Regulatory Disclaimer */}
      <div className="rounded-xl border border-slate-200 bg-slate-50 p-4 text-xs text-slate-600 flex items-start gap-2">
        <Scale className="h-4 w-4 text-fuchsia-600 shrink-0 mt-0.5" />
        <div>
          <p className="font-semibold text-slate-800">Mandatory Algorithmic Transparency Notice:</p>
          <p className="mt-0.5 leading-relaxed text-slate-500">
            {analytics?.disclaimer || "Clinical AI metrics are descriptive decision support indicators only — not diagnoses. MediNexus AI strictly disclaims automated medical diagnoses. All decision suggestions require clinical review and sign-off by a licensed medical practitioner."}
          </p>
        </div>
      </div>
    </div>
  );
}
