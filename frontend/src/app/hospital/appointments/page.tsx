"use client";

import { useState } from "react";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { hospitalService } from "@/services/hospital.service";
import { appointmentService, type HospitalCalendarExceptionItem } from "@/services/appointment.service";
import { Button } from "@/components/ui/button";
import {
  CalendarDays,
  Search,
  Filter,
  Clock,
  User,
  Stethoscope,
  CheckCircle2,
  AlertCircle,
  XCircle,
  Calendar,
  Building2,
  Plus,
  Trash2,
} from "lucide-react";
import { Skeleton } from "@/components/ui/skeleton";

export default function HospitalAppointmentsPage() {
  const qc = useQueryClient();
  const [activeTab, setActiveTab] = useState<"appointments" | "calendar">("appointments");
  const [searchTerm, setSearchTerm] = useState("");
  const [statusFilter, setStatusFilter] = useState<string>("all");

  // Form State for Hospital Calendar Exceptions
  const [exceptionDate, setExceptionDate] = useState("");
  const [exceptionReason, setExceptionReason] = useState("");
  const [exceptionType, setExceptionType] = useState("CLOSURE");
  const [calendarError, setCalendarError] = useState<string | null>(null);

  // 1. Fetch Administrator Hospital Profile
  const hospitalQuery = useQuery({
    queryKey: ["my-hospital-profile"],
    queryFn: () => hospitalService.getMyHospital(),
  });
  const hospitalId = hospitalQuery.data?.id;

  // 2. Fetch Hospital Appointments
  const { data: appointments = [], isLoading } = useQuery({
    queryKey: ["my-hospital-appointments"],
    queryFn: () => hospitalService.getMyAppointments(),
  });

  // 3. Fetch Hospital Calendar Exceptions
  const calendarExceptionsQuery = useQuery({
    queryKey: ["hospital-calendar-exceptions", hospitalId],
    queryFn: () => appointmentService.listHospitalCalendarExceptions(hospitalId!),
    enabled: Boolean(hospitalId),
  });

  // Add Calendar Exception Mutation
  const addExceptionMutation = useMutation({
    mutationFn: async () => {
      if (!hospitalId) throw new Error("Hospital profile not identified.");
      if (!exceptionDate) throw new Error("Please select a date for the facility closure.");
      return appointmentService.createHospitalCalendarException(hospitalId, {
        exceptionDate,
        reason: exceptionReason || "Facility Closure / Holiday",
        exceptionType,
        isClosed: true,
      });
    },
    onSuccess: () => {
      setExceptionDate("");
      setExceptionReason("");
      setCalendarError(null);
      void qc.invalidateQueries({ queryKey: ["hospital-calendar-exceptions", hospitalId] });
    },
    onError: (err: any) => {
      setCalendarError(err.message || "Failed to record calendar exception.");
    },
  });

  // Delete Calendar Exception Mutation
  const deleteExceptionMutation = useMutation({
    mutationFn: (exceptionId: string) => appointmentService.deleteHospitalCalendarException(exceptionId),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ["hospital-calendar-exceptions", hospitalId] });
    },
  });

  const filteredAppointments = appointments.filter((appt: any) => {
    const doctorName = appt.doctorName || appt.doctor?.name || "";
    const patientName = appt.patientName || appt.patient?.name || "";
    const reason = appt.reason || "";
    const matchesSearch =
      doctorName.toLowerCase().includes(searchTerm.toLowerCase()) ||
      patientName.toLowerCase().includes(searchTerm.toLowerCase()) ||
      reason.toLowerCase().includes(searchTerm.toLowerCase());
    const matchesStatus =
      statusFilter === "all" ||
      (appt.status && appt.status.toLowerCase() === statusFilter.toLowerCase());
    return matchesSearch && matchesStatus;
  });

  return (
    <div className="mx-auto max-w-7xl space-y-8">
      {/* Header */}
      <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between rounded-2xl border border-slate-200 bg-white p-6 shadow-xs">
        <div>
          <div className="inline-flex items-center gap-1.5 rounded-full bg-emerald-50 px-3 py-1 text-xs font-semibold text-emerald-800 border border-emerald-200/80 mb-2">
            <CalendarDays className="h-3.5 w-3.5 text-emerald-700" />
            Outpatient & Inpatient Consultations
          </div>
          <h1 className="text-2xl font-black text-slate-900 tracking-tight">Facility Appointments</h1>
          <p className="text-xs text-slate-500 mt-1">
            Institutional schedule overview across affiliated clinical departments and practitioners.
          </p>
        </div>

        <div className="flex items-center gap-2">
          <button
            onClick={() => setActiveTab("appointments")}
            className={`rounded-xl px-3.5 py-2 text-xs font-semibold transition ${
              activeTab === "appointments"
                ? "bg-emerald-700 text-white shadow-xs"
                : "border border-slate-200 bg-slate-50 text-slate-700 hover:bg-slate-100"
            }`}
          >
            Appointments (<strong>{appointments.length}</strong>)
          </button>
          <button
            onClick={() => setActiveTab("calendar")}
            className={`rounded-xl px-3.5 py-2 text-xs font-semibold transition ${
              activeTab === "calendar"
                ? "bg-emerald-700 text-white shadow-xs"
                : "border border-slate-200 bg-slate-50 text-slate-700 hover:bg-slate-100"
            }`}
          >
            Calendar Exceptions (<strong>{calendarExceptionsQuery.data?.length ?? 0}</strong>)
          </button>
        </div>
      </div>

      {activeTab === "appointments" ? (
        <>
          {/* Filter and Search Bar */}
          <div className="flex flex-col sm:flex-row items-center gap-4 justify-between bg-white p-4 rounded-xl border border-slate-200">
            <div className="relative w-full sm:w-80">
              <Search className="absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
              <input
                type="text"
                placeholder="Search by practitioner, patient, or reason..."
                value={searchTerm}
                onChange={(e) => setSearchTerm(e.target.value)}
                className="w-full rounded-lg border border-slate-300 pl-9 pr-3 py-2 text-xs text-slate-900 focus:border-emerald-500 focus:outline-hidden"
              />
            </div>

            <div className="flex items-center gap-2 w-full sm:w-auto">
              <Filter className="h-4 w-4 text-slate-400" />
              <span className="text-xs font-medium text-slate-500">Status:</span>
              {(["all", "confirmed", "rescheduled", "pending", "completed", "cancelled"] as const).map((s) => (
                <button
                  key={s}
                  onClick={() => setStatusFilter(s)}
                  className={`rounded-lg px-2.5 py-1 text-xs font-semibold capitalize transition ${
                    statusFilter === s
                      ? "bg-emerald-700 text-white"
                      : "bg-slate-100 text-slate-600 hover:bg-slate-200"
                  }`}
                >
                  {s}
                </button>
              ))}
            </div>
          </div>

          {/* Appointments List */}
          {isLoading ? (
            <div className="space-y-4">
              <Skeleton className="h-24 rounded-2xl" />
              <Skeleton className="h-24 rounded-2xl" />
              <Skeleton className="h-24 rounded-2xl" />
            </div>
          ) : filteredAppointments.length === 0 ? (
            <div className="rounded-2xl border border-dashed border-slate-300 bg-white p-12 text-center">
              <Calendar className="mx-auto h-12 w-12 text-slate-300" />
              <h3 className="mt-3 text-sm font-bold text-slate-800">No scheduled appointments found</h3>
              <p className="mt-1 text-xs text-slate-500 max-w-sm mx-auto">
                {appointments.length === 0
                  ? "No scheduled consultations have been booked for staff physicians at this facility yet."
                  : "No appointments match your active filter."}
              </p>
            </div>
          ) : (
            <div className="space-y-3">
              {filteredAppointments.map((appt: any) => {
                const statusStr = (appt.status || "CONFIRMED").toUpperCase();
                return (
                  <div
                    key={appt.id}
                    className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs flex flex-col md:flex-row md:items-center md:justify-between gap-4 hover:border-slate-300 transition"
                  >
                    <div className="flex items-start gap-4">
                      <div className="grid h-12 w-12 place-items-center rounded-xl bg-emerald-50 text-emerald-700 shrink-0 border border-emerald-100">
                        <CalendarDays className="h-6 w-6" />
                      </div>

                      <div>
                        <div className="flex flex-wrap items-center gap-2">
                          <h3 className="font-bold text-slate-900 text-sm">
                            {appt.reason || "General Clinical Consultation"}
                          </h3>
                          <span
                            className={`rounded-full px-2.5 py-0.5 text-2xs font-bold uppercase tracking-wider ${
                              statusStr === "CONFIRMED"
                                ? "bg-emerald-50 text-emerald-800 border border-emerald-200"
                                : statusStr === "RESCHEDULED"
                                ? "bg-indigo-50 text-indigo-800 border border-indigo-200"
                                : statusStr === "COMPLETED"
                                ? "bg-sky-50 text-sky-800 border border-sky-200"
                                : statusStr === "CANCELLED"
                                ? "bg-red-50 text-red-800 border border-red-200"
                                : "bg-amber-50 text-amber-800 border border-amber-200"
                            }`}
                          >
                            {statusStr}
                          </span>
                        </div>

                        <div className="mt-2 flex flex-wrap items-center gap-4 text-xs text-slate-600">
                          <span className="inline-flex items-center gap-1">
                            <Stethoscope className="h-3.5 w-3.5 text-slate-400" />
                            Dr. {appt.doctorName || "Staff Clinician"}
                          </span>
                          <span className="inline-flex items-center gap-1">
                            <User className="h-3.5 w-3.5 text-slate-400" />
                            Patient: {appt.patientName || "Confidential Patient"}
                          </span>
                          <span className="inline-flex items-center gap-1">
                            <Clock className="h-3.5 w-3.5 text-slate-400" />
                            {appt.date} at {appt.time}
                          </span>
                        </div>
                      </div>
                    </div>

                    <div className="text-right shrink-0">
                      <span className="text-2xs font-mono text-slate-400">
                        Ref: {appt.id.slice(0, 8)}
                      </span>
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </>
      ) : (
        /* Hospital Calendar Exceptions View */
        <div className="space-y-6">
          <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-xs space-y-5">
            <div>
              <h2 className="text-sm font-bold text-slate-900">Facility Closures & Calendar Exceptions</h2>
              <p className="text-xs text-slate-500">
                Configure facility holidays, maintenance days, and closure exceptions to prevent outpatient bookings and rescheduling.
              </p>
            </div>

            {calendarError && (
              <div className="rounded-xl bg-rose-50 border border-rose-200 p-3 text-xs font-semibold text-rose-900 flex items-center gap-2">
                <AlertCircle className="h-4 w-4 text-rose-600 shrink-0" />
                <span>{calendarError}</span>
              </div>
            )}

            {/* Add Facility Closure Form */}
            <div className="flex flex-col sm:flex-row items-end gap-3 p-4 rounded-xl bg-slate-50 border border-slate-200">
              <div className="w-full sm:w-48">
                <label className="block text-2xs font-semibold text-slate-600 mb-1">Closure Date</label>
                <input
                  type="date"
                  value={exceptionDate}
                  onChange={(e) => setExceptionDate(e.target.value)}
                  className="w-full rounded-lg border border-slate-300 px-3 py-1.5 text-xs text-slate-900 focus:border-emerald-500 focus:outline-none"
                />
              </div>
              <div className="w-full sm:w-40">
                <label className="block text-2xs font-semibold text-slate-600 mb-1">Exception Type</label>
                <select
                  value={exceptionType}
                  onChange={(e) => setExceptionType(e.target.value)}
                  className="w-full rounded-lg border border-slate-300 px-3 py-1.5 text-xs text-slate-900 focus:border-emerald-500 focus:outline-none"
                >
                  <option value="CLOSURE">Facility Closure</option>
                  <option value="HOLIDAY">Public / National Holiday</option>
                  <option value="MAINTENANCE">Facility Maintenance</option>
                </select>
              </div>
              <div className="w-full sm:flex-1">
                <label className="block text-2xs font-semibold text-slate-600 mb-1">Reason / Description</label>
                <input
                  type="text"
                  placeholder="e.g. National Holiday, Facility Deep Cleaning"
                  value={exceptionReason}
                  onChange={(e) => setExceptionReason(e.target.value)}
                  className="w-full rounded-lg border border-slate-300 px-3 py-1.5 text-xs text-slate-900 focus:border-emerald-500 focus:outline-none"
                />
              </div>
              <Button
                size="sm"
                onClick={() => addExceptionMutation.mutate()}
                isLoading={addExceptionMutation.isPending}
                disabled={!exceptionDate}
                className="shrink-0 bg-emerald-700 hover:bg-emerald-800"
              >
                <Plus className="h-3.5 w-3.5 mr-1" />
                Add Exception
              </Button>
            </div>

            {/* List of active exceptions */}
            <div className="space-y-2">
              <h3 className="text-xs font-bold uppercase tracking-wider text-slate-500">
                Registered Hospital Calendar Exceptions
              </h3>
              {calendarExceptionsQuery.isLoading ? (
                <Skeleton className="h-16 rounded-xl" />
              ) : !calendarExceptionsQuery.data?.length ? (
                <div className="rounded-xl border border-dashed border-slate-200 p-8 text-center text-xs text-slate-400">
                  No facility closure dates or calendar exceptions registered.
                </div>
              ) : (
                <div className="divide-y divide-slate-100 rounded-xl border border-slate-200 overflow-hidden">
                  {calendarExceptionsQuery.data.map((item) => (
                    <div key={item.id} className="flex items-center justify-between p-3.5 bg-white hover:bg-slate-50 text-xs">
                      <div className="flex items-center gap-3">
                        <span className="font-bold text-slate-900">{item.exceptionDate}</span>
                        <span className="rounded-full bg-slate-100 px-2 py-0.5 text-2xs font-bold text-slate-700 border border-slate-200">
                          {item.exceptionType}
                        </span>
                        <span className="text-slate-600">{item.reason || "Facility Closed"}</span>
                        <span className="rounded-full bg-rose-50 px-2 py-0.5 text-2xs font-bold text-rose-700 border border-rose-200">
                          Closed
                        </span>
                      </div>
                      <button
                        onClick={() => deleteExceptionMutation.mutate(item.id)}
                        disabled={deleteExceptionMutation.isPending}
                        className="p-1.5 text-slate-400 hover:text-rose-600 rounded-lg hover:bg-rose-50 transition"
                        title="Remove Exception"
                      >
                        <Trash2 className="h-4 w-4" />
                      </button>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
