"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AlertCircle,
  AlertTriangle,
  ArrowRight,
  ArrowUpRight,
  Calendar,
  CheckCircle2,
  Clock,
  Download,
  Eye,
  FileCheck2,
  FileText,
  Filter,
  FlaskConical,
  Info,
  Layers,
  Microscope,
  Pill,
  RefreshCw,
  Search,
  ShieldAlert,
  ShieldCheck,
  Stethoscope,
  TestTube2,
  UploadCloud,
  X,
} from "lucide-react";
import { medicalRecordService, type MedicalRecord } from "@/services/medical-record.service";
import {
  laboratoryService,
  type LabOrder,
  type DiagnosticReport,
  type LabReportVerification,
} from "@/services/laboratory.service";
import { ehrService, type TimelineEvent } from "@/services/ehr.service";
import { medicalAIService } from "@/services/medical-ai.service";
import {
  documentsService,
  type VaultDocument,
  type DocumentIntegrityResult,
} from "@/services/documents.service";
import { Skeleton } from "@/components/ui/skeleton";
import { EmptyState } from "@/components/ui/states";
import { Modal } from "@/components/ui/modal";

type TabKey = "ALL" | "CLINICAL_NOTES" | "LAB_DIAGNOSTICS" | "TIMELINE" | "VAULT";

