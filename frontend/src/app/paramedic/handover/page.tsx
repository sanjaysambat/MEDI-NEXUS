"use client";

import { Suspense, useEffect, useState, useCallback } from "react";
import { useSearchParams } from "next/navigation";
import Link from "next/link";
import {
  FileText,
  Building2,
  CheckCircle2,
  Send,
  Save,
  AlertTriangle,
  Clock,
  Info,
  XCircle,
  Lock,
  History,
} from "lucide-react";
import {
  paramedicService,
  type FieldAssessmentRecord,
  type PersistedHospitalHandover,
} from "@/services/paramedic.service";
import { type EmergencyHospital } from "@/services/emergency.service";

function HandoverContent() {
  const searchParams = useSearchParams();
  const preselectedHospitalId = searchParams.get("hospitalId") || "";
  const preselectedAssessmentId = searchParams.get("assessmentId") || "";

  const [hospitals, setHospitals] = useState<EmergencyHospital[]>([]);
  const [assessments, setAssessments] = useState<FieldAssessmentRecord[]>([]);
  const [handovers, setHandovers] = useState<PersistedHospitalHandover[]>([]);
  const [loading, setLoading] = useState(true);

  // Selected persisted records
  const [activeHandover, setActiveHandover] = useState<PersistedHospitalHandover | null>(null);
  const [selectedAssessmentId, setSelectedAssessmentId] = useState(preselectedAssessmentId);
  const [selectedHospitalId, setSelectedHospitalId] = useState(preselectedHospitalId);
  const [receivingClinician, setReceivingClinician] = useState("");

  // SBAR (never pre-seeded with fabricated clinical scenarios)
  const [situation, setSituation] = useState("");
  const [background, setBackground] = useState("");
  const [assessment, setAssessment] = useState("");
  const [recommendation, setRecommendation] = useState("");

  const [busyAction, setBusyAction] = useState<string | null>(null);
  const [feedback, setFeedback] = useState<{ type: "success" | "error"; message: string } | null>(null);

  const hydrateFromHandover = useCallback((h: PersistedHospitalHandover) => {
    setActiveHandover(h);
    setSelectedAssessmentId(h.fieldAssessmentId);
    setSelectedHospitalId(h.receivingHospitalId);
    setReceivingClinician(h.receivingClinicianName || "");
    setSituation(h.situation);
    setBackground(h.background);
    setAssessment(h.assessment);
    setRecommendation(h.recommendation);
  }, []);

  const prefillFromAssessment = useCallback((a: FieldAssessmentRecord) => {
    setSelectedAssessmentId(a.id);
    if (a.destinationHospitalId && !selectedHospitalId) {
      setSelectedHospitalId(a.destinationHospitalId);
    }
    if (!situation.trim() && a.presentingComplaint) {
      setSituation(`Incident ${a.incidentReference}: ${a.presentingComplaint} (${a.incidentLocation || "Field response"}).`);
    }
    if (!background.trim()) {
      setBackground(
        `Allergies: ${a.allergiesSummary || "Unknown/Not documented"}. History: ${a.relevantHistorySummary || "Not documented"}.`
      );
    }
    if (!assessment.trim()) {
      const v0 = a.vitals[0];
      const vText = v0
        ? `Vitals HR ${v0.heartRate ?? "--"}, BP ${v0.systolicBp ?? "--"}/${v0.diastolicBp ?? "--"}, SpO2 ${v0.spo2 ?? "--"}%, RR ${v0.respiratoryRate ?? "--"}.`
        : "No numeric vitals attached.";
      setAssessment(
        `ESI-${a.esiLevel} (${a.triageRationale || "Assessed"}). ABCDE: A=${a.airwayStatus}, B=${a.breathingStatus}, C=${a.circulationStatus}, AVPU=${a.consciousnessAvpu}. ${vText} Interventions: ${a.interventionsSummary || "None documented"}.`
      );
    }
  }, [selectedHospitalId, situation, background, assessment]);

  const loadWorkspaceData = useCallback(async () => {
    setLoading(true);
    try {
      const [hospRes, assessRes, handoversRes] = await Promise.allSettled([
        paramedicService.getDestinationHospitals(),
        paramedicService.listFieldAssessments(),
        paramedicService.listHandovers(),
      ]);

      if (hospRes.status === "fulfilled") {
        setHospitals(hospRes.value);
        if (!selectedHospitalId && hospRes.value.length > 0) {
          setSelectedHospitalId(hospRes.value[0].id);
        }
      }
      if (assessRes.status === "fulfilled") {
        setAssessments(assessRes.value);
        if (preselectedAssessmentId) {
          const found = assessRes.value.find((a) => a.id === preselectedAssessmentId);
          if (found) prefillFromAssessment(found);
        }
      }
      if (handoversRes.status === "fulfilled") {
        setHandovers(handoversRes.value);
        if (preselectedAssessmentId && !activeHandover) {
          const matchedHandover = handoversRes.value.find((h) => h.fieldAssessmentId === preselectedAssessmentId);
          if (matchedHandover) hydrateFromHandover(matchedHandover);
        }
      }
    } finally {
      setLoading(false);
    }
  }, [preselectedAssessmentId, selectedHospitalId, activeHandover, prefillFromAssessment, hydrateFromHandover]);

  useEffect(() => {
    void loadWorkspaceData();
  }, [loadWorkspaceData]);

  const isMutableDraft = !activeHandover || activeHandover.status === "DRAFT";
  const currentStatus = activeHandover?.status || "DRAFT";

  const handleSaveDraft = async () => {
    if (!selectedAssessmentId) {
      setFeedback({ type: "error", message: "Select a persisted Field Assessment before saving an SBAR handover." });
      return;
    }
    if (!selectedHospitalId) {
      setFeedback({ type: "error", message: "Select a destination receiving emergency hospital." });
      return;
    }
    setBusyAction("SAVE");
    setFeedback(null);
    try {
      let saved: PersistedHospitalHandover;
      if (!activeHandover || activeHandover.status === "REJECTED") {
        saved = await paramedicService.createHandover({
          fieldAssessmentId: selectedAssessmentId,
          receivingHospitalId: selectedHospitalId,
          situation: situation.trim(),
          background: background.trim(),
          assessment: assessment.trim(),
          recommendation: recommendation.trim(),
          receivingClinicianName: receivingClinician.trim() || undefined,
        });
      } else {
        saved = await paramedicService.updateHandoverDraft(activeHandover.id, {
          receivingHospitalId: selectedHospitalId,
          situation: situation.trim(),
          background: background.trim(),
          assessment: assessment.trim(),
          recommendation: recommendation.trim(),
          receivingClinicianName: receivingClinician.trim() || undefined,
        });
      }
      hydrateFromHandover(saved);
      await loadWorkspaceData();
      setFeedback({
        type: "success",
        message: `Handover draft ${saved.handoverReference} persisted (${saved.status}). Not submitted to ED yet.`,
      });
    } catch (err: any) {
      setFeedback({ type: "error", message: err?.message || "Failed to save handover draft." });
    } finally {
      setBusyAction(null);
    }
  };

  const handleSubmitHandover = async () => {
    if (!selectedAssessmentId || !selectedHospitalId) {
      setFeedback({ type: "error", message: "Field assessment and receiving hospital are required." });
      return;
    }
    setBusyAction("SUBMIT");
    setFeedback(null);
    try {
      let draft = activeHandover;
      if (!draft || draft.status === "REJECTED") {
        draft = await paramedicService.createHandover({
          fieldAssessmentId: selectedAssessmentId,
          receivingHospitalId: selectedHospitalId,
          situation: situation.trim(),
          background: background.trim(),
          assessment: assessment.trim(),
          recommendation: recommendation.trim(),
          receivingClinicianName: receivingClinician.trim() || undefined,
        });
      } else if (draft.status === "DRAFT") {
        draft = await paramedicService.updateHandoverDraft(draft.id, {
          receivingHospitalId: selectedHospitalId,
          situation: situation.trim(),
          background: background.trim(),
          assessment: assessment.trim(),
          recommendation: recommendation.trim(),
          receivingClinicianName: receivingClinician.trim() || undefined,
        });
      }

      const submitted = await paramedicService.submitHandover(draft.id);
      hydrateFromHandover(submitted);
      await loadWorkspaceData();
      setFeedback({
        type: "success",
        message: `Handover ${submitted.handoverReference} submitted to internal Hospital ED Queue (awaiting hospital acknowledgement).`,
      });
    } catch (err: any) {
      setFeedback({ type: "error", message: err?.message || "Failed to submit SBAR handover." });
    } finally {
      setBusyAction(null);
    }
  };

  const selectedAssessmentObj = assessments.find((a) => a.id === selectedAssessmentId);

  return (
    <div className="space-y-6">
      {/* ── Page Header ── */}
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4 border-b border-slate-800 pb-4">
        <div>
          <div className="flex items-center gap-2">
            <FileText className="h-6 w-6 text-rose-500" />
            <h1 className="text-xl sm:text-2xl font-black text-white tracking-tight">
              Pre-Hospital Handover Pre-Notification (SBAR)
            </h1>
          </div>
          <p className="text-sm text-slate-400 mt-1">
            Persistent SBAR clinical handover transmitted to receiving MediNexus hospital emergency queue with ED acknowledgement tracking.
          </p>
        </div>

        {/* Truthful Status Badge */}
        <div className="flex flex-wrap items-center gap-2">
          {handovers.length > 0 && (
            <select
              value={activeHandover?.id || ""}
              onChange={(e) => {
                const match = handovers.find((h) => h.id === e.target.value);
                if (match) hydrateFromHandover(match);
                else {
                  setActiveHandover(null);
                  setSituation("");
                  setBackground("");
                  setAssessment("");
                  setRecommendation("");
                }
              }}
              className="bg-slate-950 border border-slate-700 rounded-xl px-3 py-2 text-xs text-slate-100"
            >
              <option value="">+ New SBAR Handover</option>
              {handovers.map((h) => (
                <option key={h.id} value={h.id}>
                  {h.handoverReference} · {h.status} · {h.receivingHospitalName || "Hospital"}
                </option>
              ))}
            </select>
          )}

          <span
            className={`text-xs font-bold px-3 py-1.5 rounded-xl border flex items-center gap-1.5 ${
              currentStatus === "ACKNOWLEDGED"
                ? "bg-emerald-950/70 text-emerald-300 border-emerald-700"
                : currentStatus === "SUBMITTED"
                ? "bg-sky-950/70 text-sky-300 border-sky-700"
                : currentStatus === "REJECTED"
                ? "bg-rose-950/70 text-rose-300 border-rose-700"
                : "bg-amber-950/70 text-amber-300 border-amber-700"
            }`}
          >
            {currentStatus === "ACKNOWLEDGED" && (
              <>
                <CheckCircle2 className="h-4 w-4 text-emerald-400" />
                ACKNOWLEDGED BY RECEIVING ED
              </>
            )}
            {currentStatus === "SUBMITTED" && (
              <>
                <Send className="h-4 w-4 text-sky-400" />
                SUBMITTED TO RECEIVING ED
              </>
            )}
            {currentStatus === "REJECTED" && (
              <>
                <XCircle className="h-4 w-4 text-rose-400" />
                REJECTED / CLARIFICATION REQUESTED
              </>
            )}
            {currentStatus === "DRAFT" && (
              <>
                <Clock className="h-4 w-4 text-amber-400" />
                DRAFT (NOT SUBMITTED)
              </>
            )}
          </span>
        </div>
      </div>

      {/* ── External Integration Boundary Disclosure ── */}
      <div className="p-3.5 rounded-xl bg-slate-950 border border-slate-800 flex items-center gap-3 text-xs text-slate-400">
        <Info className="h-5 w-5 shrink-0 text-sky-400" />
        <span>
          Delivery Channel: <strong className="text-slate-200">Internal MediNexus Hospital Queue</strong> · External 108 / Municipal CAD &amp; EMS Dispatch Telemetry: <strong className="text-amber-400">NOT CONNECTED</strong>.
        </span>
      </div>

      {activeHandover?.status === "REJECTED" && activeHandover.rejectionReason && (
        <div className="p-4 rounded-xl bg-rose-950/50 border border-rose-700 text-xs text-rose-200 space-y-1">
          <p className="font-bold flex items-center gap-1.5 text-rose-300">
            <XCircle className="h-4 w-4" />
            Receiving Hospital Returned Handover for Clarification:
          </p>
          <p>{activeHandover.rejectionReason}</p>
          <p className="text-[11px] text-rose-400">
            Save &amp; Submit below to create a corrected handover revision preserving this rejection in audit history.
          </p>
        </div>
      )}

      {activeHandover?.status === "ACKNOWLEDGED" && (
        <div className="p-4 rounded-xl bg-emerald-950/50 border border-emerald-700 text-xs text-emerald-200 space-y-1">
          <p className="font-bold flex items-center gap-1.5 text-emerald-300">
            <CheckCircle2 className="h-4 w-4" />
            Acknowledged by {activeHandover.acknowledgedByName || activeHandover.receivingClinicianName || "Receiving ED Staff"}
            {activeHandover.acknowledgedAt ? ` at ${new Date(activeHandover.acknowledgedAt).toLocaleString()}` : ""}
          </p>
          {activeHandover.acknowledgementNotes && <p>Notes: {activeHandover.acknowledgementNotes}</p>}
        </div>
      )}

      {feedback && (
        <div
          className={`p-3 rounded-xl text-xs font-bold flex items-center gap-2 border ${
            feedback.type === "success"
              ? "bg-emerald-950/60 border-emerald-800/60 text-emerald-300"
              : "bg-rose-950/60 border-rose-800/60 text-rose-300"
          }`}
        >
          {feedback.type === "success" ? <CheckCircle2 className="h-4 w-4" /> : <AlertTriangle className="h-4 w-4" />}
          <span>{feedback.message}</span>
        </div>
      )}

      {activeHandover && (activeHandover.status === "SUBMITTED" || activeHandover.status === "ACKNOWLEDGED") && (
        <div className="p-3 rounded-xl bg-slate-900 border border-slate-700 text-xs text-slate-300 flex items-center gap-2">
          <Lock className="h-4 w-4 text-slate-400" />
          <span>Submitted handovers are locked and immutable to preserve pre-hospital clinical audit integrity.</span>
        </div>
      )}

      {/* ── Main SBAR Form ── */}
      <form className="space-y-6" onSubmit={(e) => { e.preventDefault(); void handleSubmitHandover(); }}>
        <div className="bg-slate-800/80 rounded-2xl p-5 border border-slate-700/60 shadow-lg space-y-4">
          <h2 className="text-sm font-bold text-white flex items-center gap-2">
            <Building2 className="h-4 w-4 text-rose-500" />
            Linked Field Assessment &amp; Destination Facility
          </h2>

          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
            <div>
              <label className="text-xs font-bold text-slate-300 block mb-1">Field Assessment (Required):</label>
              <select
                disabled={!isMutableDraft && activeHandover?.status !== "REJECTED"}
                value={selectedAssessmentId}
                onChange={(e) => {
                  const chosen = assessments.find((a) => a.id === e.target.value);
                  setSelectedAssessmentId(e.target.value);
                  if (chosen) prefillFromAssessment(chosen);
                }}
                className="w-full bg-slate-950 border border-slate-700 rounded-xl p-2.5 text-xs text-white min-h-[44px] disabled:opacity-60"
              >
                <option value="">-- Select Field Assessment --</option>
                {assessments.map((a) => (
                  <option key={a.id} value={a.id}>
                    {a.incidentReference} · ESI-{a.esiLevel} · {a.status}
                  </option>
                ))}
              </select>
              {assessments.length === 0 && !loading && (
                <p className="text-[11px] text-amber-400 mt-1">
                  No field assessments found. <Link href="/paramedic/triage" className="underline">Create &amp; submit an assessment first</Link>.
                </p>
              )}
            </div>

            <div>
              <label className="text-xs font-bold text-slate-300 block mb-1">Receiving Emergency Hospital:</label>
              <select
                disabled={!isMutableDraft && activeHandover?.status !== "REJECTED"}
                value={selectedHospitalId}
                onChange={(e) => setSelectedHospitalId(e.target.value)}
                className="w-full bg-slate-950 border border-slate-700 rounded-xl p-2.5 text-xs text-white min-h-[44px] disabled:opacity-60"
              >
                {hospitals.map((h) => (
                  <option key={h.id} value={h.id}>
                    {h.name} {h.city ? `(${h.city})` : ""}
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label className="text-xs font-bold text-slate-300 block mb-1">Receiving ED Contact / Clinician:</label>
              <input
                type="text"
                disabled={!isMutableDraft && activeHandover?.status !== "REJECTED"}
                value={receivingClinician}
                onChange={(e) => setReceivingClinician(e.target.value)}
                placeholder="e.g., ED Attending / Charge Nurse"
                className="w-full bg-slate-950 border border-slate-700 rounded-xl p-2.5 text-xs text-white min-h-[44px] disabled:opacity-60"
              />
            </div>
          </div>

          {selectedAssessmentObj && (
            <div className="rounded-xl border border-slate-700 bg-slate-950/70 p-3 text-xs text-slate-300 flex flex-wrap items-center justify-between gap-2">
              <span>
                Assessment <strong className="font-mono text-white">{selectedAssessmentObj.incidentReference}</strong> · Status:{" "}
                <strong className={selectedAssessmentObj.status === "SUBMITTED" ? "text-emerald-400" : "text-amber-400"}>
                  {selectedAssessmentObj.status}
                </strong>{" "}
                · Patient: {selectedAssessmentObj.patientName || selectedAssessmentObj.unidentifiedPatientLabel || "Unidentified"}
              </span>
              {selectedAssessmentObj.status !== "SUBMITTED" && (
                <Link href={`/paramedic/triage?assessmentId=${selectedAssessmentObj.id}`} className="text-rose-400 underline font-bold">
                  Submit Field Assessment before Handover Transmission
                </Link>
              )}
            </div>
          )}
        </div>

        {/* ── SBAR Sections ── */}
        <div className="grid grid-cols-1 md:grid-cols-2 gap-5">
          <div className="bg-slate-800/80 rounded-2xl p-5 border border-slate-700/60 shadow-lg space-y-2">
            <div className="flex items-center justify-between">
              <label className="text-sm font-black text-rose-400 flex items-center gap-2">
                <span className="h-6 w-6 rounded-full bg-rose-600 text-white text-xs font-mono font-bold flex items-center justify-center">S</span>
                SITUATION
              </label>
              <span className="text-[11px] text-slate-400">Chief complaint &amp; onset</span>
            </div>
            <textarea
              rows={4}
              disabled={!isMutableDraft && activeHandover?.status !== "REJECTED"}
              value={situation}
              onChange={(e) => setSituation(e.target.value)}
              placeholder="Concise summary of the emergency reason for transfer and acute condition..."
              className="w-full bg-slate-950 border border-slate-700 rounded-xl p-3 text-xs text-white placeholder-slate-500 disabled:opacity-60"
            />
          </div>

          <div className="bg-slate-800/80 rounded-2xl p-5 border border-slate-700/60 shadow-lg space-y-2">
            <div className="flex items-center justify-between">
              <label className="text-sm font-black text-sky-400 flex items-center gap-2">
                <span className="h-6 w-6 rounded-full bg-sky-600 text-white text-xs font-mono font-bold flex items-center justify-center">B</span>
                BACKGROUND
              </label>
              <span className="text-[11px] text-slate-400">Allergies &amp; past medical history</span>
            </div>
            <textarea
              rows={4}
              disabled={!isMutableDraft && activeHandover?.status !== "REJECTED"}
              value={background}
              onChange={(e) => setBackground(e.target.value)}
              placeholder="Document allergies, known chronic conditions, home medications, event context..."
              className="w-full bg-slate-950 border border-slate-700 rounded-xl p-3 text-xs text-white placeholder-slate-500 disabled:opacity-60"
            />
          </div>

          <div className="bg-slate-800/80 rounded-2xl p-5 border border-slate-700/60 shadow-lg space-y-2">
            <div className="flex items-center justify-between">
              <label className="text-sm font-black text-amber-400 flex items-center gap-2">
                <span className="h-6 w-6 rounded-full bg-amber-600 text-white text-xs font-mono font-bold flex items-center justify-center">A</span>
                ASSESSMENT
              </label>
              <span className="text-[11px] text-slate-400">Vitals &amp; interventions given</span>
            </div>
            <textarea
              rows={4}
              disabled={!isMutableDraft && activeHandover?.status !== "REJECTED"}
              value={assessment}
              onChange={(e) => setAssessment(e.target.value)}
              placeholder="Document primary survey findings, vitals readings, ESI level, and pre-hospital treatments..."
              className="w-full bg-slate-950 border border-slate-700 rounded-xl p-3 text-xs text-white placeholder-slate-500 disabled:opacity-60"
            />
          </div>

          <div className="bg-slate-800/80 rounded-2xl p-5 border border-slate-700/60 shadow-lg space-y-2">
            <div className="flex items-center justify-between">
              <label className="text-sm font-black text-emerald-400 flex items-center gap-2">
                <span className="h-6 w-6 rounded-full bg-emerald-600 text-white text-xs font-mono font-bold flex items-center justify-center">R</span>
                RECOMMENDATION
              </label>
              <span className="text-[11px] text-slate-400">Target interventions upon arrival</span>
            </div>
            <textarea
              rows={4}
              disabled={!isMutableDraft && activeHandover?.status !== "REJECTED"}
              value={recommendation}
              onChange={(e) => setRecommendation(e.target.value)}
              placeholder="Immediate ED bay readiness, specialist consults, isolation/blood product requests..."
              className="w-full bg-slate-950 border border-slate-700 rounded-xl p-3 text-xs text-white placeholder-slate-500 disabled:opacity-60"
            />
          </div>
        </div>

        {/* ── Actions Footer ── */}
        {(isMutableDraft || activeHandover?.status === "REJECTED") && (
          <div className="flex flex-col sm:flex-row items-stretch sm:items-center justify-between gap-3 pt-2">
            <button
              type="button"
              disabled={busyAction !== null}
              onClick={handleSaveDraft}
              className="inline-flex items-center justify-center gap-2 bg-slate-800 hover:bg-slate-700 text-slate-200 font-bold px-5 py-3 rounded-xl transition-colors border border-slate-700 text-xs min-h-[44px]"
            >
              <Save className="h-4 w-4" />
              {busyAction === "SAVE" ? "Saving..." : "Save Handover Draft"}
            </button>

            <button
              type="submit"
              disabled={busyAction !== null}
              className="inline-flex items-center justify-center gap-2 bg-rose-600 hover:bg-rose-500 text-white font-bold px-6 py-3 rounded-xl transition-colors shadow-lg shadow-rose-600/30 text-xs min-h-[44px]"
            >
              <Send className="h-4 w-4" />
              {busyAction === "SUBMIT" ? "Submitting Handover..." : "Submit Handover to Receiving Emergency Department"}
            </button>
          </div>
        )}
      </form>

      {/* ── Handover Audit Transition Timeline ── */}
      {activeHandover && activeHandover.events.length > 0 && (
        <div className="bg-slate-800/70 rounded-2xl p-5 border border-slate-700/60 space-y-3">
          <h2 className="text-sm font-bold text-white flex items-center gap-2">
            <History className="h-4 w-4 text-sky-400" />
            Handover Status Transition History ({activeHandover.handoverReference})
          </h2>
          <div className="space-y-2">
            {activeHandover.events.map((ev) => (
              <div key={ev.id} className="rounded-xl border border-slate-700 bg-slate-950/70 p-3 text-xs flex flex-wrap items-center justify-between gap-2">
                <div>
                  <span className="font-mono font-bold text-white">{ev.eventType}</span>
                  <span className="text-slate-400"> ({ev.fromStatus || "NONE"} → {ev.toStatus})</span>
                  {ev.notes && <p className="text-slate-300 mt-0.5">{ev.notes}</p>}
                </div>
                <span className="text-slate-400">
                  {new Date(ev.occurredAt).toLocaleString()} {ev.actorName ? `· ${ev.actorName}` : ""}
                </span>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}

export default function ParamedicHandoverPage() {
  return (
    <Suspense
      fallback={
        <div className="p-12 text-center text-slate-400">
          <div className="animate-spin h-8 w-8 border-2 border-rose-500 border-t-transparent rounded-full mx-auto mb-3" />
          <p className="text-xs">Loading SBAR handover protocol...</p>
        </div>
      }
    >
      <HandoverContent />
    </Suspense>
  );
}
