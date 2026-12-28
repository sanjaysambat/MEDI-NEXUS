"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Activity, AlertTriangle, RefreshCw, ShieldCheck, Sparkles } from "lucide-react";
import { useState } from "react";
import { digitalTwinService } from "@/services/digital-twin.service";

const statusLabel: Record<string, string> = {
  HEALTHY: "No elevated signals recorded",
  MONITORING: "Monitoring recorded activity",
  AT_RISK: "Elevated statistical signal",
  INSUFFICIENT_DATA: "Not enough information yet",
};

export default function PatientDigitalTwinPage() {
  const queryClient = useQueryClient();
  const [scenarioName, setScenarioName] = useState<"FOLLOW_UP" | "ESCALATION">("FOLLOW_UP");
  const twin = useQuery({
    queryKey: ["digital-twin", "patient-me"],
    queryFn: digitalTwinService.summary,
  });
  const scenario = useMutation({
    mutationFn: digitalTwinService.simulate,
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["digital-twin", "patient-me"] }),
  });
  const evidence = Object.entries(twin.data?.evidenceSources ?? {});

  return (
    <div className="mx-auto max-w-6xl space-y-6">
      <header className="flex flex-col gap-4 border-b border-slate-200 pb-6 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <p className="flex items-center gap-2 text-sm font-semibold text-medical-600">
            <Activity className="h-4 w-4" aria-hidden="true" /> Personal health model
          </p>
          <h1 className="mt-2 text-3xl font-bold text-navy-900">Digital Twin</h1>
          <p className="mt-2 max-w-2xl text-sm leading-6 text-slate-600">
            A read-only view of evidence already recorded in your MediNexus account. It does not simulate your body or replace clinical care.
          </p>
        </div>
        <button
          type="button"
          className="btn-ghost inline-flex items-center justify-center gap-2"
          onClick={() => void twin.refetch()}
          disabled={twin.isFetching}
        >
          <RefreshCw className={`h-4 w-4 ${twin.isFetching ? "animate-spin" : ""}`} aria-hidden="true" />
          Refresh
        </button>
      </header>

      {/* Telemetry Boundary Notice: Real Data vs Future Device Data */}
      <div className="grid gap-4 sm:grid-cols-2">
        <div className="rounded-xl border border-teal-200 bg-teal-50/70 p-4 text-xs text-teal-900">
          <span className="font-bold flex items-center gap-1.5 text-teal-800 mb-1">
            <ShieldCheck className="h-4 w-4 text-teal-600" /> Real Clinical Data Active
          </span>
          All model metrics, evidence counts, and trajectory signals shown below derive strictly from clinician-authored records, lab reports, and doctor encounters.
        </div>
        <div className="rounded-xl border border-slate-200 bg-slate-50/80 p-4 text-xs text-slate-600">
          <span className="font-bold flex items-center gap-1.5 text-slate-700 mb-1">
            <Activity className="h-4 w-4 text-slate-500" /> Wearable Telemetry Streams: Unavailable
          </span>
          Real-time physiological wearable hardware (continuous ECG, continuous SpO2, continuous glucose monitoring) is not connected. Telemetry is not fabricated.
        </div>
      </div>

      {twin.isLoading && (
        <div className="space-y-4" aria-label="Loading Digital Twin data" aria-busy="true">
          <div className="h-36 animate-pulse rounded-2xl bg-slate-100" />
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            {Array.from({ length: 4 }, (_, index) => <div key={index} className="h-24 animate-pulse rounded-xl bg-slate-100" />)}
          </div>
        </div>
      )}

      {twin.isError && (
        <section className="rounded-xl border border-rose-200 bg-rose-50 p-5" role="alert">
          <h2 className="font-semibold text-rose-900">We couldn’t load your Digital Twin.</h2>
          <p className="mt-1 text-sm text-rose-800">Your information has not been changed. Try again shortly.</p>
          <button type="button" className="btn-ghost mt-3" onClick={() => void twin.refetch()}>Try again</button>
        </section>
      )}

      {twin.data && (
        <>
          <section className="grid gap-5 lg:grid-cols-[1.2fr_0.8fr]">
            <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-card sm:p-6">
              <div className="flex flex-wrap items-start justify-between gap-4">
                <div>
                  <p className="text-xs font-semibold uppercase text-slate-500">Current evidence status</p>
                  <h2 className="mt-2 text-2xl font-bold text-navy-900">
                    {statusLabel[twin.data.status] ?? "Status unavailable"}
                  </h2>
                </div>
                <span className="rounded-full bg-brand-50 px-3 py-1 text-xs font-bold text-brand-700">
                  {twin.data.status.replaceAll("_", " ")}
                </span>
              </div>
              {twin.data.status === "INSUFFICIENT_DATA" ? (
                <p className="mt-4 rounded-lg bg-slate-50 p-4 text-sm text-slate-700">
                  There is not enough recorded information to produce a useful statistical view. No risk estimate or prediction is being shown.
                </p>
              ) : (
                <div className="mt-5 grid gap-3 sm:grid-cols-2">
                  <div className="rounded-lg bg-slate-50 p-4">
                    <p className="text-xs font-semibold uppercase text-slate-500">Care trajectory</p>
                    <p className="mt-2 font-semibold text-navy-900">{twin.data.worldModel.careTrajectory.replaceAll("_", " ")}</p>
                  </div>
                  <div className="rounded-lg bg-slate-50 p-4">
                    <p className="text-xs font-semibold uppercase text-slate-500">Data confidence</p>
                    <p className="mt-2 font-semibold text-navy-900">{twin.data.worldModel.confidence}</p>
                  </div>
                </div>
              )}
              <p className="mt-4 flex items-start gap-2 text-xs leading-5 text-slate-600">
                <ShieldCheck className="mt-0.5 h-4 w-4 shrink-0 text-teal-brand" aria-hidden="true" />
                {twin.data.disclaimer}
              </p>
            </div>

            <div className="rounded-xl bg-navy-900 p-5 text-white sm:p-6">
              <div className="flex items-center gap-2 text-cyan-electric">
                <Sparkles className="h-4 w-4" aria-hidden="true" />
                <p className="text-xs font-semibold uppercase">Evidence on file</p>
              </div>
              <dl className="mt-4 grid grid-cols-2 gap-3">
                {evidence.map(([name, count]) => (
                  <div key={name} className="rounded-lg bg-white/5 p-3">
                    <dt className="text-xs capitalize text-slate-300">{name.replace(/[A-Z]/g, (letter) => ` ${letter.toLowerCase()}`)}</dt>
                    <dd className="mt-1 text-2xl font-bold">{count}</dd>
                  </div>
                ))}
                {evidence.length === 0 && <p className="col-span-2 text-sm text-slate-300">No evidence source counts are available.</p>}
              </dl>
            </div>
          </section>

          <section className="grid gap-5 lg:grid-cols-2">
            <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-card sm:p-6">
              <h2 className="text-lg font-bold text-navy-900">Statistical signals</h2>
              <p className="mt-1 text-sm text-slate-600">Only previously recorded analytics are shown here.</p>
              {twin.data.riskSummary.length ? (
                <ul className="mt-4 divide-y divide-slate-100">
                  {twin.data.riskSummary.map((risk, index) => (
                    <li key={`${risk.model_name}-${index}`} className="flex flex-wrap items-center justify-between gap-3 py-3">
                      <div>
                        <p className="font-semibold text-navy-900">{risk.model_name}</p>
                        <p className="mt-1 text-xs text-slate-500">{risk.model_status} · {new Date(risk.prediction_timestamp).toLocaleDateString()}</p>
                      </div>
                      <span className="rounded-full bg-amber-50 px-3 py-1 text-xs font-bold text-amber-800">{risk.risk_category.replaceAll("_", " ")}</span>
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="mt-4 rounded-lg bg-slate-50 p-4 text-sm text-slate-700">No stored statistical risk signals are available.</p>
              )}
              <p className="mt-4 text-xs leading-5 text-slate-500">Signals are decision support only, may be prototype outputs, and are not diagnoses or confirmed predictions.</p>
            </div>

            <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-card sm:p-6">
              <div className="flex items-start gap-3">
                <AlertTriangle className="mt-0.5 h-5 w-5 shrink-0 text-amber-600" aria-hidden="true" />
                <div>
                  <h2 className="text-lg font-bold text-navy-900">Care scenario sandbox</h2>
                  <p className="mt-1 text-sm leading-6 text-slate-600">This runs a read-only workflow scenario. It is not a health outcome prediction and does not alter records.</p>
                </div>
              </div>
              <div className="mt-4 flex flex-col gap-3 sm:flex-row">
                <label htmlFor="twin-scenario" className="sr-only">Scenario type</label>
                <select id="twin-scenario" value={scenarioName} onChange={(event) => setScenarioName(event.target.value as "FOLLOW_UP" | "ESCALATION")} className="input-field min-w-0 flex-1">
                  <option value="FOLLOW_UP">Routine follow-up</option>
                  <option value="ESCALATION">Clinician review escalation</option>
                </select>
                <button
                  type="button"
                  className="btn-primary"
                  disabled={scenario.isPending}
                  onClick={() => scenario.mutate(scenarioName)}
                >
                  {scenario.isPending ? "Running…" : "Run scenario"}
                </button>
              </div>
              {scenario.isError && <p className="mt-3 text-sm text-rose-700" role="alert">The scenario could not be completed. Please try again.</p>}
              {scenario.data?.scenarios.map((item, index) => (
                <div key={`${item.name}-${index}`} className="mt-4 rounded-lg border border-teal-200 bg-teal-50 p-4">
                  <p className="font-semibold text-navy-900">{item.name.replaceAll("_", " ")}</p>
                  <p className="mt-2 text-sm leading-6 text-slate-700">{item.description}</p>
                  <p className="mt-3 text-xs font-semibold uppercase text-teal-800">Simulation only · Clinical review required</p>
                </div>
              ))}
            </div>
          </section>

          <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-card sm:p-6">
            <h2 className="text-lg font-bold text-navy-900">Data handling and review</h2>
            <ul className="mt-4 grid gap-3 text-sm text-slate-700 sm:grid-cols-2">
              <li className="rounded-lg bg-slate-50 p-4"><strong>Read-only:</strong> no scenario writes to medical records.</li>
              <li className="rounded-lg bg-slate-50 p-4"><strong>Source-aware:</strong> the counts reflect data returned by existing health services.</li>
              <li className="rounded-lg bg-slate-50 p-4"><strong>Human review:</strong> statistical signals need clinician interpretation.</li>
              <li className="rounded-lg bg-slate-50 p-4"><strong>Safety gate:</strong> {twin.data.worldModel.safetyGate.replaceAll("_", " ")}.</li>
            </ul>
          </section>
        </>
      )}
    </div>
  );
}