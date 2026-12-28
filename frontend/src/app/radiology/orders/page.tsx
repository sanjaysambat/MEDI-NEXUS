"use client";

import { useEffect, useState, useMemo, useCallback } from "react";
import Link from "next/link";
import {
  FileText,
  Search,
  Filter,
  Clock,
  CheckCircle2,
  AlertTriangle,
  RefreshCw,
  ChevronRight,
  Inbox,
  ShieldAlert,
  User,
  Calendar,
  Layers,
  Eye,
} from "lucide-react";
import { radiologyService, type ImagingStudy } from "@/services/radiology.service";

export default function RadiologyOrdersPage() {
  const [studies, setStudies] = useState<ImagingStudy[]>([]);
  const [loading, setLoading] = useState(true);
  const [selectedModality, setSelectedModality] = useState<string>("ALL");
  const [selectedStatus, setSelectedStatus] = useState<string>("ALL");
  const [search, setSearch] = useState("");

  const loadOrders = useCallback(async () => {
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
    loadOrders();
  }, [loadOrders]);

  const filteredOrders = useMemo(() => {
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
            Imaging Orders & Requisitions
          </h1>
          <p className="mt-1 text-sm text-slate-600">
            Intake stream for physician-ordered diagnostic radiological studies and protocoling.
          </p>
        </div>

        <div className="flex items-center gap-2">
          <Link
            href="/radiology/studies"
            className="inline-flex items-center gap-2 rounded-xl bg-slate-900 px-4 py-2 text-sm font-semibold text-white shadow-sm hover:bg-slate-800 transition-colors"
          >
            Register &amp; Upload Study
          </Link>
          <button
            onClick={loadOrders}
            className="inline-flex items-center gap-2 rounded-xl border border-slate-200 bg-white px-4 py-2 text-sm font-semibold text-slate-700 shadow-sm hover:bg-slate-50 transition-colors"
          >
            <RefreshCw className="h-4 w-4" />
            Refresh Orders
          </button>
        </div>
      </div>

      {/* ── Filter Controls ── */}
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div className="flex flex-wrap items-center gap-2">
          {/* Modality Filter */}
          <select
            aria-label="Filter imaging orders by modality"
            value={selectedModality}
            onChange={(e) => setSelectedModality(e.target.value)}
            className="rounded-xl border border-slate-200 bg-white px-3 py-2 text-xs font-medium text-slate-700 shadow-sm focus:border-cyan-500 focus:outline-none"
          >
            <option value="ALL">All Modalities</option>
            <option value="X_RAY">X-Ray</option>
            <option value="CT">Computed Tomography (CT)</option>
            <option value="MRI">Magnetic Resonance (MRI)</option>
            <option value="ULTRASOUND">Ultrasound</option>
            <option value="MAMMOGRAPHY">Mammography</option>
          </select>

          {/* Status Filter */}
          <select
            aria-label="Filter imaging orders by workflow status"
            value={selectedStatus}
            onChange={(e) => setSelectedStatus(e.target.value)}
            className="rounded-xl border border-slate-200 bg-white px-3 py-2 text-xs font-medium text-slate-700 shadow-sm focus:border-cyan-500 focus:outline-none"
          >
            <option value="ALL">All Statuses</option>
            <option value="NOT_ANALYZED">Not Analyzed</option>
            <option value="PENDING_REVIEW">Pending Review</option>
            <option value="CLINICIAN_REVIEWED">Clinician Reviewed</option>
            <option value="COMPLETED">Completed</option>
          </select>
        </div>

        {/* Search */}
        <div className="relative w-full sm:w-72">
          <Search className="absolute left-3 top-1/2 -translate-y-1/2 h-4 w-4 text-slate-400" />
          <input
            aria-label="Search imaging orders by ID, body site, or filename"
            type="text"
            placeholder="Search by ID, body site, file..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            className="w-full rounded-xl border border-slate-200 bg-white pl-9 pr-3 py-2 text-xs text-slate-900 placeholder-slate-400 focus:border-cyan-500 focus:outline-none"
          />
        </div>
      </div>

      {/* ── Orders Table / Feed ── */}
      <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
        {loading ? (
          <div className="py-12 text-center">
            <div className="inline-block h-6 w-6 animate-spin rounded-full border-2 border-cyan-600 border-t-transparent" />
            <p className="mt-2 text-xs text-slate-500">Querying active diagnostic orders...</p>
          </div>
        ) : filteredOrders.length === 0 ? (
          <div className="rounded-xl border border-dashed border-slate-200 p-12 text-center">
            <Inbox className="mx-auto h-8 w-8 text-slate-400" />
            <h3 className="mt-2 text-sm font-semibold text-slate-900">
              No imaging orders available.
            </h3>
            <p className="mt-1 text-xs text-slate-500">
              No physician diagnostic imaging requisitions match your active filter parameters.
            </p>
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="bg-slate-50 text-slate-500 uppercase tracking-wider">
                <tr>
                  <th className="px-3.5 py-2.5 font-semibold">Order / Requisition ID</th>
                  <th className="px-3.5 py-2.5 font-semibold">Modality</th>
                  <th className="px-3.5 py-2.5 font-semibold">Anatomical Target</th>
                  <th className="px-3.5 py-2.5 font-semibold">Patient Ref</th>
                  <th className="px-3.5 py-2.5 font-semibold">Order Date</th>
                  <th className="px-3.5 py-2.5 font-semibold">Status</th>
                  <th className="px-3.5 py-2.5 font-semibold text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {filteredOrders.map((ord) => (
                  <tr key={ord.id} className="hover:bg-slate-50/70 transition-colors">
                    <td className="px-3.5 py-3">
                      <div className="font-semibold text-slate-900">{ord.fileName}</div>
                      <div className="font-mono text-[11px] text-slate-400">Order #{ord.id.slice(0, 8)}</div>
                    </td>
                    <td className="px-3.5 py-3">
                      <span className="rounded-md bg-slate-100 px-2 py-0.5 text-[11px] font-bold text-slate-700">
                        {ord.modality}
                      </span>
                    </td>
                    <td className="px-3.5 py-3 text-slate-700 font-medium">
                      {ord.bodySite || "Standard Diagnostic View"}
                    </td>
                    <td className="px-3.5 py-3 font-mono text-slate-500">
                      {ord.patientId ? ord.patientId.slice(0, 8) : "Encrypted Vault"}
                    </td>
                    <td className="px-3.5 py-3 text-slate-500">
                      {ord.createdAt ? ord.createdAt.split("T")[0] : "Logged"}
                    </td>
                    <td className="px-3.5 py-3">
                      <span
                        className={`rounded-md px-2 py-0.5 text-[10px] font-bold uppercase ${
                          ord.status === "CLINICIAN_REVIEWED"
                            ? "bg-emerald-100 text-emerald-800"
                            : ord.status === "PENDING_REVIEW"
                            ? "bg-purple-100 text-purple-800"
                            : "bg-amber-100 text-amber-800"
                        }`}
                      >
                        {ord.status}
                      </span>
                    </td>
                    <td className="px-3.5 py-3 text-right">
                      <div className="inline-flex items-center gap-3">
                        <Link
                          href={`/radiology/reports?studyId=${ord.id}`}
                          className="inline-flex items-center gap-1 font-semibold text-slate-700 hover:text-slate-900"
                        >
                          <FileText className="h-3.5 w-3.5" />
                          Report
                        </Link>
                        <Link
                          href={`/radiology/viewer?studyId=${ord.id}`}
                          className="inline-flex items-center gap-1 font-semibold text-cyan-600 hover:text-cyan-800"
                        >
                          <Eye className="h-3.5 w-3.5" />
                          View Study
                        </Link>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* ── Clinical Requisition Policy Notice ── */}
      <div className="rounded-2xl border border-slate-200 bg-slate-50/70 p-5">
        <div className="flex items-start gap-3">
          <ShieldAlert className="h-5 w-5 text-slate-700 mt-0.5 shrink-0" />
          <div className="space-y-1 text-xs text-slate-600">
            <h4 className="font-semibold text-slate-900">
              Clinical Requisition & Diagnostic Scope Policy
            </h4>
            <p>
              Diagnostic imaging orders originate strictly from authorized licensed physicians. Radiology clinicians protocol, execute, and interpret acquisitions based on verified clinical indications. Never initiate ionizing radiation imaging without a verified physician requisition.
            </p>
          </div>
        </div>
      </div>
    </div>
  );
}
