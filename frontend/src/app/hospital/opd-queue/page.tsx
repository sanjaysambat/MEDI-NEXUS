"use client";

import { useCallback, useEffect, useState } from "react";
import { ArrowRightCircle, CheckCircle2, ListOrdered, RefreshCw, ShieldAlert } from "lucide-react";
import { opdQueueService, type OpdQueueEntry } from "@/services/phase20-ops.service";
import {
  KpiCard,
  PageHeader,
  SectionCard,
  StatusPill,
  WorkspaceErrorBoundary,
} from "@/components/ui/enterprise";

const field = (obj: any, camel: string, snake: string) => obj?.[camel] ?? obj?.[snake];

export default function HospitalOpdQueuePage() {
  const [entries, setEntries] = useState<OpdQueueEntry[]>([]);
  const [loading, setLoading] = useState(true);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [successMsg, setSuccessMsg] = useState<string | null>(null);

  const [appointmentId, setAppointmentId] = useState("");
  const [priorityLevel, setPriorityLevel] = useState<"ROUTINE" | "PRIORITY" | "URGENT">("ROUTINE");
  const [priorityJustification, setPriorityJustification] = useState("");
  const [doctorIdFilter, setDoctorIdFilter] = useState("");

  const loadQueue = useCallback(async () => {
    setLoading(true);
    setErrorMsg(null);
    try {
      const list = await opdQueueService.listQueue(doctorIdFilter || undefined);
      setEntries(list);
    } catch (err: any) {
      setErrorMsg(err?.message || "Failed to load OPD queue.");
    } finally {
      setLoading(false);
    }
  }, [doctorIdFilter]);

  useEffect(() => {
    void loadQueue();
  }, [loadQueue]);

  const handleCheckIn = async (e: React.FormEvent) => {
    e.preventDefault();
    setErrorMsg(null);
    setSuccessMsg(null);
    try {
      const created = await opdQueueService.checkInAppointment({
        appointmentId,
        priorityLevel,
        priorityJustification: priorityJustification || undefined,
      });
      setAppointmentId("");
      setPriorityJustification("");
      setSuccessMsg(`Token ${field(created, "tokenDisplay", "token_display")} generated.`);
      await loadQueue();
    } catch (err: any) {
      setErrorMsg(err?.message || "OPD check-in failed.");
    }
  };

  const handleCallNext = async () => {
    setErrorMsg(null);
    setSuccessMsg(null);
    try {
      const called = await opdQueueService.callNext(doctorIdFilter || undefined);
      setSuccessMsg(`Called token ${field(called, "tokenDisplay", "token_display")}.`);
      await loadQueue();
    } catch (err: any) {
      setErrorMsg(err?.message || "Unable to call next patient.");
    }
  };

  const handleComplete = async (entryId: string) => {
    setErrorMsg(null);
    setSuccessMsg(null);
    try {
      await opdQueueService.completeConsultation(entryId);
      setSuccessMsg("OPD consultation completed.");
      await loadQueue();
    } catch (err: any) {
      setErrorMsg(err?.message || "Failed to complete consultation.");
    }
  };

  const waiting = entries.filter((e) => e.status === "WAITING").length;
  const inConsultation = entries.filter((e) => e.status === "IN_CONSULTATION").length;

  return (
    <WorkspaceErrorBoundary fallbackTitle="OPD Queue workspace encountered an unexpected error">
      <div className="space-y-6">
        <PageHeader
          eyebrow="Phase 20 • Outpatient Operations"
          title="OPD Queue & Token Management"
          subtitle="Appointment-linked tokens, priority clinical justification, wait-time tracking, and call-next workflow."
          breadcrumbs={[{ label: "Hospital", href: "/hospital/dashboard" }, { label: "OPD Queue" }]}
          actions={
            <div className="flex flex-wrap gap-2">
              <button
                type="button"
                onClick={() => void handleCallNext()}
                className="inline-flex items-center gap-2 rounded-xl bg-gradient-to-r from-[#7000D8] to-[#5600B3] px-4 py-2 text-sm font-semibold text-white"
              >
                <ArrowRightCircle className="h-4 w-4" />
                Call Next Patient
              </button>
              <button
                type="button"
                onClick={() => void loadQueue()}
                className="inline-flex items-center gap-2 rounded-xl border border-purple-200 bg-white px-4 py-2 text-sm font-semibold text-[#4B0082]"
              >
                <RefreshCw className="h-4 w-4" />
                Refresh
              </button>
            </div>
          }
        />

        {errorMsg && (
          <div className="flex items-start gap-2 rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">
            <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0" />
            <span>{errorMsg}</span>
          </div>
        )}
        {successMsg && (
          <div className="rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-700">
            {successMsg}
          </div>
        )}

        <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
          <KpiCard label="Total Tokens Today" value={entries.length} detail="Issued for facility" icon={ListOrdered} tone="info" />
          <KpiCard label="Waiting" value={waiting} detail="In outpatient waiting area" icon={ListOrdered} tone="warn" />
          <KpiCard label="In Consultation" value={inConsultation} detail="Currently with clinician" icon={CheckCircle2} tone="ok" />
        </div>

        <SectionCard title="Check In Appointment & Issue Token" subtitle="Prevents duplicate tokens per appointment">
          <form onSubmit={handleCheckIn} className="grid grid-cols-1 gap-3 md:grid-cols-4">
            <input
              required
              placeholder="Appointment UUID"
              value={appointmentId}
              onChange={(e) => setAppointmentId(e.target.value)}
              className="rounded-xl border border-purple-200 px-3 py-2 text-sm"
            />
            <select
              value={priorityLevel}
              onChange={(e) => setPriorityLevel(e.target.value as "ROUTINE" | "PRIORITY" | "URGENT")}
              className="rounded-xl border border-purple-200 px-3 py-2 text-sm"
            >
              <option value="ROUTINE">ROUTINE</option>
              <option value="PRIORITY">PRIORITY</option>
              <option value="URGENT">URGENT</option>
            </select>
            <input
              placeholder="Clinical justification (required for PRIORITY/EMERGENCY)"
              value={priorityJustification}
              onChange={(e) => setPriorityJustification(e.target.value)}
              className="rounded-xl border border-purple-200 px-3 py-2 text-sm"
            />
            <button
              type="submit"
              className="rounded-xl bg-[#7000D8] px-4 py-2 text-sm font-semibold text-white"
            >
              Check In & Generate Token
            </button>
          </form>
        </SectionCard>

        <SectionCard
          title="Live OPD Queue Board"
          subtitle="Ordered by clinical priority (Emergency → Priority → Routine) then token sequence"
          actions={
            <input
              placeholder="Filter by Doctor Profile UUID"
              value={doctorIdFilter}
              onChange={(e) => setDoctorIdFilter(e.target.value)}
              className="rounded-xl border border-purple-200 px-3 py-1.5 text-xs"
            />
          }
        >
          {loading ? (
            <p className="text-sm text-[#6B5B8E]">Loading OPD queue...</p>
          ) : entries.length === 0 ? (
            <p className="text-sm text-[#6B5B8E]">No active tokens in queue.</p>
          ) : (
            <div className="space-y-2.5">
              {entries.map((item) => (
                <div
                  key={item.id}
                  className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-purple-100 bg-purple-50/40 p-3.5"
                >
                  <div className="flex flex-wrap items-center gap-3">
                    <span className="rounded-lg bg-[#7000D8] px-3 py-1 text-sm font-bold text-white">
                      {field(item, "tokenDisplay", "token_display")}
                    </span>
                    <StatusPill status={item.status} />
                    <StatusPill
                      status={field(item, "priorityLevel", "priority_level") || "ROUTINE"}
                      tone={
                        field(item, "priorityLevel", "priority_level") === "URGENT"
                          ? "danger"
                          : field(item, "priorityLevel", "priority_level") === "PRIORITY"
                            ? "warn"
                            : "neutral"
                      }
                    />
                    <span className="text-xs text-[#5F5282]">
                      Est. Wait: {field(item, "estimatedWaitMinutes", "estimated_wait_minutes") ?? 0} mins
                    </span>
                  </div>
                  {item.status === "IN_CONSULTATION" && (
                    <button
                      type="button"
                      onClick={() => void handleComplete(item.id)}
                      className="rounded-lg bg-emerald-600 px-3 py-1.5 text-xs font-semibold text-white"
                    >
                      Complete Consultation
                    </button>
                  )}
                </div>
              ))}
            </div>
          )}
        </SectionCard>
      </div>
    </WorkspaceErrorBoundary>
  );
}
