"use client";

import { useEffect, useState, useMemo, useCallback } from "react";
import Link from "next/link";
import {
  Scan,
  Search,
  Filter,
  Clock,
  CheckCircle2,
  AlertTriangle,
  RefreshCw,
  Film,
  Eye,
  ShieldCheck,
  Inbox,
  FileText,
  Activity,
  HardDrive,
  Download,
  Info,
  Upload,
} from "lucide-react";
import { radiologyService, type ImagingStudy } from "@/services/radiology.service";

export default function RadiologyStudiesPage() {
  const [studies, setStudies] = useState<ImagingStudy[]>([]);
  const [loading, setLoading] = useState(true);
  const [selectedStudy, setSelectedStudy] = useState<ImagingStudy | null>(null);
  const [search, setSearch] = useState("");
  const [analyzingId, setAnalyzingId] = useState<string | null>(null);
  const [qualityCheckingId, setQualityCheckingId] = useState<string | null>(null);
  const [showUpload, setShowUpload] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [uploadModality, setUploadModality] = useState("X_RAY");
  const [uploadBodySite, setUploadBodySite] = useState("");
  const [uploadPatientId, setUploadPatientId] = useState("");
  const [uploadFile, setUploadFile] = useState<File | null>(null);
  const [actionNotice, setActionNotice] = useState<string | null>(null);

  const loadStudies = useCallback(async () => {
    setLoading(true);
    try {
      const records = await radiologyService.listStudies({ limit: 100 });
      setStudies(records);
      setSelectedStudy((prev) =>
        prev ? records.find((r) => r.id === prev.id) ?? prev : null,
      );
    } catch {
      setStudies([]);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadStudies();
  }, [loadStudies]);

  const handleUploadStudy = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!uploadFile) {
      setActionNotice("Select a PNG, JPEG, TIFF, DICOM (.dcm), or PDF scan file first.");
      return;
    }
    setUploading(true);
    setActionNotice(null);
    try {
      const created = await radiologyService.createStudy({
        file: uploadFile,
        modality: uploadModality,
        bodySite: uploadBodySite || undefined,
        patientId: uploadPatientId || undefined,
      });
      setActionNotice(`Study ${created.id.slice(0, 8)} registered and encrypted cleanly.`);
      setUploadFile(null);
      setUploadBodySite("");
      setUploadPatientId("");
      setShowUpload(false);
      await loadStudies();
      setSelectedStudy(created);
    } catch (err) {
      setActionNotice(
        err instanceof Error && err.message
          ? `Study upload failed: ${err.message}`
          : "Unable to register imaging study.",
      );
    } finally {
      setUploading(false);
    }
  };

  const handleRunQualityCheck = async (studyId: string) => {
    setQualityCheckingId(studyId);
    setActionNotice(null);
    try {
      const qs = await radiologyService.runQualityCheck(studyId);
      setActionNotice(
        `Quality screen finished: ${qs.classification} (${qs.quality_passed ? "PASSED" : "REVIEW REQUIRED"}).`,
      );
      await loadStudies();
    } catch (err) {
      setActionNotice(
        err instanceof Error && err.message
          ? `Quality screening failed: ${err.message}`
          : "Unable to run image quality screening.",
      );
    } finally {
      setQualityCheckingId(null);
    }
  };

  const handleDownloadStudy = async (study: ImagingStudy) => {
    try {
      const blob = await radiologyService.downloadDocument(study.documentId);
      const url = window.URL.createObjectURL(blob);
      const a = window.document.createElement("a");
      a.href = url;
      a.download = study.fileName;
      a.click();
      window.URL.revokeObjectURL(url);
    } catch (err) {
      setActionNotice(
        err instanceof Error && err.message ? err.message : "Failed to download decrypted study.",
      );
    }
  };

  const handleTriggerAnalysis = async (studyId: string) => {
    setAnalyzingId(studyId);
    setActionNotice(null);
    try {
      await radiologyService.requestAnalysis(studyId);
      setActionNotice(`Decision support analysis queued for study ${studyId.slice(0, 8)}.`);
      await loadStudies();
    } catch (err) {
      setActionNotice(
        err instanceof Error && err.message
          ? `Unable to queue analysis: ${err.message}`
          : "Unable to queue decision support analysis for this study."
      );
    } finally {
      setAnalyzingId(null);
    }
  };

  const filteredStudies = useMemo(() => {
    return studies.filter((s) => {
      const q = search.toLowerCase().trim();
      return (
        !q ||
        s.id.toLowerCase().includes(q) ||
        s.fileName.toLowerCase().includes(q) ||
        (s.bodySite && s.bodySite.toLowerCase().includes(q)) ||
        s.modality.toLowerCase().includes(q)
      );
    });
  }, [studies, search]);

  return (
    <div className="space-y-6">
      {/* ── Page Header ── */}
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-900 sm:text-3xl">
            Imaging Studies & Archive
          </h1>
          <p className="mt-1 text-sm text-slate-600">
            Encrypted diagnostic image study repository, series metadata, and audit provenance.
          </p>
        </div>

        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={() => setShowUpload((v) => !v)}
            className="inline-flex items-center gap-2 rounded-xl bg-slate-900 px-4 py-2 text-sm font-semibold text-white shadow-sm hover:bg-slate-800 transition-colors"
          >
            <Upload className="h-4 w-4" />
            {showUpload ? "Close Upload Form" : "Register & Upload Study"}
          </button>
          <button
            onClick={loadStudies}
            className="inline-flex items-center gap-2 rounded-xl border border-slate-200 bg-white px-4 py-2 text-sm font-semibold text-slate-700 shadow-sm hover:bg-slate-50 transition-colors"
          >
            <RefreshCw className="h-4 w-4" />
            Refresh Archive
          </button>
        </div>
      </div>

      {showUpload && (
        <form
          onSubmit={handleUploadStudy}
          className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-5 items-end text-xs"
        >
          <div>
            <label className="block font-semibold text-slate-700 mb-1">Modality</label>
            <select
              value={uploadModality}
              onChange={(e) => setUploadModality(e.target.value)}
              className="w-full rounded-xl border border-slate-200 bg-white px-3 py-2 text-slate-900"
            >
              <option value="X_RAY">X-Ray</option>
              <option value="CT">CT</option>
              <option value="MRI">MRI</option>
              <option value="ULTRASOUND">Ultrasound</option>
              <option value="MAMMOGRAPHY">Mammography</option>
            </select>
          </div>
          <div>
            <label className="block font-semibold text-slate-700 mb-1">Body Site</label>
            <input
              type="text"
              value={uploadBodySite}
              onChange={(e) => setUploadBodySite(e.target.value)}
              placeholder="e.g. CHEST PA"
              className="w-full rounded-xl border border-slate-200 bg-white px-3 py-2 text-slate-900"
            />
          </div>
          <div>
            <label className="block font-semibold text-slate-700 mb-1">Patient ID (optional)</label>
            <input
              type="text"
              value={uploadPatientId}
              onChange={(e) => setUploadPatientId(e.target.value)}
              placeholder="Patient Profile UUID"
              className="w-full rounded-xl border border-slate-200 bg-white px-3 py-2 text-slate-900 font-mono"
            />
          </div>
          <div>
            <label className="block font-semibold text-slate-700 mb-1">Scan File (PNG/JPEG/TIFF/DCM/PDF)</label>
            <input
              type="file"
              accept=".png,.jpg,.jpeg,.tif,.tiff,.dcm,.pdf"
              onChange={(e) => setUploadFile(e.target.files?.[0] ?? null)}
              className="w-full rounded-xl border border-slate-200 bg-white px-2 py-1.5 text-slate-700"
            />
          </div>
          <button
            type="submit"
            disabled={uploading || !uploadFile}
            className="rounded-xl bg-cyan-600 px-4 py-2 font-semibold text-white hover:bg-cyan-700 disabled:opacity-50"
          >
            {uploading ? "Encrypting & Saving..." : "Upload Encrypted Study"}
          </button>
        </form>
      )}

      {actionNotice && (
        <div className="rounded-xl border border-cyan-200 bg-cyan-50 p-3.5 text-xs text-cyan-800">
          {actionNotice}
        </div>
      )}

      {/* ── Search Bar ── */}
      <div className="relative w-full max-w-md">
        <Search className="absolute left-3 top-1/2 -translate-y-1/2 h-4 w-4 text-slate-400" />
        <input
          aria-label="Filter imaging studies by ID, modality, or anatomical region"
          type="text"
          placeholder="Filter studies by ID, modality, anatomical region..."
          value={search}
          onChange={(e) => setSearch(e.target.value)}
          className="w-full rounded-xl border border-slate-200 bg-white pl-9 pr-3 py-2 text-xs text-slate-900 placeholder-slate-400 focus:border-cyan-500 focus:outline-none"
        />
      </div>

      {/* ── Studies Master-Detail View ── */}
      {loading ? (
        <div className="rounded-2xl border border-slate-200 bg-white p-12 text-center">
          <div className="inline-block h-6 w-6 animate-spin rounded-full border-2 border-cyan-600 border-t-transparent" />
          <p className="mt-2 text-xs text-slate-500">Retrieving imaging studies archive...</p>
        </div>
      ) : filteredStudies.length === 0 ? (
        <div className="rounded-2xl border border-dashed border-slate-200 bg-white p-12 text-center">
          <Inbox className="mx-auto h-8 w-8 text-slate-400" />
          <h3 className="mt-2 text-sm font-semibold text-slate-900">
            No imaging studies available.
          </h3>
          <p className="mt-1 text-xs text-slate-500">
            No diagnostic imaging studies are currently registered in the encrypted vault.
          </p>
        </div>
      ) : (
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
          {/* Studies List (2 columns on large screens) */}
          <div className="space-y-3 lg:col-span-2">
            {filteredStudies.map((s) => (
              <div
                key={s.id}
                onClick={() => setSelectedStudy(s)}
                className={`cursor-pointer rounded-2xl border p-4 transition-all ${
                  selectedStudy?.id === s.id
                    ? "border-cyan-500 bg-cyan-50/30 shadow-sm"
                    : "border-slate-200 bg-white hover:border-slate-300"
                }`}
              >
                <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
                  <div className="space-y-1">
                    <div className="flex items-center gap-2">
                      <span className="rounded-md bg-slate-900 px-2 py-0.5 text-xs font-bold text-white">
                        {s.modality}
                      </span>
                      <span className="font-semibold text-sm text-slate-900">{s.fileName}</span>
                    </div>
                    <p className="text-xs text-slate-600">
                      Anatomical Target: <span className="font-medium">{s.bodySite || "Standard Region"}</span>
                    </p>
                    <div className="flex items-center gap-3 text-[11px] text-slate-400">
                      <span>ID: {s.id.slice(0, 8)}...</span>
                      <span>•</span>
                      <span>{s.mimeType || "application/dicom"}</span>
                      <span>•</span>
                      <span>{s.createdAt ? s.createdAt.split("T")[0] : "Logged"}</span>
                    </div>
                  </div>

                  <div className="flex items-center gap-2 self-end sm:self-center">
                    <span
                      className={`rounded-md px-2 py-0.5 text-[10px] font-bold uppercase ${
                        s.status === "CLINICIAN_REVIEWED"
                          ? "bg-emerald-100 text-emerald-800"
                          : s.status === "PENDING_REVIEW"
                          ? "bg-purple-100 text-purple-800"
                          : "bg-amber-100 text-amber-800"
                      }`}
                    >
                      {s.status}
                    </span>

                    <Link
                      href={`/radiology/viewer?studyId=${s.id}`}
                      className="inline-flex items-center gap-1 rounded-xl border border-slate-200 bg-white px-2.5 py-1 text-xs font-semibold text-slate-700 hover:bg-slate-50"
                    >
                      <Eye className="h-3.5 w-3.5 text-cyan-600" />
                      View
                    </Link>
                  </div>
                </div>
              </div>
            ))}
          </div>

          {/* Study Metadata Inspector Drawer */}
          <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm space-y-4">
            <h3 className="text-sm font-bold text-slate-900 flex items-center gap-2">
              <Scan className="h-4 w-4 text-cyan-600" />
              Study Metadata Inspector
            </h3>

            {selectedStudy ? (
              <div className="space-y-3 text-xs">
                <div className="rounded-xl bg-slate-50 p-3 space-y-2 border border-slate-100">
                  <div>
                    <span className="text-[11px] font-semibold text-slate-400 uppercase">Accession / Study UID</span>
                    <p className="font-mono text-slate-800 break-all">{selectedStudy.id}</p>
                  </div>
                  <div>
                    <span className="text-[11px] font-semibold text-slate-400 uppercase">Encrypted Document Ref</span>
                    <p className="font-mono text-slate-800 break-all">{selectedStudy.documentId}</p>
                  </div>
                  <div>
                    <span className="text-[11px] font-semibold text-slate-400 uppercase">Scanner Modality</span>
                    <p className="font-bold text-slate-900">{selectedStudy.modality}</p>
                  </div>
                  <div>
                    <span className="text-[11px] font-semibold text-slate-400 uppercase">Anatomical Site</span>
                    <p className="text-slate-800">{selectedStudy.bodySite || "Standard Diagnostic Projection"}</p>
                  </div>
                  <div>
                    <span className="text-[11px] font-semibold text-slate-400 uppercase">File Format & Encoding</span>
                    <p className="text-slate-800">{selectedStudy.mimeType || "application/dicom"}</p>
                  </div>
                  <div>
                    <span className="text-[11px] font-semibold text-slate-400 uppercase">Current Workflow State</span>
                    <p className="font-bold text-cyan-700">{selectedStudy.status}</p>
                  </div>
                </div>

                <div className="space-y-2 pt-2">
                  <button
                    onClick={() => handleRunQualityCheck(selectedStudy.id)}
                    disabled={qualityCheckingId === selectedStudy.id}
                    className="w-full inline-flex items-center justify-center gap-2 rounded-xl border border-cyan-200 bg-cyan-50 px-4 py-2 text-xs font-semibold text-cyan-800 hover:bg-cyan-100 disabled:opacity-50 transition-colors"
                  >
                    <ShieldCheck className="h-3.5 w-3.5" />
                    {qualityCheckingId === selectedStudy.id ? "Validating Quality..." : "Run Quality Validation"}
                  </button>

                  <button
                    onClick={() => handleTriggerAnalysis(selectedStudy.id)}
                    disabled={analyzingId === selectedStudy.id}
                    className="w-full inline-flex items-center justify-center gap-2 rounded-xl bg-cyan-600 px-4 py-2 text-xs font-semibold text-white shadow-sm hover:bg-cyan-700 disabled:opacity-50 transition-colors"
                  >
                    <Activity className="h-3.5 w-3.5" />
                    {analyzingId === selectedStudy.id ? "Queuing Evaluation..." : "Request AI Decision Support"}
                  </button>

                  <div className="grid grid-cols-2 gap-2">
                    <Link
                      href={`/radiology/reports?studyId=${selectedStudy.id}`}
                      className="inline-flex items-center justify-center gap-1.5 rounded-xl border border-slate-200 bg-white px-3 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-50 transition-colors"
                    >
                      <FileText className="h-3.5 w-3.5" />
                      Open Report
                    </Link>
                    <button
                      type="button"
                      onClick={() => void handleDownloadStudy(selectedStudy)}
                      className="inline-flex items-center justify-center gap-1.5 rounded-xl border border-slate-200 bg-white px-3 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-50 transition-colors"
                    >
                      <Download className="h-3.5 w-3.5" />
                      Download
                    </button>
                  </div>

                  <Link
                    href={`/radiology/viewer?studyId=${selectedStudy.id}`}
                    className="w-full inline-flex items-center justify-center gap-2 rounded-xl bg-slate-900 px-4 py-2 text-xs font-semibold text-white shadow-sm hover:bg-slate-800 transition-colors"
                  >
                    <Eye className="h-3.5 w-3.5" />
                    Launch DICOM Viewer Shell
                  </Link>
                </div>
              </div>
            ) : (
              <div className="py-8 text-center text-slate-400">
                <Info className="mx-auto h-6 w-6 text-slate-300 mb-2" />
                <p className="text-xs">Select any imaging study from the list to inspect DICOM metadata and clinical provenance.</p>
              </div>
            )}
          </div>
        </div>
      )}

      {/* ── Storage Vault Notice ── */}
      <div className="rounded-2xl border border-slate-200 bg-slate-50/70 p-5">
        <div className="flex items-start gap-3">
          <HardDrive className="h-5 w-5 text-slate-700 mt-0.5 shrink-0" />
          <div className="space-y-1 text-xs text-slate-600">
            <h4 className="font-semibold text-slate-900">
              Encrypted Diagnostic Vault & Cryptographic Integrity Policy
            </h4>
            <p>
              All medical imaging studies are stored with AES-256 encrypted payloads in the MediNexus diagnostic vault with SHA-256 integrity checksums. Raw files are decrypted ephemerally in authorized clinical sessions with strict role-based access control.
            </p>
          </div>
        </div>
      </div>
    </div>
  );
}
