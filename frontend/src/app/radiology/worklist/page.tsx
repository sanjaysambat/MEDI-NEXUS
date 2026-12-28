"use client";

import { useEffect, useState, useMemo, useCallback } from "react";
import Link from "next/link";
import {
  Layers,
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
} from "lucide-react";
import { radiologyService, type ImagingStudy } from "@/services/radiology.service";

export default function RadiologyWorklistPage() {
  const [studies, setStudies] = useState<ImagingStudy[]>([]);
  const [loading, setLoading] = useState(true);
  const [selectedModality, setSelectedModality] = useState<string>("ALL");
  const [selectedStatus, setSelectedStatus] = useState<string>("ALL");
  const [search, setSearch] = useState("");

  const loadWorklist = useCallback(async () => {
    setLoading(true);
    try {
      const records = await radiologyService.listStudies({ limit: 100 });
      setStudies(records);
    } catch {
      setStudies([]);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadWorklist();
  }, [loadWorklist]);

  const filteredWorklist = useMemo(() => {
    return studies.filter((s) => {
      const matchMod =
        selectedModality === "ALL" || s.modality.toUpperCase() === selectedModality;
      const matchStatus =
        selectedStatus === "ALL" || s.status.toUpperCase() === selectedStatus;
      const q = search.toLowerCase().trim();
      const matchSearch =
        !q ||
        s.id.toLowerCase().includes(q) ||
        s.fileName.toLowerCase().includes(q) ||
        (s.bodySite && s.bodySite.toLowerCase().includes(q)) ||
        (s.patientId && s.patientId.toLowerCase().includes(q));
      return matchMod && matchStatus && matchSearch;
    });
  }, [studies, selectedModality, selectedStatus, search]);

  return (
    <div className="space-y-6">
      {/* ── Page Header ── */}
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-900 sm:text-3xl">
            Modality Worklist & Protocoling
          </h1>
          <p className="mt-1 text-sm text-slate-600">
            Multi-modality scanner queue, protocol verification, and acquisition tracking.
          </p>
        </div>

        <button
          onClick={loadWorklist}
          className="inline-flex items-center gap-2 rounded-xl border border-slate-200 bg-white px-4 py-2 text-sm font-semibold text-slate-700 shadow-sm hover:bg-slate-50 transition-colors"
        >
          <RefreshCw className="h-4 w-4" />
          Refresh Worklist
        </button>
      </div>

      {/* ── Modality Selector Tabs ── */}
      <div className="flex items-center gap-2 overflow-x-auto pb-1 sm:pb-0">
        {[
          { key: "ALL", label: "All Modalities" },
          { key: "X_RAY", label: "X-Ray" },
          { key: "CT", label: "Computed Tomography (CT)" },
          { key: "MRI", label: "Magnetic Resonance (MRI)" },
          { key: "ULTRASOUND", label: "Ultrasound" },
          { key: "MAMMOGRAPHY", label: "Mammography" },
        ].map((tab) => (
          <button
            key={tab.key}
            onClick={() => setSelectedModality(tab.key)}
            className={`whitespace-nowrap rounded-xl px-4 py-2 text-xs font-semibold transition-all ${
              selectedModality === tab.key
                ? "bg-slate-900 text-white shadow-sm"
                : "border border-slate-200 bg-white text-slate-600 hover:bg-slate-50"
            }`}
          >
            {tab.label}
          </button>
        ))}
      </div>

      {/* ── Secondary Controls ── */}
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div className="flex items-center gap-2">
          {["ALL", "NOT_ANALYZED", "PENDING_REVIEW", "CLINICIAN_REVIEWED"].map((st) => (
            <button
              key={st}
              onClick={() => setSelectedStatus(st)}
              className={`rounded-lg px-3 py-1.5 text-xs font-medium transition-colors ${
                selectedStatus === st
                  ? "bg-cyan-600 text-white"
                  : "bg-white text-slate-600 border border-slate-200 hover:bg-slate-50"
              }`}
            >
              {st.replace("_", " ")}
            </button>
          ))}
        </div>

        <div className="relative w-full sm:w-72">
          <Search className="absolute left-3 top-1/2 -translate-y-1/2 h-4 w-4 text-slate-400" />
          <input
            aria-label="Search modality worklist studies"
            type="text"
            placeholder="Search worklist studies..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            className="w-full rounded-xl border border-slate-200 bg-white pl-9 pr-3 py-2 text-xs text-slate-900 placeholder-slate-400 focus:border-cyan-500 focus:outline-none"
          />
        </div>
      </div>

      {/* ── Worklist Cards Grid ── */}
      {loading ? (
        <div className="rounded-2xl border border-slate-200 bg-white p-12 text-center">
          <div className="inline-block h-6 w-6 animate-spin rounded-full border-2 border-cyan-600 border-t-transparent" />
          <p className="mt-2 text-xs text-slate-500">Loading modality worklist...</p>
        </div>
      ) : filteredWorklist.length === 0 ? (
        <div className="rounded-2xl border border-dashed border-slate-200 bg-white p-12 text-center">
          <Inbox className="mx-auto h-8 w-8 text-slate-400" />
          <h3 className="mt-2 text-sm font-semibold text-slate-900">
            No imaging studies available.
          </h3>
          <p className="mt-1 text-xs text-slate-500">
            No active studies found for {selectedModality.replace("_", " ")} modality queue.
          </p>
        </div>
      ) : (
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {filteredWorklist.map((study) => (
            <div
              key={study.id}
              className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm hover:border-cyan-500 hover:shadow-md transition-all flex flex-col justify-between"
            >
              <div className="space-y-2.5">
                <div className="flex items-start justify-between">
                  <span className="rounded-md bg-cyan-50 px-2 py-0.5 text-xs font-bold text-cyan-800">
                    {study.modality}
                  </span>
                  <span
                    className={`rounded-md px-2 py-0.5 text-[10px] font-bold uppercase ${
                      study.status === "CLINICIAN_REVIEWED"
                        ? "bg-emerald-100 text-emerald-800"
                        : study.status === "PENDING_REVIEW"
                        ? "bg-purple-100 text-purple-800"
                        : "bg-amber-100 text-amber-800"
                    }`}
                  >
                    {study.status}
                  </span>
                </div>

                <div>
                  <h3 className="text-sm font-bold text-slate-900">{study.fileName}</h3>
                  <p className="text-xs text-slate-600 mt-0.5">
                    Target: <span className="font-medium">{study.bodySite || "Standard Diagnostic View"}</span>
                  </p>
                </div>

                <div className="space-y-1 text-[11px] text-slate-500 pt-2 border-t border-slate-100">
                  <div className="flex items-center justify-between">
                    <span>Study ID:</span>
                    <span className="font-mono">{study.id.slice(0, 8)}...</span>
                  </div>
                  <div className="flex items-center justify-between">
                    <span>File Format:</span>
                    <span className="font-medium text-slate-700">{study.mimeType || "application/dicom"}</span>
                  </div>
                  <div className="flex items-center justify-between">
                    <span>Payload Size:</span>
                    <span>{study.fileSize ? `${(study.fileSize / 1024).toFixed(1)} KB` : "Stored in Vault"}</span>
                  </div>
                  <div className="flex items-center justify-between">
                    <span>Acquisition:</span>
                    <span>{study.createdAt ? study.createdAt.split("T")[0] : "Recorded"}</span>
                  </div>
                </div>
              </div>

              <div className="mt-4 pt-3 border-t border-slate-100 flex items-center justify-between">
                <Link
                  href={`/radiology/viewer?studyId=${study.id}`}
                  className="inline-flex items-center gap-1.5 rounded-xl bg-slate-900 px-3 py-1.5 text-xs font-semibold text-white hover:bg-slate-800 transition-colors"
                >
                  <Eye className="h-3.5 w-3.5" />
                  Open Viewer
                </Link>

                <Link
                  href={`/radiology/reports`}
                  className="text-xs font-medium text-slate-600 hover:text-slate-900"
                >
                  Report →
                </Link>
              </div>
            </div>
          ))}
        </div>
      )}

      {/* ── ALARA Radiation Safety Notice ── */}
      <div className="rounded-2xl border border-slate-200 bg-slate-50/70 p-5">
        <div className="flex items-start gap-3">
          <ShieldCheck className="h-5 w-5 text-slate-700 mt-0.5 shrink-0" />
          <div className="space-y-1 text-xs text-slate-600">
            <h4 className="font-semibold text-slate-900">
              Modality Protocoling & ALARA Radiation Safety Policy
            </h4>
            <p>
              All imaging acquisitions must adhere to the As Low As Reasonably Achievable (ALARA) radiation protection principle. Radiation parameters must be optimized for patient clinical indication and diagnostic efficacy.
            </p>
          </div>
        </div>
      </div>
    </div>
  );
}
