"use client";

import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Activity,
  AlertTriangle,
  CheckCircle2,
  Clock,
  FlaskConical,
  RefreshCw,
  Search,
  XCircle,
} from "lucide-react";
import { Button } from "@/components/ui/button";
import { StatusBadge, toneFor } from "@/components/ui/badge";
import { EmptyState, ErrorState } from "@/components/ui/states";
import { Skeleton } from "@/components/ui/skeleton";
import { laboratoryService, type LabOrder } from "@/services/laboratory.service";

export default function LaboratorySpecimensPage() {
  const queryClient = useQueryClient();
  const [selectedOrderId, setSelectedOrderId] = useState<string>("");
  const [specimenType, setSpecimenType] = useState<string>("Blood");
  const [collectionNotes, setCollectionNotes] = useState<string>("");
  const [actionSuccess, setActionSuccess] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);

  // 1. Fetch Diagnostic Orders awaiting specimen collection or in-progress
  const ordersQuery = useQuery({
    queryKey: ["laboratory-specimen-orders"],
    queryFn: () => laboratoryService.listOrders(),
    staleTime: 10_000,
  });

  const orders = ordersQuery.data ?? [];
  const selectedOrder = orders.find((o) => o.id === selectedOrderId);

  // Specimen Collection Mutation calling API v2 endpoint
  const recordSpecimenMutation = useMutation({
    mutationFn: async ({
      orderId,
      payload,
    }: {
      orderId: string;
      payload: { specimenType: string; collectionNotes?: string };
    }) => {
      return laboratoryService.recordSpecimenCollection(orderId, payload);
    },
    onSuccess: (result) => {
      void queryClient.invalidateQueries({ queryKey: ["laboratory-specimen-orders"] });
      void queryClient.invalidateQueries({ queryKey: ["laboratory-orders-queue"] });
      void queryClient.invalidateQueries({ queryKey: ["laboratory-results-orders"] });
      setActionSuccess(
        `Specimen (${result.specimen_type || specimenType}) recorded successfully. Order transitioned to IN_PROGRESS.`,
      );
      setActionError(null);
      setCollectionNotes("");
    },
    onError: (err: any) => {
      setActionError(err.message || "Failed to record specimen collection.");
    },
  });

  const handleRecordSpecimen = (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedOrder) return;
    setActionSuccess(null);
    setActionError(null);

    // Terminal state protection
    if (selectedOrder.status === "completed") {
      setActionError("Cannot record specimen for a completed and verified diagnostic order.");
      return;
    }
    if (selectedOrder.status === "cancelled") {
      setActionError("Cannot record specimen for a cancelled diagnostic order.");
      return;
    }

    recordSpecimenMutation.mutate({
      orderId: selectedOrder.id,
      payload: {
        specimenType,
        collectionNotes: collectionNotes.trim() || undefined,
      },
    });
  };

  return (
    <div className="space-y-6">
      {/* Header */}
      <header className="rounded-2xl border border-slate-200/90 bg-white p-6 shadow-xs">
        <div className="flex flex-col gap-3 md:flex-row md:items-center md:justify-between">
          <div>
            <div className="inline-flex items-center gap-1.5 rounded-full bg-sky-50 px-3 py-1 text-xs font-semibold text-sky-800 border border-sky-200/80">
              <Activity className="h-3.5 w-3.5 text-sky-700" />
              Specimen Intake & Sample Chain-of-Custody
            </div>
            <h1 className="mt-2 text-2xl font-extrabold text-slate-900 tracking-tight">
              Biological Specimen Intake & Processing
            </h1>
            <p className="mt-1 text-xs text-slate-500">
              Log sample collection (Blood, Urine, Swab, Tissue), record barcode/tube identifiers, and advance orders into lab analysis.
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

      {/* Notifications */}
      {actionSuccess && (
        <div className="rounded-2xl border border-emerald-200 bg-emerald-50 p-4 text-xs text-emerald-800 flex items-center gap-2">
          <CheckCircle2 className="h-4 w-4 text-emerald-600 shrink-0" />
          <span>{actionSuccess}</span>
        </div>
      )}

      {actionError && (
        <div className="rounded-2xl border border-rose-200 bg-rose-50 p-4 text-xs text-rose-800 flex items-center gap-2">
          <AlertTriangle className="h-4 w-4 text-rose-600 shrink-0" />
          <span>{actionError}</span>
        </div>
      )}

      {/* Main Workspace Grid */}
      <div className="grid gap-6 lg:grid-cols-12">
        {/* Left Column: Select Diagnostic Order */}
        <div className="lg:col-span-5 space-y-4">
          <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs space-y-4">
            <h3 className="text-sm font-bold text-slate-900 border-b border-slate-100 pb-2">
              1. Diagnostic Order Selection
            </h3>

            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">
                Select Order from Queue ({orders.length}) *
              </label>
              {ordersQuery.isLoading ? (
                <Skeleton className="h-9 w-full rounded-xl" />
              ) : (
                <select
                  value={selectedOrderId}
                  onChange={(e) => {
                    setSelectedOrderId(e.target.value);
                    setActionSuccess(null);
                    setActionError(null);
                  }}
                  className="w-full rounded-xl border border-slate-200 bg-white px-3 py-2 text-xs text-slate-800 focus:outline-hidden focus:border-sky-500"
                >
                  <option value="">-- Choose Diagnostic Order --</option>
                  {orders.map((ord) => (
                    <option key={ord.id} value={ord.id}>
                      Order #{ord.id.slice(0, 8)} · Patient {ord.patientId?.slice(0, 8) || ord.patient_id?.slice(0, 8)} [{ord.status.toUpperCase()}]
                    </option>
                  ))}
                </select>
              )}
            </div>

            {selectedOrder && (
              <div className="rounded-xl bg-slate-50 p-3 text-xs space-y-2 border border-slate-100">
                <div className="flex items-center justify-between">
                  <span className="text-slate-500">Lifecycle Status:</span>
                  <StatusBadge
                    tone={toneFor(selectedOrder.status)}
                    status={selectedOrder.status.replace("_", " ").toUpperCase()}
                  />
                </div>
                <div>
                  <span className="text-slate-500">Laboratory:</span>{" "}
                  <strong>{selectedOrder.laboratoryName || selectedOrder.laboratory_name || "Facility"}</strong>
                </div>
                <div>
                  <span className="text-slate-500">Ordered Tests:</span>{" "}
                  <span>{selectedOrder.results?.map((r) => r.testName || r.test_name).join(", ") || "Standard"}</span>
                </div>
                {selectedOrder.orderNotes && (
                  <p className="text-[11px] text-slate-600 italic pt-1 border-t border-slate-200/60">
                    Notes: {selectedOrder.orderNotes}
                  </p>
                )}
              </div>
            )}
          </div>
        </div>

        {/* Right Column: Specimen Collection Form */}
        <div className="lg:col-span-7">
          <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs space-y-4">
            <h3 className="text-sm font-bold text-slate-900 border-b border-slate-100 pb-2">
              2. Specimen Intake & Barcode Logging
            </h3>

            {!selectedOrder ? (
              <div className="py-12 text-center text-xs text-slate-400">
                Select a diagnostic order from the queue to record specimen collection.
              </div>
            ) : selectedOrder.status === "completed" ? (
              <div className="py-12 text-center text-xs text-emerald-700 bg-emerald-50 rounded-xl p-4">
                This diagnostic order has already been completed and verified. Specimen intake is locked.
              </div>
            ) : selectedOrder.status === "cancelled" ? (
              <div className="py-12 text-center text-xs text-rose-700 bg-rose-50 rounded-xl p-4">
                This diagnostic order was cancelled. Specimen intake is disabled.
              </div>
            ) : (
              <form onSubmit={handleRecordSpecimen} className="space-y-4">
                <div className="grid gap-3 sm:grid-cols-2">
                  <div>
                    <label className="block text-xs font-semibold text-slate-700 mb-1">
                      Biological Specimen Type *
                    </label>
                    <select
                      value={specimenType}
                      onChange={(e) => setSpecimenType(e.target.value)}
                      className="w-full rounded-xl border border-slate-200 bg-white px-3 py-2 text-xs text-slate-800 focus:outline-hidden focus:border-sky-500"
                    >
                      <option value="Blood">Blood (EDTA / Serum / Heparin)</option>
                      <option value="Urine">Urine (Midstream / 24h)</option>
                      <option value="Saliva">Saliva / Oral Fluid</option>
                      <option value="Swab">Nasopharyngeal / Throat Swab</option>
                      <option value="Tissue">Biopsy / Tissue Specimen</option>
                      <option value="Stool">Stool / Fecal Specimen</option>
                      <option value="CSF">Cerebrospinal Fluid (CSF)</option>
                    </select>
                  </div>

                  <div>
                    <label className="block text-xs font-semibold text-slate-700 mb-1">
                      Target Analysis Order
                    </label>
                    <input
                      type="text"
                      disabled
                      value={`Order #${selectedOrder.id.slice(0, 8)}`}
                      className="w-full rounded-xl border border-slate-200 bg-slate-100 px-3 py-2 text-xs text-slate-600 cursor-not-allowed"
                    />
                  </div>
                </div>

                <div>
                  <label className="block text-xs font-semibold text-slate-700 mb-1">
                    Specimen Barcode / Tube ID & Processing Notes
                  </label>
                  <textarea
                    rows={3}
                    value={collectionNotes}
                    onChange={(e) => setCollectionNotes(e.target.value)}
                    placeholder="e.g. Vacutainer EDTA tube #BC-99281 · Fasting sample received at 4°C · 5 mL volume..."
                    className="w-full rounded-xl border border-slate-200 bg-white p-3 text-xs text-slate-800 focus:outline-hidden focus:border-sky-500"
                  />
                </div>

                <div className="flex items-center justify-between pt-2 border-t border-slate-100">
                  <span className="text-[11px] text-slate-400">
                    Advances order to IN_PROGRESS state
                  </span>
                  <Button
                    type="submit"
                    variant="primary"
                    disabled={recordSpecimenMutation.isPending}
                    isLoading={recordSpecimenMutation.isPending}
                  >
                    <FlaskConical className="mr-1.5 h-4 w-4" />
                    Record Specimen Collection
                  </Button>
                </div>
              </form>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
