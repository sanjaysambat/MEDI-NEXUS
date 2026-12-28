"use client";

import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { emergencyService } from "@/services/emergency.service";
import { Button } from "@/components/ui/button";
import {
  Stethoscope,
  AlertTriangle,
  Search,
  KeyRound,
  ShieldAlert,
  Info,
  Clock,
  User,
  HeartPulse,
  Activity,
  CheckCircle2,
  Phone,
} from "lucide-react";
import { Skeleton } from "@/components/ui/skeleton";
import Link from "next/link";

export default function EmergencyTriagePage() {
  const queryClient = useQueryClient();
  const [patientIdInput, setPatientIdInput] = useState("");
  const [activePatientId, setActivePatientId] = useState<string | null>(null);
  const [selectedAssessmentId, setSelectedAssessmentId] = useState<string | null>(null);
  const [selectedUrgency, setSelectedUrgency] = useState<string>("URGENT");
  const [triageNotes, setTriageNotes] = useState("");
  const [triageStatusFeedback, setTriageStatusFeedback] = useState<string | null>(null);
  const [handoverNotes, setHandoverNotes] = useState<Record<string, string>>({});
  const [handoverFeedback, setHandoverFeedback] = useState<{ type: "success" | "error"; text: string } | null>(null);
  const [processingHandoverId, setProcessingHandoverId] = useState<string | null>(null);

  const esiMap: Record<string, number> = {
    RESUSCITATION: 1,
    EMERGENT: 2,
    URGENT: 3,
    LESS_URGENT: 4,
    NON_URGENT: 5,
  };

  const { data: grants = [], isLoading: grantsLoading } = useQuery({
    queryKey: ["emergency-clinician-my-grants"],
    queryFn: () => emergencyService.listGrants(),
  });

  const { data: fieldAssessments = [], isLoading: assessmentsLoading } = useQuery({
    queryKey: ["emergency-clinician-field-assessments"],
    queryFn: () => emergencyService.listFieldAssessments({ limit: 30 }),
  });

  const { data: incomingHandovers = [] } = useQuery({
    queryKey: ["emergency-clinician-incoming-handovers"],
    queryFn: () => emergencyService.listIncomingHandovers(),
  });

  const saveTriageMutation = useMutation({
    mutationFn: async () => {
      if (!activePatientId) {
        throw new Error("Select a patient or emergency case before recording triage.");
      }
      const rationale =
        triageNotes.trim().length >= 5
          ? triageNotes.trim()
          : `ED Triage assessment: ${selectedUrgency} (ESI-${esiMap[selectedUrgency] ?? 3})`;
      const esiLevel = esiMap[selectedUrgency] ?? 3;

      if (selectedAssessmentId) {
        const current = fieldAssessments.find((a) => a.id === selectedAssessmentId);
        return emergencyService.reassessFieldTriage(selectedAssessmentId, {
          esi_level: esiLevel,
          airway_status: current?.airway_status ?? "PATENT",
          breathing_status: current?.breathing_status ?? "NORMAL",
          circulation_status: current?.circulation_status ?? "NORMAL_PULSE",
          consciousness_avpu: current?.consciousness_avpu ?? "ALERT",
          bleeding_trauma: current?.bleeding_trauma ?? "NONE",
          triage_rationale: rationale,
        });
      }

      const uuidPattern = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;
      return emergencyService.createFieldAssessment({
        ...(uuidPattern.test(activePatientId)
          ? { patient_id: activePatientId, break_glass_grant_id: targetGrant?.id }
          : { unidentified_patient_label: activePatientId }),
        esi_level: esiLevel,
        presenting_complaint: rationale.slice(0, 200),
        triage_rationale: rationale,
        clinical_notes: triageNotes.trim() || undefined,
        airway_status: "PATENT",
        breathing_status: "NORMAL",
        circulation_status: "NORMAL_PULSE",
        consciousness_avpu: "ALERT",
        bleeding_trauma: "NONE",
      });
    },
    onSuccess: (saved) => {
      if (saved?.id) {
        setSelectedAssessmentId(saved.id);
      }
      setTriageStatusFeedback(
        `Saved ${selectedUrgency} (ESI-${esiMap[selectedUrgency] ?? 3}) triage record to PostgreSQL (${saved?.incident_reference || "Triage Updated"}).`,
      );
      queryClient.invalidateQueries({ queryKey: ["emergency-clinician-field-assessments"] });
      queryClient.invalidateQueries({ queryKey: ["emergency-clinician-incoming-handovers"] });
    },
  });

  const activeGrants = grants.filter((g) => g.active);

  // Check if active grant exists for target patient
  const targetGrant = activePatientId
    ? activeGrants.find(
        (g) =>
          (g.patient_id && g.patient_id === activePatientId) ||
          (g.patientId && g.patientId === activePatientId)
      )
    : null;

  const { data: emergencyProfile, isLoading: profileLoading } = useQuery({
    queryKey: ["emergency-triage-profile", targetGrant?.id],
    queryFn: () => emergencyService.accessProfile(targetGrant!.id),
    enabled: !!targetGrant?.id,
  });

  const triageLevels = [
    {
      level: "RESUSCITATION",
      color: "bg-red-700 text-white border-red-800",
      desc: "Immediate life-threatening condition requiring immediate resuscitation.",
    },
    {
      level: "EMERGENT",
      color: "bg-orange-600 text-white border-orange-700",
      desc: "High-risk, severe pain, or acute alteration requiring assessment within 15 minutes.",
    },
    {
      level: "URGENT",
      color: "bg-amber-500 text-white border-amber-600",
      desc: "Stable condition requiring multiple diagnostic or clinical resources.",
    },
    {
      level: "LESS_URGENT",
      color: "bg-teal-600 text-white border-teal-700",
      desc: "Stable condition requiring a single focused resource (e.g. X-ray, suture).",
    },
    {
      level: "NON_URGENT",
      color: "bg-slate-600 text-white border-slate-700",
      desc: "Minor illness or routine consultation requiring no urgent resources.",
    },
  ];

  return (
    <div className="mx-auto max-w-7xl space-y-8">
      {/* Header */}
      <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between rounded-2xl border border-slate-200 bg-white p-6 shadow-xs">
        <div>
          <div className="inline-flex items-center gap-1.5 rounded-full bg-red-50 px-3 py-1 text-xs font-semibold text-red-800 border border-red-200/80 mb-2">
            <Stethoscope className="h-3.5 w-3.5 text-red-600" />
            Acute Intake Station
          </div>
          <h1 className="text-2xl font-black text-slate-900 tracking-tight">
            Emergency Triage Management
          </h1>
          <p className="text-xs text-slate-500 mt-1">
            Clinical urgency categorization, break-glass profile validation, and immediate acute assessment.
          </p>
        </div>

        <div className="flex items-center gap-2">
          <Link
            href="/emergency-clinician/break-glass"
            className="inline-flex items-center gap-1.5 rounded-xl bg-red-600 px-4 py-2 text-xs font-semibold text-white shadow-xs hover:bg-red-700"
          >
            <KeyRound className="h-4 w-4" />
            Request Break-Glass
          </Link>
        </div>
      </div>

      {/* Connected Architecture Status Notice */}
      <div className="rounded-2xl border border-emerald-200 bg-emerald-50/70 p-5 shadow-xs flex items-start gap-3">
        <ShieldAlert className="h-5 w-5 text-emerald-700 shrink-0 mt-0.5" />
        <div className="space-y-1 text-xs text-emerald-950">
          <p className="font-bold">
            Persistent Emergency Triage &amp; SBAR Handover Connected (API v2 PostgreSQL)
          </p>
          <p>
            Emergency field assessments ({fieldAssessments.length}), append-only ESI triage revisions, and incoming hospital ED handovers ({incomingHandovers.length}) persist directly to PostgreSQL. External 108/CAD dispatch &amp; GPS telemetry remain disconnected.
          </p>
        </div>
      </div>

      {/* Incoming Prehospital SBAR Handovers Queue */}
      <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-xs space-y-4">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2">
          <div>
            <h2 className="text-sm font-bold text-slate-900 flex items-center gap-2">
              <HeartPulse className="h-4 w-4 text-red-600" />
              Incoming Prehospital SBAR Handovers ({incomingHandovers.length})
            </h2>
            <p className="text-xs text-slate-500 mt-0.5">
              Hospital-scoped incoming paramedic/field handovers awaiting ED acknowledgement or clarification return.
            </p>
          </div>
        </div>

        {handoverFeedback && (
          <div
            role={handoverFeedback.type === "error" ? "alert" : "status"}
            className={`rounded-xl border px-4 py-3 text-xs font-semibold ${
              handoverFeedback.type === "error"
                ? "border-rose-200 bg-rose-50 text-rose-800"
                : "border-emerald-200 bg-emerald-50 text-emerald-800"
            }`}
          >
            {handoverFeedback.text}
          </div>
        )}

        {incomingHandovers.length === 0 ? (
          <div className="rounded-xl border border-dashed border-slate-200 bg-slate-50/70 p-6 text-center text-xs text-slate-500">
            No incoming prehospital SBAR handovers queued for your receiving hospital.
          </div>
        ) : (
          <div className="space-y-3">
            {incomingHandovers.map((h: any) => {
              const hStatus = String(h.status || "SUBMITTED");
              const isSubmitted = hStatus === "SUBMITTED";
              const noteVal = handoverNotes[h.id] || "";
              return (
                <div
                  key={h.id}
                  className="rounded-xl border border-slate-200 bg-slate-50/60 p-4 space-y-3 text-xs"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="font-mono font-bold text-slate-900 bg-white border border-slate-200 px-2 py-0.5 rounded">
                        {h.handover_reference || h.handoverReference}
                      </span>
                      <span className="rounded bg-rose-600 px-2 py-0.5 text-[10px] font-bold text-white">
                        ESI-{h.esi_level_at_handover ?? h.esiLevelAtHandover ?? 3}
                      </span>
                      <span
                        className={`rounded-full px-2.5 py-0.5 text-[10px] font-bold ${
                          hStatus === "ACKNOWLEDGED"
                            ? "bg-emerald-100 text-emerald-800"
                            : hStatus === "REJECTED"
                              ? "bg-rose-100 text-rose-800"
                              : "bg-amber-100 text-amber-800"
                        }`}
                      >
                        {hStatus}
                      </span>
                    </div>
                    {h.patient_id && (
                      <button
                        type="button"
                        onClick={() => {
                          setPatientIdInput(h.patient_id);
                          setActivePatientId(h.patient_id);
                        }}
                        className="text-sky-700 font-semibold hover:underline"
                      >
                        Load Patient Context
                      </button>
                    )}
                  </div>

                  <div className="grid sm:grid-cols-2 gap-2 text-slate-700">
                    <div><strong>S:</strong> {h.situation}</div>
                    <div><strong>B:</strong> {h.background}</div>
                    <div><strong>A:</strong> {h.assessment}</div>
                    <div><strong>R:</strong> {h.recommendation}</div>
                  </div>

                  {isSubmitted && (
                    <div className="flex flex-col sm:flex-row gap-2 pt-2 border-t border-slate-200/80">
                      <input
                        type="text"
                        value={noteVal}
                        onChange={(e) =>
                          setHandoverNotes((prev) => ({ ...prev, [h.id]: e.target.value }))
                        }
                        placeholder="Acknowledgement notes or clarification/rejection reason (min 5 chars to reject)..."
                        className="flex-1 rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs text-slate-900"
                      />
                      <button
                        type="button"
                        disabled={processingHandoverId === h.id}
                        onClick={async () => {
                          setProcessingHandoverId(h.id);
                          setHandoverFeedback(null);
                          try {
                            await emergencyService.acknowledgeIncomingHandover(h.id, {
                              acknowledgement_notes: noteVal.trim() || "Accepted by receiving ED clinician.",
                            });
                            setHandoverFeedback({
                              type: "success",
                              text: `Handover ${h.handover_reference || h.handoverReference} acknowledged and linked to EHR.`,
                            });
                            await queryClient.invalidateQueries({ queryKey: ["emergency-clinician-incoming-handovers"] });
                          } catch (err: any) {
                            setHandoverFeedback({
                              type: "error",
                              text: err?.message || "Failed to acknowledge incoming handover.",
                            });
                          } finally {
                            setProcessingHandoverId(null);
                          }
                        }}
                        className="rounded-lg bg-emerald-600 px-3.5 py-1.5 font-semibold text-white hover:bg-emerald-700 disabled:opacity-50"
                      >
                        Acknowledge
                      </button>
                      <button
                        type="button"
                        disabled={processingHandoverId === h.id}
                        onClick={async () => {
                          const reason = noteVal.trim();
                          if (reason.length < 5) {
                            setHandoverFeedback({
                              type: "error",
                              text: "Enter a clinical clarification / rejection reason (minimum 5 characters).",
                            });
                            return;
                          }
                          setProcessingHandoverId(h.id);
                          setHandoverFeedback(null);
                          try {
                            await emergencyService.rejectIncomingHandover(h.id, {
                              rejection_reason: reason,
                            });
                            setHandoverFeedback({
                              type: "success",
                              text: `Handover ${h.handover_reference || h.handoverReference} returned with clarification note.`,
                            });
                            await queryClient.invalidateQueries({ queryKey: ["emergency-clinician-incoming-handovers"] });
                          } catch (err: any) {
                            setHandoverFeedback({
                              type: "error",
                              text: err?.message || "Failed to reject incoming handover.",
                            });
                          } finally {
                            setProcessingHandoverId(null);
                          }
                        }}
                        className="rounded-lg border border-rose-300 bg-rose-50 px-3.5 py-1.5 font-semibold text-rose-700 hover:bg-rose-100 disabled:opacity-50"
                      >
                        Reject / Return
                      </button>
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        )}
      </div>

      {/* Patient Search & Active Grant Selection */}
      <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-xs space-y-4">
        <h2 className="text-sm font-bold text-slate-900 flex items-center gap-2">
          <Search className="h-4 w-4 text-slate-500" />
          Select Emergency Patient Intake
        </h2>

        <div className="flex flex-col sm:flex-row gap-3">
          <div className="relative flex-1">
            <Search className="absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
            <input
              type="text"
              placeholder="Enter Patient UUID (e.g. from hospital queue or ID wristband)..."
              value={patientIdInput}
              onChange={(e) => setPatientIdInput(e.target.value)}
              className="w-full rounded-xl border border-slate-300 pl-9 pr-3 py-2 text-xs text-slate-900 focus:border-red-500 focus:outline-hidden"
            />
          </div>

          <Button
            onClick={() => {
              setSelectedAssessmentId(null);
              setTriageStatusFeedback(null);
              setActivePatientId(patientIdInput.trim());
            }}
            disabled={!patientIdInput.trim()}
            className="bg-red-600 text-white text-xs hover:bg-red-700 px-5"
          >
            Load Patient Triage
          </Button>
        </div>

        {/* Active Field Assessments & Incoming SBAR Handovers Queue */}
        {!assessmentsLoading && (fieldAssessments.length > 0 || incomingHandovers.length > 0) && (
          <div className="pt-2 space-y-2">
            <span className="text-2xs font-semibold uppercase tracking-wider text-slate-400 block">
              Live Field Triage Cases &amp; Incoming ED Handovers:
            </span>
            <div className="flex flex-wrap gap-2">
              {fieldAssessments.slice(0, 8).map((fa) => {
                const targetPid = fa.patient_id || fa.unidentified_patient_label || fa.incident_reference;
                return (
                  <button
                    key={fa.id}
                    type="button"
                    onClick={() => {
                      setSelectedAssessmentId(fa.id);
                      setPatientIdInput(targetPid);
                      setActivePatientId(targetPid);
                      setTriageStatusFeedback(null);
                    }}
                    className={`rounded-lg border px-3 py-1.5 text-xs font-semibold transition ${
                      selectedAssessmentId === fa.id
                        ? "bg-red-600 text-white border-red-700 shadow-2xs"
                        : "bg-slate-50 text-slate-700 border-slate-200 hover:bg-slate-100"
                    }`}
                  >
                    {fa.incident_reference} · ESI-{fa.esi_level} ({fa.status})
                  </button>
                );
              })}
            </div>
          </div>
        )}

        {/* Quick Select from Active Break-Glass Grants */}
        {activeGrants.length > 0 && (
          <div className="pt-2">
            <span className="text-2xs font-semibold uppercase tracking-wider text-slate-400 block mb-2">
              Or Select Active Break-Glass Session:
            </span>
            <div className="flex flex-wrap gap-2">
              {activeGrants.map((grant) => {
                const pid = grant.patient_id || grant.patientId || "";
                return (
                  <button
                    key={grant.id}
                    onClick={() => {
                      setPatientIdInput(pid);
                      setActivePatientId(pid);
                    }}
                    className={`rounded-lg border px-3 py-1.5 text-xs font-semibold transition ${
                      activePatientId === pid
                        ? "bg-red-600 text-white border-red-700 shadow-2xs"
                        : "bg-slate-50 text-slate-700 border-slate-200 hover:bg-slate-100"
                    }`}
                  >
                    Patient ID: {pid.slice(0, 8)}... (Active Grant)
                  </button>
                );
              })}
            </div>
          </div>
        )}
      </div>

      {/* Triage Workspace Panels */}
      {activePatientId && (
        <div className="grid gap-6 lg:grid-cols-3">
          {/* Clinical Urgency Categorization */}
          <div className="lg:col-span-1 rounded-2xl border border-slate-200 bg-white p-6 shadow-xs space-y-4">
            <div className="flex items-center justify-between">
              <h3 className="text-sm font-bold text-slate-900 flex items-center gap-2">
                <Activity className="h-4 w-4 text-red-600" />
                Urgency Categorization (CDS)
              </h3>
            </div>

            <p className="text-xs text-slate-500">
              Select clinical urgency level for immediate emergency prioritization:
            </p>

            <div className="space-y-2">
              {triageLevels.map((lvl) => (
                <button
                  key={lvl.level}
                  type="button"
                  onClick={() => setSelectedUrgency(lvl.level)}
                  className={`w-full text-left p-3 rounded-xl border transition ${
                    selectedUrgency === lvl.level
                      ? `${lvl.color} shadow-xs font-bold`
                      : "bg-slate-50 text-slate-700 border-slate-200 hover:bg-slate-100"
                  }`}
                >
                  <div className="flex items-center justify-between text-xs">
                    <span>{lvl.level}</span>
                    {selectedUrgency === lvl.level && <CheckCircle2 className="h-3.5 w-3.5" />}
                  </div>
                  <p className="text-2xs font-normal mt-1 opacity-90">{lvl.desc}</p>
                </button>
              ))}
            </div>

            <div className="pt-2">
              <label className="block text-xs font-semibold text-slate-700 mb-1">
                Triage Clinical Notes
              </label>
              <textarea
                rows={3}
                placeholder="Observed presentation, trauma mechanism, airway/breathing status..."
                value={triageNotes}
                onChange={(e) => setTriageNotes(e.target.value)}
                className="w-full rounded-xl border border-slate-300 p-2.5 text-xs text-slate-900 focus:border-red-500 focus:outline-hidden"
              />
            </div>

            <div className="pt-2 space-y-2">
              <Button
                type="button"
                onClick={() => {
                  setTriageStatusFeedback(null);
                  saveTriageMutation.mutate();
                }}
                isLoading={saveTriageMutation.isPending}
                className="w-full bg-red-600 text-white text-xs hover:bg-red-700"
              >
                {selectedAssessmentId ? "Record Triage Reassessment (ESI)" : "Save New Triage Assessment"}
              </Button>
              {saveTriageMutation.isError && (
                <p className="text-2xs font-medium text-red-700">
                  {(saveTriageMutation.error as Error)?.message || "Unable to persist triage assessment."}
                </p>
              )}
              {triageStatusFeedback && (
                <p className="text-2xs font-medium text-emerald-700">
                  {triageStatusFeedback}
                </p>
              )}
            </div>

            <p className="text-2xs text-slate-400 italic">
              Disclaimer: Triage categorization is for clinical decision support only; final clinical judgment rests with the attending practitioner.
            </p>
          </div>

          {/* Patient Emergency Clinical Profile Context */}
          <div className="lg:col-span-2 rounded-2xl border border-slate-200 bg-white p-6 shadow-xs space-y-5">
            <div className="flex items-center justify-between">
              <h3 className="text-sm font-bold text-slate-900 flex items-center gap-2">
                <User className="h-4 w-4 text-sky-700" />
                Emergency Clinical Context
              </h3>
              {targetGrant ? (
                <span className="rounded-full bg-emerald-50 text-emerald-800 border border-emerald-200 px-2.5 py-0.5 text-2xs font-bold uppercase">
                  BREAK-GLASS AUTHORIZED
                </span>
              ) : (
                <span className="rounded-full bg-amber-50 text-amber-800 border border-amber-200 px-2.5 py-0.5 text-2xs font-bold uppercase">
                  GRANT REQUIRED
                </span>
              )}
            </div>

            {!targetGrant ? (
              <div className="rounded-xl border border-amber-200 bg-amber-50 p-6 text-center space-y-3">
                <KeyRound className="mx-auto h-8 w-8 text-amber-700" />
                <h4 className="text-xs font-bold text-amber-900">
                  Break-Glass Emergency Grant Required
                </h4>
                <p className="text-xs text-amber-800 max-w-md mx-auto">
                  To view this patient&apos;s critical safety profile (allergies, medications, major conditions), you must activate an audited 15-minute emergency access grant with a clinical justification.
                </p>
                <Link
                  href={`/emergency-clinician/break-glass?patientId=${activePatientId}`}
                  className="inline-flex items-center gap-1.5 rounded-lg bg-red-600 px-4 py-2 text-xs font-semibold text-white shadow-xs hover:bg-red-700"
                >
                  <KeyRound className="h-3.5 w-3.5" />
                  Activate Break-Glass for this Patient
                </Link>
              </div>
            ) : profileLoading ? (
              <div className="space-y-3">
                <Skeleton className="h-20 rounded-xl" />
                <Skeleton className="h-20 rounded-xl" />
              </div>
            ) : (
              <div className="space-y-4">
                {/* Demographic & Blood Group Banner */}
                <div className="rounded-xl border border-slate-200 bg-slate-50 p-4 flex flex-wrap items-center justify-between gap-3">
                  <div>
                    <span className="text-2xs text-slate-500 uppercase block font-semibold">Patient Name</span>
                    <span className="text-sm font-bold text-slate-900">
                      {emergencyProfile?.profile?.patient_name || emergencyProfile?.profile?.patientName || "Emergency Patient"}
                    </span>
                  </div>
                  <div>
                    <span className="text-2xs text-slate-500 uppercase block font-semibold">Blood Group</span>
                    <span className="text-sm font-black text-red-600">
                      {emergencyProfile?.profile?.blood_group || emergencyProfile?.profile?.bloodGroup || "Unknown"}
                    </span>
                  </div>
                  <div>
                    <span className="text-2xs text-slate-500 uppercase block font-semibold">Grant Expiry</span>
                    <span className="text-xs font-mono font-semibold text-slate-800">
                      {new Date(targetGrant.expires_at || targetGrant.expiresAt || "").toLocaleTimeString()}
                    </span>
                  </div>
                </div>

                {/* Critical Allergies */}
                <div className="rounded-xl border border-red-200 bg-red-50/60 p-4">
                  <span className="text-xs font-bold text-red-900 block flex items-center gap-1.5">
                    <AlertTriangle className="h-4 w-4 text-red-600" />
                    Known Severe Allergies & Hypersensitivities
                  </span>
                  <p className="mt-1.5 text-xs text-red-950 font-medium">
                    {emergencyProfile?.profile?.allergies || "No documented drug or environmental allergies reported."}
                  </p>
                </div>

                {/* Active Medications */}
                <div className="rounded-xl border border-amber-200 bg-amber-50/60 p-4">
                  <span className="text-xs font-bold text-amber-900 block">
                    Current Active Medications
                  </span>
                  <p className="mt-1.5 text-xs text-amber-950">
                    {emergencyProfile?.profile?.current_medications || emergencyProfile?.profile?.currentMedications || "No active medications reported."}
                  </p>
                </div>

                {/* Major Conditions */}
                <div className="rounded-xl border border-slate-200 bg-slate-50 p-4">
                  <span className="text-xs font-bold text-slate-800 block">
                    Major Chronic Conditions & Medical History
                  </span>
                  <p className="mt-1.5 text-xs text-slate-700">
                    {emergencyProfile?.profile?.major_conditions || emergencyProfile?.profile?.majorConditions || "No major chronic conditions reported."}
                  </p>
                </div>

                {/* Ranked Emergency Contacts */}
                {emergencyProfile?.profile?.contacts && emergencyProfile.profile.contacts.length > 0 && (
                  <div className="space-y-2">
                    <span className="text-xs font-bold text-slate-800 block">
                      Emergency Contacts
                    </span>
                    <div className="grid gap-2 sm:grid-cols-2">
                      {emergencyProfile.profile.contacts.map((c) => (
                        <div key={c.id || c.name} className="rounded-lg border border-slate-200 bg-white p-3 text-xs">
                          <div className="flex items-center justify-between">
                            <span className="font-semibold text-slate-900">{c.name}</span>
                            <span className="rounded-full bg-slate-100 px-2 py-0.5 text-3xs font-semibold text-slate-600">
                              Priority {c.priority}
                            </span>
                          </div>
                          {c.relationship && (
                            <span className="text-2xs text-slate-500 block">{c.relationship}</span>
                          )}
                          <a href={`tel:${c.phone}`} className="mt-1.5 inline-flex items-center gap-1 text-xs font-semibold text-red-600 hover:underline">
                            <Phone className="h-3 w-3" />
                            {c.phone}
                          </a>
                        </div>
                      ))}
                    </div>
                  </div>
                )}
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
