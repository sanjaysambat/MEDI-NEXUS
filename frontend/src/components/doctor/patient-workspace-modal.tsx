"use client";

import { useState } from "react";
import Link from "next/link";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import {
  User,
  FileText,
  Calendar,
  Clock,
  Activity,
  Pill,
  FlaskConical,
  Video,
  AlertTriangle,
  CheckCircle2,
  ExternalLink,
  Plus,
  X,
  Stethoscope,
  ShieldAlert,
  ShieldCheck,
  Check,
  Download,
  Loader2,
} from "lucide-react";
import type { AppointmentDetail } from "@/types";
import { patientService, type PatientProfileData } from "@/services/patient.service";
import { medicalRecordService, type MedicalRecord } from "@/services/medical-record.service";
import { prescriptionService, type Prescription, type Medicine } from "@/services/prescription.service";
import {
  laboratoryService,
  type LabOrder,
  type DiagnosticReport,
  type LabReportVerification,
  type Laboratory,
  type LabTest,
} from "@/services/laboratory.service";
import { clinicalAiService, type MedicationSafetyCheckOut } from "@/services/clinical-ai.service";
import { ehrService, type TimelineEvent } from "@/services/ehr.service";
import { radiologyService, type ImagingStudy, type ImagingStudyReport } from "@/services/radiology.service";
import { telemedicineService } from "@/services/telemedicine.service";
import { paramedicService } from "@/services/paramedic.service";
import { Skeleton } from "@/components/ui/skeleton";
import { Button } from "@/components/ui/button";

interface PatientWorkspaceModalProps {
  open: boolean;
  onClose: () => void;
  appointment: AppointmentDetail | null;
  patientId?: string;
}