export default function PatientMedicalRecordsPage() {
  const queryClient = useQueryClient();
  const [search, setSearch] = useState("");
  const [activeTab, setActiveTab] = useState<TabKey>("ALL");
  const [selectedRecord, setSelectedRecord] = useState<MedicalRecord | null>(null);
  const [selectedLabOrder, setSelectedLabOrder] = useState<LabOrder | null>(null);
  const [downloadingOrderId, setDownloadingOrderId] = useState<string | null>(null);
  const [reportError, setReportError] = useState<string | null>(null);
  const [verificationResult, setVerificationResult] = useState<LabReportVerification | null>(null);
  const [verifyingOrderId, setVerifyingOrderId] = useState<string | null>(null);
  const [docVerificationResult, setDocVerificationResult] = useState<DocumentIntegrityResult | null>(null);
  const [previewDoc, setPreviewDoc] = useState<{ title: string; url: string; mimeType: string } | null>(null);
  const [isUploadOpen, setIsUploadOpen] = useState(false);
  const [uploadFile, setUploadFile] = useState<File | null>(null);
  const [uploadDocType, setUploadDocType] = useState<
    "CLINICAL_DOCUMENT" | "LAB_REPORT" | "PRESCRIPTION" | "MEDICAL_RECORD" | "DISCHARGE_SUMMARY" | "DIAGNOSIS"
  >("CLINICAL_DOCUMENT");
  const [uploadingDoc, setUploadingDoc] = useState(false);
  const [uploadError, setUploadError] = useState<string | null>(null);
  const [uploadSuccess, setUploadSuccess] = useState<string | null>(null);

  useEffect(() => {
    return () => {
      if (previewDoc?.url) {
        window.URL.revokeObjectURL(previewDoc.url);
      }
    };
  }, [previewDoc]);

  // Queries
  const recordsQuery = useQuery({
    queryKey: ["patient-medical-records-full"],
    queryFn: () => medicalRecordService.list(),
    staleTime: 60_000,
  });

  const labOrdersQuery = useQuery({
    queryKey: ["patient-lab-orders-full"],
    queryFn: () => laboratoryService.listOrders(),
    staleTime: 60_000,
  });

  const labReportsQuery = useQuery({
    queryKey: ["patient-diagnostic-reports-full"],
    queryFn: () => laboratoryService.listReports(),
    staleTime: 60_000,
  });

  const timelineQuery = useQuery({
    queryKey: ["patient-ehr-timeline"],
    queryFn: () => ehrService.getTimeline({ limit: 50 }),
    staleTime: 60_000,
  });

  const documentsQuery = useQuery({
    queryKey: ["patient-medical-ai-documents"],
    queryFn: medicalAIService.documents,
    staleTime: 60_000,
  });

  const encryptedVaultQuery = useQuery({
    queryKey: ["patient-encrypted-vault-documents"],
    queryFn: () => documentsService.list(),
    staleTime: 30_000,
  });

  const clinicalRecords = recordsQuery.data ?? [];
  const labOrders = labOrdersQuery.data ?? [];
  const labReports = labReportsQuery.data ?? [];
  const timelineEvents = timelineQuery.data ?? [];
  const vaultDocuments = documentsQuery.data ?? [];
  const encryptedVaultDocs: VaultDocument[] = encryptedVaultQuery.data ?? [];

  // Filter Clinical Records
  const filteredRecords = clinicalRecords.filter((rec) => {
    const s = search.toLowerCase();
    const matchesSearch =
      rec.title.toLowerCase().includes(s) ||
      (rec.doctorName && rec.doctorName.toLowerCase().includes(s)) ||
      (rec.diagnosisNotes && rec.diagnosisNotes.toLowerCase().includes(s)) ||
      (rec.clinicalNotes && rec.clinicalNotes.toLowerCase().includes(s));
    return matchesSearch;
  });

  // Filter Lab Orders & Results
  const filteredLabOrders = labOrders.filter((order) => {
    const s = search.toLowerCase();
    const matchesSearch =
      (order.laboratoryName && order.laboratoryName.toLowerCase().includes(s)) ||
      (order.orderNotes && order.orderNotes.toLowerCase().includes(s)) ||
      order.results?.some(
        (r) =>
          (r.testName && r.testName.toLowerCase().includes(s)) ||
          (r.resultValue && r.resultValue.toLowerCase().includes(s)),
      );
    return matchesSearch;
  });

  // Filter Timeline
  const filteredTimeline = timelineEvents.filter((ev) => {
    const s = search.toLowerCase();
    return (
      ev.title.toLowerCase().includes(s) ||
      (ev.description && ev.description.toLowerCase().includes(s)) ||
      (ev.doctorName && ev.doctorName.toLowerCase().includes(s))
    );
  });

  // Filter Vault
  const filteredVault = vaultDocuments.filter((doc) => {
    const s = search.toLowerCase();
    return (
      doc.fileName.toLowerCase().includes(s) ||
      doc.documentType.toLowerCase().includes(s)
    );
  });

  const filteredEncryptedDocs = encryptedVaultDocs.filter((doc) => {
    const s = search.toLowerCase();
    return (
      doc.fileName.toLowerCase().includes(s) ||
      doc.documentType.toLowerCase().includes(s)
    );
  });

  const isAnyLoading =
    recordsQuery.isLoading ||
    labOrdersQuery.isLoading ||
    timelineQuery.isLoading ||
    documentsQuery.isLoading;

  const isAnyError =
    recordsQuery.isError ||
    labOrdersQuery.isError ||
    documentsQuery.isError ||
    encryptedVaultQuery.isError;

  const handleVaultUpload = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!uploadFile) {
      setUploadError("Please select a PDF, PNG, JPEG, or DICOM document to encrypt and store.");
      return;
    }
    setUploadingDoc(true);
    setUploadError(null);
    setUploadSuccess(null);
    try {
      const created = await documentsService.upload(uploadFile, { documentType: uploadDocType });
      setUploadSuccess(`Encrypted document "${created.fileName}" stored in vault.`);
      setUploadFile(null);
      setIsUploadOpen(false);
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ["patient-encrypted-vault-documents"] }),
        queryClient.invalidateQueries({ queryKey: ["patient-medical-ai-documents"] }),
      ]);
    } catch (err: any) {
      setUploadError(err?.message || "Document upload failed.");
    } finally {
      setUploadingDoc(false);
    }
  };

  const handleRefresh = () => {
    void recordsQuery.refetch();
    void labOrdersQuery.refetch();
    void labReportsQuery.refetch();
    void timelineQuery.refetch();
    void documentsQuery.refetch();
    void encryptedVaultQuery.refetch();
  };

  const handlePreviewVaultDoc = async (doc: VaultDocument) => {
    try {
      setReportError(null);
      const { objectUrl, filename } = await documentsService.preview(doc.id);
      setPreviewDoc({
        title: filename,
        url: objectUrl,
        mimeType: doc.mimeType || "application/pdf",
      });
    } catch (err: any) {
      setReportError(err?.message || "Unable to preview encrypted document.");
    }
  };

  const handleDownloadVaultDoc = async (doc: VaultDocument) => {
    try {
      setReportError(null);
      await documentsService.download(doc.id);
    } catch (err: any) {
      setReportError(err?.message || "Unable to download encrypted document.");
    }
  };

  const handleVerifyVaultDoc = async (doc: VaultDocument) => {
    try {
      setReportError(null);
      const res = await documentsService.verify(doc.id);
      setDocVerificationResult(res);
    } catch (err: any) {
      setReportError(err?.message || "Unable to verify document integrity.");
    }
  };

  const findLinkedReport = (orderId: string): DiagnosticReport | undefined => {
    return labReports.find((rep) => {
      const repOrderId = rep.orderId || rep.order_id;
      if (repOrderId && repOrderId === orderId) return true;
      const text = rep.reportText || rep.report_text || "";
      return text.includes(`[LAB_ORDER_ID:${orderId}]`);
    });
  };

  const handleDownloadLabPdf = async (order: LabOrder, linkedReport?: DiagnosticReport) => {
    try {
      setDownloadingOrderId(order.id);
      setReportError(null);
      const res = linkedReport
        ? await laboratoryService.downloadReportPdf(linkedReport.id)
        : await laboratoryService.downloadOrderReportPdf(order.id);
      laboratoryService.triggerPdfBrowserDownload(res.blob, res.filename);
    } catch (err: any) {
      setReportError(err.message || "Unable to download laboratory PDF report.");
    } finally {
      setDownloadingOrderId(null);
    }
  };

  const handleVerifyLabReport = async (order: LabOrder, linkedReport?: DiagnosticReport) => {
    try {
      setVerifyingOrderId(order.id);
      setReportError(null);
      let reportId = linkedReport?.id;
      if (!reportId) {
        const meta = await laboratoryService.getOrderReportMetadata(order.id);
        reportId = meta.reportId || meta.report_id;
      }
      if (!reportId) {
        throw new Error("Finalized report record is not available for verification.");
      }
      const res = await laboratoryService.verifyReportIntegrity(reportId);
      setVerificationResult(res);
    } catch (err: any) {
      setReportError(err.message || "Unable to verify laboratory report integrity.");
    } finally {
      setVerifyingOrderId(null);
    }
  };

  const totalAllCount =
    clinicalRecords.length + labOrders.length + vaultDocuments.length + encryptedVaultDocs.length;

  return (
    <div className="mx-auto max-w-7xl space-y-6">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 border-b border-slate-200/80 pb-6">
        <div>
          <div className="inline-flex items-center gap-1.5 rounded-full bg-sky-50 px-3 py-1 text-xs font-semibold text-sky-800 border border-sky-200">
            <FileText className="h-3.5 w-3.5 text-sky-600" />
            Comprehensive Clinical Health Record
          </div>
          <h1 className="mt-2 text-2xl sm:text-3xl font-extrabold text-slate-900">
            Medical Records & Diagnostics
          </h1>
          <p className="mt-1 text-sm text-slate-600">
            Verified clinician encounter notes, diagnostic laboratory findings, and chronological health timeline.
          </p>
        </div>

        <div className="flex items-center gap-3">
          <button
            type="button"
            onClick={handleRefresh}
            className="inline-flex items-center gap-2 rounded-xl border border-slate-200 bg-white px-4 py-2.5 text-xs font-semibold text-slate-700 shadow-xs hover:bg-slate-50 transition"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${isAnyLoading ? "animate-spin" : ""}`} />
            Refresh
          </button>
          <button
            type="button"
            onClick={() => {
              setUploadError(null);
              setIsUploadOpen(true);
            }}
            className="inline-flex items-center gap-2 rounded-xl bg-sky-600 px-4 py-2.5 text-xs font-semibold text-white shadow-xs hover:bg-sky-700 transition"
          >
            <UploadCloud className="h-4 w-4" />
            Upload Encrypted Document
          </button>
          <Link
            href="/patient/medical-ai"
            className="inline-flex items-center gap-2 rounded-xl border border-slate-200 bg-white px-4 py-2.5 text-xs font-semibold text-slate-700 shadow-xs hover:bg-slate-50 transition"
          >
            AI Document Analysis
          </Link>
        </div>
      </div>

      {uploadSuccess && (
        <div role="status" className="rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-xs font-semibold text-emerald-800 flex items-center justify-between">
          <span>{uploadSuccess}</span>
          <button type="button" aria-label="Dismiss message" onClick={() => setUploadSuccess(null)}>
            <X className="h-4 w-4" />
          </button>
        </div>
      )}

      {isAnyError && (
        <div role="alert" className="rounded-xl border border-amber-200 bg-amber-50 px-4 py-3 text-xs font-semibold text-amber-900">
          One or more medical record streams returned an error while loading. Click Refresh to retry.
        </div>
      )}

      {/* Filter and Search Bar */}
      <div className="rounded-2xl border border-slate-200/80 bg-white p-4 shadow-xs space-y-4">
        <div className="flex flex-col md:flex-row md:items-center justify-between gap-4">
          <div className="relative flex-1">
            <Search className="absolute left-3.5 top-1/2 -translate-y-1/2 h-4 w-4 text-slate-400" />
            <input
              type="text"
              placeholder="Search by diagnosis, clinical note, test name, or doctor..."
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              className="w-full rounded-xl border border-slate-200 bg-slate-50/50 pl-10 pr-4 py-2.5 text-sm text-slate-900 placeholder:text-slate-400 focus:bg-white focus:border-sky-500 focus:outline-none transition"
            />
          </div>

          <div className="flex flex-wrap items-center gap-1.5 border-t md:border-t-0 pt-3 md:pt-0 border-slate-100">
            {[
              { id: "ALL", label: `All Records (${totalAllCount})` },
              { id: "CLINICAL_NOTES", label: `Clinical Notes (${clinicalRecords.length})` },
              { id: "LAB_DIAGNOSTICS", label: `Lab Diagnostics (${labOrders.length})` },
              { id: "TIMELINE", label: `Clinical Timeline (${timelineEvents.length})` },
              { id: "VAULT", label: `Vault (${vaultDocuments.length})` },
            ].map((tab) => (
              <button
                key={tab.id}
                onClick={() => setActiveTab(tab.id as TabKey)}
                className={`rounded-xl px-3 py-1.5 text-xs font-semibold transition ${
                  activeTab === tab.id
                    ? "bg-sky-50 text-sky-800 ring-1 ring-sky-200/80 shadow-xs"
                    : "text-slate-600 hover:bg-slate-100 hover:text-slate-900"
                }`}
              >
                {tab.label}
              </button>
            ))}
          </div>
        </div>
      </div>

      {/* Error Banner */}
      {isAnyError && (
        <div className="rounded-2xl border border-rose-200 bg-rose-50 p-5 text-center space-y-2" role="alert">
          <AlertTriangle className="mx-auto h-7 w-7 text-rose-500" />
          <p className="text-sm font-semibold text-rose-800">
            Unable to load some medical records from the server.
          </p>
          <button
            type="button"
            onClick={handleRefresh}
            className="inline-flex items-center gap-1.5 rounded-lg bg-rose-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-rose-700 transition"
          >
            Retry Fetch
          </button>
        </div>
      )}

      {/* Main Records Content */}
      {isAnyLoading ? (
        <div className="grid gap-4 md:grid-cols-2">
          <Skeleton className="h-44 rounded-2xl" />
          <Skeleton className="h-44 rounded-2xl" />
          <Skeleton className="h-44 rounded-2xl" />
          <Skeleton className="h-44 rounded-2xl" />
        </div>
      ) : (
        <div className="space-y-8">
          {/* 1. CLINICAL MEDICAL RECORDS */}
          {(activeTab === "ALL" || activeTab === "CLINICAL_NOTES") && (
            <section className="space-y-4">
              <div className="flex items-center justify-between">
                <h2 className="text-sm font-bold uppercase tracking-wider text-slate-500 flex items-center gap-2">
                  <Stethoscope className="h-4 w-4 text-teal-600" />
                  Clinician Authored Encounter Notes ({filteredRecords.length})
                </h2>
                {activeTab === "ALL" && filteredRecords.length > 0 && (
                  <button
                    onClick={() => setActiveTab("CLINICAL_NOTES")}
                    className="text-xs font-semibold text-sky-600 hover:text-sky-800"
                  >
                    View all clinical notes â†’
                  </button>
                )}
              </div>

              {filteredRecords.length === 0 ? (
                activeTab === "CLINICAL_NOTES" ? (
                  <EmptyState
                    title="No clinical notes found"
                    body={
                      search
                        ? "No clinician encounter notes match your search keywords."
                        : "Your consulting physicians have not entered any clinical encounter notes yet."
                    }
                  />
                ) : null
              ) : (
                <div className="grid gap-4 md:grid-cols-2">
                  {filteredRecords.map((rec) => (
                    <article
                      key={rec.id}
                      className="rounded-2xl border border-slate-200/80 bg-white p-5 shadow-xs hover:border-slate-300 hover:shadow-md transition flex flex-col justify-between"
                    >
                      <div>
                        <div className="flex items-start justify-between gap-3">
                          <div className="flex items-center gap-2.5">
                            <div className="grid h-9 w-9 place-items-center rounded-xl bg-teal-50 text-teal-600 border border-teal-100">
                              <Stethoscope className="h-4 w-4" />
                            </div>
                            <div>
                              <h3 className="text-base font-bold text-slate-900">{rec.title}</h3>
                              <p className="text-xs text-slate-500">
                                {rec.doctorName ? `Dr. ${rec.doctorName}` : "Consulting Clinician"}
                              </p>
                            </div>
                          </div>
                          <span className="rounded-full bg-slate-100 px-2.5 py-0.5 text-[11px] font-semibold text-slate-700 uppercase">
                            {rec.recordType.replace("_", " ")}
                          </span>
                        </div>

                        {rec.diagnosisNotes && (
                          <div className="mt-4 rounded-xl bg-slate-50 p-3 border border-slate-100">
                            <p className="text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                              Diagnosis & Observations
                            </p>
                            <p className="mt-1 text-xs text-slate-700 leading-relaxed">
                              {rec.diagnosisNotes}
                            </p>
                          </div>
                        )}

                        {rec.clinicalNotes && (
                          <div className="mt-3 text-xs text-slate-600 leading-relaxed">
                            <span className="font-semibold text-slate-800">Care Plan / Instructions: </span>
                            {rec.clinicalNotes}
                          </div>
                        )}
                      </div>

                      <div className="mt-5 pt-3 border-t border-slate-100 flex items-center justify-between text-xs text-slate-500">
                        <div className="flex items-center gap-1.5">
                          <ShieldCheck className="h-3.5 w-3.5 text-teal-600" />
                          <span>Verified medical encounter</span>
                        </div>
                        <div className="flex items-center gap-3">
                          {rec.createdAt && (
                            <span className="text-[11px] text-slate-400">
                              {new Date(rec.createdAt).toLocaleDateString()}
                            </span>
                          )}
                          <button
                            type="button"
                            onClick={() => setSelectedRecord(rec)}
                            className="font-semibold text-teal-700 hover:text-teal-800 inline-flex items-center gap-1"
                          >
                            <Eye className="h-3 w-3" /> Details
                          </button>
                        </div>
                      </div>
                    </article>
                  ))}
                </div>
              )}
            </section>
          )}

          {/* 2. LABORATORY DIAGNOSTICS & TEST FINDINGS */}
          {(activeTab === "ALL" || activeTab === "LAB_DIAGNOSTICS") && (
            <section className="space-y-4 pt-2">
              <div className="flex items-center justify-between">
                <div>
                  <h2 className="text-sm font-bold uppercase tracking-wider text-slate-500 flex items-center gap-2">
                    <FlaskConical className="h-4 w-4 text-indigo-600" />
                    Diagnostic Laboratory Orders & Test Findings ({filteredLabOrders.length})
                  </h2>
                  <p className="text-xs text-slate-500 mt-0.5">
                    Biological specimens and measured quantitative results verified by licensed diagnostic laboratories.
                  </p>
                </div>
                {activeTab === "ALL" && filteredLabOrders.length > 0 && (
                  <button
                    onClick={() => setActiveTab("LAB_DIAGNOSTICS")}
                    className="text-xs font-semibold text-indigo-600 hover:text-indigo-800"
                  >
                    View all lab orders â†’
                  </button>
                )}
              </div>

              {filteredLabOrders.length === 0 ? (
                activeTab === "LAB_DIAGNOSTICS" ? (
                  <EmptyState
                    title="No laboratory orders found"
                    body={
                      search
                        ? "No diagnostic lab tests match your search keywords."
                        : "You currently have no diagnostic laboratory orders or specimen tests on file."
                    }
                  />
                ) : null
              ) : (
                <div className="grid gap-4 md:grid-cols-2">
                  {filteredLabOrders.map((order) => {
                    const isCompleted = order.status.toLowerCase() === "completed";
                    const isPending = order.status.toLowerCase() === "ordered" || order.status.toLowerCase() === "in_progress";
                    const linkedReport = findLinkedReport(order.id);
                    const verifiedAt = linkedReport?.reviewedAt || linkedReport?.reviewed_at || linkedReport?.createdAt || linkedReport?.created_at;
                    const verifiedBy = linkedReport?.verifiedByName || linkedReport?.verified_by_name;
                    const hasPdf = Boolean(linkedReport?.pdfAvailable ?? linkedReport?.pdf_available ?? isCompleted);

                    return (
                      <article
                        key={order.id}
                        className="rounded-2xl border border-slate-200/80 bg-white p-5 shadow-xs hover:border-slate-300 hover:shadow-md transition flex flex-col justify-between"
                      >
                        <div>
                          <div className="flex items-start justify-between gap-3">
                            <div className="flex items-center gap-2.5">
                              <div className="grid h-9 w-9 place-items-center rounded-xl bg-indigo-50 text-indigo-600 border border-indigo-100">
                                <Microscope className="h-4 w-4" />
                              </div>
                              <div>
                                <h3 className="text-base font-bold text-slate-900">
                                  Lab Order #{order.id.slice(0, 8).toUpperCase()}
                                </h3>
                                <p className="text-xs text-slate-500">
                                  Facility: {order.laboratoryName || "Diagnostic Lab Center"}
                                </p>
                              </div>
                            </div>
                            <span
                              className={`rounded-full px-2.5 py-0.5 text-[11px] font-semibold capitalize ${
                                isCompleted
                                  ? "bg-emerald-50 text-emerald-800 border border-emerald-200"
                                  : isPending
                                    ? "bg-amber-50 text-amber-800 border border-amber-200"
                                    : "bg-slate-100 text-slate-700"
                              }`}
                            >
                              {order.status.replace("_", " ")}
                            </span>
                          </div>

                          {order.orderNotes && (
                            <p className="mt-3 text-xs text-slate-600 italic">
                              Clinical Instructions: {order.orderNotes}
                            </p>
                          )}

                          {/* Line items of tests and findings */}
                          <div className="mt-4 space-y-2">
                            <p className="text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                              Ordered Tests & Findings
                            </p>
                            {order.results && order.results.length > 0 ? (
                              <div className="divide-y divide-slate-100 rounded-xl border border-slate-100 bg-slate-50/50 p-2 text-xs">
                                {order.results.map((res) => (
                                  <div key={res.id} className="py-2 first:pt-1 last:pb-1 flex items-center justify-between gap-2">
                                    <div>
                                      <p className="font-semibold text-slate-900">{res.testName || "Diagnostic Test"}</p>
                                      {res.referenceRange && (
                                        <p className="text-[10px] text-slate-500">
                                          Ref Range: {res.referenceRange} {res.unit || ""}
                                        </p>
                                      )}
                                    </div>
                                    <div className="text-right">
                                      {res.resultValue ? (
                                        <p className="font-bold text-indigo-900">
                                          {res.resultValue} {res.unit || ""}
                                        </p>
                                      ) : (
                                        <span className="text-[11px] text-amber-700 italic">Pending Lab Analysis</span>
                                      )}
                                      <span className="block text-[10px] text-slate-400 capitalize">
                                        Status: {res.status}
                                      </span>
                                    </div>
                                  </div>
                                ))}
                              </div>
                            ) : (
                              <p className="text-xs text-slate-500 italic rounded-xl bg-slate-50 p-3">
                                Specimen accessioned. Quantitative findings will be published upon laboratory verification.
                              </p>
                            )}
                          </div>
                        </div>

                        <div className="mt-5 pt-3 border-t border-slate-100 flex flex-wrap items-center justify-between gap-2 text-xs text-slate-500">
                          <div className="flex items-center gap-1.5">
                            {isCompleted && hasPdf ? (
                              <>
                                <ShieldCheck className="h-3.5 w-3.5 text-emerald-600" />
                                <span className="text-emerald-800 font-medium">
                                  Verified{verifiedBy ? ` by ${verifiedBy}` : ""}{verifiedAt ? ` · ${new Date(verifiedAt).toLocaleDateString()}` : ""}
                                </span>
                              </>
                            ) : isPending ? (
                              <>
                                <Clock className="h-3.5 w-3.5 text-amber-600" />
                                <span className="text-amber-700">Pending laboratory verification</span>
                              </>
                            ) : (
                              <>
                                <CheckCircle2 className="h-3.5 w-3.5 text-slate-400" />
                                <span>Order {order.status}</span>
                              </>
                            )}
                          </div>
                          <div className="flex items-center gap-3">
                            {isCompleted && hasPdf && (
                              <>
                                <button
                                  type="button"
                                  disabled={verifyingOrderId === order.id}
                                  onClick={() => void handleVerifyLabReport(order, linkedReport)}
                                  className="font-semibold text-emerald-700 hover:text-emerald-900 inline-flex items-center gap-1 disabled:opacity-50"
                                >
                                  <ShieldCheck className="h-3 w-3" />
                                  {verifyingOrderId === order.id ? "Verifying…" : "Verify Seal"}
                                </button>
                                <button
                                  type="button"
                                  disabled={downloadingOrderId === order.id}
                                  onClick={() => void handleDownloadLabPdf(order, linkedReport)}
                                  className="font-semibold text-indigo-600 hover:text-indigo-800 inline-flex items-center gap-1 disabled:opacity-50"
                                >
                                  <Download className="h-3 w-3" />
                                  {downloadingOrderId === order.id ? "Downloading…" : "PDF Report"}
                                </button>
                              </>
                            )}
                            <button
                              type="button"
                              onClick={() => setSelectedLabOrder(order)}
                              className="font-semibold text-slate-700 hover:text-slate-900 inline-flex items-center gap-1"
                            >
                              <Eye className="h-3 w-3" /> Details
                            </button>
                          </div>
                        </div>
                      </article>
                    );
                  })}
                </div>
              )}
            </section>
          )}

          {/* 3. CLINICAL TIMELINE (EHR Event Stream) */}
          {(activeTab === "ALL" || activeTab === "TIMELINE") && (
            <section className="space-y-4 pt-2">
              <div className="flex items-center justify-between">
                <div>
                  <h2 className="text-sm font-bold uppercase tracking-wider text-slate-500 flex items-center gap-2">
                    <Clock className="h-4 w-4 text-sky-600" />
                    Chronological Clinical Timeline ({filteredTimeline.length})
                  </h2>
                  <p className="text-xs text-slate-500 mt-0.5">
                    Unified longitudinal record spanning consultations, prescriptions, diagnostics, and appointments.
                  </p>
                </div>
                {activeTab === "ALL" && filteredTimeline.length > 0 && (
                  <button
                    onClick={() => setActiveTab("TIMELINE")}
                    className="text-xs font-semibold text-sky-600 hover:text-sky-800"
                  >
                    View full timeline â†’
                  </button>
                )}
              </div>

              {filteredTimeline.length === 0 ? (
                activeTab === "TIMELINE" ? (
                  <EmptyState
                    title="No timeline events found"
                    body={
                      search
                        ? "No events match your search keywords."
                        : "No chronological events have been logged in your longitudinal clinical timeline."
                    }
                  />
                ) : null
              ) : (
                <div className="rounded-2xl border border-slate-200/80 bg-white p-5 shadow-xs">
                  <ol className="relative border-l border-slate-200 ml-3 space-y-6">
                    {filteredTimeline.slice(0, activeTab === "TIMELINE" ? 50 : 5).map((ev) => (
                      <li key={ev.eventId} className="ml-6">
                        <span className="absolute -left-3 flex h-6 w-6 items-center justify-center rounded-full bg-sky-100 ring-4 ring-white text-sky-700">
                          <Layers className="h-3 w-3" />
                        </span>
                        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-1">
                          <h3 className="text-sm font-bold text-slate-900">{ev.title}</h3>
                          <time className="text-xs text-slate-400">
                            {new Date(ev.eventDate).toLocaleString(undefined, {
                              dateStyle: "medium",
                              timeStyle: "short",
                            })}
                          </time>
                        </div>
                        {ev.description && (
                          <p className="mt-1 text-xs text-slate-600 leading-relaxed">
                            {ev.description}
                          </p>
                        )}
                        <div className="mt-2 flex items-center gap-3 text-[11px] text-slate-500">
                          <span className="rounded-md bg-slate-100 px-2 py-0.5 font-semibold text-slate-700">
                            {ev.eventType.replace("_", " ")}
                          </span>
                          {ev.doctorName && <span>Clinician: Dr. {ev.doctorName}</span>}
                          {ev.status && <span className="capitalize">Status: {ev.status}</span>}
                        </div>
                      </li>
                    ))}
                  </ol>
                </div>
              )}
            </section>
          )}

          {/* 4. UPLOADED DOCUMENTS VAULT */}
          {(activeTab === "ALL" || activeTab === "VAULT") && (
            <section className="space-y-4 pt-2">
              <div className="flex items-center justify-between">
                <div>
                  <h2 className="text-sm font-bold uppercase tracking-wider text-slate-500 flex items-center gap-2">
                    <FileCheck2 className="h-4 w-4 text-emerald-600" />
                    Uploaded & Sealed Medical Documents Vault ({filteredVault.length + filteredEncryptedDocs.length})
                  </h2>
                  <p className="text-xs text-slate-500 mt-0.5">
                    AES-256-GCM encrypted medical documents, finalized PDF reports, and verified prescriptions.
                  </p>
                </div>
                {activeTab === "ALL" && filteredVault.length > 0 && (
                  <button
                    onClick={() => setActiveTab("VAULT")}
                    className="text-xs font-semibold text-emerald-600 hover:text-emerald-800"
                  >
                    View vault â†’
                  </button>
                )}
              </div>

              {filteredVault.length === 0 && filteredEncryptedDocs.length === 0 ? (
                activeTab === "VAULT" ? (
                  <EmptyState
                    title="No uploaded documents found"
                    body="You have not uploaded any medical PDFs or images into your private vault."
                    action={
                      <Link
                        href="/patient/medical-ai"
                        className="inline-flex items-center gap-2 rounded-xl bg-sky-600 px-4 py-2 text-xs font-semibold text-white hover:bg-sky-700"
                      >
                        <UploadCloud className="h-4 w-4" /> Upload Health Report
                      </Link>
                    }
                  />
                ) : null
              ) : (
                <div className="grid gap-4 md:grid-cols-2">
                  {filteredEncryptedDocs.map((doc) => (
                    <article
                      key={`enc-${doc.id}`}
                      className="rounded-2xl border border-emerald-200/80 bg-white p-5 shadow-xs hover:border-emerald-300 hover:shadow-md transition flex flex-col justify-between"
                    >
                      <div>
                        <div className="flex items-start justify-between gap-3">
                          <div className="flex items-center gap-2.5">
                            <div className="grid h-9 w-9 place-items-center rounded-xl bg-emerald-50 text-emerald-700 border border-emerald-100">
                              <ShieldCheck className="h-4 w-4" />
                            </div>
                            <div>
                              <h3 className="text-sm font-bold text-slate-900 truncate max-w-[220px]">
                                {doc.fileName}
                              </h3>
                              <p className="text-xs text-slate-500">
                                {doc.documentType.replace(/_/g, " ")}
                              </p>
                            </div>
                          </div>
                          <span className="rounded-full px-2.5 py-0.5 text-[11px] font-semibold bg-emerald-50 text-emerald-700 border border-emerald-200">
                            {doc.integritySealPresent ? "SEALED PDF" : "AES-256-GCM"}
                          </span>
                        </div>

                        <div className="mt-4 rounded-xl bg-slate-50 p-3 border border-slate-100 text-xs text-slate-700 flex items-center justify-between">
                          <span className="text-slate-500">
                            {doc.fileSize ? `${Math.max(1, Math.round(doc.fileSize / 1024))} KB` : "Encrypted File"}
                          </span>
                          <span className="font-mono text-[11px] text-slate-600">
                            {doc.checksum ? `SHA256: ${doc.checksum.slice(0, 12)}...` : "Integrity Protected"}
                          </span>
                        </div>
                      </div>

                      <div className="mt-4 pt-3 border-t border-slate-100 flex flex-wrap items-center justify-between gap-2 text-xs">
                        <span className="text-slate-400">
                          {doc.uploadedAt ? new Date(doc.uploadedAt).toLocaleDateString() : "Active"}
                        </span>
                        <div className="flex items-center gap-2">
                          <button
                            type="button"
                            onClick={() => void handlePreviewVaultDoc(doc)}
                            className="inline-flex items-center gap-1 rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 font-semibold text-slate-700 hover:bg-slate-50"
                          >
                            <Eye className="h-3.5 w-3.5" />
                            Preview
                          </button>
                          <button
                            type="button"
                            onClick={() => void handleDownloadVaultDoc(doc)}
                            className="inline-flex items-center gap-1 rounded-lg border border-sky-200 bg-sky-50 px-2.5 py-1.5 font-semibold text-sky-700 hover:bg-sky-100"
                          >
                            <Download className="h-3.5 w-3.5" />
                            Download
                          </button>
                          <button
                            type="button"
                            onClick={() => void handleVerifyVaultDoc(doc)}
                            className="inline-flex items-center gap-1 rounded-lg border border-emerald-200 bg-emerald-50 px-2.5 py-1.5 font-semibold text-emerald-700 hover:bg-emerald-100"
                          >
                            <ShieldCheck className="h-3.5 w-3.5" />
                            Verify
                          </button>
                        </div>
                      </div>
                    </article>
                  ))}
                  {filteredVault.map((doc) => (
                    <article
                      key={doc.id}
                      className="rounded-2xl border border-slate-200/80 bg-white p-5 shadow-xs hover:border-slate-300 hover:shadow-md transition flex flex-col justify-between"
                    >
                      <div>
                        <div className="flex items-start justify-between gap-3">
                          <div className="flex items-center gap-2.5">
                            <div className="grid h-9 w-9 place-items-center rounded-xl bg-sky-50 text-sky-600 border border-sky-100">
                              <FileCheck2 className="h-4 w-4" />
                            </div>
                            <div>
                              <h3 className="text-sm font-bold text-slate-900 truncate max-w-[220px]">
                                {doc.fileName}
                              </h3>
                              <p className="text-xs text-slate-500">
                                {doc.documentType.replace("_", " ")}
                              </p>
                            </div>
                          </div>
                          <span
                            className={`rounded-full px-2.5 py-0.5 text-[11px] font-semibold ${
                              doc.status === "ANALYZED"
                                ? "bg-emerald-50 text-emerald-700 border border-emerald-200"
                                : "bg-amber-50 text-amber-700 border border-amber-200"
                            }`}
                          >
                            {doc.status.replace("_", " ")}
                          </span>
                        </div>

                        <div className="mt-4 rounded-xl bg-sky-50/40 p-3 border border-sky-100/60 text-xs text-slate-700 leading-relaxed flex items-center justify-between">
                          <span className="text-slate-500">
                            {doc.fileSize ? `${(doc.fileSize / 1024).toFixed(0)} KB` : "Document File"}
                          </span>
                          <span className="font-semibold text-sky-900">
                            {doc.latestJob ? `AI Analysis: ${doc.latestJob.status}` : "Encrypted Vault Storage"}
                          </span>
                        </div>
                      </div>

                      <div className="mt-5 pt-3 border-t border-slate-100 flex items-center justify-between text-xs">
                        <span className="text-slate-400">
                          {doc.uploadedAt ? new Date(doc.uploadedAt).toLocaleDateString() : "Uploaded"}
                        </span>
                        <Link
                          href="/patient/medical-ai"
                          className="inline-flex items-center gap-1 font-semibold text-sky-700 hover:text-sky-800"
                        >
                          <span>Open in Medical AI</span>
                          <ArrowUpRight className="h-3.5 w-3.5" />
                        </Link>
                      </div>
                    </article>
                  ))}
                </div>
              )}
            </section>
          )}
        </div>
      )}

      {/* Clinical Record Detail Modal */}
      {selectedRecord && (
        <Modal
          open={Boolean(selectedRecord)}
          onClose={() => setSelectedRecord(null)}
          title={selectedRecord.title}
        >
          <div className="space-y-4 text-xs">
            <div className="rounded-xl bg-slate-50 p-3 border border-slate-100 space-y-1">
              <p className="text-slate-500">
                Author: <strong className="text-slate-900">Dr. {selectedRecord.doctorName || "Clinician"}</strong>
              </p>
              <p className="text-slate-500">
                Category: <span className="font-semibold text-slate-800 uppercase">{selectedRecord.recordType}</span>
              </p>
              {selectedRecord.createdAt && (
                <p className="text-slate-500">
                  Encounter Date: <span>{new Date(selectedRecord.createdAt).toLocaleString()}</span>
                </p>
              )}
            </div>

            {selectedRecord.description && (
              <div>
                <h4 className="font-bold text-slate-900 mb-1">Encounter Summary</h4>
                <p className="text-slate-700 leading-relaxed bg-white p-3 rounded-lg border border-slate-100">
                  {selectedRecord.description}
                </p>
              </div>
            )}

            {selectedRecord.diagnosisNotes && (
              <div>
                <h4 className="font-bold text-slate-900 mb-1">Clinical Diagnosis & Findings</h4>
                <p className="text-slate-700 leading-relaxed bg-teal-50/50 p-3 rounded-lg border border-teal-100">
                  {selectedRecord.diagnosisNotes}
                </p>
              </div>
            )}

            {selectedRecord.clinicalNotes && (
              <div>
                <h4 className="font-bold text-slate-900 mb-1">Clinician Plan & Recommendations</h4>
                <p className="text-slate-700 leading-relaxed bg-sky-50/50 p-3 rounded-lg border border-sky-100">
                  {selectedRecord.clinicalNotes}
                </p>
              </div>
            )}

            <div className="flex justify-end pt-2">
              <button
                type="button"
                onClick={() => setSelectedRecord(null)}
                className="rounded-xl bg-slate-100 px-4 py-2 font-semibold text-slate-700 hover:bg-slate-200 transition"
              >
                Close
              </button>
            </div>
          </div>
        </Modal>
      )}

      {/* Lab Order Detail Modal */}
      {selectedLabOrder && (
        <Modal
          open={Boolean(selectedLabOrder)}
          onClose={() => setSelectedLabOrder(null)}
          title={`Diagnostic Lab Order #${selectedLabOrder.id.slice(0, 8).toUpperCase()}`}
        >
          <div className="space-y-4 text-xs">
            <div className="rounded-xl bg-slate-50 p-3 border border-slate-100 space-y-1">
              <p className="text-slate-500">
                Laboratory: <strong className="text-slate-900">{selectedLabOrder.laboratoryName || "Diagnostic Lab"}</strong>
              </p>
              <p className="text-slate-500">
                Status: <span className="font-semibold text-indigo-800 capitalize">{selectedLabOrder.status.replace("_", " ")}</span>
              </p>
              {selectedLabOrder.createdAt && (
                <p className="text-slate-500">
                  Ordered Date: <span>{new Date(selectedLabOrder.createdAt).toLocaleString()}</span>
                </p>
              )}
            </div>

            {selectedLabOrder.orderNotes && (
              <div>
                <h4 className="font-bold text-slate-900 mb-1">Physician Order Notes</h4>
                <p className="text-slate-700 bg-white p-3 rounded-lg border border-slate-100 leading-relaxed">
                  {selectedLabOrder.orderNotes}
                </p>
              </div>
            )}

            <div>
              <h4 className="font-bold text-slate-900 mb-2">Test Findings & Values</h4>
              {selectedLabOrder.results && selectedLabOrder.results.length > 0 ? (
                <div className="divide-y divide-slate-100 rounded-xl border border-slate-100 bg-white">
                  {selectedLabOrder.results.map((r) => (
                    <div key={r.id} className="p-3 flex items-center justify-between">
                      <div>
                        <p className="font-bold text-slate-900">{r.testName || "Diagnostic Test"}</p>
                        {r.referenceRange && (
                          <p className="text-[11px] text-slate-500">
                            Normal Range: {r.referenceRange} {r.unit || ""}
                          </p>
                        )}
                      </div>
                      <div className="text-right">
                        <p className="font-bold text-indigo-900 text-sm">
                          {r.resultValue ? `${r.resultValue} ${r.unit || ""}` : "Pending Result"}
                        </p>
                        <span className="text-[10px] text-slate-400 capitalize">Status: {r.status}</span>
                      </div>
                    </div>
                  ))}
                </div>
              ) : (
                <p className="text-slate-500 italic p-3 bg-slate-50 rounded-lg">
                  No individual test finding values available yet.
                </p>
              )}
            </div>

            <div className="flex justify-end pt-2">
              <button
                type="button"
                onClick={() => setSelectedLabOrder(null)}
                className="rounded-xl bg-slate-100 px-4 py-2 font-semibold text-slate-700 hover:bg-slate-200 transition"
              >
                Close
              </button>
            </div>
          </div>
        </Modal>
      )}

      {/* Error Alert Modal for Report Actions */}
      {reportError && (
        <Modal
          open={Boolean(reportError)}
          onClose={() => setReportError(null)}
          title="Laboratory Report Notice"
        >
          <div className="space-y-4 text-xs">
            <div className="rounded-xl bg-rose-50 p-4 border border-rose-200 text-rose-900 leading-relaxed flex items-start gap-3">
              <AlertTriangle className="h-5 w-5 text-rose-600 shrink-0 mt-0.5" />
              <div>
                <p className="font-bold mb-1">Unable to Complete Report Request</p>
                <p>{reportError}</p>
              </div>
            </div>
            <div className="flex justify-end">
              <button
                type="button"
                onClick={() => setReportError(null)}
                className="rounded-xl bg-slate-100 px-4 py-2 font-semibold text-slate-700 hover:bg-slate-200 transition"
              >
                Close
              </button>
            </div>
          </div>
        </Modal>
      )}

      {/* Vault Document Inline Preview Modal */}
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
            <div className="flex justify-end">
              <button
                type="button"
                onClick={() => {
                  window.URL.revokeObjectURL(previewDoc.url);
                  setPreviewDoc(null);
                }}
                className="rounded-xl bg-slate-100 px-4 py-2 font-semibold text-slate-700 hover:bg-slate-200"
              >
                Close
              </button>
            </div>
          </div>
        </Modal>
      )}

      {/* Vault Document Integrity Modal */}
      {docVerificationResult && (
        <Modal
          open={Boolean(docVerificationResult)}
          onClose={() => setDocVerificationResult(null)}
          title="Vault Document Cryptographic Verification"
        >
          <div className="space-y-4 text-xs">
            <div
              className={`rounded-xl p-4 border leading-relaxed flex items-start gap-3 ${
                docVerificationResult.verified
                  ? "bg-emerald-50 border-emerald-200 text-emerald-950"
                  : "bg-rose-50 border-rose-200 text-rose-950"
              }`}
            >
              {docVerificationResult.verified ? (
                <ShieldCheck className="h-5 w-5 text-emerald-600 shrink-0 mt-0.5" />
              ) : (
                <ShieldAlert className="h-5 w-5 text-rose-600 shrink-0 mt-0.5" />
              )}
              <div className="space-y-1">
                <p className="font-bold">Integrity Status: {docVerificationResult.integrityStatus}</p>
                <p>{docVerificationResult.schemeNotice}</p>
              </div>
            </div>
            <div className="rounded-xl bg-slate-50 p-3 border border-slate-100 space-y-1.5 text-[11px] text-slate-700">
              <div>
                <span className="text-slate-500">Encryption At Rest:</span>{" "}
                <strong>{docVerificationResult.encryptionAlgorithm}</strong>
              </div>
              <div>
                <span className="text-slate-500">Signature Scheme:</span>{" "}
                <span className="font-mono">{docVerificationResult.signatureScheme}</span>
              </div>
              <div>
                <span className="text-slate-500">PKI Legal Digital Signature:</span>{" "}
                <strong>{docVerificationResult.pkiDigitalSignatureAvailable ? "Yes" : "No (Tamper-Evidence Seal Only)"}</strong>
              </div>
              {docVerificationResult.actualSha256 && (
                <div className="break-all">
                  <span className="text-slate-500">SHA-256 Digest:</span>{" "}
                  <span className="font-mono">{docVerificationResult.actualSha256}</span>
                </div>
              )}
            </div>
            <div className="flex justify-end">
              <button
                type="button"
                onClick={() => setDocVerificationResult(null)}
                className="rounded-xl bg-slate-100 px-4 py-2 font-semibold text-slate-700 hover:bg-slate-200"
              >
                Close
              </button>
            </div>
          </div>
        </Modal>
      )}

      {/* Integrity Verification Result Modal */}
      {verificationResult && (
        <Modal
          open={Boolean(verificationResult)}
          onClose={() => setVerificationResult(null)}
          title="Laboratory Report Cryptographic Verification"
        >
          <div className="space-y-4 text-xs">
            <div
              className={`rounded-xl p-4 border leading-relaxed flex items-start gap-3 ${
                verificationResult.verified
                  ? "bg-emerald-50 border-emerald-200 text-emerald-950"
                  : "bg-rose-50 border-rose-200 text-rose-950"
              }`}
            >
              {verificationResult.verified ? (
                <ShieldCheck className="h-5 w-5 text-emerald-600 shrink-0 mt-0.5" />
              ) : (
                <ShieldAlert className="h-5 w-5 text-rose-600 shrink-0 mt-0.5" />
              )}
              <div className="space-y-1">
                <p className="font-bold">
                  Integrity Status: {verificationResult.integrityStatus || verificationResult.integrity_status}
                </p>
                <p>
                  {verificationResult.schemeNotice || verificationResult.scheme_notice}
                </p>
              </div>
            </div>

            <div className="rounded-xl bg-slate-50 p-3 border border-slate-100 space-y-1.5 text-[11px] text-slate-700">
              <div>
                <span className="text-slate-500">Report ID:</span>{" "}
                <span className="font-mono">{verificationResult.reportId || verificationResult.report_id}</span>
              </div>
              {(verificationResult.verifiedByName || verificationResult.verified_by_name) && (
                <div>
                  <span className="text-slate-500">Verified By:</span>{" "}
                  <strong>{verificationResult.verifiedByName || verificationResult.verified_by_name}</strong>
                </div>
              )}
              {(verificationResult.reviewedAt || verificationResult.reviewed_at) && (
                <div>
                  <span className="text-slate-500">Verified Timestamp:</span>{" "}
                  <span>{new Date((verificationResult.reviewedAt || verificationResult.reviewed_at)!).toLocaleString()}</span>
                </div>
              )}
              {(verificationResult.actualPdfSha256 || verificationResult.actual_pdf_sha256) && (
                <div className="break-all">
                  <span className="text-slate-500">PDF SHA-256:</span>{" "}
                  <span className="font-mono">{verificationResult.actualPdfSha256 || verificationResult.actual_pdf_sha256}</span>
                </div>
              )}
            </div>

            <div className="flex justify-end">
              <button
                type="button"
                onClick={() => setVerificationResult(null)}
                className="rounded-xl bg-slate-100 px-4 py-2 font-semibold text-slate-700 hover:bg-slate-200 transition"
              >
                Close
              </button>
            </div>
          </div>
        </Modal>
      )}

      {/* Upload Encrypted Medical Document Modal */}
      {isUploadOpen && (
        <Modal
          open={isUploadOpen}
          onClose={() => setIsUploadOpen(false)}
          title="Upload to Encrypted Medical Document Vault (AES-256-GCM)"
        >
          <form onSubmit={handleVaultUpload} className="space-y-4 text-xs">
            {uploadError && (
              <div role="alert" className="rounded-xl border border-rose-200 bg-rose-50 p-3 text-rose-800 font-semibold">
                {uploadError}
              </div>
            )}
            <div>
              <label htmlFor="vault-doc-type" className="block font-semibold text-slate-700 mb-1">
                Document Category
              </label>
              <select
                id="vault-doc-type"
                value={uploadDocType}
                onChange={(e) => setUploadDocType(e.target.value as any)}
                className="w-full rounded-xl border border-slate-200 px-3 py-2 text-xs text-slate-900"
              >
                <option value="CLINICAL_DOCUMENT">Clinical Document</option>
                <option value="LAB_REPORT">Laboratory Report</option>
                <option value="PRESCRIPTION">Prescription</option>
                <option value="MEDICAL_RECORD">Medical Record</option>
                <option value="DISCHARGE_SUMMARY">Discharge Summary</option>
                <option value="DIAGNOSIS">Diagnostic Imaging / Note</option>
              </select>
            </div>
            <div>
              <label htmlFor="vault-doc-file" className="block font-semibold text-slate-700 mb-1">
                Select File (PDF, PNG, JPEG, TIFF, DICOM) *
              </label>
              <input
                id="vault-doc-file"
                type="file"
                accept=".pdf,.png,.jpg,.jpeg,.tif,.tiff,.dcm"
                onChange={(e) => setUploadFile(e.target.files?.[0] ?? null)}
                required
                className="w-full rounded-xl border border-slate-200 p-2 text-xs text-slate-700"
              />
            </div>
            <div className="flex justify-end gap-2 pt-2">
              <button
                type="button"
                onClick={() => setIsUploadOpen(false)}
                className="rounded-xl border border-slate-200 px-4 py-2 font-semibold text-slate-700 hover:bg-slate-50"
              >
                Cancel
              </button>
              <button
                type="submit"
                disabled={uploadingDoc}
                className="rounded-xl bg-sky-600 px-4 py-2 font-semibold text-white hover:bg-sky-700 disabled:opacity-50"
              >
                {uploadingDoc ? "Encrypting & Uploading..." : "Upload Document"}
              </button>
            </div>
          </form>
        </Modal>
      )}
    </div>
  );
}
