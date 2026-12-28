"use client";

import { useCallback, useEffect, useState } from "react";
import { AlertTriangle, BellRing, Plus, RefreshCw, ShieldAlert } from "lucide-react";
import {
  criticalValueService,
  type CriticalThreshold,
  type LabCriticalAlert,
} from "@/services/critical-value.service";
import {
  PageHeader,
  SectionCard,
  StatusPill,
  WorkspaceErrorBoundary,
} from "@/components/ui/enterprise";

export default function LaboratoryCriticalValuesPage() {
  const [thresholds, setThresholds] = useState<CriticalThreshold[]>([]);
  const [alerts, setAlerts] = useState<LabCriticalAlert[]>([]);
  const [loading, setLoading] = useState(true);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [successMsg, setSuccessMsg] = useState<string | null>(null);

  // Threshold form
  const [paramName, setParamName] = useState("");
  const [unit, setUnit] = useState("");
  const [testCode, setTestCode] = useState("");
  const [critLow, setCritLow] = useState("");
  const [critHigh, setCritHigh] = useState("");
  const [refStd, setRefStd] = useState("");
  const [slaMins, setSlaMins] = useState("15");

  const loadData = useCallback(async () => {
    setLoading(true);
    setErrorMsg(null);
    try {
      const [threshList, alertList] = await Promise.all([
        criticalValueService.listThresholds(),
        criticalValueService.listAlerts(),
      ]);
      setThresholds(threshList);
      setAlerts(alertList);
    } catch (err: any) {
      setErrorMsg(err?.message || "Failed to load critical-value thresholds and escalations.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  const handleCreateThreshold = async (e: React.FormEvent) => {
    e.preventDefault();
    setErrorMsg(null);
    setSuccessMsg(null);
    try {
      await criticalValueService.createThreshold({
        parameterName: paramName.trim(),
        unit: unit.trim(),
        testCode: testCode.trim() || undefined,
        criticalLow: critLow ? Number(critLow) : null,
        criticalHigh: critHigh ? Number(critHigh) : null,
        referenceStandard: refStd.trim(),
        escalationSlaMinutes: Number(slaMins || 15),
      });
      setParamName("");
      setUnit("");
      setTestCode("");
      setCritLow("");
      setCritHigh("");
      setRefStd("");
      setSuccessMsg("Validated critical-value threshold registered cleanly.");
      await loadData();
    } catch (err: any) {
      setErrorMsg(err?.message || "Failed to validate or store critical-value threshold.");
    }
  };

  const handleRetryNotification = async (alertId: string) => {
    setErrorMsg(null);
    setSuccessMsg(null);
    try {
      const updated = await criticalValueService.retryNotification(alertId);
      setSuccessMsg(
        `Notification retry attempt #${updated.notificationAttempts ?? updated.notification_attempts} completed (${updated.notificationDeliveryStatus || updated.notification_delivery_status}).`,
      );
      await loadData();
    } catch (err: any) {
      setErrorMsg(err?.message || "Failed to retry clinician notification.");
    }
  };

  const handleEscalate = async (alertId: string) => {
    setErrorMsg(null);
    setSuccessMsg(null);
    try {
      await criticalValueService.escalateAlert(
        alertId,
        "Laboratory staff escalated unacknowledged panic value within critical SLA window.",
      );
      setSuccessMsg("Critical alert escalated to hospital clinical leadership.");
      await loadData();
    } catch (err: any) {
      setErrorMsg(err?.message || "Failed to escalate critical alert.");
    }
  };

  return (
    <WorkspaceErrorBoundary fallbackTitle="Laboratory Critical Value Escalation failed to load">
      <div className="space-y-6">
        <PageHeader
          eyebrow="Patient Safety & Panic Value Escalation"
          title="Critical-Value Thresholds & Clinician Escalation"
          subtitle="Configure clinically validated panic thresholds, monitor automatic observation triggers, retry failed clinician notifications, and track acknowledgements."
          breadcrumbs={[
            { label: "Laboratory Portal", href: "/laboratory/dashboard" },
            { label: "Critical Values" },
          ]}
          actions={
            <button type="button" onClick={() => void loadData()} className="btn-secondary gap-1.5 text-xs">
              <RefreshCw className="h-3.5 w-3.5" />
              Refresh Queue
            </button>
          }
        />

        {errorMsg && (
          <div role="alert" className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-xs font-semibold text-rose-800">
            {errorMsg}
          </div>
        )}
        {successMsg && (
          <div className="rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-xs font-semibold text-emerald-800">
            {successMsg}
          </div>
        )}

        <SectionCard title="Configure Validated Critical-Value Threshold">
          <form onSubmit={handleCreateThreshold} className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Parameter Name *</label>
              <input
                type="text"
                required
                value={paramName}
                onChange={(e) => setParamName(e.target.value)}
                placeholder="e.g. Serum Potassium"
                className="w-full rounded-xl border border-slate-200 px-3 py-2 text-xs"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Measurement Unit *</label>
              <input
                type="text"
                required
                value={unit}
                onChange={(e) => setUnit(e.target.value)}
                placeholder="e.g. mmol/L"
                className="w-full rounded-xl border border-slate-200 px-3 py-2 text-xs"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Critical Low (&lt;=)</label>
              <input
                type="number"
                step="0.01"
                value={critLow}
                onChange={(e) => setCritLow(e.target.value)}
                placeholder="Optional lower panic bound"
                className="w-full rounded-xl border border-slate-200 px-3 py-2 text-xs"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Critical High (&gt;=)</label>
              <input
                type="number"
                step="0.01"
                value={critHigh}
                onChange={(e) => setCritHigh(e.target.value)}
                placeholder="Optional upper panic bound"
                className="w-full rounded-xl border border-slate-200 px-3 py-2 text-xs"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Test / LOINC Code</label>
              <input
                type="text"
                value={testCode}
                onChange={(e) => setTestCode(e.target.value)}
                placeholder="Optional test code"
                className="w-full rounded-xl border border-slate-200 px-3 py-2 text-xs"
              />
            </div>
            <div className="sm:col-span-2">
              <label className="block text-xs font-semibold text-slate-700 mb-1">Clinical Reference Standard *</label>
              <input
                type="text"
                required
                minLength={4}
                value={refStd}
                onChange={(e) => setRefStd(e.target.value)}
                placeholder="e.g. NABL / CAP Pathology SOP Critical Value Policy v2"
                className="w-full rounded-xl border border-slate-200 px-3 py-2 text-xs"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Escalation SLA (mins)</label>
              <input
                type="number"
                min={1}
                max={240}
                value={slaMins}
                onChange={(e) => setSlaMins(e.target.value)}
                className="w-full rounded-xl border border-slate-200 px-3 py-2 text-xs"
              />
            </div>
            <div className="sm:col-span-2 lg:col-span-4 flex justify-end">
              <button type="submit" className="btn-primary gap-1.5 text-xs">
                <Plus className="h-3.5 w-3.5" />
                Save Threshold Rule
              </button>
            </div>
          </form>
        </SectionCard>

        <SectionCard title={`Active Critical-Value Escalation Queue (${alerts.length})`}>
          {loading ? (
            <p className="text-xs text-slate-500">Loading critical-value escalations...</p>
          ) : alerts.length === 0 ? (
            <p className="text-xs text-slate-500">No critical-value alerts recorded.</p>
          ) : (
            <div className="space-y-3 text-xs">
              {alerts.map((al) => {
                const isFinal = al.status === "RESOLVED";
                const isAck = al.status === "ACKNOWLEDGED";
                return (
                  <div
                    key={al.id}
                    className="flex flex-col gap-3 rounded-xl border border-rose-200 bg-rose-50/40 p-4 sm:flex-row sm:items-center sm:justify-between"
                  >
                    <div className="space-y-1">
                      <div className="flex flex-wrap items-center gap-2">
                        <AlertTriangle className="h-4 w-4 text-rose-600" />
                        <span className="font-bold text-slate-900">
                          {al.parameterName || al.parameter_name}: {al.observedValue || al.observed_value} {al.unit || ""}
                        </span>
                        <StatusPill status={al.status} />
                        <span className="rounded bg-white px-2 py-0.5 text-[11px] font-semibold text-slate-700 border border-slate-200">
                          Delivery: {al.notificationDeliveryStatus || al.notification_delivery_status} (Attempts:{" "}
                          {al.notificationAttempts ?? al.notification_attempts ?? 0})
                        </span>
                      </div>
                      <p className="text-slate-600">
                        Direction: {al.triggerDirection || al.trigger_direction} • Escalation Level{" "}
                        {al.escalationLevel ?? al.escalation_level ?? 1} • Detected{" "}
                        {new Date(al.detectedAt || al.detected_at || "").toLocaleString()}
                      </p>
                      {(al.resolutionEvidence || (al as any).resolution_evidence) && (
                        <p className="text-emerald-800">
                          Resolution Evidence: {al.resolutionEvidence || (al as any).resolution_evidence}
                        </p>
                      )}
                    </div>

                    <div className="flex flex-wrap gap-2">
                      {!isFinal && (
                        <button
                          type="button"
                          onClick={() => void handleRetryNotification(al.id)}
                          className="btn-secondary gap-1 text-xs"
                        >
                          <BellRing className="h-3.5 w-3.5" />
                          Retry Notify
                        </button>
                      )}
                      {!isFinal && !isAck && (
                        <button
                          type="button"
                          onClick={() => void handleEscalate(al.id)}
                          className="inline-flex items-center gap-1 rounded-xl bg-rose-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-rose-700"
                        >
                          <ShieldAlert className="h-3.5 w-3.5" />
                          Escalate
                        </button>
                      )}
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </SectionCard>

        <SectionCard title={`Configured Threshold Catalog (${thresholds.length})`}>
          {thresholds.length === 0 ? (
            <p className="text-xs text-slate-500">No critical-value thresholds configured yet.</p>
          ) : (
            <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3 text-xs">
              {thresholds.map((t) => (
                <div key={t.id} className="rounded-xl border border-slate-200 bg-white p-3.5 space-y-1">
                  <p className="font-bold text-purple-900">
                    {t.parameterName || t.parameter_name} ({t.unit})
                  </p>
                  <p className="text-slate-700">
                    Low: <strong>{t.criticalLow ?? t.critical_low ?? "—"}</strong> • High:{" "}
                    <strong>{t.criticalHigh ?? t.critical_high ?? "—"}</strong>
                  </p>
                  <p className="text-[11px] text-slate-500">
                    Ref: {t.referenceStandard || t.reference_standard} • SLA:{" "}
                    {t.escalationSlaMinutes ?? t.escalation_sla_minutes}m
                  </p>
                </div>
              ))}
            </div>
          )}
        </SectionCard>
      </div>
    </WorkspaceErrorBoundary>
  );
}
