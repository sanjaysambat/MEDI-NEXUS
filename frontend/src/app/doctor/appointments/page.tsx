"use client";

import { useState } from "react";
import Link from "next/link";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import {
  Calendar,
  Clock,
  Video,
  User,
  Stethoscope,
  FileText,
  AlertCircle,
  ExternalLink,
  ChevronRight,
} from "lucide-react";
import { appointmentService } from "@/services/appointment.service";
import { telemedicineService } from "@/services/telemedicine.service";
import type { AppointmentDetail } from "@/types";
import { Tabs } from "@/components/ui/tabs";
import { CancelModal } from "@/components/appointments/cancel-modal";
import { AppointmentStatusBadge } from "@/components/appointments/status-badge";
import { Skeleton } from "@/components/ui/skeleton";
import { EmptyState } from "@/components/ui/states";
import { Modal } from "@/components/ui/modal";
import { Button } from "@/components/ui/button";
import { PatientWorkspaceModal } from "@/components/doctor/patient-workspace-modal";

export default function DoctorAppointmentsPage() {
  const qc = useQueryClient();
  const [activeTab, setActiveTab] = useState("today");
  const [cancelId, setCancelId] = useState<string | null>(null);
  const [completeId, setCompleteId] = useState<string | null>(null);
  const [completionNotes, setCompletionNotes] = useState("");
  const [selectedApptForWorkspace, setSelectedApptForWorkspace] = useState<AppointmentDetail | null>(null);

  const todayStr = new Date().toISOString().split("T")[0];

  // Query appointments strictly scoped to the authenticated doctor
  const {
    data: allAppointments = [],
    isLoading,
    isError,
    refetch,
  } = useQuery({
    queryKey: ["doctor-appointments-queue"],
    queryFn: () => appointmentService.listDoctorAppointments(),
  });

  // Filter based on active tab
  const appointments = allAppointments.filter((appt) => {
    if (activeTab === "today") {
      return (
        appt.date === todayStr &&
        ["PENDING", "CONFIRMED", "CHECKED_IN", "IN_PROGRESS"].includes(appt.status)
      );
    }
    if (activeTab === "upcoming") {
      return ["PENDING", "CONFIRMED"].includes(appt.status);
    }
    if (activeTab === "completed") {
      return appt.status === "COMPLETED";
    }
    if (activeTab === "cancelled") {
      return appt.status === "CANCELLED";
    }
    return true; // "all"
  });

  const { mutateAsync: cancelAppt, isPending: isCancelling } = useMutation({
    mutationFn: (id: string) => appointmentService.cancel(id, "Cancelled by practitioner"),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ["doctor-appointments-queue"] });
      void qc.invalidateQueries({ queryKey: ["doctor-appointments-dashboard"] });
    },
  });

  const { mutateAsync: confirmAppt, isPending: isConfirming } = useMutation({
    mutationFn: (id: string) => appointmentService.updateStatus(id, "CONFIRMED"),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ["doctor-appointments-queue"] });
      void qc.invalidateQueries({ queryKey: ["doctor-appointments-dashboard"] });
    },
  });

  const { mutateAsync: checkInAppt, isPending: isCheckingIn } = useMutation({
    mutationFn: (id: string) => appointmentService.checkIn(id),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ["doctor-appointments-queue"] });
      void qc.invalidateQueries({ queryKey: ["doctor-appointments-dashboard"] });
    },
  });

  const { mutateAsync: completeAppt, isPending: isCompleting } = useMutation({
    mutationFn: ({ id, notes }: { id: string; notes?: string }) =>
      appointmentService.complete(id, notes ? { doctorNotes: notes } : undefined),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ["doctor-appointments-queue"] });
      void qc.invalidateQueries({ queryKey: ["doctor-appointments-dashboard"] });
      setCompleteId(null);
      setCompletionNotes("");
    },
  });

  const handleCancelConfirm = async () => {
    if (cancelId) {
      await cancelAppt(cancelId);
      setCancelId(null);
    }
  };

  const handleCompleteSubmit = async () => {
    if (completeId) {
      await completeAppt({ id: completeId, notes: completionNotes });
    }
  };

  const tabs = [
    { key: "today", label: "Today's Queue" },
    { key: "upcoming", label: "Upcoming" },
    { key: "all", label: "All Consultations" },
    { key: "completed", label: "Completed" },
    { key: "cancelled", label: "Cancelled" },
  ];

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-2xl font-bold text-slate-900 tracking-tight">
            Consultations & Appointments
          </h1>
          <p className="text-sm text-slate-600">
            Review patient appointments, conduct encounters, and document clinical notes.
          </p>
        </div>
        <Link
          href="/doctor/schedule"
          className="inline-flex items-center gap-1.5 rounded-xl border border-slate-200 bg-white px-4 py-2 text-xs font-semibold text-slate-700 shadow-xs hover:bg-slate-50 transition shrink-0"
        >
          <Clock className="h-4 w-4 text-slate-500" />
          <span>Working Hours & Schedule</span>
        </Link>
      </div>

      {/* Error Banner */}
      {isError && (
        <div className="rounded-xl bg-rose-50 border border-rose-200 p-4 text-xs font-semibold text-rose-900 flex items-center justify-between">
          <div className="flex items-center gap-2">
            <AlertCircle className="h-4 w-4 text-rose-600 shrink-0" />
            <span>Unable to load clinical appointments from server.</span>
          </div>
          <button
            type="button"
            onClick={() => refetch()}
            className="rounded-lg bg-rose-100 px-3 py-1 text-xs text-rose-800 hover:bg-rose-200 transition"
          >
            Retry
          </button>
        </div>
      )}

      {/* Main Appointments Container */}
      <div className="rounded-2xl border border-slate-200 bg-white shadow-xs overflow-hidden">
        <Tabs
          tabs={tabs}
          active={activeTab}
          onChange={setActiveTab}
          className="px-6 border-b border-slate-100"
        />

        <div className="p-6">
          {isLoading ? (
            <div className="grid md:grid-cols-2 gap-4">
              <Skeleton className="h-48 rounded-xl" />
              <Skeleton className="h-48 rounded-xl" />
            </div>
          ) : !appointments.length ? (
            <EmptyState
              title="No consultations found"
              body={`You have no patient consultations under the "${tabs.find((t) => t.key === activeTab)?.label}" filter.`}
            />
          ) : (
            <div className="grid lg:grid-cols-2 gap-6">
              {appointments.map((appt) => {
                const isTelemed = appt.appointmentType === "TELEMEDICINE";
                const displayName =
                  appt.patientName || (appt.patientUserId ? `Patient ID: ${appt.patientUserId.slice(0, 8)}…` : "Patient");

                return (
                  <div
                    key={appt.id}
                    className="bg-white rounded-xl shadow-xs border border-slate-200/80 p-5 flex flex-col gap-4 hover:border-slate-300 transition-colors"
                  >
                    {/* Header: Patient Info & Status */}
                    <div className="flex justify-between items-start">
                      <div className="flex items-center gap-3">
                        <div className="w-10 h-10 rounded-lg bg-sky-50 flex items-center justify-center text-sky-700 border border-sky-100/80 shrink-0">
                          {isTelemed ? <Video className="w-5 h-5 text-indigo-600" /> : <User className="w-5 h-5" />}
                        </div>
                        <div>
                          <h3 className="font-bold text-slate-900 text-base">
                            {displayName}
                          </h3>
                          <div className="flex items-center gap-2 text-xs text-slate-500 mt-0.5">
                            <span className="capitalize">{appt.appointmentType.replace("_", " ").toLowerCase()}</span>
                            <span>·</span>
                            <span>ID #{appt.id.slice(0, 8)}</span>
                          </div>
                        </div>
                      </div>
                      <AppointmentStatusBadge status={appt.status} />
                    </div>

                    {/* Schedule Details Box */}
                    <div className="grid grid-cols-2 gap-3 p-3 bg-slate-50 rounded-xl border border-slate-100 text-xs">
                      <div className="flex items-center gap-2 text-slate-800">
                        <Calendar className="w-4 h-4 text-slate-400 shrink-0" />
                        <span>{appt.date}</span>
                      </div>
                      <div className="flex items-center gap-2 text-slate-800">
                        <Clock className="w-4 h-4 text-slate-400 shrink-0" />
                        <span>
                          {appt.time} {appt.endTime ? `- ${appt.endTime}` : ""}
                        </span>
                      </div>
                    </div>

                    {/* Reason / Notes */}
                    {appt.reason && (
                      <div className="text-xs">
                        <span className="font-semibold text-slate-700">Reason:</span>{" "}
                        <span className="text-slate-600">{appt.reason}</span>
                      </div>
                    )}

                    {appt.patientNotes && (
                      <div className="text-xs bg-amber-50/60 p-2.5 rounded-lg border border-amber-100/80 text-amber-900">
                        <span className="font-semibold">Patient Note:</span> {appt.patientNotes}
                      </div>
                    )}

                    {/* Action Toolbar */}
                    <div className="flex flex-wrap items-center gap-2 mt-auto pt-3 border-t border-slate-100">
                      {/* Primary Workspace Trigger */}
                      <button
                        type="button"
                        onClick={() => setSelectedApptForWorkspace(appt)}
                        className="inline-flex items-center gap-1.5 rounded-lg bg-sky-700 px-3 py-1.5 text-xs font-semibold text-white shadow-xs hover:bg-sky-800 transition"
                      >
                        <Stethoscope className="h-3.5 w-3.5" />
                        <span>Patient Workspace & Notes</span>
                      </button>

                      {/* Telemedicine Launcher */}
                      {isTelemed && (
                        <button
                          type="button"
                          onClick={() => setSelectedApptForWorkspace(appt)}
                          className="inline-flex items-center gap-1 rounded-lg border border-indigo-200 bg-indigo-50 px-2.5 py-1.5 text-xs font-semibold text-indigo-700 hover:bg-indigo-100 transition"
                        >
                          <Video className="h-3.5 w-3.5" />
                          <span>Video Room</span>
                        </button>
                      )}

                      {/* Lifecycle Transitions */}
                      {appt.status === "PENDING" && (
                        <Button
                          size="sm"
                          variant="secondary"
                          onClick={() => confirmAppt(appt.id)}
                          isLoading={isConfirming}
                        >
                          Confirm
                        </Button>
                      )}

                      {appt.status === "CONFIRMED" && (
                        <Button
                          size="sm"
                          variant="secondary"
                          onClick={() => checkInAppt(appt.id)}
                          isLoading={isCheckingIn}
                        >
                          Check-In
                        </Button>
                      )}

                      {["CHECKED_IN", "IN_PROGRESS"].includes(appt.status) && (
                        <Button
                          size="sm"
                          variant="primary"
                          onClick={() => {
                            setCompleteId(appt.id);
                            setCompletionNotes(appt.doctorNotes || "");
                          }}
                        >
                          Complete
                        </Button>
                      )}

                      {["PENDING", "CONFIRMED"].includes(appt.status) && (
                        <button
                          type="button"
                          onClick={() => setCancelId(appt.id)}
                          className="rounded-lg px-2.5 py-1.5 text-xs font-semibold text-rose-700 hover:bg-rose-50 transition ml-auto"
                        >
                          Cancel
                        </button>
                      )}
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </div>
      </div>

      {/* Patient Workspace & Clinical Notes Modal */}
      {selectedApptForWorkspace && (
        <PatientWorkspaceModal
          open={Boolean(selectedApptForWorkspace)}
          onClose={() => setSelectedApptForWorkspace(null)}
          appointment={selectedApptForWorkspace}
          patientId={selectedApptForWorkspace.patientId || selectedApptForWorkspace.patientUserId}
        />
      )}

      {/* Cancel Modal */}
      <CancelModal
        open={Boolean(cancelId)}
        onClose={() => setCancelId(null)}
        onConfirm={handleCancelConfirm}
        isLoading={isCancelling}
      />

      {/* Appointment Complete Modal */}
      <Modal
        open={Boolean(completeId)}
        onClose={() => setCompleteId(null)}
        title="Complete Clinical Consultation"
      >
        <div className="space-y-4 text-xs">
          <p className="text-slate-600">
            Conclude this consultation encounter. Optional consultation notes can be recorded below, or formal structured encounter notes can be authored inside the Patient Workspace.
          </p>
          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">
              Practitioner Summary / Consultation Notes
            </label>
            <textarea
              value={completionNotes}
              onChange={(e) => setCompletionNotes(e.target.value)}
              placeholder="Clinical summary, follow-up instructions, prescription references…"
              rows={4}
              className="w-full rounded-xl border border-slate-300 p-3 text-xs text-slate-900 focus:border-sky-500 focus:outline-none resize-none"
            />
          </div>
          <div className="flex justify-end gap-3 pt-4 border-t border-slate-100">
            <Button variant="ghost" onClick={() => setCompleteId(null)} disabled={isCompleting}>
              Cancel
            </Button>
            <Button onClick={handleCompleteSubmit} isLoading={isCompleting}>
              Mark Completed
            </Button>
          </div>
        </div>
      </Modal>
    </div>
  );
}
