"use client";

import { useEffect, useState, useMemo, useCallback } from "react";
import Link from "next/link";
import {
  ClipboardCheck,
  Search,
  Filter,
  Clock,
  CheckCircle2,
  AlertTriangle,
  RefreshCw,
  FileText,
  User,
  ShieldAlert,
  Inbox,
  Eye,
  Activity,
  Download,
} from "lucide-react";
import {
  radiologyService,
  type ImagingStudy,
  type ImagingStudyReport,
  type DocumentAIResult,
} from "@/services/radiology.service";

export default function RadiologyReportsPage() {
  const [studies, setStudies] = useState<ImagingStudy[]>([]);
  const [selectedStudyId, setSelectedStudyId] = useState<string | null>(null);
  const [currentReport, setCurrentReport] = useState<ImagingStudyReport | null>(null);
  const [vaultAiResult, setVaultAiResult] = useState<DocumentAIResult | null>(null);
  const [loading, setLoading] = useState(true);
  const [reportLoading, setReportLoading] = useState(false);
  const [reviewDecision, setReviewDecision] = useState<"ACCEPTED" | "REJECTED" | "MODIFIED">("ACCEPTED");
  const [reviewNotes, setReviewNotes] = useState("");
  const [submittingReview, setSubmittingReview] = useState(false);
  const [feedback, setFeedback] = useState<{ type: "success" | "error"; text: string } | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);

  const loadStudies = useCallback(async () => {
    setLoading(true);
    setLoadError(null);
    try {
      const records = await radiologyService.listStudies({ limit: 50 });
      setStudies(records);
      const requestedId =
        typeof window !== "undefined"
          ? new URLSearchParams(window.location.search).get("studyId")
          : null;
      if (requestedId && records.some((r) => r.id === requestedId)) {
        setSelectedStudyId(requestedId);
      } else if (records.length > 0 && !selectedStudyId) {
        setSelectedStudyId(records[0].id);
      }
    } catch (err: any) {
      setStudies([]);
      setLoadError(err?.message || "Failed to load diagnostic imaging studies.");
    } finally {
      setLoading(false);
    }
  }, [selectedStudyId]);

  useEffect(() => {
    loadStudies();
  }, [loadStudies]);

  const loadReport = useCallback(async (studyId: string) => {
    setReportLoading(true);
    setFeedback(null);
    try {
      const targetStudy = studies.find((item) => item.id === studyId);
      const [rep, aiRes] = await Promise.allSettled([
        radiologyService.getStudyReport(studyId),
        targetStudy?.documentId ? radiologyService.getDocumentResult(targetStudy.documentId) : Promise.resolve(null),
      ]);
      if (rep.status === "fulfilled") {
        setCurrentReport(rep.value);
      } else {
        setCurrentReport(null);
        setFeedback({
          type: "error",
          text: (rep.reason as Error)?.message || "Unable to load diagnostic report for the selected study.",
        });
      }
      setVaultAiResult(aiRes.status === "fulfilled" ? aiRes.value : null);
    } catch (err: any) {
      setCurrentReport(null);
      setVaultAiResult(null);
      setFeedback({
        type: "error",
        text: err?.message || "Unable to load diagnostic report for the selected study.",
      });
    } finally {
      setReportLoading(false);
    }
  }, [studies]);

  useEffect(() => {
    if (selectedStudyId) {
      loadReport(selectedStudyId);
    }
  }, [selectedStudyId, loadReport]);

  const handleReviewSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedStudyId) return;
    setSubmittingReview(true);
    setFeedback(null);
    try {
      await radiologyService.reviewStudy(selectedStudyId, {
        decision: reviewDecision,
        notes: reviewNotes.trim() || undefined,
      });
      setFeedback({
        type: "success",
        text: "Clinical impression and report verification recorded successfully.",
      });
      setReviewNotes("");
      await loadReport(selectedStudyId);
      await loadStudies();
    } catch (err) {
      setFeedback({
        type: "error",
        text:
          err instanceof Error
            ? err.message
            : "Verification failed. Direct signing requires authorized DOCTOR, RADIOLOGIST, or SYSTEM_ADMIN access.",
      });
    } finally {
      setSubmittingReview(false);
    }
  };

  return (
    <div className="space-y-6">
      {/* ── Page Header ── */}
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-900 sm:text-3xl">
            Diagnostic Reports & Interpretation
          </h1>
          <p className="mt-1 text-sm text-slate-600">
            Structured radiological findings, clinical impressions, recommendations, and verification sign-off.
          </p>
        </div>

        <button
          onClick={loadStudies}
          className="inline-flex items-center gap-2 rounded-xl border border-slate-200 bg-white px-4 py-2 text-sm font-semibold text-slate-700 shadow-sm hover:bg-slate-50 transition-colors"
        >
          <RefreshCw className="h-4 w-4" />
          Refresh Reports
        </button>
      </div>

      {loadError && (
        <div role="alert" className="rounded-xl border border-rose-200 bg-rose-50 p-4 text-xs font-medium text-rose-900">
          {loadError}
        </div>
      )}

      {feedback && (
        <div
          role={feedback.type === "error" ? "alert" : "status"}
          className={`rounded-xl border p-4 text-xs font-medium ${
            feedback.type === "error"
              ? "border-rose-200 bg-rose-50 text-rose-900"
              : "border-emerald-200 bg-emerald-50 text-emerald-900"
          }`}
        >
          {feedback.text}
        </div>
      )}

      {loading ? (
        <div className="rounded-2xl border border-slate-200 bg-white p-12 text-center">
          <div className="inline-block h-6 w-6 animate-spin rounded-full border-2 border-cyan-600 border-t-transparent" />
          <p className="mt-2 text-xs text-slate-500">Loading diagnostic reports queue...</p>
        </div>
      ) : studies.length === 0 ? (
        <div className="rounded-2xl border border-dashed border-slate-200 bg-white p-12 text-center">
          <Inbox className="mx-auto h-8 w-8 text-slate-400" />
          <h3 className="mt-2 text-sm font-semibold text-slate-900">
            No imaging reports available.
          </h3>
          <p className="mt-1 text-xs text-slate-500">
            No imaging studies are currently registered in the diagnostic pipeline for reporting.
          </p>
        </div>
      ) : (
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
          {/* Study Selector Sidebar */}
          <div className="space-y-3">
            <h3 className="text-xs font-bold uppercase tracking-wider text-slate-500">
              Active Studies for Interpretation
            </h3>
            <div className="space-y-2">
              {studies.map((s) => (
                <div
                  key={s.id}
                  onClick={() => setSelectedStudyId(s.id)}
                  className={`cursor-pointer rounded-xl border p-3.5 transition-all ${
                    selectedStudyId === s.id
                      ? "border-cyan-500 bg-cyan-50/40 shadow-sm"
                      : "border-slate-200 bg-white hover:border-slate-300"
                  }`}
                >
                  <div className="flex items-center justify-between">
                    <span className="rounded bg-slate-900 px-1.5 py-0.5 text-[10px] font-bold text-white">
                      {s.modality}
                    </span>
                    <span
                      className={`text-[10px] font-bold uppercase ${
                        s.status === "CLINICIAN_REVIEWED"
                          ? "text-emerald-700"
                          : "text-amber-700"
                      }`}
                    >
                      {s.status}
                    </span>
                  </div>
                  <h4 className="mt-1 text-xs font-bold text-slate-900 truncate">
                    {s.fileName}
                  </h4>
                  <div className="mt-1 text-[11px] text-slate-500 flex items-center justify-between">
                    <span>{s.bodySite || "Standard View"}</span>
                    <span>{s.createdAt ? s.createdAt.split("T")[0] : ""}</span>
                  </div>
                </div>
              ))}
            </div>
          </div>

          {/* Structured Report View & Form */}
          <div className="space-y-6 lg:col-span-2">
            {reportLoading ? (
              <div className="rounded-2xl border border-slate-200 bg-white p-12 text-center">
                <div className="inline-block h-6 w-6 animate-spin rounded-full border-2 border-cyan-600 border-t-transparent" />
                <p className="mt-2 text-xs text-slate-500">Retrieving diagnostic report...</p>
              </div>
            ) : currentReport ? (
              <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm space-y-6">
                {/* Report Header */}
                <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between border-b border-slate-100 pb-4">
                  <div>
                    <span className="text-[11px] font-semibold text-slate-400 uppercase tracking-wider">
                      Diagnostic Imaging Report
                    </span>
                    <h2 className="text-lg font-bold text-slate-900">
                      {currentReport.modality} • {currentReport.bodySite || "Standard Diagnostic Projection"}
                    </h2>
                  </div>
                  <div className="flex items-center gap-2">
                    <button
                      type="button"
                      onClick={async () => {
                        const targetStudy = studies.find((item) => item.id === currentReport.studyId);
                        if (!targetStudy) return;
                        try {
                          const blob = await radiologyService.downloadDocument(targetStudy.documentId);
                          const url = window.URL.createObjectURL(blob);
                          const a = window.document.createElement("a");
                          a.href = url;
                          a.download = targetStudy.fileName;
                          a.click();
                          window.URL.revokeObjectURL(url);
                        } catch (err: any) {
                          setFeedback({ type: "error", text: err?.message || "Failed to download original study payload." });
                        }
                      }}
                      className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-2.5 py-1 text-xs font-semibold text-slate-700 hover:bg-slate-50"
                    >
                      <Download className="h-3.5 w-3.5" />
                      Download Scan
                    </button>
                    <span
                      className={`rounded-full px-3 py-1 text-xs font-bold uppercase ${
                        currentReport.verificationStatus === "CLINICIAN_REVIEWED" ||
                        currentReport.verificationStatus === "VERIFIED"
                          ? "bg-emerald-100 text-emerald-800"
                          : "bg-amber-100 text-amber-800"
                      }`}
                    >
                      {currentReport.verificationStatus}
                    </span>
                  </div>
                </div>

                {/* Structured Findings Section */}
                <div className="space-y-4 text-xs text-slate-700">
                  <div>
                    <h4 className="font-bold text-slate-900 uppercase text-[11px] tracking-wider text-slate-400">
                      Clinical Findings
                    </h4>
                    {currentReport.findings && currentReport.findings.length > 0 ? (
                      <ul className="mt-2 list-disc pl-4 space-y-1 text-slate-800">
                        {currentReport.findings.map((finding, idx) => (
                          <li key={idx}>{finding}</li>
                        ))}
                      </ul>
                    ) : (
                      <p className="mt-1 text-slate-500 italic">
                        Preliminary screening recorded. Awaiting detailed radiologist narrative.
                      </p>
                    )}
                  </div>

                  <div>
                    <h4 className="font-bold text-slate-900 uppercase text-[11px] tracking-wider text-slate-400">
                      Impression
                    </h4>
                    <p className="mt-1 text-sm font-semibold text-slate-900 bg-slate-50 p-3 rounded-xl border border-slate-100">
                      {currentReport.impression}
                    </p>
                  </div>

                  {currentReport.clinicianNotes && (
                    <div>
                      <h4 className="font-bold text-slate-900 uppercase text-[11px] tracking-wider text-slate-400">
                        Radiologist / Clinician Notes
                      </h4>
                      <p className="mt-1 text-slate-700 bg-slate-50 p-3 rounded-xl border border-slate-100">
                        {currentReport.clinicianNotes}
                      </p>
                    </div>
                  )}

                  {currentReport.qualityScreening && (
                    <div className="rounded-xl border border-slate-200 bg-slate-50 p-3 space-y-1">
                      <div className="flex items-center justify-between">
                        <span className="font-bold text-slate-800 uppercase text-[11px] tracking-wider">
                          Image Quality Validation ({currentReport.qualityScreening.classification})
                        </span>
                        <span className="font-mono text-[10px] text-slate-600">
                          {currentReport.qualityScreening.width && currentReport.qualityScreening.height
                            ? `${currentReport.qualityScreening.width}x${currentReport.qualityScreening.height}px`
                            : currentReport.qualityScreening.modality_format || "Validated"}
                        </span>
                      </div>
                      {currentReport.qualityScreening.summary && (
                        <p className="text-xs text-slate-600">{currentReport.qualityScreening.summary}</p>
                      )}
                    </div>
                  )}

                  {vaultAiResult && (
                    <div className="rounded-xl border border-cyan-100 bg-cyan-50/50 p-3 space-y-1.5">
                      <div className="flex items-center justify-between">
                        <span className="font-bold text-cyan-950 uppercase text-[11px] tracking-wider">
                          Vault Screening Output ({vaultAiResult.classification})
                        </span>
                        <span className="font-mono text-[10px] text-cyan-800">
                          {vaultAiResult.status}
                        </span>
                      </div>
                      {vaultAiResult.summary && (
                        <p className="text-xs text-slate-700">{vaultAiResult.summary}</p>
                      )}
                    </div>
                  )}

                  <div className="text-[11px] text-slate-400 italic pt-2 border-t border-slate-100">
                    {currentReport.disclaimer}
                  </div>
                </div>

                {/* Verification Form */}
                <form onSubmit={handleReviewSubmit} className="space-y-4 pt-4 border-t border-slate-100">
                  <h4 className="text-sm font-bold text-slate-900 flex items-center gap-2">
                    <ClipboardCheck className="h-4 w-4 text-cyan-600" />
                    Record Clinician Verification & Notes
                  </h4>

                  <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
                    {(["ACCEPTED", "MODIFIED", "REJECTED"] as const).map((dec) => (
                      <button
                        type="button"
                        key={dec}
                        onClick={() => setReviewDecision(dec)}
                        className={`rounded-xl border p-2.5 text-xs font-bold transition-all ${
                          reviewDecision === dec
                            ? dec === "ACCEPTED"
                              ? "border-emerald-500 bg-emerald-50 text-emerald-800"
                              : dec === "MODIFIED"
                              ? "border-amber-500 bg-amber-50 text-amber-800"
                              : "border-rose-500 bg-rose-50 text-rose-800"
                            : "border-slate-200 bg-white text-slate-600 hover:bg-slate-50"
                        }`}
                      >
                        {dec}
                      </button>
                    ))}
                  </div>

                  <div>
                    <label className="block text-xs font-semibold text-slate-700 mb-1">
                      Clinical Impression & Modification Notes
                    </label>
                    <textarea
                      rows={3}
                      value={reviewNotes}
                      onChange={(e) => setReviewNotes(e.target.value)}
                      placeholder="Add formal radiological interpretation observations or recommendations..."
                      className="w-full rounded-xl border border-slate-200 bg-white p-3 text-xs text-slate-900 placeholder-slate-400 focus:border-cyan-500 focus:outline-none"
                    />
                  </div>

                  <button
                    type="submit"
                    disabled={submittingReview}
                    className="inline-flex items-center gap-2 rounded-xl bg-slate-900 px-4 py-2 text-xs font-semibold text-white shadow-sm hover:bg-slate-800 disabled:opacity-50 transition-colors"
                  >
                    <CheckCircle2 className="h-4 w-4" />
                    {submittingReview ? "Submitting Sign-off..." : "Sign & Verify Diagnostic Report"}
                  </button>
                </form>
              </div>
            ) : (
              <div className="rounded-2xl border border-dashed border-slate-200 bg-white p-12 text-center">
                <FileText className="mx-auto h-8 w-8 text-slate-400" />
                <h4 className="mt-2 text-sm font-semibold text-slate-900">
                  Select a study from the queue
                </h4>
                <p className="mt-1 text-xs text-slate-500">
                  Click on an imaging study in the left panel to load its diagnostic report.
                </p>
              </div>
            )}
          </div>
        </div>
      )}

      {/* ── Reporting Policy Notice ── */}
      <div className="rounded-2xl border border-slate-200 bg-slate-50/70 p-5">
        <div className="flex items-start gap-3">
          <ShieldAlert className="h-5 w-5 text-slate-700 mt-0.5 shrink-0" />
          <div className="space-y-1 text-xs text-slate-600">
            <h4 className="font-semibold text-slate-900">
              Radiology Reporting & Verification Policy
            </h4>
            <p>
              Diagnostic report verification requires verified DOCTOR or SYSTEM_ADMIN role authorization in API v2. Reports maintain immutable EHR linkage with verified clinician attributions and cannot overwrite laboratory pathology or physician encounter notes.
            </p>
          </div>
        </div>
      </div>
    </div>
  );
}
