"use client";

import { useEffect, useState, useMemo, useCallback } from "react";
import {
  AlertTriangle,
  AlertCircle,
  ShieldAlert,
  Search,
  Filter,
  CheckCircle2,
  Clock,
  RefreshCw,
  Bell,
  BellOff,
  User,
  Info,
  Radio,
} from "lucide-react";
import { nurseService, type NursePatientRecord } from "@/services/nurse.service";
import type { ClinicalAlertOut } from "@/services/clinical-ai.service";
import { criticalValueService, type LabCriticalAlert } from "@/services/critical-value.service";

interface EnrichedAlert extends ClinicalAlertOut {
  patientName?: string;
  acknowledged?: boolean;
}

export default function NurseAlertsPage() {
  const [patients, setPatients] = useState<NursePatientRecord[]>([]);
  const [alerts, setAlerts] = useState<EnrichedAlert[]>([]);
  const [loading, setLoading] = useState(true);
  const [selectedPatientId, setSelectedPatientId] = useState<string>("ALL");
  const [selectedSeverity, setSelectedSeverity] = useState<string>("ALL");
  const [search, setSearch] = useState("");
  const [acknowledgedMap, setAcknowledgedMap] = useState<Record<string, boolean>>({});
  const [loadError, setLoadError] = useState<string | null>(null);
  const [criticalLabAlerts, setCriticalLabAlerts] = useState<LabCriticalAlert[]>([]);
  const [ackFeedback, setAckFeedback] = useState<string | null>(null);

  const loadAlerts = useCallback(async () => {
    setLoading(true);
    setLoadError(null);
    try {
      const [patientList, labCritList] = await Promise.all([
        nurseService.getAssignedPatients(),
        criticalValueService.listAlerts().catch(() => []),
      ]);
      setPatients(patientList);
      setCriticalLabAlerts(labCritList);

      if (patientList.length === 0) {
        setAlerts([]);
        return;
      }

      // Query clinical AI alerts for assigned patients
      const alertPromises = patientList.map(async (p) => {
        try {
          const patientAlerts = await nurseService.getClinicalAlerts(p.id);
          return patientAlerts.map((a) => ({
            ...a,
            patientName: p.fullName,
          }));
        } catch {
          return [];
        }
      });

      const results = await Promise.all(alertPromises);
      const flattened = results.flat();
      setAlerts(flattened);
    } catch (err: any) {
      setPatients([]);
      setAlerts([]);
      setLoadError(err?.message || "Unable to load clinical safety alerts from backend.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadAlerts();
  }, [loadAlerts]);

  const toggleAcknowledge = (alertId: string) => {
    setAcknowledgedMap((prev) => ({
      ...prev,
      [alertId]: !prev[alertId],
    }));
  };

  const handleAcknowledgeCriticalLab = async (alertId: string) => {
    setLoadError(null);
    setAckFeedback(null);
    try {
      await criticalValueService.acknowledgeAlert(
        alertId,
        "Bedside nursing team acknowledged critical laboratory value and notified attending clinician.",
      );
      setAckFeedback(`Critical laboratory alert #${alertId.slice(0, 8)} persisted as ACKNOWLEDGED.`);
      await loadAlerts();
    } catch (err: any) {
      setLoadError(err?.message || "Failed to persist critical laboratory alert acknowledgement.");
    }
  };

  const filteredAlerts = useMemo(() => {
    return alerts.filter((alert) => {
      const matchPatient =
        selectedPatientId === "ALL" || alert.patient_id === selectedPatientId;

      const severityUpper = alert.severity?.toUpperCase() || "INFO";
      const matchSeverity =
        selectedSeverity === "ALL" || severityUpper === selectedSeverity;

      const q = search.toLowerCase().trim();
      const matchSearch =
        !q ||
        (alert.title && alert.title.toLowerCase().includes(q)) ||
        (alert.message && alert.message.toLowerCase().includes(q)) ||
        (alert.patientName && alert.patientName.toLowerCase().includes(q)) ||
        (alert.alert_type && alert.alert_type.toLowerCase().includes(q));

      return matchPatient && matchSeverity && matchSearch;
    });
  }, [alerts, selectedPatientId, selectedSeverity, search]);

  const criticalCount = useMemo(() => {
    return alerts.filter(
      (a) =>
        (a.severity?.toUpperCase() === "CRITICAL" ||
          a.severity?.toUpperCase() === "HIGH") &&
        !acknowledgedMap[a.id]
    ).length;
  }, [alerts, acknowledgedMap]);

  const warningCount = useMemo(() => {
    return alerts.filter(
      (a) =>
        (a.severity?.toUpperCase() === "WARNING" ||
          a.severity?.toUpperCase() === "MEDIUM") &&
        !acknowledgedMap[a.id]
    ).length;
  }, [alerts, acknowledgedMap]);

  return (
    <div className="space-y-6">
      {/* ── Page Header ── */}
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-900 sm:text-3xl">
            Clinical Safety Alerts & Decision Support
          </h1>
          <p className="mt-1 text-sm text-slate-600">
            Real-time contraindication monitoring, vital sign abnormalities, and adverse medication alerts for assigned patients.
          </p>
        </div>

        <button
          onClick={loadAlerts}
          className="inline-flex items-center gap-2 rounded-xl border border-slate-200 bg-white px-4 py-2 text-sm font-semibold text-slate-700 shadow-sm hover:bg-slate-50 transition-colors"
        >
          <RefreshCw className="h-4 w-4" />
          Refresh Alerts
        </button>
      </div>

      {loadError && (
        <div role="alert" className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-xs font-semibold text-rose-800">
          {loadError}
        </div>
      )}
      {ackFeedback && (
        <div className="rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-xs font-semibold text-emerald-800">
          {ackFeedback}
        </div>
      )}

      {/* ── Persisted Critical Lab Value Escalations ── */}
      {criticalLabAlerts.length > 0 && (
        <div className="rounded-2xl border border-rose-300 bg-rose-50/50 p-5 space-y-3">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-bold text-rose-900">
              Critical Laboratory Value Alerts ({criticalLabAlerts.length})
            </h2>
            <span className="text-xs font-semibold text-rose-700">Persisted Auditable Escalation</span>
          </div>
          <div className="space-y-2.5">
            {criticalLabAlerts.map((ca) => (
              <div
                key={ca.id}
                className="flex flex-col gap-2 rounded-xl border border-rose-200 bg-white p-3.5 sm:flex-row sm:items-center sm:justify-between"
              >
                <div className="space-y-0.5">
                  <p className="text-xs font-bold text-slate-900">
                    {ca.parameterName || ca.parameter_name}: {ca.observedValue || ca.observed_value} {ca.unit || ""} ({ca.triggerDirection || ca.trigger_direction})
                  </p>
                  <p className="text-[11px] text-slate-600">
                    Status: <span className="font-semibold">{ca.status}</span> • Escalation Level {ca.escalationLevel ?? ca.escalation_level ?? 1}
                  </p>
                </div>
                {ca.status !== "ACKNOWLEDGED" && ca.status !== "RESOLVED" && (
                  <button
                    type="button"
                    onClick={() => void handleAcknowledgeCriticalLab(ca.id)}
                    className="rounded-lg bg-rose-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-rose-700"
                  >
                    Persist Acknowledgement
                  </button>
                )}
              </div>
            ))}
          </div>
        </div>
      )}

      {/* ── Real-time Status Notice ── */}
      <div className="rounded-xl border border-blue-200 bg-blue-50/70 p-4">
        <div className="flex items-start gap-3">
          <Radio className="h-5 w-5 text-blue-600 mt-0.5 shrink-0" />
          <div className="text-xs text-blue-800 space-y-1">
            <p className="font-semibold text-blue-900">
              Real-Time Telemetry Notice
            </p>
            <p>
              Live WebSocket-based broadcast streaming is currently not connected on this workstation. Clinical alerts are queried on-demand from the Clinical AI decision support engine for active patients; alert acknowledgment toggles on this screen are session-local UI markers only and are not persisted to PostgreSQL.
            </p>
          </div>
        </div>
      </div>

      {/* ── Summary Counters ── */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
        <div className="rounded-2xl border border-rose-200 bg-rose-50/50 p-4">
          <div className="flex items-center justify-between">
            <span className="text-xs font-semibold uppercase tracking-wider text-rose-700">
              Unacknowledged Critical
            </span>
            <AlertTriangle className="h-5 w-5 text-rose-600" />
          </div>
          <p className="mt-2 text-2xl font-bold text-rose-900">{criticalCount}</p>
          <p className="mt-1 text-xs text-rose-600">Immediate bedside verification or physician escalation required</p>
        </div>

        <div className="rounded-2xl border border-amber-200 bg-amber-50/50 p-4">
          <div className="flex items-center justify-between">
            <span className="text-xs font-semibold uppercase tracking-wider text-amber-700">
              Active Warnings
            </span>
            <AlertCircle className="h-5 w-5 text-amber-600" />
          </div>
          <p className="mt-2 text-2xl font-bold text-amber-900">{warningCount}</p>
          <p className="mt-1 text-xs text-amber-600">Observation cautions and medication contraindications</p>
        </div>

        <div className="rounded-2xl border border-slate-200 bg-white p-4">
          <div className="flex items-center justify-between">
            <span className="text-xs font-semibold uppercase tracking-wider text-slate-500">
              Total Monitored Alerts
            </span>
            <Bell className="h-5 w-5 text-slate-400" />
          </div>
          <p className="mt-2 text-2xl font-bold text-slate-900">{alerts.length}</p>
          <p className="mt-1 text-xs text-slate-500">Across {patients.length} assigned patient encounters</p>
        </div>
      </div>

      {/* ── Filters & Search ── */}
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div className="flex flex-wrap items-center gap-2">
          {/* Patient Selector */}
          <select
            aria-label="Filter clinical alerts by patient"
            value={selectedPatientId}
            onChange={(e) => setSelectedPatientId(e.target.value)}
            className="rounded-xl border border-slate-200 bg-white px-3 py-2 text-xs font-medium text-slate-700 shadow-sm focus:border-cyan-500 focus:outline-none"
          >
            <option value="ALL">All Assigned Patients ({patients.length})</option>
            {patients.map((p) => (
              <option key={p.id} value={p.id}>
                {p.fullName}
              </option>
            ))}
          </select>

          {/* Severity Filters */}
          <div className="flex items-center gap-1">
            {["ALL", "CRITICAL", "WARNING", "INFO"].map((sev) => (
              <button
                key={sev}
                onClick={() => setSelectedSeverity(sev)}
                className={`rounded-lg px-3 py-1.5 text-xs font-medium transition-colors ${
                  selectedSeverity === sev
                    ? "bg-slate-900 text-white"
                    : "bg-white text-slate-600 border border-slate-200 hover:bg-slate-50"
                }`}
              >
                {sev}
              </button>
            ))}
          </div>
        </div>

        {/* Search */}
        <div className="relative w-full sm:w-64">
          <Search className="absolute left-3 top-1/2 -translate-y-1/2 h-4 w-4 text-slate-400" />
          <input
            aria-label="Search clinical alerts, drugs, or signs"
            type="text"
            placeholder="Search alerts, drugs, signs..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            className="w-full rounded-xl border border-slate-200 bg-white pl-9 pr-3 py-2 text-xs text-slate-900 placeholder-slate-400 focus:border-cyan-500 focus:outline-none"
          />
        </div>
      </div>

      {/* ── Alerts Feed ── */}
      {loading ? (
        <div className="rounded-2xl border border-slate-200 bg-white p-12 text-center">
          <div className="inline-block h-6 w-6 animate-spin rounded-full border-2 border-cyan-600 border-t-transparent" />
          <p className="mt-2 text-sm text-slate-500">Scanning clinical safety alerts...</p>
        </div>
      ) : patients.length === 0 ? (
        <div className="rounded-2xl border border-dashed border-slate-200 bg-white p-12 text-center">
          <BellOff className="mx-auto h-8 w-8 text-slate-400" />
          <h3 className="mt-2 text-sm font-semibold text-slate-900">
            No assigned clinical data available.
          </h3>
          <p className="mt-1 text-xs text-slate-500">
            No patient appointments or clinical assignments are assigned to your workstation for this shift.
          </p>
        </div>
      ) : filteredAlerts.length === 0 ? (
        <div className="rounded-2xl border border-dashed border-slate-200 bg-white p-12 text-center">
          <CheckCircle2 className="mx-auto h-8 w-8 text-emerald-500" />
          <h3 className="mt-2 text-sm font-semibold text-slate-900">
            No active clinical safety alerts or adverse drug interactions detected for the current patient roster.
          </h3>
          <p className="mt-1 text-xs text-slate-500">
            All active medication profiles and clinical metrics for the selected roster conform to baseline parameters.
          </p>
        </div>
      ) : (
        <div className="space-y-3">
          {filteredAlerts.map((alert) => {
            const isAck = !!acknowledgedMap[alert.id];
            const severity = alert.severity?.toUpperCase() || "INFO";
            const isCritical = severity === "CRITICAL" || severity === "HIGH";
            const isWarning = severity === "WARNING" || severity === "MEDIUM";

            return (
              <div
                key={alert.id}
                className={`rounded-2xl border p-5 transition-all ${
                  isAck
                    ? "border-slate-200 bg-slate-50/60 opacity-75"
                    : isCritical
                    ? "border-rose-300 bg-rose-50/40 shadow-sm"
                    : isWarning
                    ? "border-amber-300 bg-amber-50/40 shadow-sm"
                    : "border-blue-200 bg-blue-50/30"
                }`}
              >
                <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
                  <div className="flex items-start gap-3">
                    <div className="mt-0.5 shrink-0">
                      {isCritical ? (
                        <div className="rounded-lg bg-rose-100 p-2 text-rose-600">
                          <AlertTriangle className="h-5 w-5" />
                        </div>
                      ) : isWarning ? (
                        <div className="rounded-lg bg-amber-100 p-2 text-amber-600">
                          <AlertCircle className="h-5 w-5" />
                        </div>
                      ) : (
                        <div className="rounded-lg bg-blue-100 p-2 text-blue-600">
                          <Info className="h-5 w-5" />
                        </div>
                      )}
                    </div>

                    <div className="space-y-1">
                      <div className="flex flex-wrap items-center gap-2">
                        <span
                          className={`inline-flex items-center rounded-md px-2 py-0.5 text-xs font-bold uppercase tracking-wider ${
                            isCritical
                              ? "bg-rose-100 text-rose-800"
                              : isWarning
                              ? "bg-amber-100 text-amber-800"
                              : "bg-blue-100 text-blue-800"
                          }`}
                        >
                          {severity}
                        </span>

                        {alert.alert_type && (
                          <span className="rounded-md bg-slate-100 px-2 py-0.5 text-xs font-semibold text-slate-700">
                            {alert.alert_type}
                          </span>
                        )}

                        {alert.patientName && (
                          <span className="inline-flex items-center gap-1 text-xs font-medium text-slate-600">
                            <User className="h-3 w-3 text-slate-400" />
                            {alert.patientName}
                          </span>
                        )}

                        {isAck && (
                          <span className="inline-flex items-center gap-1 rounded-md bg-emerald-100 px-2 py-0.5 text-xs font-semibold text-emerald-800">
                            <CheckCircle2 className="h-3 w-3" />
                            Reviewed
                          </span>
                        )}
                      </div>

                      <h3 className="text-base font-semibold text-slate-900">
                        {alert.title}
                      </h3>

                      <p className="text-sm text-slate-700 leading-relaxed">
                        {alert.message}
                      </p>

                      {alert.created_at && (
                        <div className="flex items-center gap-1 text-xs text-slate-400 pt-1">
                          <Clock className="h-3 w-3" />
                          Detected: {new Date(alert.created_at).toLocaleString()}
                        </div>
                      )}
                    </div>
                  </div>

                  <div className="shrink-0 self-end sm:self-start">
                    <button
                      onClick={() => toggleAcknowledge(alert.id)}
                      className={`inline-flex items-center gap-1.5 rounded-xl px-3 py-1.5 text-xs font-semibold transition-colors ${
                        isAck
                          ? "border border-slate-200 bg-white text-slate-600 hover:bg-slate-50"
                          : isCritical
                          ? "bg-rose-600 text-white hover:bg-rose-700 shadow-sm"
                          : "bg-slate-900 text-white hover:bg-slate-800 shadow-sm"
                      }`}
                    >
                      <CheckCircle2 className="h-3.5 w-3.5" />
                      {isAck ? "Mark Unread" : "Acknowledge"}
                    </button>
                  </div>
                </div>
              </div>
            );
          })}
        </div>
      )}

      {/* ── Clinical Safety Policy Notice ── */}
      <div className="rounded-2xl border border-slate-200 bg-slate-50/70 p-5">
        <div className="flex items-start gap-3">
          <ShieldAlert className="h-5 w-5 text-slate-700 mt-0.5 shrink-0" />
          <div className="space-y-1 text-xs text-slate-600">
            <h4 className="font-semibold text-slate-900">
              Clinical AI Decision Support & Escalation Policy
            </h4>
            <p>
              Alerts generated by the AI decision support engine are assistive observations and do not supersede clinical judgment. Nurses must verify critical findings through direct bedside assessment and immediately escalate unmitigated alerts to the attending doctor. Never adjust prescribed medication dosage without verified physician authorization.
            </p>
          </div>
        </div>
      </div>
    </div>
  );
}
