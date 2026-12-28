"use client";

import { useState } from "react";
import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import {
  ClipboardList,
  Clock,
  FileCheck,
  FlaskConical,
  RefreshCw,
  Search,
  XCircle,
  ExternalLink,
  Activity,
  CheckCircle2,
  Download,
} from "lucide-react";
import { Button } from "@/components/ui/button";
import { StatusBadge, toneFor } from "@/components/ui/badge";
import { EmptyState, ErrorState } from "@/components/ui/states";
import { Skeleton } from "@/components/ui/skeleton";
import { laboratoryService, type LabOrder } from "@/services/laboratory.service";

export default function LaboratoryOrdersPage() {
  const [statusFilter, setStatusFilter] = useState<string>("all");
  const [searchFilter, setSearchFilter] = useState<string>("");
  const [selectedOrder, setSelectedOrder] = useState<LabOrder | null>(null);

  // Query diagnostic lab orders from API v2
  const ordersQuery = useQuery({
    queryKey: ["laboratory-orders-queue", statusFilter],
    queryFn: () =>
      laboratoryService.listOrders(
        statusFilter === "all" ? undefined : { status: statusFilter },
      ),
    staleTime: 10_000,
  });

  const rawOrders = ordersQuery.data ?? [];
  const filteredOrders = rawOrders.filter((ord) => {
    if (!searchFilter.trim()) return true;
    const q = searchFilter.toLowerCase();
    const labName = (ord.laboratoryName || ord.laboratory_name || "").toLowerCase();
    const pid = (ord.patientId || ord.patient_id || "").toLowerCase();
    const ordId = ord.id.toLowerCase();
    const testNames = ord.results?.map((r) => (r.testName || r.test_name || "").toLowerCase()).join(" ") || "";
    return labName.includes(q) || pid.includes(q) || ordId.includes(q) || testNames.includes(q);
  });

  return (
    <div className="space-y-6">
      {/* Header */}
      <header className="rounded-2xl border border-slate-200/90 bg-white p-6 shadow-xs">
        <div className="flex flex-col gap-3 md:flex-row md:items-center md:justify-between">
          <div>
            <div className="inline-flex items-center gap-1.5 rounded-full bg-sky-50 px-3 py-1 text-xs font-semibold text-sky-800 border border-sky-200/80">
              <ClipboardList className="h-3.5 w-3.5 text-sky-700" />
              Diagnostic Service Order Management
            </div>
            <h1 className="mt-2 text-2xl font-extrabold text-slate-900 tracking-tight">
              Diagnostic Laboratory Orders Queue
            </h1>
            <p className="mt-1 text-xs text-slate-500">
              Track clinician-ordered diagnostic panels, inspect patient references, and advance specimen workflow.
            </p>
          </div>
          <div className="flex items-center gap-2">
            <Button
              variant="secondary"
              size="sm"
              onClick={() => ordersQuery.refetch()}
              isLoading={ordersQuery.isFetching}
            >
              <RefreshCw className="mr-1.5 h-3.5 w-3.5" /> Refresh Orders
            </Button>
          </div>
        </div>
      </header>

      {/* Filter and Search Bar */}
      <div className="flex flex-col sm:flex-row items-stretch sm:items-center justify-between gap-3 bg-white p-4 rounded-2xl border border-slate-200 shadow-xs">
        <div className="flex items-center rounded-xl bg-slate-100 p-1 text-xs font-semibold overflow-x-auto">
          {["all", "ordered", "in_progress", "completed", "cancelled"].map((tab) => (
            <button
              key={tab}
              type="button"
              onClick={() => setStatusFilter(tab)}
              className={`rounded-lg px-3 py-1.5 transition-colors whitespace-nowrap ${
                statusFilter === tab
                  ? "bg-white text-slate-900 shadow-xs"
                  : "text-slate-600 hover:text-slate-900"
              }`}
            >
              {tab === "all" ? "All" : tab.replace("_", " ").toUpperCase()}
            </button>
          ))}
        </div>

        <div className="relative w-full sm:w-72">
          <Search className="absolute left-3 top-2.5 h-3.5 w-3.5 text-slate-400" />
          <input
            type="text"
            placeholder="Search order ID, patient, tests..."
            value={searchFilter}
            onChange={(e) => setSearchFilter(e.target.value)}
            className="w-full rounded-xl border border-slate-200 bg-white pl-9 pr-3 py-1.5 text-xs text-slate-800 placeholder:text-slate-400 focus:outline-hidden focus:border-sky-500"
          />
        </div>
      </div>

      {/* Split Queue Layout */}
      <div className="grid gap-6 lg:grid-cols-12">
        {/* Left Column: Orders List */}
        <section className="lg:col-span-7 space-y-3">
          {ordersQuery.isLoading && (
            <div className="space-y-3">
              <Skeleton className="h-24 w-full rounded-2xl" />
              <Skeleton className="h-24 w-full rounded-2xl" />
              <Skeleton className="h-24 w-full rounded-2xl" />
            </div>
          )}

          {ordersQuery.isError && (
            <ErrorState
              title="Unable to load diagnostic orders"
              body="Could not query laboratory orders from API v2."
              onRetry={() => ordersQuery.refetch()}
            />
          )}

          {!ordersQuery.isLoading && !ordersQuery.isError && filteredOrders.length === 0 && (
            <EmptyState
              title="No diagnostic orders found"
              body={
                statusFilter === "all"
                  ? "There are currently no laboratory diagnostic orders registered."
                  : `No diagnostic orders found with status '${statusFilter}'.`
              }
            />
          )}

          <div className="space-y-3">
            {filteredOrders.map((ord) => {
              const isSelected = selectedOrder?.id === ord.id;
              return (
                <div
                  key={ord.id}
                  onClick={() => setSelectedOrder(ord)}
                  className={`cursor-pointer rounded-2xl border p-4 transition-all ${
                    isSelected
                      ? "border-sky-500 bg-sky-50/30 shadow-md ring-2 ring-sky-500/20"
                      : "border-slate-200 bg-white hover:border-slate-300 hover:shadow-xs"
                  }`}
                >
                  <div className="flex items-start justify-between gap-2">
                    <div>
                      <div className="flex items-center gap-2">
                        <StatusBadge
                          tone={toneFor(ord.status)}
                          status={ord.status.replace("_", " ").toUpperCase()}
                        />
                        <span className="text-xs font-mono text-slate-400">
                          #{ord.id.slice(0, 8)}
                        </span>
                      </div>
                      <p className="mt-1.5 text-sm font-bold text-slate-900">
                        {ord.laboratoryName || ord.laboratory_name || "Diagnostic Laboratory Facility"}
                      </p>
                      <p className="text-xs text-slate-500">
                        Patient Profile ID: <span className="font-mono">{ord.patientId || ord.patient_id}</span>
                      </p>
                    </div>

                    <div className="text-right text-xs text-slate-500">
                      <span>{ord.createdAt || ord.created_at ? new Date(ord.createdAt || ord.created_at!).toLocaleDateString() : "Recent"}</span>
                      <p className="mt-1 font-semibold text-sky-700">
                        {ord.results?.length ?? 0} diagnostic test{(ord.results?.length ?? 0) === 1 ? "" : "s"}
                      </p>
                    </div>
                  </div>

                  {ord.orderNotes || ord.order_notes ? (
                    <p className="mt-2.5 rounded-lg bg-slate-50 p-2 text-xs text-slate-600 line-clamp-2">
                      <span className="font-semibold text-slate-700">Clinical Indication:</span> {ord.orderNotes || ord.order_notes}
                    </p>
                  ) : null}
                </div>
              );
            })}
          </div>
        </section>

        {/* Right Column: Order Details */}
        <section className="lg:col-span-5">
          <div className="sticky top-6 rounded-2xl border border-slate-200 bg-white p-5 shadow-xs">
            {!selectedOrder ? (
              <div className="py-16 text-center">
                <div className="mx-auto grid h-12 w-12 place-items-center rounded-2xl bg-slate-100 text-slate-400">
                  <FlaskConical className="h-6 w-6" />
                </div>
                <h3 className="mt-3 text-sm font-bold text-slate-900">Select a Diagnostic Order</h3>
                <p className="mt-1 text-xs text-slate-500">
                  Choose an order from the list to view test panels and navigate to Specimen Intake or Results Entry.
                </p>
              </div>
            ) : (
              <div className="space-y-4">
                <div className="flex items-start justify-between border-b border-slate-100 pb-3">
                  <div>
                    <div className="flex items-center gap-2">
                      <StatusBadge
                        tone={toneFor(selectedOrder.status)}
                        status={selectedOrder.status.replace("_", " ").toUpperCase()}
                      />
                      <span className="text-xs font-mono text-slate-400">
                        {selectedOrder.id}
                      </span>
                    </div>
                    <h3 className="mt-1.5 text-base font-extrabold text-slate-900">
                      {selectedOrder.laboratoryName || selectedOrder.laboratory_name || "Diagnostic Order"}
                    </h3>
                  </div>
                  <button
                    type="button"
                    onClick={() => setSelectedOrder(null)}
                    className="rounded-lg p-1 text-slate-400 hover:bg-slate-100 hover:text-slate-600"
                    aria-label="Close details"
                  >
                    <XCircle className="h-5 w-5" />
                  </button>
                </div>

                {/* Patient / Clinician Metadata */}
                <div className="rounded-xl bg-slate-50 p-3 text-xs space-y-1">
                  <div>
                    <span className="text-slate-400">Patient Reference:</span>{" "}
                    <strong className="text-slate-800 font-mono">{selectedOrder.patientId || selectedOrder.patient_id}</strong>
                  </div>
                  {selectedOrder.doctorId && (
                    <div>
                      <span className="text-slate-400">Ordering Physician:</span>{" "}
                      <span className="font-mono text-slate-600">{selectedOrder.doctorId}</span>
                    </div>
                  )}
                  <div>
                    <span className="text-slate-400">Placed At:</span>{" "}
                    <span className="text-slate-700">
                      {selectedOrder.createdAt ? new Date(selectedOrder.createdAt).toLocaleString() : "—"}
                    </span>
                  </div>
                </div>

                {/* Tests in Order */}
                <div className="space-y-2">
                  <h4 className="text-xs font-bold uppercase tracking-wider text-slate-600">
                    Requested Diagnostic Tests ({selectedOrder.results?.length ?? 0})
                  </h4>
                  <div className="space-y-2 max-h-64 overflow-y-auto">
                    {selectedOrder.results?.map((res) => (
                      <div key={res.id} className="rounded-xl border border-slate-100 bg-slate-50/70 p-3 text-xs flex items-center justify-between">
                        <div>
                          <strong className="text-slate-900 block font-semibold">
                            {res.testName || res.test_name || "Diagnostic Finding"}
                          </strong>
                          <span className="text-[11px] text-slate-500">
                            {res.resultValue || res.result_value
                              ? `Result: ${res.resultValue || res.result_value} ${res.unit || ""}`
                              : "Pending specimen analysis"}
                          </span>
                        </div>
                        <span
                          className={`rounded-full px-2 py-0.5 text-[10px] font-bold uppercase ${
                            res.status === "verified"
                              ? "bg-emerald-100 text-emerald-800"
                              : res.status === "completed"
                              ? "bg-sky-100 text-sky-800"
                              : "bg-amber-100 text-amber-800"
                          }`}
                        >
                          {res.status}
                        </span>
                      </div>
                    ))}
                  </div>
                </div>

                {/* Clinical Indication Notes */}
                {(selectedOrder.orderNotes || selectedOrder.order_notes) && (
                  <div className="rounded-xl bg-slate-50 p-3 text-xs text-slate-700">
                    <span className="font-bold block mb-0.5 text-slate-800">Order Notes:</span>
                    <p className="whitespace-pre-line">{selectedOrder.orderNotes || selectedOrder.order_notes}</p>
                  </div>
                )}

                {/* Quick Workflow Action Links */}
                <div className="pt-2 border-t border-slate-100 flex flex-wrap items-center justify-between gap-2">
                  <Link
                    href={`/laboratory/specimens`}
                    className="inline-flex items-center gap-1 rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-50 transition"
                  >
                    <Activity className="h-3.5 w-3.5 text-sky-600" />
                    <span>Specimen Intake</span>
                  </Link>
                  <div className="flex items-center gap-2">
                    {selectedOrder.status === "completed" && (
                      <button
                        type="button"
                        onClick={async () => {
                          try {
                            const { blob, filename } = await laboratoryService.downloadOrderReportPdf(selectedOrder.id);
                            laboratoryService.triggerPdfBrowserDownload(blob, filename);
                          } catch {
                            // Handled on results & verification page
                          }
                        }}
                        className="inline-flex items-center gap-1 rounded-lg bg-emerald-700 px-3 py-1.5 text-xs font-semibold text-white hover:bg-emerald-800 transition"
                      >
                        <Download className="h-3.5 w-3.5" />
                        <span>Download PDF</span>
                      </button>
                    )}
                    <Link
                      href={`/laboratory/results`}
                      className="inline-flex items-center gap-1 rounded-lg bg-sky-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-sky-700 transition"
                    >
                      <span>{selectedOrder.status === "completed" ? "Report & Verification" : "Enter Results"}</span>
                      <ExternalLink className="h-3.5 w-3.5" />
                    </Link>
                  </div>
                </div>
              </div>
            )}
          </div>
        </section>
      </div>
    </div>
  );
}
