"use client";

import { useEffect, useState, useCallback } from "react";
import { useSearchParams } from "next/navigation";
import Link from "next/link";
import {
  Eye,
  Radio,
  Scan,
  Activity,
  Layers,
  Clock,
  CheckCircle2,
  AlertTriangle,
  RefreshCw,
  ChevronLeft,
  ShieldCheck,
  FileText,
  Info,
  HardDrive,
} from "lucide-react";
import {
  radiologyService,
  type ImagingStudy,
  type ImagingStudyResult,
  type DocumentAIResult,
  type PacsBridgeStatus,
} from "@/services/radiology.service";

export default function RadiologyViewerPage() {
  const searchParams = useSearchParams();
  const studyId = searchParams.get("studyId");

  const [study, setStudy] = useState<ImagingStudy | null>(null);
  const [result, setResult] = useState<ImagingStudyResult | null>(null);
  const [vaultAiResult, setVaultAiResult] = useState<DocumentAIResult | null>(null);
  const [previewObjectUrl, setPreviewObjectUrl] = useState<string | null>(null);
  const [previewError, setPreviewError] = useState<string | null>(null);
  const [pacsStatus, setPacsStatus] = useState<PacsBridgeStatus | null>(null);
  const [loading, setLoading] = useState(false);
  const [analyzing, setAnalyzing] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);

  useEffect(() => {
    return () => {
      if (previewObjectUrl) {
        window.URL.revokeObjectURL(previewObjectUrl);
      }
    };
  }, [previewObjectUrl]);

  const loadStudyDetails = useCallback(async (id: string) => {
    setLoading(true);
    setNotice(null);
    setPreviewError(null);
    try {
      const [s, res] = await Promise.allSettled([
        radiologyService.getStudyById(id),
        radiologyService.getStudyResult(id),
      ]);

      if (s.status === "fulfilled") {
        const loadedStudy = s.value;
        setStudy(loadedStudy);

        const [docRes, blobRes] = await Promise.allSettled([
          radiologyService.getDocumentResult(loadedStudy.documentId),
          loadedStudy.mimeType?.startsWith("image/") && loadedStudy.mimeType !== "image/tiff"
            ? radiologyService.downloadDocument(loadedStudy.documentId)
            : Promise.resolve(null),
        ]);
        setVaultAiResult(docRes.status === "fulfilled" ? docRes.value : null);
        if (blobRes.status === "fulfilled" && blobRes.value) {
          setPreviewObjectUrl(window.URL.createObjectURL(blobRes.value));
        } else {
          setPreviewObjectUrl(null);
          if (blobRes.status === "rejected") {
            setPreviewError((blobRes.reason as Error)?.message || "Encrypted image preview unavailable.");
          }
        }
      } else {
        setStudy(null);
        setVaultAiResult(null);
        setPreviewObjectUrl(null);
      }

      if (res.status === "fulfilled") {
        setResult(res.value);
      } else {
        setResult(null);
      }

      setPacsStatus(radiologyService.getPacsIntegrationStatus());
    } catch {
      setStudy(null);
      setResult(null);
      setVaultAiResult(null);
      setPreviewObjectUrl(null);
      setPacsStatus(radiologyService.getPacsIntegrationStatus());
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    if (studyId) {
      loadStudyDetails(studyId);
    } else {
      setPacsStatus(radiologyService.getPacsIntegrationStatus());
    }
  }, [studyId, loadStudyDetails]);

  const handleRequestAnalysis = async () => {
    if (!study) return;
    setAnalyzing(true);
    try {
      await radiologyService.requestAnalysis(study.id);
      setNotice("Clinical decision support screening initiated. Results will update once processed.");
      await loadStudyDetails(study.id);
    } catch (err) {
      setNotice(
        err instanceof Error && err.message
          ? `Unable to initiate analysis: ${err.message}`
          : "Unable to initiate decision support analysis for this study."
      );
    } finally {
      setAnalyzing(false);
    }
  };

  return (
    <div className="space-y-6">
      {/* ── Page Header ── */}
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div className="flex items-center gap-3">
          <Link
            href="/radiology/worklist"
            className="rounded-xl border border-slate-200 bg-white p-2 text-slate-600 hover:bg-slate-50 transition-colors"
          >
            <ChevronLeft className="h-5 w-5" />
          </Link>
          <div>
            <h1 className="text-2xl font-bold tracking-tight text-slate-900 sm:text-3xl">
              DICOM / PACS Diagnostic Viewer
            </h1>
            <p className="mt-1 text-sm text-slate-600">
              High-resolution study viewport, series inspection, and clinical AI assistive overlays.
            </p>
          </div>
        </div>

        {studyId && (
          <button
            onClick={() => loadStudyDetails(studyId)}
            className="inline-flex items-center gap-2 rounded-xl border border-slate-200 bg-white px-4 py-2 text-sm font-semibold text-slate-700 shadow-sm hover:bg-slate-50 transition-colors"
          >
            <RefreshCw className="h-4 w-4" />
            Reload Study
          </button>
        )}
      </div>

      {notice && (
        <div className="rounded-xl border border-cyan-200 bg-cyan-50 p-4 text-xs font-medium text-cyan-900">
          {notice}
        </div>
      )}

      {/* ── Truthful PACS / DICOM Server Disclaimer ── */}
      <div className="rounded-2xl border border-amber-300 bg-amber-50/80 p-5">
        <div className="flex items-start gap-3.5">
          <Radio className="h-5 w-5 text-amber-700 mt-0.5 shrink-0" />
          <div className="space-y-1.5 text-xs text-amber-900">
            <h3 className="text-sm font-bold text-amber-950">
              External PACS / DICOM Viewer Integration Boundary
            </h3>
            <p className="leading-relaxed">
              External PACS / DICOM viewer not connected. Storage vault is operational for encrypted file payloads (PNG, JPEG, TIFF, DICOM .dcm), but live WADO-RS / QIDO-RS streaming and multi-planar reconstruction (MPR) are currently not configured on this workstation.
            </p>
            <p className="text-[11px] text-amber-800">
              Architecture Status: Encrypted local storage vault is ACTIVE. Dedicated DICOMweb / Orthanc connector is configured as DEFERRED.
            </p>
          </div>
        </div>
      </div>

      {!studyId ? (
        <div className="rounded-2xl border border-dashed border-slate-200 bg-white p-12 text-center">
          <Scan className="mx-auto h-10 w-10 text-slate-400" />
          <h3 className="mt-3 text-base font-semibold text-slate-900">
            No Study Selected for Viewing
          </h3>
          <p className="mt-1 text-xs text-slate-500 max-w-sm mx-auto">
            Select an imaging study from the modality worklist or studies archive to inspect DICOM metadata and clinical screening status.
          </p>
          <div className="mt-4">
            <Link
              href="/radiology/worklist"
              className="inline-flex items-center gap-2 rounded-xl bg-slate-900 px-4 py-2 text-xs font-semibold text-white shadow-sm hover:bg-slate-800 transition-colors"
            >
              <Layers className="h-4 w-4" />
              Go to Modality Worklist
            </Link>
          </div>
        </div>
      ) : loading ? (
        <div className="rounded-2xl border border-slate-200 bg-white p-16 text-center">
          <div className="inline-block h-8 w-8 animate-spin rounded-full border-2 border-cyan-600 border-t-transparent" />
          <p className="mt-3 text-sm text-slate-600">Retrieving encrypted study telemetry...</p>
        </div>
      ) : !study ? (
        <div className="rounded-2xl border border-dashed border-slate-200 bg-white p-12 text-center">
          <AlertTriangle className="mx-auto h-8 w-8 text-amber-500" />
          <h3 className="mt-2 text-sm font-semibold text-slate-900">
            Study Record Not Found
          </h3>
          <p className="mt-1 text-xs text-slate-500">
            The requested imaging study ID could not be loaded or access is restricted.
          </p>
        </div>
      ) : (
        <div className="space-y-6">
          {/* ── Viewport Canvas / Shell ── */}
          <div className="rounded-2xl border border-slate-900 bg-slate-950 p-6 text-white shadow-lg">
            <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between border-b border-slate-800 pb-4">
              <div>
                <div className="flex items-center gap-2.5">
                  <span className="rounded bg-cyan-900/80 px-2 py-0.5 text-xs font-bold text-cyan-300">
                    {study.modality}
                  </span>
                  <span className="font-semibold text-sm">{study.fileName}</span>
                </div>
                <p className="text-xs text-slate-400 mt-1 font-mono">
                  Study UID: {study.id}
                </p>
              </div>

              <div className="flex items-center gap-2">
                <span className="rounded bg-slate-800 px-2.5 py-1 text-xs font-medium text-slate-300">
                  {study.bodySite || "Standard Diagnostic Projection"}
                </span>
                <span
                  className={`rounded px-2.5 py-1 text-xs font-bold uppercase ${
                    study.status === "CLINICIAN_REVIEWED"
                      ? "bg-emerald-900/80 text-emerald-300"
                      : "bg-amber-900/80 text-amber-300"
                  }`}
                >
                  {study.status}
                </span>
              </div>
            </div>

            {/* Viewport Frame */}
            <div className="my-8 flex min-h-[320px] flex-col items-center justify-center rounded-xl border border-slate-800 bg-slate-900/60 p-6 text-center">
              {previewObjectUrl ? (
                <div className="space-y-3 w-full flex flex-col items-center">
                  {/* eslint-disable-next-line @next/next/no-img-element */}
                  <img
                    src={previewObjectUrl}
                    alt={`Decrypted imaging preview for ${study.fileName}`}
                    className="max-h-[420px] w-auto rounded-lg border border-slate-700 object-contain"
                  />
                  <span className="text-[11px] text-emerald-300 font-mono">
                    AES-256-GCM Decrypted Viewport Preview
                  </span>
                </div>
              ) : (
                <>
                  <Scan className="h-16 w-16 text-slate-600 mb-3" />
                  <h4 className="text-sm font-bold text-slate-200">
                    Encrypted Study Payload Registered
                  </h4>
                  <p className="mt-1 text-xs text-slate-400 max-w-md">
                    {previewError ||
                      "Raw binary image data is stored securely in the MediNexus encrypted document vault. Use secure download below for native DICOM/TIFF payloads."}
                  </p>
                </>
              )}
              <div className="mt-4 flex flex-wrap items-center justify-center gap-2">
                <span className="rounded-md bg-slate-800 px-2.5 py-1 text-[11px] font-mono text-slate-300">
                  MIME: {study.mimeType || "application/dicom"}
                </span>
                <span className="rounded-md bg-slate-800 px-2.5 py-1 text-[11px] font-mono text-slate-300">
                  Size: {study.fileSize ? `${(study.fileSize / 1024).toFixed(1)} KB` : "Stored"}
                </span>
                <span className="rounded-md bg-slate-800 px-2.5 py-1 text-[11px] font-mono text-slate-300">
                  Vault Document: {study.documentId.slice(0, 8)}...
                </span>
              </div>
            </div>

            {/* Viewport Toolbar Footer */}
            <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between border-t border-slate-800 pt-4 text-xs text-slate-400">
              <div className="flex items-center gap-4">
                <span>Acquisition: {study.createdAt ? study.createdAt.split("T")[0] : "Logged"}</span>
                <span>•</span>
                <span>Patient Ref: {study.patientId ? study.patientId.slice(0, 8) : "Vault Scoped"}</span>
              </div>

              <div className="flex items-center gap-2">
                <button
                  onClick={handleRequestAnalysis}
                  disabled={analyzing}
                  className="rounded-lg bg-cyan-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-cyan-500 disabled:opacity-50 transition-colors"
                >
                  {analyzing ? "Queuing Analysis..." : "Request AI Evaluation"}
                </button>
                <Link
                  href={`/radiology/reports?studyId=${study.id}`}
                  className="rounded-lg bg-slate-800 px-3 py-1.5 text-xs font-semibold text-slate-200 hover:bg-slate-700 transition-colors"
                >
                  Open Report Workspace
                </Link>
              </div>
            </div>
          </div>

          {/* ── Decision Support & Review Overlay ── */}
          {result && (
            <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm space-y-3">
              <div className="flex items-center justify-between">
                <h3 className="text-sm font-bold text-slate-900 flex items-center gap-2">
                  <Activity className="h-4 w-4 text-cyan-600" />
                  Clinical Decision Support Screening
                </h3>
                <span className="rounded-md bg-slate-100 px-2 py-0.5 text-xs font-mono font-semibold text-slate-700">
                  Status: {result.status}
                </span>
              </div>

              <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 text-xs">
                <div className="rounded-xl bg-slate-50 p-3 space-y-1">
                  <span className="text-[11px] text-slate-400 font-semibold uppercase">Classification</span>
                  <p className="font-bold text-slate-800">{result.classification}</p>
                </div>
                <div className="rounded-xl bg-slate-50 p-3 space-y-1">
                  <span className="text-[11px] text-slate-400 font-semibold uppercase">Engine Availability</span>
                  <p className="font-bold text-slate-800">{result.modelStatus}</p>
                </div>
              </div>

              {(result.clinicianNotes || vaultAiResult?.summary) && (
                <div className="rounded-xl bg-slate-50 p-3 text-xs text-slate-700 space-y-1">
                  {result.clinicianNotes && (
                    <div>
                      <span className="font-semibold text-slate-900">Clinician Impressions: </span>
                      {result.clinicianNotes}
                    </div>
                  )}
                  {vaultAiResult?.summary && (
                    <div>
                      <span className="font-semibold text-slate-900">Decrypted Screening Summary: </span>
                      {vaultAiResult.summary}
                    </div>
                  )}
                </div>
              )}

              {/* Mandatory AI Safety Disclaimer */}
              <p className="text-[11px] text-slate-500 italic pt-2 border-t border-slate-100">
                {result.clinicalDisclaimer}
              </p>
            </div>
          )}
        </div>
      )}

      {/* ── Clinical Safety Notice ── */}
      <div className="rounded-2xl border border-slate-200 bg-slate-50/70 p-5">
        <div className="flex items-start gap-3">
          <ShieldCheck className="h-5 w-5 text-slate-700 mt-0.5 shrink-0" />
          <div className="space-y-1 text-xs text-slate-600">
            <h4 className="font-semibold text-slate-900">
              Diagnostic Interpretation & Medical Decision Boundary
            </h4>
            <p>
              Decision support only. Final interpretation remains the responsibility of the qualified clinician/radiologist. Never rely on automated screening output for primary patient care or surgical planning without verified practitioner sign-off.
            </p>
          </div>
        </div>
      </div>
    </div>
  );
}
