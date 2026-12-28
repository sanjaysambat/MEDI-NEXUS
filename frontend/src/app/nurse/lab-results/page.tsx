"use client";

import { useEffect, useState, useMemo, useCallback } from "react";
import {
  FlaskConical,
  Search,
  Filter,
  CheckCircle2,
  Clock,
  AlertTriangle,
  RefreshCw,
  ShieldCheck,
  FileCheck,
  FileText,
  Activity,
  Layers,
  ShieldAlert,
} from "lucide-react";
import { nurseService } from "@/services/nurse.service";
import {
  isLabOrderCompleted,
  normalizeLabOrderStatus,
  type LabOrder,
} from "@/services/laboratory.service";

export default function NurseLabResultsPage() {
  const [labOrders, setLabOrders] = useState<LabOrder[]>([]);
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState("");
  const [selectedStatus, setSelectedStatus] = useState<string>("ALL");

  const loadLabOrders = useCallback(async () => {
    setLoading(true);
    try {
      const records = await nurseService.getLabOrders();
      setLabOrders(records);
    } catch {
      setLabOrders([]);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadLabOrders();
  }, [loadLabOrders]);

  const filteredOrders = useMemo(() => {
    return labOrders.filter((o) => {
      const matchStatus =
        selectedStatus === "ALL" || normalizeLabOrderStatus(o.status) === selectedStatus;
      const q = search.toLowerCase().trim();
      const matchSearch =
        !q ||
        o.id.toLowerCase().includes(q) ||
        (o.patient_id && o.patient_id.toLowerCase().includes(q)) ||
        (o.patientId && o.patientId.toLowerCase().includes(q)) ||
        (o.laboratory_name && o.laboratory_name.toLowerCase().includes(q)) ||
        (o.laboratoryName && o.laboratoryName.toLowerCase().includes(q)) ||
        (o.results &&
          o.results.some(
            (r) =>
              (r.testName && r.testName.toLowerCase().includes(q)) ||
              (r.test_name && r.test_name.toLowerCase().includes(q))
          ));
      return matchStatus && matchSearch;
    });
  }, [labOrders, selectedStatus, search]);

  return (
    <div className="space-y-6">
      {/* ── Page Header ── */}
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-900 sm:text-3xl">
            Diagnostic Requisitions & Laboratory Findings Queue
          </h1>
          <p className="mt-1 text-sm text-slate-600">
            Review specimen processing stages, ordered pathology panels, and verified clinical diagnostic findings.
          </p>
        </div>

        <button
          onClick={loadLabOrders}
          className="inline-flex items-center gap-2 rounded-xl border border-slate-200 bg-white px-4 py-2 text-sm font-semibold text-slate-700 shadow-sm hover:bg-slate-50 transition-colors"
        >
          <RefreshCw className="h-4 w-4" />
          Refresh Orders
        </button>
      </div>

      {/* ── Pathology & Verification Authority Boundary Notice ── */}
      <div className="rounded-2xl border border-amber-200 bg-amber-50/70 p-4">
        <div className="flex items-start gap-3">
          <ShieldCheck className="h-5 w-5 text-amber-700 mt-0.5 shrink-0" />
          <div className="space-y-1">
            <h3 className="text-xs font-bold uppercase tracking-wider text-amber-900">
              Laboratory Report Verification Authority Policy
            </h3>
            <p className="text-xs text-amber-800 leading-relaxed">
              Diagnostic test result entry and EHR report publication are restricted exclusively to authorized Laboratory Administrators (LAB_ADMIN) and licensed pathologists. The clinical staff portal provides real-time specimen tracking and verified finding observation without publishing permissions.
            </p>
          </div>
        </div>
      </div>

      {/* ── Filters & Search ── */}
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div className="relative flex-1 max-w-md">
          <Search className="absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
          <input
            aria-label="Search lab orders by test name, code, or order ID"
            type="text"
            placeholder="Search by test name, standard code or order ID..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            className="w-full rounded-xl border border-slate-200 bg-white pl-10 pr-4 py-2 text-sm text-slate-900 placeholder:text-slate-400 focus:border-amber-500 focus:outline-none focus:ring-1 focus:ring-amber-500"
          />
        </div>

        <div className="flex items-center gap-2 overflow-x-auto pb-1 sm:pb-0">
          {["ALL", "ORDERED", "COLLECTED", "IN_PROGRESS", "COMPLETED", "VERIFIED"].map((st) => (
            <button
              key={st}
              onClick={() => setSelectedStatus(st)}
              className={`rounded-xl px-3 py-1.5 text-xs font-semibold transition-colors ${
                selectedStatus === st
                  ? "bg-amber-900 text-white shadow-sm"
                  : "bg-white border border-slate-200 text-slate-600 hover:bg-slate-50"
              }`}
            >
              {st}
            </button>
          ))}
        </div>
      </div>

      {/* ── Diagnostic Requisitions List ── */}
      <div className="space-y-4">
        {loading ? (
          <div className="rounded-2xl border border-slate-200 bg-white py-12 text-center text-sm text-slate-500">
            Loading diagnostic laboratory requisitions...
          </div>
        ) : filteredOrders.length === 0 ? (
          <div className="rounded-2xl border border-slate-200 bg-white p-12 text-center shadow-sm">
            <FlaskConical className="mx-auto h-10 w-10 text-slate-400" />
            <h3 className="mt-3 text-sm font-semibold text-slate-900">No assigned clinical data available.</h3>
            <p className="mt-1 text-xs text-slate-500">
              There are no diagnostic orders matching the selected status filter.
            </p>
          </div>
        ) : (
          filteredOrders.map((order) => (
            <div
              key={order.id}
              className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm space-y-4 hover:border-amber-200 transition-colors"
            >
              {/* Order Header */}
              <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between border-b border-slate-100 pb-3">
                <div className="flex items-center gap-2">
                  <div className="rounded-lg bg-amber-100 p-1.5 text-amber-700">
                    <FlaskConical className="h-4 w-4" />
                  </div>
                  <div>
                    <span className="text-xs font-bold text-slate-900">Lab Order #{order.id.slice(0, 8)}</span>
                    <span className="text-xs text-slate-400 ml-2 font-mono">
                      Patient: {order.patient_id?.slice(0, 10)}...
                    </span>
                  </div>
                </div>

                <div className="flex items-center gap-3">
                  <span
                    className={`inline-flex items-center rounded-full px-2.5 py-0.5 text-xs font-bold ${
                      isLabOrderCompleted(order.status)
                        ? "bg-emerald-50 text-emerald-700 border border-emerald-200"
                        : normalizeLabOrderStatus(order.status) === "IN_PROGRESS"
                        ? "bg-amber-50 text-amber-700 border border-amber-200"
                        : "bg-blue-50 text-blue-700 border border-blue-200"
                    }`}
                  >
                    {normalizeLabOrderStatus(order.status)}
                  </span>
                  <span className="text-xs text-slate-400 flex items-center gap-1">
                    <Clock className="h-3.5 w-3.5" />
                    {order.created_at ? order.created_at.split("T")[0] : "Order Logged"}
                  </span>
                </div>
              </div>

              {/* Tests Battery */}
              <div className="space-y-2">
                <h4 className="text-xs font-bold uppercase tracking-wider text-slate-400">
                  Ordered Diagnostic Panels
                </h4>
                <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2 lg:grid-cols-3">
                  {order.results && order.results.length > 0 ? (
                    order.results.map((res) => (
                      <div
                        key={res.id}
                        className="rounded-xl border border-slate-100 bg-slate-50/80 p-3 space-y-1"
                      >
                        <div className="font-bold text-sm text-slate-900">
                          {res.test_name || res.testName || "Diagnostic Test"}
                        </div>
                        <div className="text-[11px] font-mono text-slate-500">
                          Status: {res.status || "PENDING"}
                        </div>
                      </div>
                    ))
                  ) : (
                    <div className="text-xs text-slate-400 py-2">
                      Specimen requisition pending laboratory processing.
                    </div>
                  )}
                </div>
              </div>

              {/* Results Section (If available) */}
              {order.results && order.results.length > 0 && (
                <div className="space-y-2 pt-2 border-t border-slate-100">
                  <h4 className="text-xs font-bold uppercase tracking-wider text-slate-700 flex items-center gap-1.5">
                    <Activity className="h-3.5 w-3.5 text-emerald-600" />
                    Pathology Findings & Quantitative Values
                  </h4>
                  <div className="overflow-x-auto rounded-xl border border-slate-100">
                    <table className="w-full text-left text-xs">
                      <thead className="bg-slate-50 text-slate-500 uppercase tracking-wider">
                        <tr>
                          <th className="px-3.5 py-2 font-semibold">Test Parameter</th>
                          <th className="px-3.5 py-2 font-semibold">Result Value</th>
                          <th className="px-3.5 py-2 font-semibold">Reference Range</th>
                          <th className="px-3.5 py-2 font-semibold">Status</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-slate-100">
                        {order.results.map((res: any) => (
                          <tr key={res.id}>
                            <td className="px-3.5 py-2 font-semibold text-slate-900">{res.test_name || res.testName || "Finding"}</td>
                            <td className="px-3.5 py-2 font-mono font-bold text-slate-900">{res.result_value || res.resultValue} {res.unit || ""}</td>
                            <td className="px-3.5 py-2 text-slate-500">{res.reference_range || res.referenceRange || "Normal"}</td>
                            <td className="px-3.5 py-2">
                              <span className="rounded bg-emerald-50 px-1.5 py-0.5 text-[10px] font-bold text-emerald-700">
                                {res.status || "FINAL"}
                              </span>
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </div>
              )}

              {/* Specimen and Facility Footer */}
              <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between pt-2 border-t border-slate-100 text-xs text-slate-500">
                <div>
                  Diagnostic Facility: <span className="font-semibold text-slate-800">Licensed Pathology Facility</span>
                </div>
                {order.order_notes && (
                  <div className="text-slate-500 italic mt-1 sm:mt-0">
                    Clinician Notes: &quot;{order.order_notes}&quot;
                  </div>
                )}
              </div>
            </div>
          ))
        )}
      </div>

      {/* ── Diagnostic Authority & Verification Boundary Policy ── */}
      <div className="rounded-2xl border border-slate-200 bg-slate-50/70 p-5">
        <div className="flex items-start gap-3">
          <ShieldAlert className="h-5 w-5 text-slate-700 mt-0.5 shrink-0" />
          <div className="space-y-1 text-xs text-slate-600">
            <h4 className="font-semibold text-slate-900">
              Diagnostic Authority & Verification Boundary Policy
            </h4>
            <p>
              Laboratory diagnostic findings and specimen verification are performed exclusively by certified laboratory technician and licensed pathologist personnel. Nurses track requisition statuses, facilitate biological specimen collection, and review finalized findings for clinical monitoring.
            </p>
          </div>
        </div>
      </div>
    </div>
  );
}
