"use client";

import { useCallback, useEffect, useState } from "react";
import { CalendarClock, PlusCircle, RefreshCw, Scissors, ShieldAlert } from "lucide-react";
import {
  otService,
  type OperationTheatre,
  type SurgerySchedule,
} from "@/services/phase20-ops.service";
import {
  KpiCard,
  PageHeader,
  SectionCard,
  StatusPill,
  WorkspaceErrorBoundary,
} from "@/components/ui/enterprise";

const field = (obj: any, camel: string, snake: string) => obj?.[camel] ?? obj?.[snake];

export default function HospitalOperationTheatrePage() {
  const [theatres, setTheatres] = useState<OperationTheatre[]>([]);
  const [surgeries, setSurgeries] = useState<SurgerySchedule[]>([]);
  const [loading, setLoading] = useState(true);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [successMsg, setSuccessMsg] = useState<string | null>(null);

  // Theatre form
  const [otName, setOtName] = useState("");
  const [otCode, setOtCode] = useState("");
  const [otType, setOtType] = useState("GENERAL");
  const [otEquipment, setOtEquipment] = useState("Anesthesia Workstation, Surgical Light, Ventilator");

  // Surgery schedule form
  const [theatreId, setTheatreId] = useState("");
  const [patientId, setPatientId] = useState("");
  const [surgeonId, setSurgeonId] = useState("");
  const [consentId, setConsentId] = useState("");
  const [procedureName, setProcedureName] = useState("");
  const [scheduledStart, setScheduledStart] = useState("");
  const [scheduledEnd, setScheduledEnd] = useState("");
  const [priority, setPriority] = useState("ELECTIVE");

  const loadData = useCallback(async () => {
    setLoading(true);
    setErrorMsg(null);
    try {
      const [tList, sList] = await Promise.all([otService.listTheatres(), otService.listSurgeries()]);
      setTheatres(tList);
      setSurgeries(sList);
      if (!theatreId && tList.length > 0) setTheatreId(tList[0].id);
    } catch (err: any) {
      setErrorMsg(err?.message || "Failed to load Operation Theatre schedules.");
    } finally {
      setLoading(false);
    }
  }, [theatreId]);

  useEffect(() => {
    void loadData();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const handleCreateTheatre = async (e: React.FormEvent) => {
    e.preventDefault();
    setErrorMsg(null);
    setSuccessMsg(null);
    try {
      await otService.createTheatre({
        name: otName,
        theatreCode: otCode,
        theatreType: otType,
        equipmentInventory: otEquipment
          .split(",")
          .map((s) => s.trim())
          .filter(Boolean)
          .map((name) => ({ name })),
      });
      setOtName("");
      setOtCode("");
      setSuccessMsg("Operation Theatre registered successfully.");
      await loadData();
    } catch (err: any) {
      setErrorMsg(err?.message || "Could not create Operation Theatre.");
    }
  };

  const handleScheduleSurgery = async (e: React.FormEvent) => {
    e.preventDefault();
    setErrorMsg(null);
    setSuccessMsg(null);
    try {
      await otService.scheduleSurgery({
        operationTheatreId: theatreId,
        patientId,
        leadSurgeonId: surgeonId,
        consentId: consentId || undefined,
        procedureName,
        scheduledStart,
        scheduledEnd,
        priority,
      });
      setProcedureName("");
      setSuccessMsg("Surgery scheduled with conflict protection.");
      await loadData();
    } catch (err: any) {
      setErrorMsg(err?.message || "Could not schedule surgery.");
    }
  };

  const handleTransition = async (s: SurgerySchedule, nextStatus: string) => {
    setErrorMsg(null);
    setSuccessMsg(null);
    try {
      await otService.transitionSurgery(s.id, nextStatus, undefined, s.version);
      setSuccessMsg(`Surgery transitioned to ${nextStatus}.`);
      await loadData();
    } catch (err: any) {
      setErrorMsg(err?.message || "Failed to transition surgery.");
    }
  };

  const activeCount = surgeries.filter((s) => !["COMPLETED", "CANCELLED"].includes(s.status)).length;
  const inProgressCount = surgeries.filter((s) => s.status === "IN_THEATRE").length;

  return (
    <WorkspaceErrorBoundary fallbackTitle="Operation Theatre module encountered an unexpected error">
      <div className="space-y-6">
        <PageHeader
          eyebrow="Phase 20 • Surgical Operations"
          title="Operation Theatre & Surgery Scheduling"
          subtitle="Manage OT suites, equipment readiness, conflict-free surgical bookings, consent linkage, and pre/post-op transitions."
          breadcrumbs={[{ label: "Hospital", href: "/hospital/dashboard" }, { label: "Operation Theatres" }]}
          actions={
            <button
              type="button"
              onClick={() => void loadData()}
              className="inline-flex items-center gap-2 rounded-xl border border-purple-200 bg-white px-4 py-2 text-sm font-semibold text-[#4B0082] hover:bg-purple-50"
            >
              <RefreshCw className="h-4 w-4" />
              Refresh
            </button>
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
          <KpiCard label="Registered OTs" value={theatres.length} detail="Active surgical rooms" icon={Scissors} tone="info" />
          <KpiCard label="Active Schedules" value={activeCount} detail="Scheduled / Pre-Op / Post-Op" icon={CalendarClock} tone="neutral" />
          <KpiCard label="In Theatre Now" value={inProgressCount} detail="Live intraoperative cases" icon={Scissors} tone="warn" />
        </div>

        <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
          <SectionCard title="Register Operation Theatre" subtitle="Configure surgical suite & equipment checklist">
            <form onSubmit={handleCreateTheatre} className="space-y-3">
              <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                <input
                  required
                  placeholder="OT Name (e.g. Modular OT-1)"
                  value={otName}
                  onChange={(e) => setOtName(e.target.value)}
                  className="rounded-xl border border-purple-200 px-3 py-2 text-sm"
                />
                <input
                  required
                  placeholder="Theatre Code (e.g. OT-101)"
                  value={otCode}
                  onChange={(e) => setOtCode(e.target.value)}
                  className="rounded-xl border border-purple-200 px-3 py-2 text-sm"
                />
              </div>
              <input
                placeholder="Theatre Type (e.g. GENERAL, CARDIAC, ORTHO)"
                value={otType}
                onChange={(e) => setOtType(e.target.value)}
                className="w-full rounded-xl border border-purple-200 px-3 py-2 text-sm"
              />
              <input
                placeholder="Comma-separated equipment"
                value={otEquipment}
                onChange={(e) => setOtEquipment(e.target.value)}
                className="w-full rounded-xl border border-purple-200 px-3 py-2 text-sm"
              />
              <button
                type="submit"
                className="inline-flex items-center gap-2 rounded-xl bg-gradient-to-r from-[#7000D8] to-[#5600B3] px-4 py-2 text-sm font-semibold text-white"
              >
                <PlusCircle className="h-4 w-4" />
                Add Operation Theatre
              </button>
            </form>
          </SectionCard>

          <SectionCard title="Schedule Surgery" subtitle="Checks room and surgeon overlap conflicts">
            <form onSubmit={handleScheduleSurgery} className="space-y-3">
              <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                <select
                  required
                  value={theatreId}
                  onChange={(e) => setTheatreId(e.target.value)}
                  className="rounded-xl border border-purple-200 px-3 py-2 text-sm"
                >
                  <option value="">Select OT Suite</option>
                  {theatres.map((t) => (
                    <option key={t.id} value={t.id}>
                      {t.name} ({field(t, "theatreCode", "theatre_code")})
                    </option>
                  ))}
                </select>
                <select
                  value={priority}
                  onChange={(e) => setPriority(e.target.value)}
                  className="rounded-xl border border-purple-200 px-3 py-2 text-sm"
                >
                  <option value="ELECTIVE">ELECTIVE</option>
                  <option value="URGENT">URGENT</option>
                  <option value="EMERGENCY">EMERGENCY</option>
                </select>
              </div>
              <input
                required
                placeholder="Patient Profile UUID"
                value={patientId}
                onChange={(e) => setPatientId(e.target.value)}
                className="w-full rounded-xl border border-purple-200 px-3 py-2 text-sm"
              />
              <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                <input
                  required
                  placeholder="Lead Surgeon Profile UUID"
                  value={surgeonId}
                  onChange={(e) => setSurgeonId(e.target.value)}
                  className="rounded-xl border border-purple-200 px-3 py-2 text-sm"
                />
                <input
                  placeholder="Consent UUID (optional)"
                  value={consentId}
                  onChange={(e) => setConsentId(e.target.value)}
                  className="rounded-xl border border-purple-200 px-3 py-2 text-sm"
                />
              </div>
              <input
                required
                placeholder="Procedure Name"
                value={procedureName}
                onChange={(e) => setProcedureName(e.target.value)}
                className="w-full rounded-xl border border-purple-200 px-3 py-2 text-sm"
              />
              <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                <input
                  required
                  type="datetime-local"
                  value={scheduledStart}
                  onChange={(e) => setScheduledStart(e.target.value)}
                  className="rounded-xl border border-purple-200 px-3 py-2 text-sm"
                />
                <input
                  required
                  type="datetime-local"
                  value={scheduledEnd}
                  onChange={(e) => setScheduledEnd(e.target.value)}
                  className="rounded-xl border border-purple-200 px-3 py-2 text-sm"
                />
              </div>
              <button
                type="submit"
                className="inline-flex items-center gap-2 rounded-xl bg-gradient-to-r from-[#7000D8] to-[#5600B3] px-4 py-2 text-sm font-semibold text-white"
              >
                <PlusCircle className="h-4 w-4" />
                Schedule Surgery
              </button>
            </form>
          </SectionCard>
        </div>

        <SectionCard title="Surgical Schedule Board" subtitle="SCHEDULED → PRE_OP → IN_THEATRE → POST_OP → COMPLETED transitions">
          {loading ? (
            <p className="text-sm text-[#6B5B8E]">Loading surgical schedules...</p>
          ) : surgeries.length === 0 ? (
            <p className="text-sm text-[#6B5B8E]">No surgical cases scheduled yet.</p>
          ) : (
            <div className="space-y-3">
              {surgeries.map((s) => (
                <div
                  key={s.id}
                  className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-purple-100 bg-purple-50/40 p-4"
                >
                  <div className="space-y-1">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="font-semibold text-[#17132B]">
                        {field(s, "procedureName", "procedure_name")}
                      </span>
                      <StatusPill status={s.status} />
                      <StatusPill status={s.priority} tone={s.priority === "EMERGENCY" ? "danger" : "info"} />
                    </div>
                    <p className="text-xs text-[#5F5282]">
                      Start: {String(field(s, "scheduledStart", "scheduled_start"))} • End:{" "}
                      {String(field(s, "scheduledEnd", "scheduled_end"))}
                    </p>
                  </div>
                  <div className="flex flex-wrap gap-2">
                    {s.status === "SCHEDULED" && (
                      <button
                        type="button"
                        onClick={() => void handleTransition(s, "PRE_OP")}
                        className="rounded-lg border border-purple-200 bg-white px-3 py-1.5 text-xs font-semibold text-[#4B0082] hover:bg-purple-50"
                      >
                        Move to Pre-Op
                      </button>
                    )}
                    {s.status === "PRE_OP" && (
                      <button
                        type="button"
                        onClick={() => void handleTransition(s, "IN_THEATRE")}
                        className="rounded-lg bg-[#7000D8] px-3 py-1.5 text-xs font-semibold text-white"
                      >
                        Start In-Theatre
                      </button>
                    )}
                    {s.status === "IN_THEATRE" && (
                      <button
                        type="button"
                        onClick={() => void handleTransition(s, "POST_OP")}
                        className="rounded-lg bg-[#7000D8] px-3 py-1.5 text-xs font-semibold text-white"
                      >
                        Move to Post-Op
                      </button>
                    )}
                    {s.status === "POST_OP" && (
                      <button
                        type="button"
                        onClick={() => void handleTransition(s, "COMPLETED")}
                        className="rounded-lg bg-emerald-600 px-3 py-1.5 text-xs font-semibold text-white"
                      >
                        Complete Surgery
                      </button>
                    )}
                  </div>
                </div>
              ))}
            </div>
          )}
        </SectionCard>
      </div>
    </WorkspaceErrorBoundary>
  );
}
