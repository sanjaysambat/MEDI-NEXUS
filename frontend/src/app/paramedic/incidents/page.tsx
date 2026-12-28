"use client";

import { useEffect, useState, useCallback } from "react";
import Link from "next/link";
import {
  Siren,
  Search,
  Filter,
  Clock,
  Activity,
  ChevronRight,
  Inbox,
  RefreshCw,
  ShieldAlert,
  Building2,
  FileText,
  User,
  KeyRound,
} from "lucide-react";
import { emergencyService, type EmergencyGrant } from "@/services/emergency.service";
import { paramedicService, type FieldAssessmentRecord } from "@/services/paramedic.service";

export default function ParamedicIncidentsPage() {
  const [grants, setGrants] = useState<EmergencyGrant[]>([]);
  const [assessments, setAssessments] = useState<FieldAssessmentRecord[]>([]);
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState("");

  const loadIncidents = useCallback(async () => {
    setLoading(true);
    try {
      const [records, assessRecords] = await Promise.allSettled([
        emergencyService.listGrants(),
        paramedicService.listFieldAssessments(),
      ]);
      setGrants(records.status === "fulfilled" ? records.value : []);
      setAssessments(assessRecords.status === "fulfilled" ? assessRecords.value : []);
    } catch {
      setGrants([]);
      setAssessments([]);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadIncidents();
  }, [loadIncidents]);

  const activeIncidents = grants.filter((g) => g.active);

  const filtered = activeIncidents.filter((inc) => {
    const q = search.toLowerCase().trim();
    const pid = (inc.patient_id || inc.patientId || "").toLowerCase();
    const reason = (inc.reason || "").toLowerCase();
    const id = inc.id.toLowerCase();
    return !q || pid.includes(q) || reason.includes(q) || id.includes(q);
  });

  return (
    <div className="space-y-6">
      {/* ── Page Header ── */}
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between bg-slate-950 p-5 rounded-2xl border border-slate-800">
        <div>
          <h1 className="text-2xl font-black tracking-tight text-white sm:text-3xl">
            Field Incidents & Dispatch Stream
          </h1>
          <p className="mt-1 text-xs text-slate-400">
            Real-time emergency encounter stream linked to verified break-glass emergency authorizations.
          </p>
        </div>

        <button
          onClick={loadIncidents}
          className="inline-flex items-center gap-2 rounded-xl bg-slate-800 hover:bg-slate-700 px-4 py-2.5 text-xs font-bold text-slate-100 border border-slate-700 transition-colors shadow-sm self-start sm:self-center"
        >
          <RefreshCw className="h-4 w-4" />
          Refresh Stream
        </button>
      </div>

      {/* ── Search Bar ── */}
      <div className="relative w-full max-w-md">
        <Search className="absolute left-3 top-1/2 -translate-y-1/2 h-4 w-4 text-slate-400" />
        <input
          type="text"
          placeholder="Filter incidents by patient ref, reason, grant ID..."
          value={search}
          onChange={(e) => setSearch(e.target.value)}
          className="w-full rounded-xl border border-slate-700 bg-slate-950 pl-9 pr-3 py-2 text-xs text-slate-100 placeholder-slate-500 focus:border-rose-500 focus:outline-none"
        />
      </div>

      {/* ── Incidents Feed ── */}
      {loading ? (
        <div className="rounded-2xl border border-slate-800 bg-slate-950 p-12 text-center">
          <div className="inline-block h-6 w-6 animate-spin rounded-full border-2 border-rose-500 border-t-transparent" />
          <p className="mt-2 text-xs text-slate-400">Loading active field incidents...</p>
        </div>
      ) : filtered.length === 0 && assessments.length === 0 ? (
        <div className="rounded-2xl border border-dashed border-slate-800 bg-slate-950 p-12 text-center">
          <Inbox className="mx-auto h-8 w-8 text-slate-500" />
          <h3 className="mt-2 text-sm font-semibold text-slate-200">
            No active emergency incident
          </h3>
          <p className="mt-1 text-xs text-slate-400 max-w-sm mx-auto">
            All previous emergency field grants have concluded or no emergency calls are currently open.
          </p>
        </div>
      ) : (
        <div className="space-y-3">
          {filtered.map((inc) => (
            <div
              key={inc.id}
              className="rounded-2xl border border-rose-900/60 bg-slate-950 p-5 shadow-sm hover:border-rose-700 transition-all flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4"
            >
              <div className="space-y-1.5">
                <div className="flex items-center gap-2">
                  <span className="rounded bg-rose-600 px-2.5 py-0.5 text-xs font-black uppercase tracking-wider text-white">
                    ACTIVE CALL
                  </span>
                  <span className="font-mono text-xs text-slate-400">
                    Grant ID: {inc.id.slice(0, 8)}...
                  </span>
                </div>

                <h3 className="text-sm font-bold text-slate-100">
                  Target Patient: <span className="font-mono text-rose-400">{inc.patient_id || inc.patientId}</span>
                </h3>

                <p className="text-xs text-slate-400">
                  Clinical Reason: <span className="text-slate-300 font-medium">{inc.reason || "Field Emergency Response"}</span>
                </p>

                <div className="flex items-center gap-3 text-[11px] text-slate-500 pt-1">
                  <span className="flex items-center gap-1">
                    <Clock className="h-3 w-3" />
                    Authorized: {inc.created_at ? inc.created_at.split("T")[0] : "Active"}
                  </span>
                  <span>•</span>
                  <span>Expires in 15-minute window</span>
                </div>
              </div>

              <div className="flex flex-wrap items-center gap-2 self-start sm:self-center">
                <Link
                  href={`/paramedic/triage?patientId=${inc.patient_id || inc.patientId}`}
                  className="rounded-xl bg-rose-600 hover:bg-rose-500 text-white px-3.5 py-2 text-xs font-bold transition-colors inline-flex items-center gap-1.5 shadow-sm"
                >
                  <Activity className="h-3.5 w-3.5" />
                  Field Triage
                </Link>

                <Link
                  href={`/paramedic/patients`}
                  className="rounded-xl bg-slate-800 hover:bg-slate-700 text-slate-200 px-3.5 py-2 text-xs font-bold transition-colors inline-flex items-center gap-1.5 border border-slate-700"
                >
                  <KeyRound className="h-3.5 w-3.5 text-amber-400" />
                  View Profile
                </Link>

                <Link
                  href="/paramedic/handover"
                  className="rounded-xl bg-slate-800 hover:bg-slate-700 text-slate-200 px-3.5 py-2 text-xs font-bold transition-colors inline-flex items-center gap-1.5 border border-slate-700"
                >
                  <FileText className="h-3.5 w-3.5 text-emerald-400" />
                  Handover
                </Link>
              </div>
            </div>
          ))}
        </div>
      )}

      {/* ── Persisted Field Emergency Assessments ── */}
      {assessments.length > 0 && (
        <div className="space-y-3">
          <h2 className="text-sm font-bold text-slate-200">Persisted Field Assessments ({assessments.length})</h2>
          {assessments.map((a) => (
            <div
              key={a.id}
              className="rounded-2xl border border-slate-800 bg-slate-950 p-5 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4"
            >
              <div className="space-y-1">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="font-mono text-xs font-bold bg-rose-600 text-white px-2.5 py-0.5 rounded">
                    {a.incidentReference}
                  </span>
                  <span className="text-xs font-bold bg-slate-800 text-slate-200 px-2 py-0.5 rounded">
                    ESI-{a.esiLevel} · {a.status}
                  </span>
                  <span className="text-xs text-slate-400">
                    {a.patientName || a.unidentifiedPatientLabel || "Unidentified Patient"}
                  </span>
                </div>
                {a.presentingComplaint && <p className="text-xs text-slate-300">{a.presentingComplaint}</p>}
              </div>
              <div className="flex items-center gap-2">
                <Link
                  href={`/paramedic/triage?assessmentId=${a.id}`}
                  className="rounded-xl bg-rose-600 hover:bg-rose-500 text-white px-3.5 py-2 text-xs font-bold"
                >
                  Open Assessment
                </Link>
                <Link
                  href={`/paramedic/handover?assessmentId=${a.id}`}
                  className="rounded-xl bg-slate-800 hover:bg-slate-700 text-slate-200 px-3.5 py-2 text-xs font-bold border border-slate-700"
                >
                  SBAR Handover
                </Link>
              </div>
            </div>
          ))}
        </div>
      )}

      {/* ── Policy Disclosure ── */}
      <div className="rounded-2xl border border-slate-800 bg-slate-950/80 p-5">
        <div className="flex items-start gap-3">
          <ShieldAlert className="h-5 w-5 text-rose-500 mt-0.5 shrink-0" />
          <div className="space-y-1 text-xs text-slate-400">
            <h4 className="font-bold text-slate-200">
              Emergency Dispatch & Field Authorization Policy
            </h4>
            <p>
              All field dispatches and clinical emergency escalations must be authorized in accordance with regional emergency medical service guidelines. Emergency break-glass access is time-bound and subject to immutable HIPAA audit logging.
            </p>
          </div>
        </div>
      </div>
    </div>
  );
}
