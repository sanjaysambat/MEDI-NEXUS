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

export default function DoctorOpdQueuePage() {
  const [entries, setEntries] = useState<OpdQueueEntry[]>([]);
  const [loading, setLoading] = useState(true);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [successMsg, setSuccessMsg] = useState<string | null>(null);

  const loadQueue = useCallback(async () => {
    setLoading(true);
    setErrorMsg(null);
    try {
      const list = await opdQueueService.listQueue();
      setEntries(list);
    } catch (err: any) {
      setErrorMsg(err?.message || "Failed to load your OPD consultation queue.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadQueue();
  }, [loadQueue]);

  const handleCallNext = async () => {
    setErrorMsg(null);
    setSuccessMsg(null);
    try {
      const next = await opdQueueService.callNext();
      setSuccessMsg(`Now consulting token ${field(next, "tokenDisplay", "token_display")}.`);
      await loadQueue();
    } catch (err: any) {
      setErrorMsg(err?.message || "Unable to call next patient.");
    }
  };

  const handleComplete = async (id: string) => {
    setErrorMsg(null);
    setSuccessMsg(null);
    try {
      await opdQueueService.completeConsultation(id);
      setSuccessMsg("Consultation marked complete.");
      await loadQueue();
    } catch (err: any) {
      setErrorMsg(err?.message || "Failed to complete consultation.");
    }
  };

  const waiting = entries.filter((e) => e.status === "WAITING").length;
  const active = entries.filter((e) => e.status === "IN_CONSULTATION").length;

  return (
    <WorkspaceErrorBoundary fallbackTitle="Doctor OPD Queue encountered an unexpected error">
      <div className="space-y-6">
        <PageHeader
          eyebrow="Phase 20 • Doctor OPD Console"
          title="My Outpatient Queue"
          subtitle="Call the next waiting patient, review priority justifications, and complete active consultations."
          breadcrumbs={[{ label: "Doctor", href: "/doctor/dashboard" }, { label: "OPD Queue" }]}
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
          <KpiCard label="Assigned Queue" value={entries.length} detail="Tokens linked to your clinic" icon={ListOrdered} tone="info" />
          <KpiCard label="Waiting" value={waiting} detail="Patients ready for call" icon={ListOrdered} tone="warn" />
          <KpiCard label="In Consultation" value={active} detail="Active encounter" icon={CheckCircle2} tone="ok" />
        </div>

        <SectionCard title="Patient Queue" subtitle="Priority-sorted outpatient tokens">
          {loading ? (
            <p className="text-sm text-[#6B5B8E]">Loading queue...</p>
          ) : entries.length === 0 ? (
            <p className="text-sm text-[#6B5B8E]">No patients currently checked into your queue.</p>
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
                    <StatusPill status={field(item, "priorityLevel", "priority_level") || "ROUTINE"} />
                    {(field(item, "priorityJustification", "priority_justification") as string) && (
                      <span className="text-xs text-[#4B0082]">
                        Note: {field(item, "priorityJustification", "priority_justification")}
                      </span>
                    )}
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
