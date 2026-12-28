"use client";

import { useState } from "react";
import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import {
  Activity,
  CalendarDays,
  Download,
  Eye,
  FileCheck2,
  FileText,
  HeartPulse,
  KeyRound,
  Lock,
  Phone,
  RefreshCw,
  ShieldAlert,
  ShieldCheck,
  User,
} from "lucide-react";
import { patientService, type PatientProfileData } from "@/services/patient.service";
import { vitalsService } from "@/services/vitals.service";
import { ehrService } from "@/services/ehr.service";
import { consentService, type ConsentRecord } from "@/services/consent.service";
import { medicalRecordService, type MedicalRecord } from "@/services/medical-record.service";
import {
  documentsService,
  type VaultDocument,
  type DocumentIntegrityResult,
} from "@/services/documents.service";
import { Modal } from "@/components/ui/modal";
import {
  BoundaryNotice,
  EnterpriseDataTable,
  KpiCard,
  PageHeader,
  SectionCard,
  StatusPill,
  WorkspaceErrorBoundary,
  type TableColumn,
} from "@/components/ui/enterprise";

export default function DoctorPatientsDirectoryPage() {
  const [selectedPatient, setSelectedPatient] = useState<PatientProfileData | null>(null);
  const [consentTokenInput, setConsentTokenInput] = useState("");
  const [verifiedConsent, setVerifiedConsent] = useState<ConsentRecord | null>(null);
  const [consentedRecords, setConsentedRecords] = useState<MedicalRecord[]>([]);
  const [consentedDocuments, setConsentedDocuments] = useState<VaultDocument[]>([]);
  const [consentError, setConsentError] = useState<string | null>(null);
  const [verifyingConsent, setVerifyingConsent] = useState(false);
  const [previewDoc, setPreviewDoc] = useState<{ title: string; url: string; mimeType: string } | null>(null);
  const [verifyDocResult, setVerifyDocResult] = useState<DocumentIntegrityResult | null>(null);

  const patientsQuery = useQuery({
    queryKey: ["doctor-scoped-patients"],
    queryFn: () => patientService.list(),
    staleTime: 60_000,
  });

  const grantedConsentsQuery = useQuery({
    queryKey: ["doctor-granted-consents"],
    queryFn: () => consentService.list(),
    staleTime: 30_000,
  });

  const handleOpenConsentedRecords = async (consent: ConsentRecord) => {
    if (!consent.isActive) {
      setVerifiedConsent(null);
      setConsentedRecords([]);
      setConsentedDocuments([]);
      setConsentError("Access denied. The patient's consent is missing, expired, or revoked.");
      return;
    }
    setVerifyingConsent(true);
    setConsentError(null);
    try {
      const scope = consent.consentType.toUpperCase();
      const recordTypeFilter =
        scope === "LAB_REPORT"
          ? "lab_report"
          : scope === "PRESCRIPTION"
            ? "prescription"
            : undefined;
      const [records, docs] = await Promise.all([
        medicalRecordService.list({
          patientId: consent.patientId,
          recordType: recordTypeFilter,
        }),
        documentsService.list({
          patientId: consent.patientId,
        }),
      ]);
      setVerifiedConsent(consent);
      setConsentedRecords(records);
      setConsentedDocuments(docs);
    } catch {
      setVerifiedConsent(null);
      setConsentedRecords([]);
      setConsentedDocuments([]);
      setConsentError("Access denied. The patient's consent is missing, expired, or revoked.");
    } finally {
      setVerifyingConsent(false);
    }
  };

  const handlePreviewDoc = async (doc: VaultDocument) => {
    setConsentError(null);
    try {
      const { objectUrl, filename } = await documentsService.preview(doc.id);
      setPreviewDoc({ title: filename, url: objectUrl, mimeType: doc.mimeType || "application/pdf" });
    } catch (err: any) {
      setConsentError(err?.message || "Access denied. The patient's consent is missing, expired, or revoked.");
    }
  };

  const handleDownloadDoc = async (doc: VaultDocument) => {
    setConsentError(null);
    try {
      await documentsService.download(doc.id);
    } catch (err: any) {
      setConsentError(err?.message || "Access denied. The patient's consent is missing, expired, or revoked.");
    }
  };

  const handleVerifyDoc = async (doc: VaultDocument) => {
    setConsentError(null);
    try {
      const res = await documentsService.verify(doc.id);
      setVerifyDocResult(res);
    } catch (err: any) {
      setConsentError(err?.message || "Access denied. The patient's consent is missing, expired, or revoked.");
    }
  };

  const handleVerifyToken = async (e: React.FormEvent) => {
    e.preventDefault();
    const token = consentTokenInput.trim();
    if (!token) return;
    setVerifyingConsent(true);
    setConsentError(null);
    try {
      const verified = await consentService.verifyToken(token);
      await handleOpenConsentedRecords(verified);
    } catch {
      setVerifiedConsent(null);
      setConsentedRecords([]);
      setConsentError("Access denied. The patient's consent is missing, expired, or revoked.");
    } finally {
      setVerifyingConsent(false);
    }
  };

  const selectedId = selectedPatient?.id;

  const vitalsQuery = useQuery({
    queryKey: ["doctor-patient-latest-vitals", selectedId],
    queryFn: () => (selectedId ? vitalsService.getLatestVitals(selectedId) : Promise.resolve(null)),
    enabled: Boolean(selectedId),
    staleTime: 30_000,
  });

  const timelineQuery = useQuery({
    queryKey: ["doctor-patient-timeline", selectedId],
    queryFn: () => (selectedId ? ehrService.getTimeline({ patientId: selectedId, limit: 8 }) : Promise.resolve([])),
    enabled: Boolean(selectedId),
    staleTime: 30_000,
  });

  const directDocsQuery = useQuery({
    queryKey: ["doctor-patient-vault-documents", selectedId],
    queryFn: () => (selectedId ? documentsService.list({ patientId: selectedId }) : Promise.resolve([])),
    enabled: Boolean(selectedId),
    staleTime: 30_000,
  });

  const patients = patientsQuery.data ?? [];

  const columns: TableColumn<PatientProfileData>[] = [
    {
      key: "fullName",
      header: "Patient",
      sortValue: (p) => p.fullName || "",
      render: (p) => (
        <div>
          <p className="font-semibold text-slate-900">{p.fullName}</p>
          <p className="text-xs text-slate-500">{p.email}</p>
        </div>
      ),
    },
    {
      key: "demographics",
      header: "Demographics",
      render: (p) => (
        <span className="text-xs text-slate-700">
          {p.gender || "—"} {p.dateOfBirth ? `· DOB ${p.dateOfBirth}` : ""}
        </span>
      ),
    },
    {
      key: "bloodGroup",
      header: "Blood Group",
      sortValue: (p) => p.bloodGroup || "",
      render: (p) => (
        <span className="rounded bg-slate-100 px-2 py-0.5 text-xs font-semibold text-slate-800">
          {p.bloodGroup || "Unrecorded"}
        </span>
      ),
    },
    {
      key: "actions",
      header: "Clinical Chart",
      align: "right",
      render: (p) => (
        <button
          type="button"
          onClick={() => setSelectedPatient(p)}
          className="rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs font-semibold text-slate-800 hover:bg-slate-50"
        >
          Inspect Chart
        </button>
      ),
    },
  ];

  return (
    <WorkspaceErrorBoundary fallbackTitle="Doctor patient directory failed to load">
      <div className="space-y-6">
        <PageHeader
          eyebrow="Care-Relationship Scoped Roster"
          title="Patient Directory"
          subtitle="Patients linked to your active consultations or inpatient admissions."
          breadcrumbs={[
            { label: "Doctor Portal", href: "/doctor/dashboard" },
            { label: "Patient Directory" },
          ]}
          actions={
            <>
              <button
                type="button"
                onClick={() => patientsQuery.refetch()}
                className="btn-secondary gap-1.5 text-xs"
              >
                <RefreshCw className="h-3.5 w-3.5" />
                Refresh
              </button>
              <Link href="/doctor/appointments" className="btn-primary gap-1.5 text-xs">
                <CalendarDays className="h-3.5 w-3.5" />
                Consultations Queue
              </Link>
            </>
          }
        />

        <BoundaryNotice
          tone="info"
          title="Strict Patient Care Relationship Scoping"
          message="GET /api/v1/patients restricts doctor directory results exclusively to patients with whom you have an appointment or inpatient admission."
        />

        <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
          <KpiCard
            label="Assigned Patients"
            value={patients.length}
            detail="Active care-relationship cohort"
            icon={User}
            tone="info"
            loading={patientsQuery.isLoading}
          />
          <KpiCard
            label="Selected Patient Vitals"
            value={
              selectedPatient
                ? vitalsQuery.data?.systolicBpMmhg != null
                  ? `${vitalsQuery.data.systolicBpMmhg}/${vitalsQuery.data.diastolicBpMmhg ?? "—"}`
                  : "None on file"
                : "Select patient"
            }
            detail={selectedPatient ? selectedPatient.fullName : "Click Inspect Chart below"}
            icon={HeartPulse}
            tone="ok"
            loading={Boolean(selectedPatient) && vitalsQuery.isLoading}
          />
          <KpiCard
            label="Selected EHR Events"
            value={selectedPatient ? (timelineQuery.data?.length ?? 0) : "—"}
            detail="Recent chronological encounters"
            icon={FileText}
            tone="neutral"
            loading={Boolean(selectedPatient) && timelineQuery.isLoading}
          />
        </div>

        <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
          <div className={selectedPatient ? "lg:col-span-7" : "lg:col-span-12"}>
            <EnterpriseDataTable
              title="Authorized Patient Roster"
              subtitle="Select any patient under your care to review vitals and longitudinal EHR events"
              rows={patients}
              columns={columns}
              rowKey={(p, idx) => p.id ?? p.email ?? String(idx)}
              searchPlaceholder="Search by patient name or email..."
              searchFilter={(p, q) =>
                (p.fullName || "").toLowerCase().includes(q) ||
                (p.email || "").toLowerCase().includes(q)
              }
              pageSize={10}
              loading={patientsQuery.isLoading}
              error={patientsQuery.isError}
              onRetry={() => patientsQuery.refetch()}
              emptyTitle="No patients linked to your clinical roster yet"
              emptyBody="Patients appear automatically once an appointment is scheduled or an inpatient admission is assigned."
            />
          </div>

          {selectedPatient && (
            <div className="space-y-4 lg:col-span-5">
              <SectionCard
                title={selectedPatient.fullName}
                subtitle={`Patient ID: ${(selectedPatient.id ?? "N/A").slice(0, 8)}`}
                actions={
                  <button
                    type="button"
                    onClick={() => setSelectedPatient(null)}
                    className="text-xs font-semibold text-slate-500 hover:text-slate-900"
                  >
                    Close
                  </button>
                }
              >
                <dl className="grid grid-cols-2 gap-3 text-xs">
                  <div className="rounded-lg bg-slate-50 p-2.5 border border-slate-100">
                    <dt className="text-slate-500">Blood Group</dt>
                    <dd className="mt-0.5 font-semibold text-slate-900">
                      {selectedPatient.bloodGroup || "Unrecorded"}
                    </dd>
                  </div>
                  <div className="rounded-lg bg-slate-50 p-2.5 border border-slate-100">
                    <dt className="text-slate-500">Gender / DOB</dt>
                    <dd className="mt-0.5 font-semibold text-slate-900">
                      {selectedPatient.gender || "—"} {selectedPatient.dateOfBirth || ""}
                    </dd>
                  </div>
                  <div className="col-span-2 rounded-lg bg-slate-50 p-2.5 border border-slate-100">
                    <dt className="flex items-center gap-1 text-slate-500">
                      <Phone className="h-3 w-3" /> Contact & Location
                    </dt>
                    <dd className="mt-0.5 font-medium text-slate-800">
                      {selectedPatient.phone || "No phone"} ·{" "}
                      {[selectedPatient.city, selectedPatient.state].filter(Boolean).join(", ") || "Location unrecorded"}
                    </dd>
                  </div>
                  {selectedPatient.emergencyNotes && (
                    <div className="col-span-2 rounded-lg border border-amber-200 bg-amber-50/70 p-2.5">
                      <dt className="font-semibold text-amber-900">Emergency Clinical Notes</dt>
                      <dd className="mt-0.5 text-amber-900">{selectedPatient.emergencyNotes}</dd>
                    </div>
                  )}
                </dl>

                <div className="mt-4 border-t border-slate-100 pt-4">
                  <p className="flex items-center gap-1.5 text-xs font-semibold text-slate-800">
                    <Activity className="h-3.5 w-3.5 text-teal-700" />
                    Latest Recorded Vitals
                  </p>
                  {vitalsQuery.isLoading ? (
                    <div className="mt-2 h-12 animate-pulse rounded-lg bg-slate-100" />
                  ) : !vitalsQuery.data ? (
                    <p className="mt-1.5 text-xs text-slate-500">No vitals recorded yet for this patient.</p>
                  ) : (
                    <div className="mt-2 grid grid-cols-3 gap-2 text-xs">
                      <div className="rounded bg-slate-50 p-2">
                        <span className="text-slate-500">BP</span>
                        <p className="font-bold text-slate-900">
                          {vitalsQuery.data.systolicBpMmhg ?? "—"}/{vitalsQuery.data.diastolicBpMmhg ?? "—"}
                        </p>
                      </div>
                      <div className="rounded bg-slate-50 p-2">
                        <span className="text-slate-500">HR</span>
                        <p className="font-bold text-slate-900">
                          {vitalsQuery.data.heartRateBpm ?? "—"} bpm
                        </p>
                      </div>
                      <div className="rounded bg-slate-50 p-2">
                        <span className="text-slate-500">SpO2</span>
                        <p className="font-bold text-slate-900">
                          {vitalsQuery.data.spo2Percent ?? "—"}%
                        </p>
                      </div>
                    </div>
                  )}
                </div>

                <div className="mt-4 border-t border-slate-100 pt-4">
                  <p className="flex items-center gap-1.5 text-xs font-semibold text-slate-800">
                    <ShieldCheck className="h-3.5 w-3.5 text-blue-700" />
                    Recent EHR Timeline
                  </p>
                  {timelineQuery.isLoading ? (
                    <div className="mt-2 h-16 animate-pulse rounded-lg bg-slate-100" />
                  ) : (timelineQuery.data ?? []).length === 0 ? (
                    <p className="mt-1.5 text-xs text-slate-500">No EHR timeline events found.</p>
                  ) : (
                    <ul className="mt-2 space-y-2">
                      {(timelineQuery.data ?? []).slice(0, 5).map((ev) => (
                        <li
                          key={ev.eventId}
                          className="flex items-center justify-between gap-2 rounded border border-slate-100 bg-slate-50/70 px-2.5 py-2 text-xs"
                        >
                          <span className="truncate font-medium text-slate-800">{ev.title}</span>
                          <StatusPill status={ev.eventType} />
                        </li>
                      ))}
                    </ul>
                  )}
                </div>

                <div className="mt-4 border-t border-slate-100 pt-4">
                  <p className="flex items-center gap-1.5 text-xs font-semibold text-slate-800">
                    <FileCheck2 className="h-3.5 w-3.5 text-emerald-700" />
                    Encrypted Vault Documents ({(directDocsQuery.data ?? []).length})
                  </p>
                  {directDocsQuery.isLoading ? (
                    <div className="mt-2 h-14 animate-pulse rounded-lg bg-slate-100" />
                  ) : (directDocsQuery.data ?? []).length === 0 ? (
                    <p className="mt-1.5 text-xs text-slate-500">No encrypted vault documents linked yet.</p>
                  ) : (
                    <ul className="mt-2 space-y-2">
                      {(directDocsQuery.data ?? []).slice(0, 5).map((doc) => (
                        <li
                          key={doc.id}
                          className="flex items-center justify-between gap-2 rounded border border-slate-100 bg-slate-50/70 px-2.5 py-2 text-xs"
                        >
                          <div className="min-w-0">
                            <p className="truncate font-semibold text-slate-800">{doc.fileName}</p>
                            <p className="text-[11px] text-slate-500">{doc.documentType}</p>
                          </div>
                          <div className="flex items-center gap-1.5 shrink-0">
                            <button
                              type="button"
                              onClick={() => void handlePreviewDoc(doc)}
                              className="rounded border border-slate-200 bg-white px-2 py-1 text-[11px] font-semibold text-slate-700 hover:bg-slate-50"
                            >
                              Preview
                            </button>
                            <button
                              type="button"
                              onClick={() => void handleDownloadDoc(doc)}
                              className="rounded border border-sky-200 bg-sky-50 px-2 py-1 text-[11px] font-semibold text-sky-700 hover:bg-sky-100"
                            >
                              Download
                            </button>
                          </div>
                        </li>
                      ))}
                    </ul>
                  )}
                </div>

                <div className="mt-4 flex justify-end">
                  <Link href="/doctor/appointments" className="btn-primary text-xs">
                    Open Consultation Workspace
                  </Link>
                </div>
              </SectionCard>
            </div>
          )}
        </div>

        {/* Consent-Aware External Patient Record Access */}
        <SectionCard
          title="External Patient Consents & Token Verification"
          subtitle="Verify a patient's time-bound consent token or open active scoped access granted to you"
          actions={
            <button
              type="button"
              onClick={() => void grantedConsentsQuery.refetch()}
              className="btn-secondary gap-1.5 text-xs"
            >
              <RefreshCw className="h-3.5 w-3.5" />
              Refresh Consents
            </button>
          }
        >
          <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
            <div className="space-y-4 lg:col-span-5">
              <form onSubmit={handleVerifyToken} className="space-y-2.5">
                <label className="block text-xs font-semibold text-slate-700">
                  Verify Patient Consent Token
                </label>
                <div className="flex gap-2">
                  <input
                    type="text"
                    value={consentTokenInput}
                    onChange={(e) => setConsentTokenInput(e.target.value)}
                    placeholder="Paste signed consent token..."
                    className="flex-1 rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs text-slate-900 focus:border-teal-500 focus:outline-none"
                  />
                  <button
                    type="submit"
                    disabled={verifyingConsent}
                    className="btn-primary gap-1.5 text-xs shrink-0"
                  >
                    <KeyRound className="h-3.5 w-3.5" />
                    {verifyingConsent ? "Verifying..." : "Verify"}
                  </button>
                </div>
              </form>

              {consentError && (
                <div className="flex items-start gap-2 rounded-lg border border-rose-200 bg-rose-50 p-3 text-xs text-rose-800">
                  <ShieldAlert className="h-4 w-4 shrink-0 text-rose-600 mt-0.5" />
                  <p className="font-medium">{consentError}</p>
                </div>
              )}

              <div className="space-y-2">
                <p className="text-xs font-semibold text-slate-700">
                  Consents Granted to You ({(grantedConsentsQuery.data ?? []).length})
                </p>
                {(grantedConsentsQuery.data ?? []).length === 0 ? (
                  <p className="rounded-lg border border-slate-100 bg-slate-50 p-3 text-xs text-slate-500">
                    No external patient consents have been shared with your profile yet.
                  </p>
                ) : (
                  <ul className="space-y-2">
                    {(grantedConsentsQuery.data ?? []).map((c) => (
                      <li
                        key={c.id}
                        className="flex items-center justify-between gap-2 rounded-lg border border-slate-200 bg-slate-50/60 px-3 py-2.5 text-xs"
                      >
                        <div>
                          <div className="flex items-center gap-2">
                            <span className="font-semibold text-slate-800">
                              Patient {c.patientId.slice(0, 8)}
                            </span>
                            <StatusPill status={c.isActive ? "ACTIVE" : "REVOKED"} />
                          </div>
                          <p className="mt-0.5 text-slate-500">
                            Scope: <span className="font-medium text-slate-700">{c.consentType}</span>
                            {c.expiresAt ? ` · Exp ${new Date(c.expiresAt).toLocaleDateString()}` : ""}
                          </p>
                        </div>
                        <button
                          type="button"
                          onClick={() => void handleOpenConsentedRecords(c)}
                          className="rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs font-semibold text-slate-800 hover:bg-slate-100"
                        >
                          View Scoped Records
                        </button>
                      </li>
                    ))}
                  </ul>
                )}
              </div>
            </div>

            <div className="lg:col-span-7">
              {!verifiedConsent ? (
                <div className="flex h-full min-h-[160px] flex-col items-center justify-center rounded-xl border border-dashed border-slate-200 bg-slate-50/50 p-6 text-center">
                  <Lock className="h-6 w-6 text-slate-400 mb-2" />
                  <p className="text-xs font-semibold text-slate-700">
                    Scope-Limited Record Viewer Locked
                  </p>
                  <p className="mt-1 max-w-sm text-xs text-slate-500">
                    Select an active patient consent or verify a consent token to inspect only the clinical categories authorized by the patient.
                  </p>
                </div>
              ) : (
                <div className="space-y-3 rounded-xl border border-emerald-200 bg-emerald-50/30 p-4">
                  <div className="flex items-center justify-between">
                    <div>
                      <p className="text-xs font-bold text-emerald-900">
                        Verified Consent Access · Patient {verifiedConsent.patientId.slice(0, 8)}
                      </p>
                      <p className="text-xs text-emerald-700">
                        Authorized Scope: {verifiedConsent.consentType} · Audit logged
                      </p>
                    </div>
                    <button
                      type="button"
                      onClick={() => {
                        setVerifiedConsent(null);
                        setConsentedRecords([]);
                        setConsentedDocuments([]);
                      }}
                      className="text-xs font-semibold text-slate-500 hover:text-slate-900"
                    >
                      Close
                    </button>
                  </div>

                  {consentedDocuments.length > 0 && (
                    <div className="space-y-2">
                      <p className="text-xs font-semibold text-emerald-900">
                        Permitted Vault Documents ({consentedDocuments.length})
                      </p>
                      <ul className="space-y-2">
                        {consentedDocuments.map((doc) => (
                          <li
                            key={doc.id}
                            className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-emerald-200 bg-white p-3 text-xs"
                          >
                            <div>
                              <p className="font-bold text-slate-900">{doc.fileName}</p>
                              <p className="text-[11px] text-slate-500">
                                {doc.documentType} · {doc.uploadedAt ? new Date(doc.uploadedAt).toLocaleDateString() : "Active"}
                              </p>
                            </div>
                            <div className="flex items-center gap-1.5">
                              <button
                                type="button"
                                onClick={() => void handlePreviewDoc(doc)}
                                className="inline-flex items-center gap-1 rounded border border-slate-200 bg-white px-2.5 py-1 text-[11px] font-semibold text-slate-700 hover:bg-slate-50"
                              >
                                <Eye className="h-3 w-3" />
                                Preview
                              </button>
                              <button
                                type="button"
                                onClick={() => void handleDownloadDoc(doc)}
                                className="inline-flex items-center gap-1 rounded border border-sky-200 bg-sky-50 px-2.5 py-1 text-[11px] font-semibold text-sky-700 hover:bg-sky-100"
                              >
                                <Download className="h-3 w-3" />
                                Download
                              </button>
                              <button
                                type="button"
                                onClick={() => void handleVerifyDoc(doc)}
                                className="inline-flex items-center gap-1 rounded border border-emerald-200 bg-emerald-50 px-2.5 py-1 text-[11px] font-semibold text-emerald-700 hover:bg-emerald-100"
                              >
                                <ShieldCheck className="h-3 w-3" />
                                Verify
                              </button>
                            </div>
                          </li>
                        ))}
                      </ul>
                    </div>
                  )}

                  {consentedRecords.length === 0 ? (
                    <p className="rounded-lg bg-white p-3 text-xs text-slate-500 border border-slate-200">
                      No medical records found within the authorized scope ({verifiedConsent.consentType}).
                    </p>
                  ) : (
                    <ul className="space-y-2">
                      {consentedRecords.map((rec) => (
                        <li
                          key={rec.id}
                          className="rounded-lg border border-slate-200 bg-white p-3 text-xs space-y-1"
                        >
                          <div className="flex items-center justify-between gap-2">
                            <span className="font-bold text-slate-900">{rec.title}</span>
                            <StatusPill status={rec.recordType.toUpperCase()} />
                          </div>
                          {rec.description && <p className="text-slate-600">{rec.description}</p>}
                          {rec.diagnosisNotes && (
                            <p className="text-slate-700">
                              <span className="font-semibold">Diagnosis:</span> {rec.diagnosisNotes}
                            </p>
                          )}
                          {rec.clinicalNotes && (
                            <p className="text-slate-600 whitespace-pre-line">{rec.clinicalNotes}</p>
                          )}
                        </li>
                      ))}
                    </ul>
                  )}
                </div>
              )}
            </div>
          </div>
        </SectionCard>

        {previewDoc && (
          <Modal
            open={Boolean(previewDoc)}
            onClose={() => {
              window.URL.revokeObjectURL(previewDoc.url);
              setPreviewDoc(null);
            }}
            title={previewDoc.title}
            className="max-w-3xl"
          >
            <div className="space-y-3 text-xs">
              {previewDoc.mimeType.startsWith("image/") ? (
                <img
                  src={previewDoc.url}
                  alt={previewDoc.title}
                  className="max-h-[70vh] w-full rounded-lg object-contain border border-slate-200 bg-slate-50"
                />
              ) : (
                <iframe
                  src={previewDoc.url}
                  title={previewDoc.title}
                  className="h-[70vh] w-full rounded-lg border border-slate-200 bg-slate-50"
                />
              )}
            </div>
          </Modal>
        )}

        {verifyDocResult && (
          <Modal
            open={Boolean(verifyDocResult)}
            onClose={() => setVerifyDocResult(null)}
            title="Document Cryptographic Integrity Verification"
          >
            <div className="space-y-3 text-xs">
              <div
                className={`rounded-lg border p-3 ${
                  verifyDocResult.verified
                    ? "border-emerald-200 bg-emerald-50 text-emerald-900"
                    : "border-rose-200 bg-rose-50 text-rose-900"
                }`}
              >
                <p className="font-bold">Status: {verifyDocResult.integrityStatus}</p>
                <p className="mt-1">{verifyDocResult.schemeNotice}</p>
              </div>
              <p className="text-[11px] text-slate-600 break-all">
                Scheme: <span className="font-mono">{verifyDocResult.signatureScheme}</span> · SHA-256:{" "}
                <span className="font-mono">{verifyDocResult.actualSha256 || "Unavailable"}</span>
              </p>
            </div>
          </Modal>
        )}
      </div>
    </WorkspaceErrorBoundary>
  );
}
