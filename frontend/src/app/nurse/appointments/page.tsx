"use client";

import { useEffect, useState, useMemo, useCallback } from "react";
import Link from "next/link";
import {
  CalendarDays,
  Search,
  Filter,
  CheckCircle2,
  Clock,
  UserCheck,
  Activity,
  RefreshCw,
  AlertCircle,
  ChevronRight,
  ShieldAlert,
} from "lucide-react";
import { nurseService } from "@/services/nurse.service";
import type { AppointmentDetail } from "@/types";

export default function NurseAppointmentsPage() {
  const [appointments, setAppointments] = useState<AppointmentDetail[]>([]);
  const [loading, setLoading] = useState(true);
  const [selectedStatus, setSelectedStatus] = useState<string>("ALL");
  const [search, setSearch] = useState("");
  const [updatingId, setUpdatingId] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);

  const loadAppointments = useCallback(async () => {
    setLoading(true);
    setActionError(null);
    try {
      const records = await nurseService.getShiftAppointments();
      setAppointments(records);
    } catch (err: any) {
      setAppointments([]);
      setActionError(err?.message || "Unable to load shift encounters from server.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadAppointments();
  }, [loadAppointments]);

  const filteredAppointments = useMemo(() => {
    return appointments.filter((a) => {
      const matchStatus =
        selectedStatus === "ALL" || a.status?.toUpperCase() === selectedStatus;
      const q = search.toLowerCase().trim();
      const matchSearch =
        !q ||
        (a.patientName && a.patientName.toLowerCase().includes(q)) ||
        (a.doctorName && a.doctorName.toLowerCase().includes(q)) ||
        (a.reason && a.reason.toLowerCase().includes(q));
      return matchStatus && matchSearch;
    });
  }, [appointments, selectedStatus, search]);

  const handleStatusUpdate = async (appointmentId: string, newStatus: string) => {
    setUpdatingId(appointmentId);
    setActionError(null);
    try {
      await nurseService.updateEncounterStatus(appointmentId, newStatus);
      // Refresh local list
      await loadAppointments();
    } catch (err: any) {
      setActionError(err?.message || "Failed to update appointment encounter status.");
    } finally {
      setUpdatingId(null);
    }
  };

  return (
    <div className="space-y-6">
      {/* ── Page Header ── */}
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-900 sm:text-3xl">
            Clinical Encounters & Triage Queue
          </h1>
          <p className="mt-1 text-sm text-slate-600">
            Monitor incoming scheduled patients, confirm arrivals, record clinical triage, and advance encounter workflow.
          </p>
        </div>

        <button
          onClick={loadAppointments}
          className="inline-flex items-center gap-2 rounded-xl border border-slate-200 bg-white px-4 py-2 text-sm font-semibold text-slate-700 shadow-sm hover:bg-slate-50 transition-colors"
        >
          <RefreshCw className="h-4 w-4" />
          Refresh Encounters
        </button>
      </div>

      {/* ── Filters & Search ── */}
      {actionError && (
        <div role="alert" className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-xs font-semibold text-rose-800">
          {actionError}
        </div>
      )}
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div className="relative flex-1 max-w-md">
          <Search className="absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
          <input
            aria-label="Search encounters by patient, physician, or reason"
            type="text"
            placeholder="Search by patient, physician or encounter reason..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            className="w-full rounded-xl border border-slate-200 bg-white pl-10 pr-4 py-2 text-sm text-slate-900 placeholder:text-slate-400 focus:border-sky-500 focus:outline-none focus:ring-1 focus:ring-sky-500"
          />
        </div>

        <div className="flex items-center gap-2 overflow-x-auto pb-1 sm:pb-0">
          {["ALL", "CONFIRMED", "PENDING", "COMPLETED", "CANCELLED"].map((st) => (
            <button
              key={st}
              onClick={() => setSelectedStatus(st)}
              className={`rounded-xl px-3 py-1.5 text-xs font-semibold transition-colors ${
                selectedStatus === st
                  ? "bg-slate-900 text-white shadow-sm"
                  : "bg-white border border-slate-200 text-slate-600 hover:bg-slate-50"
              }`}
            >
              {st}
            </button>
          ))}
        </div>
      </div>

      {/* ── Encounters List ── */}
      <div className="overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-sm">
        {loading ? (
          <div className="py-12 text-center text-sm text-slate-500">Loading scheduled encounters...</div>
        ) : filteredAppointments.length === 0 ? (
          <div className="p-12 text-center">
            <CalendarDays className="mx-auto h-10 w-10 text-slate-400" />
            <h3 className="mt-3 text-sm font-semibold text-slate-900">No assigned clinical data available.</h3>
            <p className="mt-1 text-xs text-slate-500">
              There are no patient encounters matching the selected triage filter.
            </p>
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm text-slate-600">
              <thead className="bg-slate-50/80 text-xs uppercase tracking-wider text-slate-500 border-b border-slate-200">
                <tr>
                  <th className="px-6 py-3.5 font-semibold">Scheduled Time</th>
                  <th className="px-6 py-3.5 font-semibold">Patient</th>
                  <th className="px-6 py-3.5 font-semibold">Attending Physician</th>
                  <th className="px-6 py-3.5 font-semibold">Encounter Reason</th>
                  <th className="px-6 py-3.5 font-semibold">Triage Status</th>
                  <th className="px-6 py-3.5 font-semibold text-right">Triage Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {filteredAppointments.map((appt) => (
                  <tr key={appt.id} className="hover:bg-slate-50/60 transition-colors">
                    <td className="px-6 py-4">
                      <div className="font-bold text-slate-900">
                        {appt.time ? appt.time.slice(0, 5) : "--:--"}
                      </div>
                      <div className="text-xs text-slate-400 font-medium">{appt.date}</div>
                    </td>
                    <td className="px-6 py-4">
                      <div className="font-semibold text-slate-900">
                        {appt.patientName || `Patient #${appt.patientId?.slice(0, 8)}`}
                      </div>
                      <div className="text-xs text-slate-400 font-mono">ID: {appt.patientId?.slice(0, 10)}...</div>
                    </td>
                    <td className="px-6 py-4">
                      <div className="font-medium text-slate-800">Dr. {appt.doctorName || "Practitioner"}</div>
                      <div className="text-xs text-slate-400">{appt.appointmentType || "Consultation"}</div>
                    </td>
                    <td className="px-6 py-4">
                      <div className="text-xs text-slate-700 max-w-xs truncate font-medium">
                        {appt.reason || "General clinical evaluation"}
                      </div>
                    </td>
                    <td className="px-6 py-4">
                      <span
                        className={`inline-flex items-center rounded-full px-2.5 py-0.5 text-xs font-semibold ${
                          appt.status === "COMPLETED"
                            ? "bg-emerald-50 text-emerald-700 border border-emerald-200"
                            : appt.status === "CONFIRMED"
                            ? "bg-sky-50 text-sky-700 border border-sky-200"
                            : appt.status === "IN_PROGRESS"
                            ? "bg-indigo-50 text-indigo-700 border border-indigo-200"
                            : "bg-amber-50 text-amber-700 border border-amber-200"
                        }`}
                      >
                        {appt.status}
                      </span>
                    </td>
                    <td className="px-6 py-4 text-right space-x-2">
                      {appt.status === "PENDING" && (
                        <button
                          disabled={updatingId === appt.id}
                          onClick={() => handleStatusUpdate(appt.id, "CONFIRMED")}
                          className="rounded-lg bg-sky-50 border border-sky-200 px-3 py-1.5 text-xs font-semibold text-sky-700 hover:bg-sky-100 disabled:opacity-50"
                        >
                          Check In
                        </button>
                      )}
                      <Link
                        href={`/nurse/vitals?patientId=${appt.patientId}&appointmentId=${appt.id}`}
                        className="inline-flex items-center gap-1 rounded-lg bg-emerald-600 px-3 py-1.5 text-xs font-semibold text-white shadow-sm hover:bg-emerald-500"
                      >
                        <Activity className="h-3 w-3" />
                        Take Vitals
                      </Link>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* ── Operational Guidance Notice ── */}
      <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm text-xs text-slate-500 space-y-1">
        <div className="flex items-center gap-2 font-bold text-slate-700">
          <Clock className="h-4 w-4 text-slate-600" />
          CLINICAL ENCOUNTER WORKFLOW PROTOCOL
        </div>
        <p className="leading-relaxed">
          Nurses triage arriving patients by recording baseline physiological vital signs prior to physician consultation. Advancing an appointment status to &apos;CONFIRMED&apos; signals patient presence in the clinical waiting area.
        </p>
      </div>
    </div>
  );
}