export function PatientWorkspaceModal({
  open,
  onClose,
  appointment,
  patientId: initialPatientId,
}: PatientWorkspaceModalProps) {
  const qc = useQueryClient();
  const [activeTab, setActiveTab] = useState<"NOTES" | "DEMOGRAPHICS" | "TIMELINE" | "PRESCRIPTIONS" | "LABS" | "IMAGING" | "EMERGENCY">("NOTES");

  // Determine authorized target patient ID
  const effectivePatientId =
    initialPatientId ||
    appointment?.patientId ||
    appointment?.patientUserId ||
    "";

  // 1. Patient Demographic Profile Query
  const patientProfileQuery = useQuery({
    queryKey: ["doctor-patient-workspace-profile", effectivePatientId],
    queryFn: () => patientService.getPatientById(effectivePatientId),
    enabled: open && Boolean(effectivePatientId),
  });

  // 2. Patient Medical Records Query
  const recordsQuery = useQuery({
    queryKey: ["doctor-patient-records", effectivePatientId],
    queryFn: () => medicalRecordService.list({ patientId: effectivePatientId }),
    enabled: open && Boolean(effectivePatientId),
  });

  // 3. Patient Clinical Timeline Query
  const timelineQuery = useQuery({
    queryKey: ["doctor-patient-timeline", effectivePatientId],
    queryFn: () => ehrService.getTimeline({ patient_id: effectivePatientId }),
    enabled: open && Boolean(effectivePatientId),
  });

  // 4. Patient Prescriptions Query
  const prescriptionsQuery = useQuery({
    queryKey: ["doctor-patient-prescriptions", effectivePatientId],
    queryFn: () => prescriptionService.list({ patientId: effectivePatientId }),
    enabled: open && Boolean(effectivePatientId),
  });

  // 5. Patient Lab Orders Query (Scoped to authorized patient)
  const labOrdersQuery = useQuery({
    queryKey: ["doctor-patient-lab-orders", effectivePatientId],
    queryFn: () => laboratoryService.listOrders({ patientId: effectivePatientId }),
    enabled: open && Boolean(effectivePatientId),
  });

  // 5b. Patient Verified Lab Reports Query (Scoped to authorized patient)
  const labReportsQuery = useQuery({
    queryKey: ["doctor-patient-lab-reports", effectivePatientId],
    queryFn: () => laboratoryService.listReports({ patientId: effectivePatientId }),
    enabled: open && Boolean(effectivePatientId),
  });

  // 5c. Patient Pre-Hospital Emergency Field & Handover Records Query
  const emergencyFieldQuery = useQuery({
    queryKey: ["doctor-patient-emergency-field", effectivePatientId],
    queryFn: () => paramedicService.getPatientFieldRecords(effectivePatientId),
    enabled: open && Boolean(effectivePatientId),
  });

  // 5d. Patient Diagnostic Imaging Studies Query
  const imagingStudiesQuery = useQuery({
    queryKey: ["doctor-patient-imaging", effectivePatientId],
    queryFn: () => radiologyService.getPatientImagingHistory(effectivePatientId),
    enabled: open && Boolean(effectivePatientId),
  });
  const [selectedImagingStudyReport, setSelectedImagingStudyReport] = useState<ImagingStudyReport | null>(null);
  const [imagingModalError, setImagingModalError] = useState<string | null>(null);

  const [downloadingLabPdfId, setDownloadingLabPdfId] = useState<string | null>(null);
  const [labPdfError, setLabPdfError] = useState<string | null>(null);
  const [labReportVerifyResult, setLabReportVerifyResult] = useState<LabReportVerification | null>(null);

  // 6. Formulary Medicines Query for Prescription Authoring
  const medicinesQuery = useQuery({
    queryKey: ["formulary-medicines-catalogue"],
    queryFn: () => prescriptionService.listMedicines({ limit: 100 }),
    enabled: open && activeTab === "PRESCRIPTIONS",
  });

  // 7. Registered Laboratories Directory Query for Lab Ordering
  const laboratoriesQuery = useQuery({
    queryKey: ["laboratories-directory-list"],
    queryFn: () => laboratoryService.listLaboratories({ limit: 100 }),
    enabled: open && activeTab === "LABS",
  });

  // Clinical Note Form State
  const [noteTitle, setNoteTitle] = useState("");
  const [recordType, setRecordType] = useState("consultation_note");
  const [description, setDescription] = useState("");
  const [diagnosisNotes, setDiagnosisNotes] = useState("");
  const [clinicalNotes, setClinicalNotes] = useState("");
  const [submitSuccess, setSubmitSuccess] = useState(false);
  const [submitError, setSubmitError] = useState<string | null>(null);

  // Prescription Authoring State
  const [showNewPrescriptionForm, setShowNewPrescriptionForm] = useState(false);
  const [selectedMedicineId, setSelectedMedicineId] = useState("");
  const [dosage, setDosage] = useState("");
  const [frequency, setFrequency] = useState("Once daily");
  const [duration, setDuration] = useState("7 days");
  const [route, setRoute] = useState("Oral");
  const [instructions, setInstructions] = useState("");
  const [prescriptionNotes, setPrescriptionNotes] = useState("");
  const [expiresAt, setExpiresAt] = useState("");
  const [prescriptionSuccess, setPrescriptionSuccess] = useState(false);
  const [prescriptionError, setPrescriptionError] = useState<string | null>(null);

  // Clinical AI Safety Screening State
  const [safetyScreening, setSafetyScreening] = useState<MedicationSafetyCheckOut | null>(null);
  const [isCheckingSafety, setIsCheckingSafety] = useState(false);
  const [safetyError, setSafetyError] = useState<string | null>(null);

  // Diagnostic Lab Ordering State
  const [showNewLabOrderForm, setShowNewLabOrderForm] = useState(false);
  const [selectedLabId, setSelectedLabId] = useState("");
  const [selectedTestId, setSelectedTestId] = useState("");
  const [orderNotes, setOrderNotes] = useState("");
  const [labOrderSuccess, setLabOrderSuccess] = useState(false);
  const [labOrderError, setLabOrderError] = useState<string | null>(null);

  // Tests for Selected Laboratory
  const labTestsQuery = useQuery({
    queryKey: ["lab-tests-by-laboratory", selectedLabId],
    queryFn: () => laboratoryService.listTests(selectedLabId),
    enabled: Boolean(selectedLabId) && showNewLabOrderForm,
  });

  // Clinical Note Mutation
  const createRecordMutation = useMutation({
    mutationFn: async () => {
      if (!effectivePatientId) {
        throw new Error("Missing authorized patient identifier.");
      }
      return medicalRecordService.create({
        patientId: effectivePatientId,
        appointmentId: appointment?.id || undefined,
        recordType,
        title: noteTitle.trim() || `Consultation Note: ${appointment?.reason || "Clinical Encounter"}`,
        description: description.trim() || undefined,
        diagnosisNotes: diagnosisNotes.trim() || undefined,
        clinicalNotes: clinicalNotes.trim() || undefined,
      });
    },
    onSuccess: () => {
      setSubmitSuccess(true);
      setSubmitError(null);
      setNoteTitle("");
      setDescription("");
      setDiagnosisNotes("");
      setClinicalNotes("");
      void qc.invalidateQueries({ queryKey: ["doctor-patient-records", effectivePatientId] });
      void qc.invalidateQueries({ queryKey: ["doctor-patient-timeline", effectivePatientId] });
      void qc.invalidateQueries({ queryKey: ["doctor-appointments-dashboard"] });
      void qc.invalidateQueries({ queryKey: ["my-appointments"] });
      setTimeout(() => setSubmitSuccess(false), 4000);
    },
    onError: (err: any) => {
      setSubmitError(err.message || "Failed to save clinical encounter record.");
    },
  });

  // Clinical AI Pre-submission Safety Check
  const handleRunSafetyCheck = async () => {
    if (!effectivePatientId) {
      setSafetyError("Target patient profile identifier required for screening.");
      return;
    }
    const med = medicinesQuery.data?.find((m) => m.id === selectedMedicineId);
    const medName = med ? `${med.name}${med.strength ? ` ${med.strength}` : ""}` : "";
    if (!medName) {
      setSafetyError("Select a medication from the formulary catalog to run safety screening.");
      return;
    }
    try {
      setIsCheckingSafety(true);
      setSafetyError(null);
      const result = await clinicalAiService.checkMedicationSafety({
        patient_id: effectivePatientId,
        medications: [medName],
        appointment_id: appointment?.id || undefined,
        clinical_notes: prescriptionNotes.trim() || undefined,
      });
      setSafetyScreening(result);
    } catch (err: any) {
      setSafetyError(err.message || "Failed to complete clinical safety screening.");
    } finally {
      setIsCheckingSafety(false);
    }
  };

  // Prescription Authoring Mutation
  const createPrescriptionMutation = useMutation({
    mutationFn: async () => {
      if (!effectivePatientId) {
        throw new Error("Missing authorized patient identifier.");
      }
      if (!selectedMedicineId) {
        throw new Error("Please select a formulary medicine.");
      }
      return prescriptionService.create({
        patientId: effectivePatientId,
        appointmentId: appointment?.id || undefined,
        notes: prescriptionNotes.trim() || undefined,
        expiresAt: expiresAt || undefined,
        items: [
          {
            medicineId: selectedMedicineId,
            dosage: dosage.trim() || undefined,
            frequency: frequency.trim() || undefined,
            duration: duration.trim() || undefined,
            route: route.trim() || undefined,
            instructions: instructions.trim() || undefined,
          },
        ],
      });
    },
    onSuccess: () => {
      setPrescriptionSuccess(true);
      setPrescriptionError(null);
      setShowNewPrescriptionForm(false);
      setSelectedMedicineId("");
      setDosage("");
      setInstructions("");
      setPrescriptionNotes("");
      setExpiresAt("");
      setSafetyScreening(null);
      void qc.invalidateQueries({ queryKey: ["doctor-patient-prescriptions", effectivePatientId] });
      void qc.invalidateQueries({ queryKey: ["doctor-patient-timeline", effectivePatientId] });
      setTimeout(() => setPrescriptionSuccess(false), 4000);
    },
    onError: (err: any) => {
      setPrescriptionError(err.message || "Failed to issue prescription.");
    },
  });

  // Diagnostic Lab Order Mutation
  const createLabOrderMutation = useMutation({
    mutationFn: async () => {
      if (!effectivePatientId) {
        throw new Error("Missing authorized patient identifier.");
      }
      if (!selectedLabId) {
        throw new Error("Please select a licensed diagnostic laboratory.");
      }
      if (!selectedTestId) {
        throw new Error("Please select a diagnostic test from the laboratory catalogue.");
      }
      return laboratoryService.createOrder({
        laboratoryId: selectedLabId,
        patientId: effectivePatientId,
        appointmentId: appointment?.id || undefined,
        testIds: [selectedTestId],
        orderNotes: orderNotes.trim() || undefined,
      });
    },
    onSuccess: () => {
      setLabOrderSuccess(true);
      setLabOrderError(null);
      setShowNewLabOrderForm(false);
      setSelectedLabId("");
      setSelectedTestId("");
      setOrderNotes("");
      void qc.invalidateQueries({ queryKey: ["doctor-patient-lab-orders", effectivePatientId] });
      void qc.invalidateQueries({ queryKey: ["doctor-patient-timeline", effectivePatientId] });
      setTimeout(() => setLabOrderSuccess(false), 4000);
    },
    onError: (err: any) => {
      setLabOrderError(err.message || "Failed to place diagnostic laboratory order.");
    },
  });

  // Telemedicine Session Launcher
  const [launchingTelemed, setLaunchingTelemed] = useState(false);
  const handleLaunchTelemedicine = async () => {
    if (!appointment) return;
    try {
      setLaunchingTelemed(true);
      const session = await telemedicineService.createSession(appointment.id);
      if (session?.id) {
        window.location.href = `/consultation/${session.id}`;
      }
    } catch (err: any) {
      setSubmitError(err.message || "Unable to launch telemedicine consultation.");
    } finally {
      setLaunchingTelemed(false);
    }
  };

  if (!open) return null;

  const patient = patientProfileQuery.data;
  const isTelemedicine = appointment?.appointmentType === "TELEMEDICINE";

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-labelledby="patient-workspace-title"
      className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/60 backdrop-blur-xs p-4 sm:p-6 overflow-y-auto"
    >
      <div className="relative w-full max-w-5xl rounded-2xl bg-white shadow-2xl border border-slate-200 overflow-hidden flex flex-col max-h-[90vh]">
        {/* Modal Header */}
        <div className="flex items-center justify-between border-b border-slate-100 bg-slate-50/80 px-6 py-4">
          <div className="flex items-center gap-3">
            <div className="grid h-10 w-10 place-items-center rounded-xl bg-sky-100 text-sky-800">
              <Stethoscope className="h-5 w-5" />
            </div>
            <div>
              <div className="flex items-center gap-2">
                <h2 id="patient-workspace-title" className="text-lg font-bold text-slate-900">
                  Patient Clinical Workspace
                </h2>
                {isTelemedicine && (
                  <span className="inline-flex items-center gap-1 rounded-full bg-indigo-50 px-2 py-0.5 text-[11px] font-semibold text-indigo-700 border border-indigo-200">
                    <Video className="h-3 w-3" />
                    Telemedicine
                  </span>
                )}
              </div>
              <p className="text-xs text-slate-500">
                {patient?.fullName ? `Subject: ${patient.fullName}` : (appointment?.patientName ? `Patient: ${appointment.patientName}` : `Patient ID: ${effectivePatientId.slice(0, 12)}…`)}
                {appointment?.date && ` · Scheduled: ${appointment.date} ${appointment.time}`}
              </p>
            </div>
          </div>

          <button
            type="button"
            onClick={onClose}
            className="rounded-lg p-2 text-slate-400 hover:bg-slate-200/60 hover:text-slate-600 transition"
            aria-label="Close patient workspace"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        {/* Telemedicine Banner */}
        {isTelemedicine && (
          <div className="bg-indigo-50/80 border-b border-indigo-100 px-6 py-3 flex items-center justify-between gap-4">
            <div className="flex items-center gap-2 text-xs text-indigo-900">
              <Video className="h-4 w-4 text-indigo-600 shrink-0" />
              <span>
                This encounter is a scheduled <strong>Virtual Telemedicine Consultation</strong> with WebRTC video signaling.
              </span>
            </div>
            <button
              type="button"
              onClick={handleLaunchTelemedicine}
              disabled={launchingTelemed}
              className="inline-flex items-center gap-1.5 rounded-lg bg-indigo-600 px-3 py-1.5 text-xs font-semibold text-white shadow-xs hover:bg-indigo-700 transition shrink-0"
            >
              <Video className="h-3.5 w-3.5" />
              <span>{launchingTelemed ? "Connecting Room…" : "Launch Video Call"}</span>
            </button>
          </div>
        )}

        {/* Workspace Navigation Tabs */}
        <div className="flex border-b border-slate-200 bg-white px-6 overflow-x-auto text-xs font-semibold text-slate-600">
          <button
            type="button"
            onClick={() => setActiveTab("NOTES")}
            className={`border-b-2 py-3 px-3 transition whitespace-nowrap ${
              activeTab === "NOTES"
                ? "border-sky-600 text-sky-700 font-bold"
                : "border-transparent hover:text-slate-900"
            }`}
          >
            Clinical Encounter Note
          </button>
          <button
            type="button"
            onClick={() => setActiveTab("DEMOGRAPHICS")}
            className={`border-b-2 py-3 px-3 transition whitespace-nowrap ${
              activeTab === "DEMOGRAPHICS"
                ? "border-sky-600 text-sky-700 font-bold"
                : "border-transparent hover:text-slate-900"
            }`}
          >
            Demographics & History
          </button>
          <button
            type="button"
            onClick={() => setActiveTab("TIMELINE")}
            className={`border-b-2 py-3 px-3 transition whitespace-nowrap ${
              activeTab === "TIMELINE"
                ? "border-sky-600 text-sky-700 font-bold"
                : "border-transparent hover:text-slate-900"
            }`}
          >
            Clinical Timeline
          </button>
          <button
            type="button"
            onClick={() => setActiveTab("PRESCRIPTIONS")}
            className={`border-b-2 py-3 px-3 transition whitespace-nowrap ${
              activeTab === "PRESCRIPTIONS"
                ? "border-sky-600 text-sky-700 font-bold"
                : "border-transparent hover:text-slate-900"
            }`}
          >
            Prescriptions ({prescriptionsQuery.data?.length ?? 0})
          </button>
          <button
            type="button"
            onClick={() => setActiveTab("LABS")}
            className={`border-b-2 py-3 px-3 transition whitespace-nowrap ${
              activeTab === "LABS"
                ? "border-sky-600 text-sky-700 font-bold"
                : "border-transparent hover:text-slate-900"
            }`}
          >
            Diagnostic Lab Orders ({labOrdersQuery.data?.length ?? 0})
          </button>
          <button
            type="button"
            onClick={() => setActiveTab("IMAGING")}
            className={`border-b-2 py-3 px-3 transition whitespace-nowrap ${
              activeTab === "IMAGING"
                ? "border-sky-600 text-sky-700 font-bold"
                : "border-transparent hover:text-slate-900"
            }`}
          >
            Imaging Reports ({imagingStudiesQuery.data?.length ?? 0})
          </button>
          <button
            type="button"
            onClick={() => setActiveTab("EMERGENCY")}
            className={`border-b-2 py-3 px-3 transition whitespace-nowrap ${
              activeTab === "EMERGENCY"
                ? "border-rose-600 text-rose-700 font-bold"
                : "border-transparent hover:text-slate-900"
            }`}
          >
            Emergency Field &amp; Handover ({emergencyFieldQuery.data?.assessments?.length ?? 0})
          </button>
        </div>

        {/* Modal Scrollable Body */}
        <div className="flex-1 overflow-y-auto p-6 space-y-6">
          {/* TAB 1: CLINICAL ENCOUNTER NOTE */}
          {activeTab === "NOTES" && (
            <div className="space-y-6">
              {submitSuccess && (
                <div className="rounded-xl border border-emerald-200 bg-emerald-50 p-4 text-xs text-emerald-800 flex items-center gap-2">
                  <CheckCircle2 className="h-4 w-4 text-emerald-600 shrink-0" />
                  <span>Clinical note securely written to patient&apos;s EHR timeline.</span>
                </div>
              )}

              {submitError && (
                <div className="rounded-xl border border-rose-200 bg-rose-50 p-4 text-xs text-rose-800 flex items-center gap-2">
                  <AlertTriangle className="h-4 w-4 text-rose-600 shrink-0" />
                  <span>{submitError}</span>
                </div>
              )}

              <div className="grid gap-4 sm:grid-cols-2">
                <div>
                  <label className="block text-xs font-semibold text-slate-700 mb-1">
                    Encounter Record Type
                  </label>
                  <select
                    value={recordType}
                    onChange={(e) => setRecordType(e.target.value)}
                    className="w-full rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs text-slate-800 focus:border-sky-500 focus:outline-hidden"
                  >
                    <option value="consultation_note">Consultation / SOAP Note</option>
                    <option value="progress_note">Progress Note</option>
                    <option value="clinical_summary">Clinical Summary</option>
                    <option value="discharge_summary">Discharge Summary</option>
                    <option value="referral_letter">Referral Note</option>
                  </select>
                </div>

                <div>
                  <label className="block text-xs font-semibold text-slate-700 mb-1">
                    Encounter Title
                  </label>
                  <input
                    type="text"
                    value={noteTitle}
                    onChange={(e) => setNoteTitle(e.target.value)}
                    placeholder={appointment?.reason ? `Consultation: ${appointment.reason}` : "General Consultation"}
                    className="w-full rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs text-slate-800 focus:border-sky-500 focus:outline-hidden"
                  />
                </div>
              </div>

              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1">
                  Clinical Examination & Findings
                </label>
                <textarea
                  rows={3}
                  value={description}
                  onChange={(e) => setDescription(e.target.value)}
                  placeholder="Subjective complaints, objective vitals, physical examination observations..."
                  className="w-full rounded-lg border border-slate-200 bg-white p-3 text-xs text-slate-800 focus:border-sky-500 focus:outline-hidden"
                />
              </div>

              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1">
                  Differential / Final Diagnosis Notes
                </label>
                <textarea
                  rows={2}
                  value={diagnosisNotes}
                  onChange={(e) => setDiagnosisNotes(e.target.value)}
                  placeholder="Primary clinical diagnosis, ICD code references, or rule-out considerations..."
                  className="w-full rounded-lg border border-slate-200 bg-white p-3 text-xs text-slate-800 focus:border-sky-500 focus:outline-hidden"
                />
              </div>

              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1">
                  Treatment Plan & Recommendations
                </label>
                <textarea
                  rows={3}
                  value={clinicalNotes}
                  onChange={(e) => setClinicalNotes(e.target.value)}
                  placeholder="Pharmacotherapy regimen, laboratory follow-up orders, dietary/lifestyle counseling..."
                  className="w-full rounded-lg border border-slate-200 bg-white p-3 text-xs text-slate-800 focus:border-sky-500 focus:outline-hidden"
                />
              </div>

              <div className="flex items-center justify-between pt-2 border-t border-slate-100">
                <span className="text-[11px] text-slate-400">
                  Protected Health Information (PHI) · Authoring clinician: Authenticated Doctor Profile · IDOR guarded
                </span>
                <Button
                  onClick={() => createRecordMutation.mutate()}
                  disabled={createRecordMutation.isPending}
                  className="bg-sky-600 hover:bg-sky-700 text-white text-xs font-semibold"
                >
                  {createRecordMutation.isPending ? "Signing Note…" : "Sign & Append to EHR"}
                </Button>
              </div>
            </div>
          )}

          {/* TAB 2: DEMOGRAPHICS & MEDICAL HISTORY */}
          {activeTab === "DEMOGRAPHICS" && (
            <div className="space-y-4">
              {patientProfileQuery.isLoading ? (
                <div className="space-y-3">
                  <Skeleton className="h-6 w-48" />
                  <Skeleton className="h-20 w-full rounded-xl" />
                </div>
              ) : !patient ? (
                <div className="rounded-xl border border-dashed border-slate-200 p-8 text-center text-xs text-slate-400">
                  Patient demographic profile not loaded or access unauthorized.
                </div>
              ) : (
                <div className="space-y-4 text-xs">
                  <div className="rounded-xl border border-slate-200 bg-slate-50/50 p-4">
                    <h4 className="font-bold text-slate-900 mb-3 flex items-center gap-2">
                      <User className="h-4 w-4 text-sky-600" />
                      Patient Identity
                    </h4>
                    <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
                      <div>
                        <span className="text-slate-400 block">Full Name</span>
                        <strong className="text-slate-800">{patient.fullName || "—"}</strong>
                      </div>
                      <div>
                        <span className="text-slate-400 block">Date of Birth</span>
                        <strong className="text-slate-800">{patient.dateOfBirth || "—"}</strong>
                      </div>
                      <div>
                        <span className="text-slate-400 block">Gender</span>
                        <strong className="text-slate-800 capitalize">{patient.gender || "—"}</strong>
                      </div>
                      <div>
                        <span className="text-slate-400 block">Blood Group</span>
                        <strong className="text-rose-700">{patient.bloodGroup || "—"}</strong>
                      </div>
                    </div>
                  </div>

                  <div className="rounded-xl border border-slate-200 bg-white p-4">
                    <h4 className="font-bold text-slate-900 mb-3 flex items-center gap-2">
                      <Activity className="h-4 w-4 text-rose-600" />
                      Clinical Baseline & Allergies
                    </h4>
                    <div className="space-y-3">
                      <div>
                        <span className="text-slate-400 block">Known Allergies / Contraindications</span>
                        {patient.allergies?.length ? (
                          <div className="flex flex-wrap gap-1.5 mt-1">
                            {patient.allergies.map((allergy, i) => (
                              <span key={i} className="rounded-full bg-rose-50 px-2.5 py-0.5 text-[11px] font-semibold text-rose-800 border border-rose-200">
                                {allergy}
                              </span>
                            ))}
                          </div>
                        ) : (
                          <span className="text-slate-500 italic">No known drug or environmental allergies logged.</span>
                        )}
                      </div>

                      <div>
                        <span className="text-slate-400 block">Medical History Conditions</span>
                        {patient.medicalHistory?.length ? (
                          <div className="flex flex-wrap gap-1.5 mt-1">
                            {patient.medicalHistory.map((cond, i) => (
                              <span key={i} className="rounded-full bg-slate-100 px-2.5 py-0.5 text-[11px] font-semibold text-slate-800">
                                {cond}
                              </span>
                            ))}
                          </div>
                        ) : (
                          <span className="text-slate-500 italic">No chronic medical conditions logged.</span>
                        )}
                      </div>
                    </div>
                  </div>
                </div>
              )}
            </div>
          )}

          {/* TAB 3: LONGITUDINAL CLINICAL TIMELINE */}
          {activeTab === "TIMELINE" && (
            <div className="space-y-4">
              <div className="flex items-center justify-between pb-2 border-b border-slate-100">
                <h4 className="text-xs font-bold uppercase tracking-wider text-slate-500">
                  Longitudinal EHR Events
                </h4>
                <span className="text-[11px] text-slate-400">Authenticated Timeline Feed</span>
              </div>

              {timelineQuery.isLoading ? (
                <Skeleton className="h-32 w-full rounded-xl" />
              ) : !timelineQuery.data?.length ? (
                <div className="rounded-xl border border-dashed border-slate-200 p-8 text-center text-xs text-slate-400">
                  No chronological clinical events logged in this patient&apos;s EHR timeline.
                </div>
              ) : (
                <div className="relative pl-6 space-y-4 before:absolute before:bottom-0 before:top-2 before:left-2.5 before:w-0.5 before:bg-slate-200">
                  {timelineQuery.data.map((ev) => (
                    <div key={ev.eventId} className="relative rounded-xl border border-slate-200 bg-white p-4 space-y-1">
                      <div className="absolute -left-[21px] top-4 h-3 w-3 rounded-full border-2 border-white bg-sky-600 shadow-xs" />
                      <div className="flex items-center justify-between">
                        <strong className="text-xs text-slate-900">{ev.title}</strong>
                        <span className="text-[10px] font-semibold text-slate-400 uppercase">
                          {ev.eventType.replace("_", " ")}
                        </span>
                      </div>
                      {ev.description && <p className="text-xs text-slate-600">{ev.description}</p>}
                      <div className="flex items-center justify-between text-[10px] text-slate-400 pt-1 border-t border-slate-100">
                        <span>{ev.doctorName ? `Dr. ${ev.doctorName}` : "Clinical Staff"}</span>
                        <span>{new Date(ev.eventDate).toLocaleString()}</span>
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>
          )}

          {/* TAB 4: PRESCRIPTIONS & MEDICATION AUTHORING */}
          {activeTab === "PRESCRIPTIONS" && (
            <div className="space-y-5">
              <div className="flex items-center justify-between pb-2 border-b border-slate-100">
                <div>
                  <h4 className="text-xs font-bold uppercase tracking-wider text-slate-700">
                    Patient Prescriptions & Medication Regimens
                  </h4>
                  <p className="text-[11px] text-slate-400">
                    View active therapies or author a new structured prescription with Clinical AI safety checks.
                  </p>
                </div>
                <div className="flex items-center gap-2">
                  <Button
                    size="sm"
                    variant={showNewPrescriptionForm ? "secondary" : "primary"}
                    onClick={() => {
                      setShowNewPrescriptionForm(!showNewPrescriptionForm);
                      setSafetyScreening(null);
                      setSafetyError(null);
                      setPrescriptionError(null);
                    }}
                    className={!showNewPrescriptionForm ? "bg-sky-600 hover:bg-sky-700 text-white text-xs font-semibold" : "text-xs"}
                  >
                    {showNewPrescriptionForm ? (
                      <>
                        <X className="h-3.5 w-3.5 mr-1" />
                        Cancel
                      </>
                    ) : (
                      <>
                        <Plus className="h-3.5 w-3.5 mr-1" />
                        New Prescription
                      </>
                    )}
                  </Button>
                </div>
              </div>

              {/* Status Alerts */}
              {prescriptionSuccess && (
                <div className="rounded-xl border border-emerald-200 bg-emerald-50 p-4 text-xs text-emerald-800 flex items-center gap-2">
                  <CheckCircle2 className="h-4 w-4 text-emerald-600 shrink-0" />
                  <span>Digital prescription issued successfully with cryptographic token.</span>
                </div>
              )}

              {prescriptionError && (
                <div className="rounded-xl border border-rose-200 bg-rose-50 p-4 text-xs text-rose-800 flex items-center gap-2">
                  <AlertTriangle className="h-4 w-4 text-rose-600 shrink-0" />
                  <span>{prescriptionError}</span>
                </div>
              )}

              {/* NEW PRESCRIPTION AUTHORING FORM */}
              {showNewPrescriptionForm && (
                <div className="rounded-2xl border-2 border-sky-100 bg-sky-50/30 p-5 space-y-4">
                  <div className="flex items-center justify-between border-b border-sky-100 pb-2">
                    <div className="flex items-center gap-2">
                      <Pill className="h-4 w-4 text-sky-700" />
                      <span className="text-xs font-bold text-sky-950 uppercase tracking-wider">
                        Author New Digital Prescription
                      </span>
                    </div>
                    <span className="text-[10px] font-semibold text-slate-400">
                      Doctor Authoring · Real Formulary
                    </span>
                  </div>

                  <div className="grid gap-3 sm:grid-cols-2">
                    <div className="sm:col-span-2">
                      <label className="block text-xs font-semibold text-slate-700 mb-1">
                        Select Formulary Medicine *
                      </label>
                      {medicinesQuery.isLoading ? (
                        <Skeleton className="h-9 w-full rounded-lg" />
                      ) : (
                        <select
                          value={selectedMedicineId}
                          onChange={(e) => {
                            setSelectedMedicineId(e.target.value);
                            setSafetyScreening(null);
                          }}
                          className="w-full rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs text-slate-800 focus:border-sky-500 focus:outline-hidden"
                        >
                          <option value="">-- Choose Formulary Medication --</option>
                          {medicinesQuery.data?.map((med) => (
                            <option key={med.id} value={med.id}>
                              {med.name} {med.strength ? `(${med.strength})` : ""} {med.dosageForm ? `· ${med.dosageForm}` : ""}
                            </option>
                          ))}
                        </select>
                      )}
                      {!medicinesQuery.isLoading && !medicinesQuery.data?.length && (
                        <p className="text-[11px] text-amber-700 mt-1">
                          No formulary medicines found in catalogue. Contact hospital pharmacy administration.
                        </p>
                      )}
                    </div>

                    <div>
                      <label className="block text-xs font-semibold text-slate-700 mb-1">Dosage</label>
                      <input
                        type="text"
                        value={dosage}
                        onChange={(e) => setDosage(e.target.value)}
                        placeholder="e.g. 500 mg / 1 tablet"
                        className="w-full rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs text-slate-800 focus:border-sky-500 focus:outline-hidden"
                      />
                    </div>

                    <div>
                      <label className="block text-xs font-semibold text-slate-700 mb-1">Frequency</label>
                      <select
                        value={frequency}
                        onChange={(e) => setFrequency(e.target.value)}
                        className="w-full rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs text-slate-800 focus:border-sky-500 focus:outline-hidden"
                      >
                        <option value="Once daily">Once daily</option>
                        <option value="Twice daily">Twice daily (q12h)</option>
                        <option value="Three times daily">Three times daily (tid)</option>
                        <option value="Four times daily">Four times daily (qid)</option>
                        <option value="Every 8 hours">Every 8 hours</option>
                        <option value="As needed (PRN)">As needed (PRN)</option>
                        <option value="At bedtime">At bedtime</option>
                      </select>
                    </div>

                    <div>
                      <label className="block text-xs font-semibold text-slate-700 mb-1">Duration</label>
                      <input
                        type="text"
                        value={duration}
                        onChange={(e) => setDuration(e.target.value)}
                        placeholder="e.g. 7 days, 14 days, 1 month"
                        className="w-full rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs text-slate-800 focus:border-sky-500 focus:outline-hidden"
                      />
                    </div>

                    <div>
                      <label className="block text-xs font-semibold text-slate-700 mb-1">Route</label>
                      <select
                        value={route}
                        onChange={(e) => setRoute(e.target.value)}
                        className="w-full rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs text-slate-800 focus:border-sky-500 focus:outline-hidden"
                      >
                        <option value="Oral">Oral</option>
                        <option value="Topical">Topical</option>
                        <option value="Inhalation">Inhalation</option>
                        <option value="Intravenous (IV)">Intravenous (IV)</option>
                        <option value="Intramuscular (IM)">Intramuscular (IM)</option>
                        <option value="Sublingual">Sublingual</option>
                        <option value="Ophthalmic">Ophthalmic</option>
                      </select>
                    </div>

                    <div className="sm:col-span-2">
                      <label className="block text-xs font-semibold text-slate-700 mb-1">
                        Administration Instructions (Sig)
                      </label>
                      <input
                        type="text"
                        value={instructions}
                        onChange={(e) => setInstructions(e.target.value)}
                        placeholder="e.g. Take with food or water; finish entire course."
                        className="w-full rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs text-slate-800 focus:border-sky-500 focus:outline-hidden"
                      />
                    </div>

                    <div className="sm:col-span-2">
                      <label className="block text-xs font-semibold text-slate-700 mb-1">
                        Doctor Clinical Notes / Precautions
                      </label>
                      <input
                        type="text"
                        value={prescriptionNotes}
                        onChange={(e) => setPrescriptionNotes(e.target.value)}
                        placeholder="Optional clinical notes or refill specifications..."
                        className="w-full rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs text-slate-800 focus:border-sky-500 focus:outline-hidden"
                      />
                    </div>
                  </div>

                  {/* CLINICAL AI MEDICATION SAFETY SCREENING SECTION */}
                  <div className="rounded-xl border border-indigo-100 bg-white p-4 space-y-3">
                    <div className="flex items-center justify-between">
                      <div className="flex items-center gap-2">
                        <ShieldCheck className="h-4 w-4 text-indigo-600" />
                        <span className="text-xs font-bold text-slate-900">
                          Clinical AI Decision Support & Safety Screening
                        </span>
                      </div>
                      <Button
                        type="button"
                        size="sm"
                        variant="secondary"
                        disabled={!selectedMedicineId || isCheckingSafety}
                        onClick={handleRunSafetyCheck}
                        className="text-xs border-indigo-200 text-indigo-700 hover:bg-indigo-50"
                      >
                        {isCheckingSafety ? (
                          <>
                            <Loader2 className="h-3.5 w-3.5 animate-spin mr-1" />
                            Screening…
                          </>
                        ) : (
                          "Screen Medication Safety"
                        )}
                      </Button>
                    </div>

                    {safetyError && (
                      <p className="text-xs text-rose-600">{safetyError}</p>
                    )}

                    {safetyScreening && (
                      <div className="space-y-3 pt-2 border-t border-slate-100">
                        <div className="flex items-center gap-2">
                          <span className="text-xs text-slate-500">Overall Safety Status:</span>
                          <span
                            className={`rounded-full px-2.5 py-0.5 text-[11px] font-bold ${
                              safetyScreening.overall_safety_status === "SAFE"
                                ? "bg-emerald-100 text-emerald-800"
                                : safetyScreening.overall_safety_status === "WARNING"
                                ? "bg-amber-100 text-amber-800"
                                : "bg-rose-100 text-rose-800"
                            }`}
                          >
                            {safetyScreening.overall_safety_status}
                          </span>
                        </div>

                        {/* Allergy Alerts */}
                        {safetyScreening.allergy_alerts?.length > 0 && (
                          <div className="rounded-lg bg-rose-50 border border-rose-200 p-3 space-y-1">
                            <span className="text-xs font-bold text-rose-900 flex items-center gap-1.5">
                              <AlertTriangle className="h-3.5 w-3.5 text-rose-600" />
                              Allergy Contraindication Warning:
                            </span>
                            {safetyScreening.allergy_alerts.map((al, idx) => (
                              <p key={idx} className="text-xs text-rose-800">
                                {al.message} ({al.rationale})
                              </p>
                            ))}
                          </div>
                        )}

                        {/* Duplicate Therapy */}
                        {safetyScreening.duplicate_therapy_alerts?.length > 0 && (
                          <div className="rounded-lg bg-amber-50 border border-amber-200 p-3 space-y-1">
                            <span className="text-xs font-bold text-amber-900 flex items-center gap-1.5">
                              <AlertTriangle className="h-3.5 w-3.5 text-amber-600" />
                              Duplicate Therapy Warning:
                            </span>
                            {safetyScreening.duplicate_therapy_alerts.map((dup, idx) => (
                              <p key={idx} className="text-xs text-amber-800">
                                {dup.message}
                              </p>
                            ))}
                          </div>
                        )}

                        {/* Drug-Drug Interactions */}
                        {safetyScreening.interactions?.length > 0 && (
                          <div className="rounded-lg bg-amber-50 border border-amber-200 p-3 space-y-1">
                            <span className="text-xs font-bold text-amber-900 flex items-center gap-1.5">
                              <AlertTriangle className="h-3.5 w-3.5 text-amber-600" />
                              Pairwise Drug-Drug Interactions:
                            </span>
                            {safetyScreening.interactions.map((intn, idx) => (
                              <p key={idx} className="text-xs text-amber-800">
                                <strong>{intn.drug_a} ↔ {intn.drug_b}:</strong> {intn.description} ({intn.clinical_recommendation})
                              </p>
                            ))}
                          </div>
                        )}

                        {/* Disclaimer */}
                        <p className="text-[10px] text-slate-400 italic">
                          {safetyScreening.disclaimer || "MediNexus AI Decision Support is a clinical advisory aid. Clinician retains final prescribing authority."}
                        </p>
                      </div>
                    )}
                  </div>

                  {/* Form Submission Actions */}
                  <div className="flex items-center justify-between pt-2">
                    <span className="text-[11px] text-slate-500">
                      Authorized Doctor Signature required
                    </span>
                    <Button
                      type="button"
                      disabled={!selectedMedicineId || createPrescriptionMutation.isPending}
                      onClick={() => createPrescriptionMutation.mutate()}
                      className="bg-sky-600 hover:bg-sky-700 text-white text-xs font-semibold"
                    >
                      {createPrescriptionMutation.isPending ? "Signing & Issuing…" : "Sign & Issue Prescription"}
                    </Button>
                  </div>
                </div>
              )}

              {/* EXISTING PRESCRIPTIONS LIST */}
              {prescriptionsQuery.isLoading ? (
                <Skeleton className="h-28 w-full rounded-xl" />
              ) : !prescriptionsQuery.data?.length ? (
                <div className="rounded-xl border border-dashed border-slate-200 p-8 text-center text-xs text-slate-400">
                  No active or historical prescriptions on file for this patient.
                </div>
              ) : (
                <div className="grid gap-3 sm:grid-cols-2">
                  {prescriptionsQuery.data.map((rx) => (
                    <div key={rx.id} className="rounded-xl border border-slate-200 bg-white p-4 space-y-2 shadow-xs">
                      <div className="flex items-center justify-between">
                        <strong className="text-xs text-slate-900">Prescription #{rx.id.slice(0, 8)}</strong>
                        <span className="rounded-full bg-slate-100 px-2 py-0.5 text-[10px] font-semibold text-slate-600 capitalize">
                          {rx.status.toLowerCase()}
                        </span>
                      </div>
                      {rx.notes && <p className="text-xs text-slate-600 italic">{rx.notes}</p>}
                      {rx.items?.length ? (
                        <div className="space-y-1.5 pt-1">
                          {rx.items.map((item) => (
                            <div key={item.id} className="rounded-lg bg-slate-50 p-2 text-xs border border-slate-100">
                              <span className="font-semibold text-slate-800 block">{item.medicineName || "Prescribed Medication"}</span>
                              {item.dosage && <span className="text-slate-600 block">Dosage: {item.dosage}</span>}
                              {item.frequency && <span className="text-slate-500 text-[11px] block">Freq: {item.frequency} · {item.duration || "Standard"}</span>}
                              {item.instructions && <span className="text-slate-500 text-[11px] block">Sig: {item.instructions}</span>}
                            </div>
                          ))}
                        </div>
                      ) : (
                        <p className="text-xs text-slate-400">Standard medication regimen.</p>
                      )}
                      <div className="text-[10px] text-slate-400 pt-1 border-t border-slate-100 flex items-center justify-between">
                        <span>Doctor: Dr. {rx.doctorName || "Prescribing Clinician"}</span>
                        <span>{rx.createdAt ? new Date(rx.createdAt).toLocaleDateString() : ""}</span>
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>
          )}

          {/* TAB 5: DIAGNOSTIC LAB ORDERS & ORDERING */}
          {activeTab === "LABS" && (
            <div className="space-y-5">
              <div className="flex items-center justify-between pb-2 border-b border-slate-100">
                <div>
                  <h4 className="text-xs font-bold uppercase tracking-wider text-slate-700">
                    Diagnostic Laboratory Orders & Findings
                  </h4>
                  <p className="text-[11px] text-slate-400">
                    Track specimen processing stages or place a new laboratory diagnostic order.
                  </p>
                </div>
                <div className="flex items-center gap-2">
                  <Button
                    size="sm"
                    variant={showNewLabOrderForm ? "secondary" : "primary"}
                    onClick={() => {
                      setShowNewLabOrderForm(!showNewLabOrderForm);
                      setLabOrderError(null);
                    }}
                    className={!showNewLabOrderForm ? "bg-sky-600 hover:bg-sky-700 text-white text-xs font-semibold" : "text-xs"}
                  >
                    {showNewLabOrderForm ? (
                      <>
                        <X className="h-3.5 w-3.5 mr-1" />
                        Cancel
                      </>
                    ) : (
                      <>
                        <Plus className="h-3.5 w-3.5 mr-1" />
                        New Lab Order
                      </>
                    )}
                  </Button>
                </div>
              </div>

              {/* Status Alerts */}
              {labOrderSuccess && (
                <div className="rounded-xl border border-emerald-200 bg-emerald-50 p-4 text-xs text-emerald-800 flex items-center gap-2">
                  <CheckCircle2 className="h-4 w-4 text-emerald-600 shrink-0" />
                  <span>Diagnostic laboratory order placed successfully.</span>
                </div>
              )}

              {labOrderError && (
                <div className="rounded-xl border border-rose-200 bg-rose-50 p-4 text-xs text-rose-800 flex items-center gap-2">
                  <AlertTriangle className="h-4 w-4 text-rose-600 shrink-0" />
                  <span>{labOrderError}</span>
                </div>
              )}

              {/* NEW LAB ORDER FORM */}
              {showNewLabOrderForm && (
                <div className="rounded-2xl border-2 border-sky-100 bg-sky-50/30 p-5 space-y-4">
                  <div className="flex items-center justify-between border-b border-sky-100 pb-2">
                    <div className="flex items-center gap-2">
                      <FlaskConical className="h-4 w-4 text-sky-700" />
                      <span className="text-xs font-bold text-sky-950 uppercase tracking-wider">
                        Place Diagnostic Laboratory Order
                      </span>
                    </div>
                    <span className="text-[10px] font-semibold text-slate-400">
                      Licensed Facilities · Standard Test Catalogue
                    </span>
                  </div>

                  <div className="grid gap-3 sm:grid-cols-2">
                    <div>
                      <label className="block text-xs font-semibold text-slate-700 mb-1">
                        Select Licensed Laboratory *
                      </label>
                      {laboratoriesQuery.isLoading ? (
                        <Skeleton className="h-9 w-full rounded-lg" />
                      ) : (
                        <select
                          value={selectedLabId}
                          onChange={(e) => {
                            setSelectedLabId(e.target.value);
                            setSelectedTestId("");
                          }}
                          className="w-full rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs text-slate-800 focus:border-sky-500 focus:outline-hidden"
                        >
                          <option value="">-- Choose Diagnostic Facility --</option>
                          {laboratoriesQuery.data?.map((lab) => (
                            <option key={lab.id} value={lab.id}>
                              {lab.name} {lab.city ? `(${lab.city})` : ""}
                            </option>
                          ))}
                        </select>
                      )}
                    </div>

                    <div>
                      <label className="block text-xs font-semibold text-slate-700 mb-1">
                        Select Diagnostic Test *
                      </label>
                      {labTestsQuery.isLoading ? (
                        <Skeleton className="h-9 w-full rounded-lg" />
                      ) : (
                        <select
                          value={selectedTestId}
                          disabled={!selectedLabId}
                          onChange={(e) => setSelectedTestId(e.target.value)}
                          className="w-full rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs text-slate-800 focus:border-sky-500 focus:outline-hidden disabled:bg-slate-100"
                        >
                          <option value="">
                            {!selectedLabId ? "-- Select Laboratory First --" : "-- Choose Diagnostic Test --"}
                          </option>
                          {labTestsQuery.data?.map((t) => (
                            <option key={t.id} value={t.id}>
                              {t.name} {t.code ? `[${t.code}]` : ""} {t.price != null ? `· $${t.price}` : ""}
                            </option>
                          ))}
                        </select>
                      )}
                    </div>

                    <div className="sm:col-span-2">
                      <label className="block text-xs font-semibold text-slate-700 mb-1">
                        Clinical Indication / Order Notes
                      </label>
                      <textarea
                        rows={2}
                        value={orderNotes}
                        onChange={(e) => setOrderNotes(e.target.value)}
                        placeholder="Reason for test, clinical indications, urgent handling requests..."
                        className="w-full rounded-lg border border-slate-200 bg-white p-2.5 text-xs text-slate-800 focus:border-sky-500 focus:outline-hidden"
                      />
                    </div>
                  </div>

                  <div className="flex items-center justify-between pt-2">
                    <span className="text-[11px] text-slate-500">
                      Clinician ordered · Scoped to patient
                    </span>
                    <Button
                      type="button"
                      disabled={!selectedLabId || !selectedTestId || createLabOrderMutation.isPending}
                      onClick={() => createLabOrderMutation.mutate()}
                      className="bg-sky-600 hover:bg-sky-700 text-white text-xs font-semibold"
                    >
                      {createLabOrderMutation.isPending ? "Placing Order…" : "Place Diagnostic Order"}
                    </Button>
                  </div>
                </div>
              )}

              {/* EXISTING LAB ORDERS LIST */}
              {labPdfError && (
                <div className="rounded-xl border border-rose-200 bg-rose-50 p-3 text-xs text-rose-800 flex items-center gap-2">
                  <AlertTriangle className="h-4 w-4 text-rose-600 shrink-0" />
                  <span>{labPdfError}</span>
                </div>
              )}

              {labReportVerifyResult && (
                <div
                  className={`rounded-xl border p-3 text-xs space-y-1 ${
                    labReportVerifyResult.verified
                      ? "border-emerald-200 bg-emerald-50 text-emerald-900"
                      : "border-rose-200 bg-rose-50 text-rose-900"
                  }`}
                >
                  <div className="flex items-center justify-between">
                    <span className="font-bold flex items-center gap-1.5">
                      <ShieldCheck className="h-4 w-4" />
                      Report Integrity: {labReportVerifyResult.integrityStatus || labReportVerifyResult.integrity_status}
                    </span>
                    <button
                      type="button"
                      onClick={() => setLabReportVerifyResult(null)}
                      className="text-[11px] font-semibold underline"
                    >
                      Dismiss
                    </button>
                  </div>
                  <p className="text-[11px]">
                    {labReportVerifyResult.schemeNotice || labReportVerifyResult.scheme_notice}
                  </p>
                </div>
              )}

              {labOrdersQuery.isLoading ? (
                <Skeleton className="h-28 w-full rounded-xl" />
              ) : !labOrdersQuery.data?.length ? (
                <div className="rounded-xl border border-dashed border-slate-200 p-8 text-center text-xs text-slate-400">
                  No laboratory diagnostic orders or test findings recorded for this patient.
                </div>
              ) : (
                <div className="space-y-3">
                  {labOrdersQuery.data.map((ord) => {
                    const linkedReport = (labReportsQuery.data ?? []).find((rep) => {
                      const roid = rep.orderId || rep.order_id;
                      if (roid && roid === ord.id) return true;
                      return (rep.reportText || rep.report_text || "").includes(`[LAB_ORDER_ID:${ord.id}]`);
                    });
                    const isCompleted = ord.status === "completed";

                    return (
                      <div key={ord.id} className="rounded-xl border border-slate-200 bg-white p-4 space-y-2">
                        <div className="flex items-center justify-between">
                          <strong className="text-xs text-slate-900">
                            Diagnostic Order #{ord.id.slice(0, 8)}
                          </strong>
                          <span
                            className={`rounded-full px-2 py-0.5 text-[10px] font-semibold border uppercase ${
                              isCompleted
                                ? "bg-emerald-50 text-emerald-700 border-emerald-100"
                                : ord.status === "cancelled"
                                ? "bg-rose-50 text-rose-700 border-rose-100"
                                : ord.status === "in_progress"
                                ? "bg-amber-50 text-amber-700 border-amber-100"
                                : "bg-indigo-50 text-indigo-700 border-indigo-100"
                            }`}
                          >
                            {ord.status}
                          </span>
                        </div>
                        {ord.laboratoryName && (
                          <p className="text-xs text-slate-700 font-medium">Facility: {ord.laboratoryName}</p>
                        )}
                        {ord.orderNotes && <p className="text-xs text-slate-600">{ord.orderNotes}</p>}
                        {ord.results?.length ? (
                          <div className="rounded-lg bg-slate-50 p-2.5 space-y-1.5 border border-slate-100">
                            {ord.results.map((res) => (
                              <div key={res.id} className="flex items-center justify-between text-xs">
                                <span className="font-medium text-slate-800">{res.testName || "Laboratory Finding"}</span>
                                <span className="font-bold text-slate-900">
                                  {res.resultValue ? `${res.resultValue} ${res.unit || ""}` : "Pending Result"}
                                </span>
                              </div>
                            ))}
                          </div>
                        ) : (
                          <p className="text-[11px] text-slate-400 italic">Specimen analysis in progress.</p>
                        )}

                        <div className="pt-2 border-t border-slate-100 flex flex-wrap items-center justify-between gap-2 text-[11px]">
                          <span className="text-slate-500">
                            {isCompleted
                              ? `Verified Final${linkedReport?.verifiedByName || linkedReport?.verified_by_name ? ` by ${linkedReport.verifiedByName || linkedReport.verified_by_name}` : ""}`
                              : "Pending laboratory verification"}
                          </span>
                          {isCompleted && (
                            <div className="flex items-center gap-2">
                              {linkedReport && (
                                <button
                                  type="button"
                                  onClick={async () => {
                                    try {
                                      setLabPdfError(null);
                                      const v = await laboratoryService.verifyReportIntegrity(linkedReport.id);
                                      setLabReportVerifyResult(v);
                                    } catch (err: any) {
                                      setLabPdfError(err.message || "Failed to verify report integrity.");
                                    }
                                  }}
                                  className="inline-flex items-center gap-1 rounded-lg border border-emerald-200 bg-emerald-50 px-2.5 py-1 text-[11px] font-semibold text-emerald-800 hover:bg-emerald-100 transition"
                                >
                                  <ShieldCheck className="h-3 w-3" />
                                  Verify Seal
                                </button>
                              )}
                              <button
                                type="button"
                                disabled={downloadingLabPdfId === ord.id}
                                onClick={async () => {
                                  try {
                                    setDownloadingLabPdfId(ord.id);
                                    setLabPdfError(null);
                                    const res = linkedReport
                                      ? await laboratoryService.downloadReportPdf(linkedReport.id)
                                      : await laboratoryService.downloadOrderReportPdf(ord.id);
                                    laboratoryService.triggerPdfBrowserDownload(res.blob, res.filename);
                                  } catch (err: any) {
                                    setLabPdfError(err.message || "Failed to download laboratory report PDF.");
                                  } finally {
                                    setDownloadingLabPdfId(null);
                                  }
                                }}
                                className="inline-flex items-center gap-1 rounded-lg bg-sky-600 px-2.5 py-1 text-[11px] font-semibold text-white hover:bg-sky-700 transition disabled:opacity-50"
                              >
                                <Download className="h-3 w-3" />
                                {downloadingLabPdfId === ord.id ? "Downloading…" : "Download PDF"}
                              </button>
                            </div>
                          )}
                        </div>
                      </div>
                    );
                  })}
                </div>
              )}
            </div>
          )}

          {/* TAB 6: SIGNED & ACTIVE DIAGNOSTIC IMAGING STUDIES */}
          {activeTab === "IMAGING" && (
            <div className="space-y-4">
              {imagingModalError && (
                <div role="alert" className="rounded-xl border border-rose-200 bg-rose-50 p-3 text-xs text-rose-800">
                  {imagingModalError}
                </div>
              )}
              {imagingStudiesQuery.isLoading ? (
                <Skeleton className="h-32 rounded-xl" />
              ) : (imagingStudiesQuery.data?.length ?? 0) === 0 ? (
                <div className="rounded-xl border border-dashed border-slate-200 bg-slate-50 p-8 text-center text-xs text-slate-500">
                  No authorized diagnostic imaging studies recorded for this patient.
                </div>
              ) : (
                <div className="space-y-3">
                  {imagingStudiesQuery.data?.map((study: ImagingStudy) => (
                    <div key={study.id} className="rounded-xl border border-slate-200 bg-white p-4 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3 text-xs">
                      <div>
                        <div className="flex items-center gap-2">
                          <span className="font-bold text-slate-900">{study.fileName}</span>
                          <span className="rounded bg-slate-900 px-1.5 py-0.5 text-[10px] font-bold text-white">{study.modality}</span>
                          <span className="rounded bg-slate-100 px-1.5 py-0.5 text-[10px] font-bold text-slate-700">{study.status}</span>
                        </div>
                        <p className="text-slate-500 mt-1">
                          Anatomical Site: {study.bodySite || "Standard"} · {study.createdAt?.split("T")[0]}
                        </p>
                      </div>
                      <div className="flex items-center gap-2">
                        <button
                          type="button"
                          onClick={async () => {
                            setImagingModalError(null);
                            try {
                              setSelectedImagingStudyReport(await radiologyService.getStudyReport(study.id));
                            } catch (err: any) {
                              setImagingModalError(err?.message || "Failed to load diagnostic imaging report.");
                            }
                          }}
                          className="rounded-lg bg-sky-600 px-3 py-1.5 font-semibold text-white hover:bg-sky-700"
                        >
                          View Report
                        </button>
                        <button
                          type="button"
                          onClick={async () => {
                            setImagingModalError(null);
                            try {
                              const blob = await radiologyService.downloadDocument(study.documentId);
                              const url = window.URL.createObjectURL(blob);
                              const a = window.document.createElement("a");
                              a.href = url;
                              a.download = study.fileName;
                              a.click();
                              window.URL.revokeObjectURL(url);
                            } catch (err: any) {
                              setImagingModalError(err?.message || "Failed to download decrypted scan.");
                            }
                          }}
                          className="rounded-lg border border-slate-200 bg-white px-3 py-1.5 font-semibold text-slate-700 hover:bg-slate-50"
                        >
                          Download Scan
                        </button>
                      </div>
                    </div>
                  ))}
                  {selectedImagingStudyReport && (
                    <div className="rounded-xl border border-sky-200 bg-sky-50/50 p-4 space-y-2 text-xs">
                      <div className="flex items-center justify-between">
                        <h4 className="font-bold text-slate-900">
                          {selectedImagingStudyReport.modality} Report · {selectedImagingStudyReport.verificationStatus}
                        </h4>
                        <button type="button" onClick={() => setSelectedImagingStudyReport(null)} className="text-slate-500 hover:text-slate-900">
                          Close
                        </button>
                      </div>
                      <p className="font-semibold text-slate-900">{selectedImagingStudyReport.impression}</p>
                      {selectedImagingStudyReport.clinicianNotes && (
                        <p className="text-slate-700 bg-white rounded-lg p-2.5 border border-slate-200">{selectedImagingStudyReport.clinicianNotes}</p>
                      )}
                      <p className="text-[11px] text-slate-500 italic">{selectedImagingStudyReport.disclaimer}</p>
                    </div>
                  )}
                </div>
              )}
            </div>
          )}

          {/* TAB 7: SUBMITTED EMERGENCY FIELD ASSESSMENTS & HOSPITAL HANDOVERS */}
          {activeTab === "EMERGENCY" && (
            <div className="space-y-5">
              <div className="rounded-xl border border-slate-200 bg-slate-50 p-3.5 text-xs text-slate-600 flex items-center justify-between">
                <span>
                  Pre-hospital field assessments and SBAR handovers (draft records excluded from verified clinical record).
                </span>
                <span className="font-semibold text-slate-700">External CAD / Devices: NOT CONNECTED</span>
              </div>

              {emergencyFieldQuery.isLoading ? (
                <Skeleton className="h-32 rounded-xl" />
              ) : emergencyFieldQuery.isError ? (
                <div className="rounded-xl border border-amber-200 bg-amber-50 p-4 text-xs text-amber-900">
                  Emergency pre-hospital records could not be retrieved for the current authorization scope.
                </div>
              ) : (emergencyFieldQuery.data?.assessments?.length ?? 0) === 0 ? (
                <div className="rounded-xl border border-dashed border-slate-200 bg-slate-50 p-8 text-center text-xs text-slate-500">
                  No submitted emergency field assessments or hospital handovers recorded for this patient.
                </div>
              ) : (
                <div className="space-y-4">
                  {emergencyFieldQuery.data?.assessments.map((a) => (
                    <div key={a.id} className="rounded-xl border border-slate-200 bg-white p-4 space-y-3 shadow-xs">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <div className="flex flex-wrap items-center gap-2">
                          <span className="font-mono text-xs font-bold bg-slate-900 text-white px-2.5 py-0.5 rounded">
                            {a.incidentReference}
                          </span>
                          <span className="rounded bg-rose-600 text-white px-2 py-0.5 text-[10px] font-bold">
                            ESI-{a.esiLevel}
                          </span>
                          <span className="rounded-full bg-emerald-50 text-emerald-800 border border-emerald-200 px-2 py-0.5 text-[10px] font-bold">
                            {a.status}
                          </span>
                        </div>
                        <span className="text-[11px] text-slate-500">
                          Submitted: {a.submittedAt ? new Date(a.submittedAt).toLocaleString() : "N/A"}
                        </span>
                      </div>

                      {a.presentingComplaint && (
                        <p className="text-xs font-semibold text-slate-800">
                          Complaint: {a.presentingComplaint}
                        </p>
                      )}
                      {a.triageRationale && (
                        <p className="text-xs text-slate-600">
                          Triage Rationale: {a.triageRationale}
                        </p>
                      )}
                      <p className="text-[11px] font-mono text-slate-600 bg-slate-50 p-2 rounded border border-slate-100">
                        ABCDE: A={a.airwayStatus} · B={a.breathingStatus} · C={a.circulationStatus} · AVPU={a.consciousnessAvpu} · Trauma={a.bleedingTrauma}
                      </p>

                      {a.vitals.length > 0 && (
                        <div className="space-y-1">
                          <p className="text-[11px] font-bold text-slate-700">Field Vitals ({a.vitals.length}):</p>
                          {a.vitals.map((v) => (
                            <div key={v.id} className="text-[11px] font-mono text-slate-700 bg-sky-50/50 border border-sky-100 rounded p-2 flex flex-wrap justify-between gap-2">
                              <span>
                                HR {v.heartRate ?? "--"} · BP {v.systolicBp ?? "--"}/{v.diastolicBp ?? "--"} · SpO2 {v.spo2 ?? "--"}% · RR {v.respiratoryRate ?? "--"}
                              </span>
                              <span className="text-slate-500">{new Date(v.recordedAt).toLocaleString()}</span>
                            </div>
                          ))}
                        </div>
                      )}

                      {a.triageRecords.length > 1 && (
                        <div className="text-[11px] text-slate-600 space-y-1">
                          <p className="font-bold text-slate-700">Triage Revisions ({a.triageRecords.length}):</p>
                          {a.triageRecords.map((tr) => (
                            <p key={tr.id}>
                              Rev #{tr.revisionNumber}: ESI-{tr.esiLevel} ({tr.triageRationale})
                            </p>
                          ))}
                        </div>
                      )}
                    </div>
                  ))}

                  {emergencyFieldQuery.data?.handovers.map((h) => (
                    <div key={h.id} className="rounded-xl border border-sky-200 bg-sky-50/40 p-4 space-y-2">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <div className="flex items-center gap-2">
                          <span className="font-mono text-xs font-bold text-slate-900">{h.handoverReference}</span>
                          <span className="rounded-full bg-white border border-slate-200 px-2 py-0.5 text-[10px] font-bold text-slate-800">
                            {h.status}
                          </span>
                          <span className="text-xs text-slate-600">{h.receivingHospitalName}</span>
                        </div>
                      </div>
                      <div className="grid sm:grid-cols-2 gap-1.5 text-xs text-slate-700">
                        <div><strong>S:</strong> {h.situation}</div>
                        <div><strong>B:</strong> {h.background}</div>
                        <div><strong>A:</strong> {h.assessment}</div>
                        <div><strong>R:</strong> {h.recommendation}</div>
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>
          )}
        </div>

        {/* Modal Footer */}
        <div className="flex items-center justify-between border-t border-slate-100 bg-slate-50 px-6 py-3">
          <div className="text-[11px] text-slate-500">
            MediNexus Clinical EHR Engine · Encrypted Patient Record
          </div>
          <Button variant="ghost" onClick={onClose}>
            Close Workspace
          </Button>
        </div>
      </div>
    </div>
  );
}
