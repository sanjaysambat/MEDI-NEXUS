"use client";

import { useEffect, useState, useMemo, useCallback } from "react";
import { usePathname } from "next/navigation";
import {
  FileText,
  Search,
  Filter,
  CheckCircle2,
  Clock,
  AlertTriangle,
  RefreshCw,
  ShieldAlert,
  User,
  Calendar,
  Layers,
  Lock,
} from "lucide-react";
import { nurseService, type NursePatientRecord } from "@/services/nurse.service";
import { vitalsService } from "@/services/vitals.service";
import { emarService } from "@/services/emar.service";
import { inpatientService } from "@/services/inpatient.service";
import { criticalValueService } from "@/services/critical-value.service";
import type { TimelineEvent } from "@/services/ehr.service";
import { useAuthStore } from "@/store/auth-store";

export default function NurseClinicalNotesPage() {
  const session = useAuthStore((state) => state.session);
  const [timelineEvents, setTimelineEvents] = useState<TimelineEvent[]>([]);
  const [assignedPatients, setAssignedPatients] = useState<NursePatientRecord[]>([]);
  const [selectedPatientId, setSelectedPatientId] = useState<string>("");
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState("");
  const [selectedType, setSelectedType] = useState<string>("ALL");

  const activeRoles = new Set<string>([
    ...(session?.user?.roles || []),
    ...(session?.user?.role ? [session.user.role] : []),
  ]);
  const isPhysicianOrAdmin = activeRoles.has("DOCTOR") || activeRoles.has("SYSTEM_ADMIN");
  const pathname = usePathname();
  const isNurseWorkspace = pathname?.startsWith("/nurse") ?? true;

  const loadTimeline = useCallback(async () => {
    setLoading(true);
    try {
      const patients = await nurseService.getAssignedPatients();
      setAssignedPatients(patients);

      // Preserve strict API v2 RBAC: /api/v1/ehr/timeline requires PATIENT, DOCTOR, or SYSTEM_ADMIN.
      // For NURSE scope, aggregate nursing-authorized clinical streams (vitals, eMAR, inpatient admissions, critical alerts).
      if (isPhysicianOrAdmin && !isNurseWorkspace) {
        if (!selectedPatientId) {
          setTimelineEvents([]);
          return;
        }
        const records = await nurseService.getClinicalTimeline(selectedPatientId);
        setTimelineEvents(records);
        return;
      }

      const targetPatientId = selectedPatientId || patients[0]?.id || "";
      if (!selectedPatientId && targetPatientId) {
        setSelectedPatientId(targetPatientId);
      }

      const [vitalsRes, emarRes, admissionsRes, alertsRes] = await Promise.allSettled([
        targetPatientId ? vitalsService.getPatientVitalsHistory(targetPatientId, { limit: 25 }) : Promise.resolve(null),
        emarService.list({ ...(targetPatientId ? { patientId: targetPatientId } : {}), limit: 25 }),
        inpatientService.listAdmissions({ ...(targetPatientId ? { patientId: targetPatientId } : {}), limit: 25 }),
        criticalValueService.listAlerts(),
      ]);

      const events: TimelineEvent[] = [];

      if (vitalsRes.status === "fulfilled" && vitalsRes.value?.items) {
        for (const v of vitalsRes.value.items) {
          const bp = v.bloodPressureDisplay || (v.systolicBpMmhg && v.diastolicBpMmhg ? `${v.systolicBpMmhg}/${v.diastolicBpMmhg} mmHg` : null);
          const parts = [
            bp ? `BP ${bp}` : null,
            v.heartRateBpm != null ? `HR ${v.heartRateBpm} bpm` : null,
            v.spo2Percent != null ? `SpO2 ${v.spo2Percent}%` : null,
            v.temperatureC != null ? `Temp ${v.temperatureC}°C` : null,
          ].filter(Boolean);
          events.push({
            eventId: `vitals-${v.id}`,
            eventType: "CLINICAL",
            title: "Nursing Vitals Observation",
            description: [parts.join(" • "), v.notes].filter(Boolean).join(" — ") || "Recorded bedside vital signs.",
            eventDate: v.recordedAt || v.createdAt,
            sourceTable: "patient_vitals",
            sourceId: v.id,
            doctorName: "Nursing Care Team",
          });
        }
      }

      if (emarRes.status === "fulfilled" && Array.isArray(emarRes.value)) {
        for (const med of emarRes.value) {
          events.push({
            eventId: `emar-${med.id}`,
            eventType: "PRESCRIPTION",
            title: `eMAR ${med.status}: ${med.medicineName || med.medicine_name || "Medication"} (${med.dose})`,
            description: `Route: ${med.route}${med.clinicalNotes ? ` — ${med.clinicalNotes}` : ""}`,
            eventDate: med.administeredAt || med.administered_at || med.scheduledFor || med.scheduled_for || med.createdAt || "",
            sourceTable: "emar_administrations",
            sourceId: med.id,
            doctorName: "Nursing eMAR",
          });
        }
      }

      if (admissionsRes.status === "fulfilled" && Array.isArray(admissionsRes.value)) {
        for (const adm of admissionsRes.value) {
          events.push({
            eventId: `adm-${adm.id}`,
            eventType: "ENCOUNTER",
            title: `Inpatient ${adm.status}: ${adm.patientName || adm.admissionNumber}`,
            description: [adm.admissionReason, adm.dischargeNotes].filter(Boolean).join(" — "),
            eventDate: adm.dischargedAt || adm.admissionDate || adm.createdAt,
            sourceTable: "inpatient_admissions",
            sourceId: adm.id,
            doctorName: adm.admittingDoctorName || "Inpatient Unit",
          });
        }
      }

      if (alertsRes.status === "fulfilled" && Array.isArray(alertsRes.value)) {
        for (const alert of alertsRes.value) {
          if (targetPatientId && alert.patientId && alert.patientId !== targetPatientId) continue;
          const pName = alert.parameterName || alert.parameter_name || "Lab Parameter";
          const obs = alert.observedValue || alert.observed_value || "";
          events.push({
            eventId: `alert-${alert.id}`,
            eventType: "LAB",
            title: `Critical Lab Alert (${alert.severity}): ${pName}`,
            description: `Observed ${obs}${alert.unit ? ` ${alert.unit}` : ""} — Status: ${alert.status}`,
            eventDate: alert.detectedAt || alert.detected_at || "",
            sourceTable: "lab_critical_alerts",
            sourceId: alert.id,
            doctorName: "Laboratory Critical Escalation",
          });
        }
      }

      events.sort((a, b) => (b.eventDate || "").localeCompare(a.eventDate || ""));
      setTimelineEvents(events);
    } catch {
      setTimelineEvents([]);
    } finally {
      setLoading(false);
    }
  }, [selectedPatientId, isNurseWorkspace, isPhysicianOrAdmin]);

  useEffect(() => {
    loadTimeline();
  }, [loadTimeline]);

  const filteredEvents = useMemo(() => {
    return timelineEvents.filter((ev) => {
      const matchType =
        selectedType === "ALL" || ev.eventType?.toUpperCase() === selectedType;
      const q = search.toLowerCase().trim();
      const matchSearch =
        !q ||
        ev.title.toLowerCase().includes(q) ||
        (ev.description && ev.description.toLowerCase().includes(q)) ||
        (ev.doctorName && ev.doctorName.toLowerCase().includes(q));
      return matchType && matchSearch;
    });
  }, [timelineEvents, selectedType, search]);

  return (
    <div className="space-y-6">
      {/* ── Page Header ── */}
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-900 sm:text-3xl">
            Clinical Documentation & Encounter Notes Review
          </h1>
          <p className="mt-1 text-sm text-slate-600">
            Multi-disciplinary clinical notes, physician encounter documentation, and longitudinal care records.
          </p>
        </div>

        <button
          onClick={loadTimeline}
          className="inline-flex items-center gap-2 rounded-xl border border-slate-200 bg-white px-4 py-2 text-sm font-semibold text-slate-700 shadow-sm hover:bg-slate-50 transition-colors"
        >
          <RefreshCw className="h-4 w-4" />
          Refresh Notes
        </button>
      </div>

      {/* ── Clinical Documentation Write Boundary Notice ── */}
      <div className="rounded-2xl border border-blue-200 bg-blue-50/70 p-4">
        <div className="flex items-start gap-3">
          <Lock className="h-5 w-5 text-blue-700 mt-0.5 shrink-0" />
          <div className="space-y-1">
            <h3 className="text-xs font-bold uppercase tracking-wider text-blue-900">
              Clinical Documentation Governance & Integrity Policy
            </h3>
            <p className="text-xs text-blue-800 leading-relaxed">
              In API v2, clinical medical records creation and diagnostic notes are restricted to DOCTOR and SYSTEM_ADMIN roles. Direct nurse-authored documentation persistence is deferred pending a dedicated nursing note schema extension. Existing physician entries are immutable and protected from alteration.
            </p>
          </div>
        </div>
      </div>

      {/* ── Filters & Search ── */}
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div className="relative flex-1 max-w-md">
          <Search className="absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
          <input
            aria-label="Search clinical notes by title, text, or clinician"
            type="text"
            placeholder="Search by title, clinical text, or clinician..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            className="w-full rounded-xl border border-slate-200 bg-white pl-10 pr-4 py-2 text-sm text-slate-900 placeholder:text-slate-400 focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500"
          />
        </div>

        <div className="flex flex-wrap items-center gap-2 overflow-x-auto pb-1 sm:pb-0">
          {assignedPatients.length > 0 && (
            <select
              aria-label="Select patient for clinical timeline"
              value={selectedPatientId}
              onChange={(e) => setSelectedPatientId(e.target.value)}
              className="rounded-xl border border-slate-200 bg-white px-3 py-1.5 text-xs font-medium text-slate-700"
            >
              <option value="">Select Patient ({assignedPatients.length})</option>
              {assignedPatients.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.fullName}
                </option>
              ))}
            </select>
          )}
          {["ALL", "ENCOUNTER", "DIAGNOSIS", "CLINICAL", "LAB", "PRESCRIPTION"].map((st) => (
            <button
              key={st}
              onClick={() => setSelectedType(st)}
              className={`rounded-xl px-3 py-1.5 text-xs font-semibold transition-colors ${
                selectedType === st
                  ? "bg-blue-900 text-white shadow-sm"
                  : "bg-white border border-slate-200 text-slate-600 hover:bg-slate-50"
              }`}
            >
              {st}
            </button>
          ))}
        </div>
      </div>

      {/* ── Timeline Events Feed ── */}
      <div className="space-y-4">
        {loading ? (
          <div className="rounded-2xl border border-slate-200 bg-white py-12 text-center text-sm text-slate-500">
            Loading longitudinal documentation stream...
          </div>
        ) : filteredEvents.length === 0 ? (
          <div className="rounded-2xl border border-slate-200 bg-white p-12 text-center shadow-sm">
            <FileText className="mx-auto h-10 w-10 text-slate-400" />
            <h3 className="mt-3 text-sm font-semibold text-slate-900">No assigned clinical data available.</h3>
            <p className="mt-1 text-xs text-slate-500">
              There are no clinical documentation events recorded matching your filter.
            </p>
          </div>
        ) : (
          filteredEvents.map((ev) => (
            <div
              key={ev.eventId}
              className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm space-y-3 hover:border-blue-200 transition-colors"
            >
              <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between border-b border-slate-100 pb-3">
                <div className="flex items-center gap-2">
                  <div className="rounded-lg bg-blue-100 p-1.5 text-blue-700">
                    <FileText className="h-4 w-4" />
                  </div>
                  <div>
                    <h3 className="text-sm font-bold text-slate-900">{ev.title}</h3>
                    <div className="text-xs text-slate-500">
                      Author: <span className="font-semibold text-slate-700">Dr. {ev.doctorName || "Attending Clinician"}</span>
                    </div>
                  </div>
                </div>

                <div className="flex items-center gap-2">
                  <span className="rounded-full bg-slate-100 px-2.5 py-0.5 text-xs font-bold text-slate-700">
                    {ev.eventType}
                  </span>
                  <span className="text-xs text-slate-400 flex items-center gap-1">
                    <Clock className="h-3.5 w-3.5" />
                    {ev.eventDate ? ev.eventDate.split("T")[0] : "Recorded"}
                  </span>
                </div>
              </div>

              {ev.description && (
                <p className="text-xs text-slate-700 leading-relaxed bg-slate-50/70 p-3.5 rounded-xl border border-slate-100">
                  {ev.description}
                </p>
              )}

              <div className="flex items-center justify-between text-[11px] text-slate-400 pt-1">
                <span>Source: {ev.sourceTable} • Ref: {ev.sourceId.slice(0, 8)}</span>
                <span className="font-medium text-emerald-700">Verified Electronic Health Record</span>
              </div>
            </div>
          ))
        )}
      </div>

      {/* ── Clinical Documentation & Write Boundary Policy ── */}
      <div className="rounded-2xl border border-slate-200 bg-slate-50/70 p-5">
        <div className="flex items-start gap-3">
          <ShieldAlert className="h-5 w-5 text-slate-700 mt-0.5 shrink-0" />
          <div className="space-y-1 text-xs text-slate-600">
            <h4 className="font-semibold text-slate-900">
              Clinical Documentation & Write Boundary Policy
            </h4>
            <p>
              Formal electronic health record signing and medical encounter documentation require an authorized DOCTOR or physician / SYSTEM_ADMIN role. Nurses maintain longitudinal timeline review, bedside intake observations, and shift handover records in accordance with nursing scope of practice.
            </p>
          </div>
        </div>
      </div>
    </div>
  );
}
