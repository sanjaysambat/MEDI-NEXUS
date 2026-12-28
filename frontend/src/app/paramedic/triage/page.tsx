"use client";

import { Suspense, useEffect, useState, useCallback } from "react";
import { useSearchParams } from "next/navigation";
import Link from "next/link";
import {
  Activity,
  AlertTriangle,
  Heart,
  ShieldAlert,
  CheckCircle2,
  FileCheck,
  Save,
  RotateCcw,
  Clock,
  ArrowRight,
  HeartPulse,
  History,
} from "lucide-react";
import {
  paramedicService,
  type FieldVitals,
  type FieldTriageAssessment,
  type FieldAssessmentRecord,
} from "@/services/paramedic.service";
import { emergencyService, type EmergencyHospital, type EmergencyGrant } from "@/services/emergency.service";

function TriageWorkspaceContent() {
  const searchParams = useSearchParams();
  const queryAssessmentId = searchParams.get("assessmentId") || "";
  const queryPatientId = searchParams.get("patientId") || "";
  const queryGrantId = searchParams.get("grantId") || "";

  // Reference options
  const [hospitals, setHospitals] = useState<EmergencyHospital[]>([]);
  const [grants, setGrants] = useState<EmergencyGrant[]>([]);
  const [assessments, setAssessments] = useState<FieldAssessmentRecord[]>([]);
  const [activeAssessment, setActiveAssessment] = useState<FieldAssessmentRecord | null>(null);

  // Case Identification & Assignment
  const [incidentRef, setIncidentRef] = useState("");
  const [patientMode, setPatientMode] = useState<"IDENTIFIED" | "UNIDENTIFIED">(
    queryPatientId ? "IDENTIFIED" : "UNIDENTIFIED"
  );
  const [patientId, setPatientId] = useState(queryPatientId);
  const [unidentifiedLabel, setUnidentifiedLabel] = useState("Unknown Field Trauma Patient");
  const [breakGlassGrantId, setBreakGlassGrantId] = useState(queryGrantId);
  const [destinationHospitalId, setDestinationHospitalId] = useState("");
  const [incidentLocation, setIncidentLocation] = useState("");
  const [presentingComplaint, setPresentingComplaint] = useState("");

  // ESI & Primary Survey (ABCDE)
  const [selectedEsi, setSelectedEsi] = useState<number>(2);
  const [airway, setAirway] = useState<FieldTriageAssessment["airway"]>("PATENT");
  const [breathing, setBreathing] = useState<FieldTriageAssessment["breathing"]>("NORMAL");
  const [circulation, setCirculation] = useState<FieldTriageAssessment["circulation"]>("NORMAL_PULSE");
  const [consciousness, setConsciousness] = useState<FieldTriageAssessment["consciousness"]>("ALERT");
  const [bleedingTrauma, setBleedingTrauma] = useState<FieldTriageAssessment["bleedingTrauma"]>("NONE");
  const [triageRationale, setTriageRationale] = useState("");
  const [allergiesSummary, setAllergiesSummary] = useState("");
  const [relevantHistorySummary, setRelevantHistorySummary] = useState("");
  const [interventionsSummary, setInterventionsSummary] = useState("");
  const [clinicalNotes, setClinicalNotes] = useState("");

  // Field Vitals State
  const [heartRate, setHeartRate] = useState<string>("");
  const [systolicBp, setSystolicBp] = useState<string>("");
  const [diastolicBp, setDiastolicBp] = useState<string>("");
  const [respiratoryRate, setRespiratoryRate] = useState<string>("");
  const [oxygenSaturation, setOxygenSaturation] = useState<string>("");
  const [temperature, setTemperature] = useState<string>("");
  const [gcsScore, setGcsScore] = useState<string>("15");
  const [bloodGlucose, setBloodGlucose] = useState<string>("");
  const [painScore, setPainScore] = useState<string>("");

  // UI Feedback
  const [busyAction, setBusyAction] = useState<string | null>(null);
  const [feedback, setFeedback] = useState<{ type: "success" | "error"; message: string } | null>(null);

  const hydrateFromAssessment = useCallback((rec: FieldAssessmentRecord) => {
    setActiveAssessment(rec);
    setIncidentRef(rec.incidentReference);
    if (rec.patientId) {
      setPatientMode("IDENTIFIED");
      setPatientId(rec.patientId);
    } else {
      setPatientMode("UNIDENTIFIED");
      setUnidentifiedLabel(rec.unidentifiedPatientLabel || "Unknown Field Patient");
    }
    setBreakGlassGrantId(rec.breakGlassGrantId || "");
    setDestinationHospitalId(rec.destinationHospitalId || "");
    setIncidentLocation(rec.incidentLocation || "");
    setPresentingComplaint(rec.presentingComplaint || "");
    setSelectedEsi(rec.esiLevel);
    setAirway(rec.airwayStatus);
    setBreathing(rec.breathingStatus);
    setCirculation(rec.circulationStatus);
    setConsciousness(rec.consciousnessAvpu);
    setBleedingTrauma(rec.bleedingTrauma);
    setGcsScore(rec.gcsScore != null ? String(rec.gcsScore) : "");
    setPainScore(rec.painScore != null ? String(rec.painScore) : "");
    setTriageRationale(rec.triageRationale || "");
    setAllergiesSummary(rec.allergiesSummary || "");
    setRelevantHistorySummary(rec.relevantHistorySummary || "");
    setInterventionsSummary(rec.interventionsSummary || "");
    setClinicalNotes(rec.clinicalNotes || "");
  }, []);

  const loadWorkspaceData = useCallback(async () => {
    const [hospRes, grantRes, assessRes] = await Promise.allSettled([
      paramedicService.getDestinationHospitals(),
      emergencyService.listGrants(),
      paramedicService.listFieldAssessments(),
    ]);

    if (hospRes.status === "fulfilled") {
      setHospitals(hospRes.value);
    }
    if (grantRes.status === "fulfilled") {
      const active = grantRes.value.filter((g) => g.active);
      setGrants(active);
      if (queryPatientId && !queryGrantId) {
        const match = active.find((g) => (g.patientId || g.patient_id) === queryPatientId);
        if (match) setBreakGlassGrantId(match.id);
      }
    }
    if (assessRes.status === "fulfilled") {
      setAssessments(assessRes.value);
      if (queryAssessmentId) {
        const found = assessRes.value.find((a) => a.id === queryAssessmentId);
        if (found) hydrateFromAssessment(found);
      }
    }
  }, [queryAssessmentId, queryPatientId, queryGrantId, hydrateFromAssessment]);

  useEffect(() => {
    void loadWorkspaceData();
  }, [loadWorkspaceData]);

  const currentVitals: Partial<FieldVitals> = {
    heartRate: heartRate ? Number(heartRate) : undefined,
    systolicBp: systolicBp ? Number(systolicBp) : undefined,
    diastolicBp: diastolicBp ? Number(diastolicBp) : undefined,
    respiratoryRate: respiratoryRate ? Number(respiratoryRate) : undefined,
    oxygenSaturation: oxygenSaturation ? Number(oxygenSaturation) : undefined,
    temperature: temperature ? Number(temperature) : undefined,
    gcsScore: gcsScore ? Number(gcsScore) : undefined,
    bloodGlucoseMgDl: bloodGlucose ? Number(bloodGlucose) : undefined,
    painScore: painScore ? Number(painScore) : undefined,
  };

  const evaluation = paramedicService.evaluateFieldVitals(currentVitals);

  const handleSaveDraft = async () => {
    setBusyAction("SAVE_DRAFT");
    setFeedback(null);
    try {
      let saved: FieldAssessmentRecord;
      if (!activeAssessment) {
        saved = await paramedicService.createFieldAssessment({
          incidentReference: incidentRef.trim() || undefined,
          patientId: patientMode === "IDENTIFIED" && patientId.trim() ? patientId.trim() : undefined,
          unidentifiedPatientLabel: patientMode === "UNIDENTIFIED" ? unidentifiedLabel.trim() || "Unknown Field Patient" : undefined,
          breakGlassGrantId: patientMode === "IDENTIFIED" && breakGlassGrantId.trim() ? breakGlassGrantId.trim() : undefined,
          destinationHospitalId: destinationHospitalId || undefined,
          incidentLocation: incidentLocation.trim() || undefined,
          presentingComplaint: presentingComplaint.trim() || undefined,
          airwayStatus: airway,
          breathingStatus: breathing,
          circulationStatus: circulation,
          consciousnessAvpu: consciousness,
          bleedingTrauma,
          gcsScore: gcsScore ? Number(gcsScore) : undefined,
          painScore: painScore ? Number(painScore) : undefined,
          esiLevel: selectedEsi,
          triageRationale: triageRationale.trim() || undefined,
          allergiesSummary: allergiesSummary.trim() || undefined,
          relevantHistorySummary: relevantHistorySummary.trim() || undefined,
          interventionsSummary: interventionsSummary.trim() || undefined,
          clinicalNotes: clinicalNotes.trim() || undefined,
        });
      } else {
        saved = await paramedicService.updateFieldAssessment(activeAssessment.id, {
          patientId: patientMode === "IDENTIFIED" && patientId.trim() ? patientId.trim() : undefined,
          unidentifiedPatientLabel: patientMode === "UNIDENTIFIED" ? unidentifiedLabel.trim() || undefined : undefined,
          breakGlassGrantId: patientMode === "IDENTIFIED" && breakGlassGrantId.trim() ? breakGlassGrantId.trim() : undefined,
          destinationHospitalId: destinationHospitalId || undefined,
          incidentLocation: incidentLocation.trim() || undefined,
          presentingComplaint: presentingComplaint.trim() || undefined,
          airwayStatus: airway,
          breathingStatus: breathing,
          circulationStatus: circulation,
          consciousnessAvpu: consciousness,
          bleedingTrauma,
          gcsScore: gcsScore ? Number(gcsScore) : undefined,
          painScore: painScore ? Number(painScore) : undefined,
          esiLevel: selectedEsi,
          triageRationale: triageRationale.trim() || undefined,
          allergiesSummary: allergiesSummary.trim() || undefined,
          relevantHistorySummary: relevantHistorySummary.trim() || undefined,
          interventionsSummary: interventionsSummary.trim() || undefined,
          clinicalNotes: clinicalNotes.trim() || undefined,
        });
      }
      hydrateFromAssessment(saved);
      await loadWorkspaceData();
      setFeedback({ type: "success", message: `Assessment ${saved.incidentReference} saved (${saved.status}).` });
    } catch (err: any) {
      setFeedback({ type: "error", message: err?.message || "Failed to persist field assessment draft." });
    } finally {
      setBusyAction(null);
    }
  };

  const handleRecordVitals = async () => {
    if (!activeAssessment) {
      setFeedback({ type: "error", message: "Save an assessment draft first before recording physiological vitals." });
      return;
    }
    setBusyAction("VITALS");
    setFeedback(null);
    try {
      await paramedicService.recordFieldVitals(activeAssessment.id, {
        source: "MANUAL",
        temperatureC: temperature ? Number(temperature) : undefined,
        heartRateBpm: heartRate ? Number(heartRate) : undefined,
        respiratoryRateBpm: respiratoryRate ? Number(respiratoryRate) : undefined,
        systolicBpMmhg: systolicBp ? Number(systolicBp) : undefined,
        diastolicBpMmhg: diastolicBp ? Number(diastolicBp) : undefined,
        spo2Percent: oxygenSaturation ? Number(oxygenSaturation) : undefined,
        bloodGlucoseMgDl: bloodGlucose ? Number(bloodGlucose) : undefined,
        notes: clinicalNotes.trim() || undefined,
      });
      const updated = await paramedicService.getFieldAssessment(activeAssessment.id);
      hydrateFromAssessment(updated);
      setFeedback({ type: "success", message: "Field vitals recorded into patient_vitals time-series ledger." });
    } catch (err: any) {
      setFeedback({ type: "error", message: err?.message || "Failed to record field vitals." });
    } finally {
      setBusyAction(null);
    }
  };

  const handleReassessTriage = async () => {
    if (!activeAssessment) {
      setFeedback({ type: "error", message: "Save or load an assessment before recording a reassessment revision." });
      return;
    }
    if (!triageRationale.trim() || triageRationale.trim().length < 5) {
      setFeedback({ type: "error", message: "Clinical triage rationale (min 5 characters) is required for reassessment." });
      return;
    }
    setBusyAction("REASSESS");
    setFeedback(null);
    try {
      const updated = await paramedicService.reassessFieldTriage(activeAssessment.id, {
        esiLevel: selectedEsi,
        airwayStatus: airway,
        breathingStatus: breathing,
        circulationStatus: circulation,
        consciousnessAvpu: consciousness,
        bleedingTrauma,
        gcsScore: gcsScore ? Number(gcsScore) : undefined,
        painScore: painScore ? Number(painScore) : undefined,
        triageRationale: triageRationale.trim(),
      });
      hydrateFromAssessment(updated);
      await loadWorkspaceData();
      setFeedback({
        type: "success",
        message: `Triage reassessment #${updated.triageRecords.length} recorded; prior triage history preserved.`,
      });
    } catch (err: any) {
      setFeedback({ type: "error", message: err?.message || "Failed to record triage reassessment." });
    } finally {
      setBusyAction(null);
    }
  };

  const handleSubmitAssessment = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusyAction("SUBMIT");
    setFeedback(null);
    try {
      let target = activeAssessment;
      if (!target) {
        target = await paramedicService.createFieldAssessment({
          incidentReference: incidentRef.trim() || undefined,
          patientId: patientMode === "IDENTIFIED" && patientId.trim() ? patientId.trim() : undefined,
          unidentifiedPatientLabel: patientMode === "UNIDENTIFIED" ? unidentifiedLabel.trim() || "Unknown Field Patient" : undefined,
          breakGlassGrantId: patientMode === "IDENTIFIED" && breakGlassGrantId.trim() ? breakGlassGrantId.trim() : undefined,
          destinationHospitalId: destinationHospitalId || undefined,
          incidentLocation: incidentLocation.trim() || undefined,
          presentingComplaint: presentingComplaint.trim() || undefined,
          airwayStatus: airway,
          breathingStatus: breathing,
          circulationStatus: circulation,
          consciousnessAvpu: consciousness,
          bleedingTrauma,
          gcsScore: gcsScore ? Number(gcsScore) : undefined,
          painScore: painScore ? Number(painScore) : undefined,
          esiLevel: selectedEsi,
          triageRationale: triageRationale.trim() || undefined,
          allergiesSummary: allergiesSummary.trim() || undefined,
          relevantHistorySummary: relevantHistorySummary.trim() || undefined,
          interventionsSummary: interventionsSummary.trim() || undefined,
          clinicalNotes: clinicalNotes.trim() || undefined,
        });
      } else if (target.status === "DRAFT") {
        target = await paramedicService.updateFieldAssessment(target.id, {
          patientId: patientMode === "IDENTIFIED" && patientId.trim() ? patientId.trim() : undefined,
          unidentifiedPatientLabel: patientMode === "UNIDENTIFIED" ? unidentifiedLabel.trim() || undefined : undefined,
          breakGlassGrantId: patientMode === "IDENTIFIED" && breakGlassGrantId.trim() ? breakGlassGrantId.trim() : undefined,
          destinationHospitalId: destinationHospitalId || undefined,
          incidentLocation: incidentLocation.trim() || undefined,
          presentingComplaint: presentingComplaint.trim() || undefined,
          airwayStatus: airway,
          breathingStatus: breathing,
          circulationStatus: circulation,
          consciousnessAvpu: consciousness,
          bleedingTrauma,
          gcsScore: gcsScore ? Number(gcsScore) : undefined,
          painScore: painScore ? Number(painScore) : undefined,
          esiLevel: selectedEsi,
          triageRationale: triageRationale.trim() || undefined,
          allergiesSummary: allergiesSummary.trim() || undefined,
          relevantHistorySummary: relevantHistorySummary.trim() || undefined,
          interventionsSummary: interventionsSummary.trim() || undefined,
          clinicalNotes: clinicalNotes.trim() || undefined,
        });
      }
      const submitted = await paramedicService.submitFieldAssessment(target.id);
      hydrateFromAssessment(submitted);
      await loadWorkspaceData();
      setFeedback({
        type: "success",
        message: `Field assessment ${submitted.incidentReference} validated & submitted (EHR linked: ${submitted.medicalRecordId ? "Yes" : "Unidentified Case"}).`,
      });
    } catch (err: any) {
      setFeedback({ type: "error", message: err?.message || "Failed to submit field triage assessment." });
    } finally {
      setBusyAction(null);
    }
  };

  const esiOptions = [
    {
      level: 1,
      name: "ESI 1 — Resuscitation",
      desc: "Immediate life-saving intervention needed (apneic, pulseless, severe shock)",
      badgeColor: "bg-rose-600 text-white border-rose-500",
      activeBg: "bg-rose-950/80 border-rose-500 ring-2 ring-rose-500",
    },
    {
      level: 2,
      name: "ESI 2 — Emergent",
      desc: "High risk, confused/lethargic, severe distress or vitals in danger zone",
      badgeColor: "bg-orange-600 text-white border-orange-500",
      activeBg: "bg-orange-950/80 border-orange-500 ring-2 ring-orange-500",
    },
    {
      level: 3,
      name: "ESI 3 — Urgent",
      desc: "Stable vitals, multiple hospital resources predicted (IV, labs, CT/X-ray)",
      badgeColor: "bg-amber-600 text-white border-amber-500",
      activeBg: "bg-amber-950/80 border-amber-500 ring-2 ring-amber-500",
    },
    {
      level: 4,
      name: "ESI 4 — Less Urgent",
      desc: "Stable vitals, one hospital resource required (simple sutures, X-ray)",
      badgeColor: "bg-emerald-600 text-white border-emerald-500",
      activeBg: "bg-emerald-950/80 border-emerald-500 ring-2 ring-emerald-500",
    },
    {
      level: 5,
      name: "ESI 5 — Non-Urgent",
      desc: "Stable vitals, zero hospital resources predicted",
      badgeColor: "bg-sky-600 text-white border-sky-500",
      activeBg: "bg-sky-950/80 border-sky-500 ring-2 ring-sky-500",
    },
  ];

  const isLockedDraftFields = activeAssessment?.status === "SUBMITTED";

  return (
    <div className="space-y-6">
      {/* ── Page Header ── */}
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4 border-b border-slate-800 pb-4">
        <div>
          <div className="flex items-center gap-2">
            <Activity className="h-6 w-6 text-rose-500" />
            <h1 className="text-xl sm:text-2xl font-black text-white tracking-tight">
              Rapid Field Triage, Persistent Assessment &amp; ESI Classification
            </h1>
          </div>
          <p className="text-sm text-slate-400 mt-1">
            Persistent ABCDE survey, ESI 1–5 acuity, Task 21 vitals linkage, and append-only reassessment tracking.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {assessments.length > 0 && (
            <select
              value={activeAssessment?.id || ""}
              onChange={(e) => {
                const chosen = assessments.find((a) => a.id === e.target.value);
                if (chosen) hydrateFromAssessment(chosen);
                else setActiveAssessment(null);
              }}
              className="bg-slate-950 border border-slate-700 rounded-xl px-3 py-2 text-xs text-slate-100"
            >
              <option value="">+ New Field Assessment</option>
              {assessments.map((a) => (
                <option key={a.id} value={a.id}>
                  {a.incidentReference} · ESI-{a.esiLevel} · {a.status}
                </option>
              ))}
            </select>
          )}
          {activeAssessment && (
            <span
              className={`text-xs font-bold px-3 py-1.5 rounded-xl border ${
                activeAssessment.status === "SUBMITTED"
                  ? "bg-emerald-950/70 text-emerald-300 border-emerald-700"
                  : "bg-amber-950/70 text-amber-300 border-amber-700"
              }`}
            >
              {activeAssessment.incidentReference} · {activeAssessment.status}
            </span>
          )}
        </div>
      </div>

      {/* ── Clinical Safety Disclaimer Banner ── */}
      <div className="p-3.5 rounded-xl bg-slate-950 border border-slate-800 flex items-center gap-3 text-xs text-slate-400">
        <ShieldAlert className="h-5 w-5 shrink-0 text-rose-500" />
        <span>
          Clinical decision support only. Final clinical decisions remain with qualified emergency professionals. Live hardware monitor streaming: <strong className="text-amber-400">NOT CONNECTED</strong>.
        </span>
      </div>

      {feedback && (
        <div
          className={`p-3.5 rounded-xl border text-xs font-bold flex items-center gap-2 ${
            feedback.type === "success"
              ? "bg-emerald-950/60 border-emerald-800 text-emerald-300"
              : "bg-rose-950/60 border-rose-800 text-rose-300"
          }`}
        >
          {feedback.type === "success" ? <CheckCircle2 className="h-4 w-4 shrink-0" /> : <AlertTriangle className="h-4 w-4 shrink-0" />}
          <span>{feedback.message}</span>
        </div>
      )}

      <form onSubmit={handleSubmitAssessment} className="space-y-6">
        {/* ── 0. Case Identification & Receiving Destination ── */}
        <div className="bg-slate-800/80 rounded-2xl p-5 border border-slate-700/60 shadow-lg space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 className="text-sm font-bold text-white">0. Emergency Case &amp; Break-Glass Authorization</h2>
            {isLockedDraftFields && (
              <span className="text-[11px] font-bold text-emerald-300 bg-emerald-950/60 border border-emerald-800 px-2.5 py-1 rounded-lg">
                Submitted Assessment (Use Reassess Triage below to record updates)
              </span>
            )}
          </div>

          <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
            <div>
              <label className="text-xs font-bold text-slate-300 block mb-1">Incident Reference (optional auto-generated)</label>
              <input
                type="text"
                disabled={isLockedDraftFields}
                value={incidentRef}
                onChange={(e) => setIncidentRef(e.target.value)}
                placeholder="e.g. INC-2026-9041"
                className="w-full bg-slate-950 border border-slate-700 rounded-xl p-2.5 text-xs text-white font-mono disabled:opacity-60"
              />
            </div>

            <div>
              <label className="text-xs font-bold text-slate-300 block mb-1">Patient Identification Mode</label>
              <select
                disabled={isLockedDraftFields}
                value={patientMode}
                onChange={(e) => setPatientMode(e.target.value as "IDENTIFIED" | "UNIDENTIFIED")}
                className="w-full bg-slate-950 border border-slate-700 rounded-xl p-2.5 text-xs text-white disabled:opacity-60"
              >
                <option value="UNIDENTIFIED">Unidentified Field Emergency Case</option>
                <option value="IDENTIFIED">Identified Patient (Break-Glass / Consented)</option>
              </select>
            </div>

            <div>
              <label className="text-xs font-bold text-slate-300 block mb-1">Destination Emergency Hospital</label>
              <select
                disabled={isLockedDraftFields}
                value={destinationHospitalId}
                onChange={(e) => setDestinationHospitalId(e.target.value)}
                className="w-full bg-slate-950 border border-slate-700 rounded-xl p-2.5 text-xs text-white disabled:opacity-60"
              >
                <option value="">-- Select Target ED (Optional until Handover) --</option>
                {hospitals.map((h) => (
                  <option key={h.id} value={h.id}>
                    {h.name} {h.city ? `(${h.city})` : ""}
                  </option>
                ))}
              </select>
            </div>
          </div>

          {patientMode === "IDENTIFIED" ? (
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              <div>
                <label className="text-xs font-bold text-slate-300 block mb-1">Patient Profile UUID</label>
                <input
                  type="text"
                  disabled={isLockedDraftFields}
                  value={patientId}
                  onChange={(e) => setPatientId(e.target.value)}
                  placeholder="UUID from Paramedic Patient Lookup"
                  className="w-full bg-slate-950 border border-slate-700 rounded-xl p-2.5 text-xs text-white font-mono disabled:opacity-60"
                />
              </div>
              <div>
                <label className="text-xs font-bold text-slate-300 block mb-1">Active Break-Glass Grant</label>
                <select
                  disabled={isLockedDraftFields}
                  value={breakGlassGrantId}
                  onChange={(e) => setBreakGlassGrantId(e.target.value)}
                  className="w-full bg-slate-950 border border-slate-700 rounded-xl p-2.5 text-xs text-white font-mono disabled:opacity-60"
                >
                  <option value="">Auto-resolve active break-glass grant</option>
                  {grants.map((g) => (
                    <option key={g.id} value={g.id}>
                      Grant #{g.id.slice(0, 8)} · Patient {(g.patientId || g.patient_id || "").slice(0, 8)}
                    </option>
                  ))}
                </select>
              </div>
            </div>
          ) : (
            <div>
              <label className="text-xs font-bold text-slate-300 block mb-1">Unidentified Emergency Case Label</label>
              <input
                type="text"
                disabled={isLockedDraftFields}
                value={unidentifiedLabel}
                onChange={(e) => setUnidentifiedLabel(e.target.value)}
                placeholder="e.g. Unidentified Male RTA Sector-14"
                className="w-full bg-slate-950 border border-slate-700 rounded-xl p-2.5 text-xs text-white disabled:opacity-60"
              />
            </div>
          )}

          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <div>
              <label className="text-xs font-bold text-slate-300 block mb-1">Presenting Complaint (Required to Submit)</label>
              <input
                type="text"
                disabled={isLockedDraftFields}
                value={presentingComplaint}
                onChange={(e) => setPresentingComplaint(e.target.value)}
                placeholder="e.g. Acute crushing retrosternal chest pain radiating to left jaw"
                className="w-full bg-slate-950 border border-slate-700 rounded-xl p-2.5 text-xs text-white disabled:opacity-60"
              />
            </div>
            <div>
              <label className="text-xs font-bold text-slate-300 block mb-1">Incident Scene Location</label>
              <input
                type="text"
                disabled={isLockedDraftFields}
                value={incidentLocation}
                onChange={(e) => setIncidentLocation(e.target.value)}
                placeholder="e.g. NH-48 Junction Milepost 12 (Crew reported)"
                className="w-full bg-slate-950 border border-slate-700 rounded-xl p-2.5 text-xs text-white disabled:opacity-60"
              />
            </div>
          </div>
        </div>

        {/* ── 1. ESI Triage Level Selector ── */}
        <div className="bg-slate-800/80 rounded-2xl p-5 border border-slate-700/60 shadow-lg space-y-4">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-bold text-white flex items-center gap-2">
              <span className="h-2 w-2 rounded-full bg-rose-500" />
              1. Emergency Severity Index (ESI) Classification
            </h2>
            <span className="text-xs text-slate-400">Level 1 (Highest) – Level 5 (Lowest)</span>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-3">
            {esiOptions.map((opt) => {
              const isSelected = selectedEsi === opt.level;
              return (
                <button
                  key={opt.level}
                  type="button"
                  onClick={() => setSelectedEsi(opt.level)}
                  className={`text-left p-3.5 rounded-xl border transition-all flex flex-col justify-between min-h-[100px] ${
                    isSelected
                      ? opt.activeBg
                      : "bg-slate-900/70 border-slate-700/60 hover:border-slate-500"
                  }`}
                >
                  <div>
                    <span className={`inline-block text-[10px] font-black px-2 py-0.5 rounded uppercase mb-1.5 ${opt.badgeColor}`}>
                      LEVEL {opt.level}
                    </span>
                    <h3 className="text-xs font-bold text-white leading-tight">{opt.name}</h3>
                  </div>
                  <p className="text-[11px] text-slate-400 mt-1 leading-snug">{opt.desc}</p>
                </button>
              );
            })}
          </div>

          <div>
            <label className="text-xs font-bold text-slate-300 block mb-1">
              Triage Rationale &amp; Justification (Required for Submission &amp; Reassessment):
            </label>
            <textarea
              rows={2}
              value={triageRationale}
              onChange={(e) => setTriageRationale(e.target.value)}
              placeholder="Document acuity triggers, red flags, and rationale for selected ESI level..."
              className="w-full bg-slate-950 border border-slate-700 rounded-xl p-3 text-xs text-white placeholder-slate-500 focus:ring-2 focus:ring-rose-500"
            />
          </div>
        </div>

        {/* ── 2. Primary Assessment (ABCDE + AVPU) ── */}
        <div className="bg-slate-800/80 rounded-2xl p-5 border border-slate-700/60 shadow-lg space-y-4">
          <h2 className="text-sm font-bold text-white flex items-center gap-2">
            <span className="h-2 w-2 rounded-full bg-cyan-500" />
            2. Primary Assessment Survey (ABCDE)
          </h2>

          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
            <div className="bg-slate-900/60 p-3.5 rounded-xl border border-slate-800">
              <label className="text-xs font-bold text-slate-300 block mb-2">Airway Status</label>
              <select
                value={airway}
                onChange={(e) => setAirway(e.target.value as any)}
                className="w-full bg-slate-950 border border-slate-700 rounded-xl p-2.5 text-xs text-white"
              >
                <option value="PATENT">Patent (Self-Maintaining)</option>
                <option value="MAINTAINABLE">Maintainable (OPA / NPA / Jaw Thrust)</option>
                <option value="OBSTRUCTED">Obstructed (Intubation / Cricothyrotomy Required)</option>
              </select>
            </div>

            <div className="bg-slate-900/60 p-3.5 rounded-xl border border-slate-800">
              <label className="text-xs font-bold text-slate-300 block mb-2">Breathing / Ventilation</label>
              <select
                value={breathing}
                onChange={(e) => setBreathing(e.target.value as any)}
                className="w-full bg-slate-950 border border-slate-700 rounded-xl p-2.5 text-xs text-white"
              >
                <option value="NORMAL">Normal / Symmetrical Effort</option>
                <option value="LABORED">Labored / Accessory Muscle Use</option>
                <option value="WHEEZING">Wheezing / Bronchospasm</option>
                <option value="APNEIC">Apneic / Inadequate (BVM Assisted)</option>
              </select>
            </div>

            <div className="bg-slate-900/60 p-3.5 rounded-xl border border-slate-800">
              <label className="text-xs font-bold text-slate-300 block mb-2">Circulation & Pulses</label>
              <select
                value={circulation}
                onChange={(e) => setCirculation(e.target.value as any)}
                className="w-full bg-slate-950 border border-slate-700 rounded-xl p-2.5 text-xs text-white"
              >
                <option value="NORMAL_PULSE">Strong Radial Pulses / Normal Cap Refill</option>
                <option value="WEAK_RAPID">Weak / Thready Rapid Pulse</option>
                <option value="ABSENT_RADIAL">Absent Radial (Carotid Present / Hypotension)</option>
              </select>
            </div>

            <div className="bg-slate-900/60 p-3.5 rounded-xl border border-slate-800">
              <label className="text-xs font-bold text-slate-300 block mb-2">Consciousness (AVPU)</label>
              <select
                value={consciousness}
                onChange={(e) => setConsciousness(e.target.value as any)}
                className="w-full bg-slate-950 border border-slate-700 rounded-xl p-2.5 text-xs text-white"
              >
                <option value="ALERT">A — Alert &amp; Oriented</option>
                <option value="VOICE">V — Responds to Verbal Stimuli</option>
                <option value="PAIN">P — Responds to Painful Stimuli</option>
                <option value="UNRESPONSIVE">U — Unresponsive</option>
              </select>
            </div>

            <div className="bg-slate-900/60 p-3.5 rounded-xl border border-slate-800">
              <label className="text-xs font-bold text-slate-300 block mb-2">Hemorrhage & Trauma</label>
              <select
                value={bleedingTrauma}
                onChange={(e) => setBleedingTrauma(e.target.value as any)}
                className="w-full bg-slate-950 border border-slate-700 rounded-xl p-2.5 text-xs text-white"
              >
                <option value="NONE">None Observed</option>
                <option value="CONTROLLED">Minor Bleeding Controlled</option>
                <option value="SEVERE_HEMORRHAGE">Severe Hemorrhage (Tourniquet / Gauze Packed)</option>
                <option value="POLYTRAUMA">Multi-System Polytrauma</option>
              </select>
            </div>

            <div className="bg-slate-900/60 p-3.5 rounded-xl border border-slate-800 grid grid-cols-2 gap-2">
              <div>
                <label className="text-xs font-bold text-slate-300 block mb-1">GCS (3–15)</label>
                <input
                  type="number"
                  min="3"
                  max="15"
                  value={gcsScore}
                  onChange={(e) => setGcsScore(e.target.value)}
                  className="w-full bg-slate-950 border border-slate-700 rounded-xl p-2 text-xs text-white font-mono"
                />
              </div>
              <div>
                <label className="text-xs font-bold text-slate-300 block mb-1">Pain (0–10)</label>
                <input
                  type="number"
                  min="0"
                  max="10"
                  value={painScore}
                  onChange={(e) => setPainScore(e.target.value)}
                  className="w-full bg-slate-950 border border-slate-700 rounded-xl p-2 text-xs text-white font-mono"
                />
              </div>
            </div>
          </div>
        </div>

        {/* ── 3. Allergies, History & Clinical Interventions ── */}
        <div className="bg-slate-800/80 rounded-2xl p-5 border border-slate-700/60 shadow-lg space-y-4">
          <h2 className="text-sm font-bold text-white flex items-center gap-2">
            <span className="h-2 w-2 rounded-full bg-amber-500" />
            3. Allergies, Field History &amp; Interventions
          </h2>

          <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
            <div>
              <label className="text-xs font-bold text-slate-300 block mb-1">Allergies Summary</label>
              <textarea
                rows={2}
                disabled={isLockedDraftFields}
                value={allergiesSummary}
                onChange={(e) => setAllergiesSummary(e.target.value)}
                placeholder="NKDA or documented drug/food allergies..."
                className="w-full bg-slate-950 border border-slate-700 rounded-xl p-2.5 text-xs text-white disabled:opacity-60"
              />
            </div>
            <div>
              <label className="text-xs font-bold text-slate-300 block mb-1">Relevant History</label>
              <textarea
                rows={2}
                disabled={isLockedDraftFields}
                value={relevantHistorySummary}
                onChange={(e) => setRelevantHistorySummary(e.target.value)}
                placeholder="PMH, anticoagulants, last oral intake, event timeline..."
                className="w-full bg-slate-950 border border-slate-700 rounded-xl p-2.5 text-xs text-white disabled:opacity-60"
              />
            </div>
            <div>
              <label className="text-xs font-bold text-slate-300 block mb-1">Interventions Documented</label>
              <textarea
                rows={2}
                disabled={isLockedDraftFields}
                value={interventionsSummary}
                onChange={(e) => setInterventionsSummary(e.target.value)}
                placeholder="IV access, O2 therapy, fluids, medications, immobilization..."
                className="w-full bg-slate-950 border border-slate-700 rounded-xl p-2.5 text-xs text-white disabled:opacity-60"
              />
            </div>
          </div>
        </div>

        {/* ── 4. Field Vitals Monitoring (Task 21 Integration) ── */}
        <div className="bg-slate-800/80 rounded-2xl p-5 border border-slate-700/60 shadow-lg space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 className="text-sm font-bold text-white flex items-center gap-2">
              <HeartPulse className="h-4 w-4 text-rose-500" />
              4. Field Physiological Vitals (Reuses Task 21 Time-Series Ledger)
            </h2>
            <button
              type="button"
              disabled={!activeAssessment || busyAction !== null}
              onClick={handleRecordVitals}
              className="inline-flex items-center gap-1.5 rounded-xl bg-sky-600 hover:bg-sky-500 disabled:opacity-50 px-3.5 py-2 text-xs font-bold text-white"
            >
              <Heart className="h-3.5 w-3.5" />
              {busyAction === "VITALS" ? "Recording Vitals..." : "Record Vitals Reading"}
            </button>
          </div>

          <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-3">
            <div className="bg-slate-900/60 p-3 rounded-xl border border-slate-800">
              <label className="text-[11px] font-bold text-slate-400 block mb-1">Heart Rate (bpm)</label>
              <input type="number" value={heartRate} onChange={(e) => setHeartRate(e.target.value)} className="w-full bg-slate-950 border border-slate-700 rounded-lg p-2 text-sm text-white font-mono" placeholder="60-100" />
            </div>
            <div className="bg-slate-900/60 p-3 rounded-xl border border-slate-800">
              <label className="text-[11px] font-bold text-slate-400 block mb-1">Systolic BP (mmHg)</label>
              <input type="number" value={systolicBp} onChange={(e) => setSystolicBp(e.target.value)} className="w-full bg-slate-950 border border-slate-700 rounded-lg p-2 text-sm text-white font-mono" placeholder="90-140" />
            </div>
            <div className="bg-slate-900/60 p-3 rounded-xl border border-slate-800">
              <label className="text-[11px] font-bold text-slate-400 block mb-1">Diastolic BP (mmHg)</label>
              <input type="number" value={diastolicBp} onChange={(e) => setDiastolicBp(e.target.value)} className="w-full bg-slate-950 border border-slate-700 rounded-lg p-2 text-sm text-white font-mono" placeholder="60-90" />
            </div>
            <div className="bg-slate-900/60 p-3 rounded-xl border border-slate-800">
              <label className="text-[11px] font-bold text-slate-400 block mb-1">Resp. Rate (/min)</label>
              <input type="number" value={respiratoryRate} onChange={(e) => setRespiratoryRate(e.target.value)} className="w-full bg-slate-950 border border-slate-700 rounded-lg p-2 text-sm text-white font-mono" placeholder="12-20" />
            </div>
            <div className="bg-slate-900/60 p-3 rounded-xl border border-slate-800">
              <label className="text-[11px] font-bold text-slate-400 block mb-1">SpO2 (%)</label>
              <input type="number" value={oxygenSaturation} onChange={(e) => setOxygenSaturation(e.target.value)} className="w-full bg-slate-950 border border-slate-700 rounded-lg p-2 text-sm text-white font-mono" placeholder="95-100" />
            </div>
            <div className="bg-slate-900/60 p-3 rounded-xl border border-slate-800">
              <label className="text-[11px] font-bold text-slate-400 block mb-1">Temperature (°C)</label>
              <input type="number" step="0.1" value={temperature} onChange={(e) => setTemperature(e.target.value)} className="w-full bg-slate-950 border border-slate-700 rounded-lg p-2 text-sm text-white font-mono" placeholder="36.5-37.5" />
            </div>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
            <div className="bg-slate-900/60 p-3 rounded-xl border border-slate-800">
              <label className="text-[11px] font-bold text-slate-400 block mb-1">Blood Glucose (mg/dL)</label>
              <input type="number" value={bloodGlucose} onChange={(e) => setBloodGlucose(e.target.value)} className="w-full bg-slate-950 border border-slate-700 rounded-lg p-2 text-sm text-white font-mono" placeholder="70-140" />
            </div>
            <div className="md:col-span-2">
              <label className="text-xs font-bold text-slate-300 block mb-1">Field Clinical Assessment Notes:</label>
              <textarea
                rows={2}
                disabled={isLockedDraftFields}
                value={clinicalNotes}
                onChange={(e) => setClinicalNotes(e.target.value)}
                placeholder="Physical exam findings, mechanism of injury, telemetry notes..."
                className="w-full bg-slate-950 border border-slate-700 rounded-xl p-2.5 text-xs text-white placeholder-slate-500 disabled:opacity-60"
              />
            </div>
          </div>

          {evaluation.flags.length > 0 && (
            <div className="p-3 bg-rose-950/40 border border-rose-800/60 rounded-xl space-y-1.5">
              <span className="text-xs font-bold text-rose-300 flex items-center gap-1.5">
                <AlertTriangle className="h-4 w-4 text-rose-400 shrink-0" />
                Abnormal Field Threshold Alert:
              </span>
              <div className="flex flex-wrap gap-2 pt-1">
                {evaluation.flags.map((flag, idx) => (
                  <span key={idx} className="text-xs font-mono font-bold bg-rose-900/60 text-rose-200 border border-rose-700/60 px-2.5 py-1 rounded-md">
                    {flag}
                  </span>
                ))}
              </div>
            </div>
          )}

          {activeAssessment && activeAssessment.vitals.length > 0 && (
            <div className="space-y-2 pt-2">
              <p className="text-xs font-bold text-slate-300">Persisted Field Vitals Observations ({activeAssessment.vitals.length})</p>
              <div className="space-y-2">
                {activeAssessment.vitals.map((v) => (
                  <div key={v.id} className="rounded-xl border border-slate-700 bg-slate-950/70 p-3 text-xs flex flex-wrap items-center justify-between gap-2">
                    <div className="flex flex-wrap items-center gap-3 font-mono text-slate-200">
                      <span className="text-slate-400">{new Date(v.recordedAt).toLocaleString()}</span>
                      {v.heartRate != null && <span>HR {v.heartRate}</span>}
                      {v.systolicBp != null && <span>BP {v.systolicBp}/{v.diastolicBp ?? "--"}</span>}
                      {v.spo2 != null && <span>SpO2 {v.spo2}%</span>}
                      {v.respiratoryRate != null && <span>RR {v.respiratoryRate}</span>}
                      {v.bloodGlucose != null && <span>BG {v.bloodGlucose}</span>}
                    </div>
                    {v.isCritical && (
                      <span className="text-[11px] font-bold text-rose-300 bg-rose-950/70 border border-rose-800 px-2 py-0.5 rounded">
                        {v.criticalFlags.join(" · ")}
                      </span>
                    )}
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>

        {/* ── Action Buttons ── */}
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex flex-wrap items-center gap-2">
            {!isLockedDraftFields && (
              <button
                type="button"
                disabled={busyAction !== null}
                onClick={handleSaveDraft}
                className="inline-flex items-center gap-2 bg-slate-800 hover:bg-slate-700 text-slate-100 font-bold px-5 py-3 rounded-xl border border-slate-700 text-xs min-h-[44px]"
              >
                <Save className="h-4 w-4" />
                {busyAction === "SAVE_DRAFT" ? "Saving Draft..." : activeAssessment ? "Update Assessment Draft" : "Save Assessment Draft"}
              </button>
            )}

            {activeAssessment && (
              <button
                type="button"
                disabled={busyAction !== null}
                onClick={handleReassessTriage}
                className="inline-flex items-center gap-2 bg-amber-600 hover:bg-amber-500 text-white font-bold px-5 py-3 rounded-xl text-xs min-h-[44px]"
              >
                <RotateCcw className="h-4 w-4" />
                {busyAction === "REASSESS" ? "Recording Revision..." : "Record Triage Reassessment"}
              </button>
            )}
          </div>

          <div className="flex flex-wrap items-center gap-2">
            {activeAssessment?.status === "SUBMITTED" && (
              <Link
                href={`/paramedic/handover?assessmentId=${activeAssessment.id}${
                  activeAssessment.destinationHospitalId ? `&hospitalId=${activeAssessment.destinationHospitalId}` : ""
                }`}
                className="inline-flex items-center gap-2 bg-emerald-600 hover:bg-emerald-500 text-white font-bold px-5 py-3 rounded-xl text-xs min-h-[44px]"
              >
                <span>Create / Open SBAR Handover</span>
                <ArrowRight className="h-4 w-4" />
              </Link>
            )}

            {!isLockedDraftFields && (
              <button
                type="submit"
                disabled={busyAction !== null}
                className="inline-flex items-center justify-center gap-2 bg-rose-600 hover:bg-rose-500 text-white font-bold px-6 py-3 rounded-xl transition-colors shadow-lg shadow-rose-600/30 text-xs min-h-[44px]"
              >
                <FileCheck className="h-4 w-4" />
                {busyAction === "SUBMIT" ? "Submitting..." : "Validate & Submit Field Assessment"}
              </button>
            )}
          </div>
        </div>
      </form>

      {/* ── Immutable Triage & Reassessment History ── */}
      {activeAssessment && activeAssessment.triageRecords.length > 0 && (
        <div className="bg-slate-800/70 rounded-2xl p-5 border border-slate-700/60 space-y-3">
          <h2 className="text-sm font-bold text-white flex items-center gap-2">
            <History className="h-4 w-4 text-amber-400" />
            Immutable Triage &amp; Reassessment History ({activeAssessment.triageRecords.length} Revisions)
          </h2>
          <div className="space-y-2.5">
            {activeAssessment.triageRecords.map((tr) => (
              <div key={tr.id} className="rounded-xl border border-slate-700 bg-slate-950/70 p-3.5 text-xs space-y-1.5">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex items-center gap-2">
                    <span className="font-mono font-bold bg-slate-900 px-2 py-0.5 rounded border border-slate-700 text-white">
                      Revision #{tr.revisionNumber}
                    </span>
                    <span className="font-bold px-2 py-0.5 rounded bg-rose-600 text-white">ESI-{tr.esiLevel}</span>
                    {tr.isReassessment && (
                      <span className="font-bold px-2 py-0.5 rounded bg-amber-950/80 text-amber-300 border border-amber-800">
                        REASSESSMENT
                      </span>
                    )}
                  </div>
                  <span className="text-slate-400 flex items-center gap-1">
                    <Clock className="h-3 w-3" />
                    {new Date(tr.assessedAt).toLocaleString()} {tr.assessedByName ? `· ${tr.assessedByName}` : ""}
                  </span>
                </div>
                <p className="text-slate-300">{tr.triageRationale}</p>
                <p className="text-[11px] font-mono text-slate-400">
                  A:{tr.airwayStatus} · B:{tr.breathingStatus} · C:{tr.circulationStatus} · AVPU:{tr.consciousnessAvpu} · Trauma:{tr.bleedingTrauma}
                  {tr.gcsScore != null ? ` · GCS:${tr.gcsScore}` : ""}
                </p>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}

export default function ParamedicTriagePage() {
  return (
    <Suspense
      fallback={
        <div className="p-12 text-center text-slate-400">
          <div className="animate-spin h-8 w-8 border-2 border-rose-500 border-t-transparent rounded-full mx-auto mb-3" />
          <p className="text-xs">Loading field triage workspace...</p>
        </div>
      }
    >
      <TriageWorkspaceContent />
    </Suspense>
  );
}
