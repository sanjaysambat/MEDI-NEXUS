"use client";

import { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AlertTriangle,
  Building2,
  CheckCircle2,
  PackageCheck,
  Pill,
  RefreshCw,
  ShieldCheck,
  XCircle,
  QrCode,
} from "lucide-react";
import { Button } from "@/components/ui/button";
import { StatusBadge, toneFor } from "@/components/ui/badge";
import { EmptyState, ErrorState } from "@/components/ui/states";
import { Skeleton } from "@/components/ui/skeleton";
import {
  pharmacyService,
  type Pharmacy,
  type PharmacyInventory,
  type Prescription,
} from "@/services/pharmacy.service";

export default function PharmacyDispensingPage() {
  const queryClient = useQueryClient();
  const [selectedPrescriptionId, setSelectedPrescriptionId] = useState<string>("");
  const [selectedPharmacyId, setSelectedPharmacyId] = useState<string>("");
  const [dispenseError, setDispenseError] = useState<string | null>(null);
  const [dispenseSuccess, setDispenseSuccess] = useState<string | null>(null);

  // Token Quick Search
  const [tokenInput, setTokenInput] = useState<string>("");
  const [isVerifyingToken, setIsVerifyingToken] = useState<boolean>(false);
  const [tokenError, setTokenError] = useState<string | null>(null);
  const [verifiedPrescription, setVerifiedPrescription] = useState<Prescription | null>(null);

  // 1. Fetch Active Prescriptions
  const prescriptionsQuery = useQuery({
    queryKey: ["pharmacy-active-prescriptions"],
    queryFn: () => pharmacyService.listPrescriptions({ status: "active" }),
    staleTime: 10_000,
  });

  // 2. Fetch Licensed Pharmacies Directory
  const pharmaciesQuery = useQuery({
    queryKey: ["registered-pharmacies-directory"],
    queryFn: () => pharmacyService.list(),
    staleTime: 60_000,
  });

  // Auto-select first pharmacy facility
  useEffect(() => {
    if (pharmaciesQuery.data && pharmaciesQuery.data.length > 0 && !selectedPharmacyId) {
      setSelectedPharmacyId(pharmaciesQuery.data[0].id);
    }
  }, [pharmaciesQuery.data, selectedPharmacyId]);

  // 3. Fetch Selected Pharmacy Real Inventory Stock
  const inventoryQuery = useQuery({
    queryKey: ["pharmacy-inventory-stock", selectedPharmacyId],
    queryFn: () => pharmacyService.getInventory(selectedPharmacyId),
    enabled: Boolean(selectedPharmacyId),
    staleTime: 10_000,
  });

  // Find active or token-verified prescription object
  const activePrescriptions = prescriptionsQuery.data ?? [];
  const selectedPrescription =
    activePrescriptions.find((p) => p.id === selectedPrescriptionId) ??
    (verifiedPrescription?.id === selectedPrescriptionId ? verifiedPrescription : undefined);

  // Build Inventory Map for fast lookup
  const inventory = inventoryQuery.data ?? [];
  const inventoryMap = new Map<string, PharmacyInventory>();
  for (const inv of inventory) {
    inventoryMap.set(inv.medicineId || (inv as any).medicine_id, inv);
  }

  // Token Quick Lookup
  const handleVerifyToken = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!tokenInput.trim()) return;
    setIsVerifyingToken(true);
    setTokenError(null);
    setDispenseError(null);
    setDispenseSuccess(null);
    try {
      const rx = await pharmacyService.verifyToken(tokenInput.trim());
      setVerifiedPrescription(rx);
      setSelectedPrescriptionId(rx.id);
      setDispenseSuccess(`Prescription #${rx.id.slice(0, 8).toUpperCase()} loaded and verified via token (${rx.status.toUpperCase()}).`);
      setTokenInput("");
    } catch (err: any) {
      setTokenError(err.message || "Invalid or unverified prescription token.");
    } finally {
      setIsVerifyingToken(false);
    }
  };

  // Dispense Mutation calling authoritative API v2
  const dispenseMutation = useMutation({
    mutationFn: async ({
      prescriptionId,
      pharmacyId,
    }: {
      prescriptionId: string;
      pharmacyId?: string;
    }) => {
      return pharmacyService.dispensePrescription(prescriptionId, pharmacyId);
    },
    onSuccess: (updated) => {
      void queryClient.invalidateQueries({ queryKey: ["pharmacy-active-prescriptions"] });
      void queryClient.invalidateQueries({ queryKey: ["pharmacy-prescriptions-queue"] });
      void queryClient.invalidateQueries({ queryKey: ["pharmacy-inventory-stock", selectedPharmacyId] });
      setDispenseSuccess(
        `Prescription #${updated.id.slice(0, 8).toUpperCase()} successfully dispensed and pharmacy inventory decremented.`,
      );
      setDispenseError(null);
      setVerifiedPrescription(null);
      setSelectedPrescriptionId("");
    },
    onError: (err: any) => {
      setDispenseError(err.message || "Failed to dispense prescription. Check stock or expiration.");
    },
  });

  const handleDispense = () => {
    if (!selectedPrescription) return;
    setDispenseError(null);
    setDispenseSuccess(null);

    // Terminal state protection: if already dispensed or cancelled
    if (selectedPrescription.status === "dispensed") {
      setDispenseError("Prescription has already been dispensed. Duplicate dispensing is strictly prevented.");
      return;
    }
    if (selectedPrescription.status === "cancelled") {
      setDispenseError("Prescription was cancelled by the prescribing clinician and cannot be dispensed.");
      return;
    }

    // Expiration validation
    if (selectedPrescription.expiresAt) {
      const expDate = new Date(selectedPrescription.expiresAt);
      if (expDate.getTime() < Date.now()) {
        setDispenseError("Prescription has expired and cannot be dispensed.");
        return;
      }
    }

    dispenseMutation.mutate({
      prescriptionId: selectedPrescription.id,
      pharmacyId: selectedPharmacyId || undefined,
    });
  };

  return (
    <div className="space-y-6">
      {/* Header */}
      <header className="rounded-2xl border border-slate-200/90 bg-white p-6 shadow-xs">
        <div className="flex flex-col gap-3 md:flex-row md:items-center md:justify-between">
          <div>
            <div className="inline-flex items-center gap-1.5 rounded-full bg-teal-50 px-3 py-1 text-xs font-semibold text-teal-800 border border-teal-200/80">
              <PackageCheck className="h-3.5 w-3.5 text-teal-700" />
              Dispensary Fulfillment Station
            </div>
            <h1 className="mt-2 text-2xl font-extrabold text-slate-900 tracking-tight">
              Prescription Dispensing & Stock Fulfillment
            </h1>
            <p className="mt-1 text-xs text-slate-500">
              Verify prescribed medication items against live pharmacy inventory and record authoritative dispensing events.
            </p>
          </div>
          <div className="flex items-center gap-2">
            <Button
              variant="secondary"
              size="sm"
              onClick={() => {
                prescriptionsQuery.refetch();
                inventoryQuery.refetch();
              }}
              isLoading={prescriptionsQuery.isFetching || inventoryQuery.isFetching}
            >
              <RefreshCw className="mr-1.5 h-3.5 w-3.5" /> Refresh Station
            </Button>
          </div>
        </div>
      </header>

      {/* Quick Token Search Banner */}
      <div className="rounded-2xl border border-indigo-100 bg-indigo-50/60 p-4 space-y-2">
        <span className="text-xs font-bold text-indigo-950 flex items-center gap-1.5">
          <QrCode className="h-4 w-4 text-indigo-700" />
          Load by Digital Verification Token
        </span>
        <form onSubmit={handleVerifyToken} className="flex gap-2">
          <input
            type="text"
            placeholder="Paste prescription verification token..."
            value={tokenInput}
            onChange={(e) => setTokenInput(e.target.value)}
            className="flex-1 rounded-xl border border-indigo-200 bg-white px-3 py-1.5 text-xs text-slate-800 focus:outline-hidden focus:border-indigo-500"
          />
          <Button
            type="submit"
            size="sm"
            variant="primary"
            isLoading={isVerifyingToken}
            disabled={!tokenInput.trim() || isVerifyingToken}
          >
            Load
          </Button>
        </form>
        {tokenError && <p className="text-xs text-rose-600">{tokenError}</p>}
      </div>

      {/* Notification Banners */}
      {dispenseSuccess && (
        <div className="rounded-2xl border border-emerald-200 bg-emerald-50 p-4 text-xs text-emerald-800 flex items-center gap-2">
          <CheckCircle2 className="h-4 w-4 text-emerald-600 shrink-0" />
          <span>{dispenseSuccess}</span>
        </div>
      )}

      {dispenseError && (
        <div className="rounded-2xl border border-rose-200 bg-rose-50 p-4 text-xs text-rose-800 flex items-center gap-2">
          <AlertTriangle className="h-4 w-4 text-rose-600 shrink-0" />
          <span>{dispenseError}</span>
        </div>
      )}

      {/* Station Form Grid */}
      <div className="grid gap-6 lg:grid-cols-12">
        {/* Left Column: Select Prescription & Pharmacy */}
        <div className="lg:col-span-5 space-y-4">
          <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs space-y-4">
            <h3 className="text-sm font-bold text-slate-900 border-b border-slate-100 pb-2">
              1. Dispensary Context & Selection
            </h3>

            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">
                Fulfilling Pharmacy Facility *
              </label>
              {pharmaciesQuery.isLoading ? (
                <Skeleton className="h-9 w-full rounded-xl" />
              ) : (
                <select
                  value={selectedPharmacyId}
                  onChange={(e) => setSelectedPharmacyId(e.target.value)}
                  className="w-full rounded-xl border border-slate-200 bg-white px-3 py-2 text-xs text-slate-800 focus:outline-hidden focus:border-teal-500"
                >
                  {pharmaciesQuery.data?.map((p) => (
                    <option key={p.id} value={p.id}>
                      {p.name} {p.city ? `(${p.city})` : ""}
                    </option>
                  ))}
                </select>
              )}
            </div>

            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">
                Active Prescription Queue ({activePrescriptions.length}) *
              </label>
              {prescriptionsQuery.isLoading ? (
                <Skeleton className="h-9 w-full rounded-xl" />
              ) : (
                <select
                  value={selectedPrescriptionId}
                  onChange={(e) => {
                    setSelectedPrescriptionId(e.target.value);
                    setDispenseError(null);
                    setDispenseSuccess(null);
                  }}
                  className="w-full rounded-xl border border-slate-200 bg-white px-3 py-2 text-xs text-slate-800 focus:outline-hidden focus:border-teal-500"
                >
                  <option value="">-- Choose Active Prescription --</option>
                  {activePrescriptions.map((rx) => (
                    <option key={rx.id} value={rx.id}>
                      Rx #{rx.id.slice(0, 8)} · Patient {rx.patientId?.slice(0, 8) || rx.patient_id?.slice(0, 8)} · Dr. {rx.doctorName || rx.doctor_name || "Clinician"} ({rx.items?.length ?? 0} meds)
                    </option>
                  ))}
                </select>
              )}
            </div>

            <p className="text-[11px] text-slate-400">
              Only prescriptions in &apos;active&apos; state appear in the fulfillment queue.
            </p>
          </div>
        </div>

        {/* Right Column: Medication Items & Stock Verification */}
        <div className="lg:col-span-7">
          <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs space-y-4">
            <h3 className="text-sm font-bold text-slate-900 border-b border-slate-100 pb-2">
              2. Formulary Stock Verification & Fulfillment
            </h3>

            {!selectedPrescription ? (
              <div className="py-12 text-center text-xs text-slate-400">
                Select an active prescription to cross-check inventory stock and execute dispensing.
              </div>
            ) : (
              <div className="space-y-4">
                <div className="flex items-center justify-between">
                  <div>
                    <span className="text-xs text-slate-500">Prescribing Clinician:</span>
                    <strong className="text-xs text-slate-800 block">
                      Dr. {selectedPrescription.doctorName || selectedPrescription.doctor_name || "Doctor"}
                    </strong>
                  </div>
                  <StatusBadge
                    tone={toneFor(selectedPrescription.status)}
                    status={selectedPrescription.status.toUpperCase()}
                  />
                </div>

                {/* Prescribed Items with Live Stock Check */}
                <div className="space-y-2">
                  <span className="text-xs font-semibold text-slate-600 block">
                    Prescribed Medication Line Items:
                  </span>
                  {selectedPrescription.items?.map((item) => {
                    const inv = inventoryMap.get(item.medicineId || (item as any).medicine_id);
                    const stock = inv ? (inv.stockQuantity ?? (inv as any).stock_quantity ?? 0) : 0;
                    const hasStock = stock > 0;

                    return (
                      <div
                        key={item.id}
                        className="rounded-xl border border-slate-100 bg-slate-50 p-3 text-xs flex items-center justify-between"
                      >
                        <div>
                          <strong className="text-slate-900 block font-semibold">
                            {item.medicineName || item.medicine_name || "Prescribed Medicine"}
                          </strong>
                          <span className="text-[11px] text-slate-500">
                            {item.dosage || "Standard"} · {item.frequency || "Daily"} · {item.duration || "Course"} · {item.route || "Oral"}
                          </span>
                        </div>
                        <span
                          className={`rounded-full px-2.5 py-0.5 text-[11px] font-bold ${
                            hasStock
                              ? "bg-emerald-100 text-emerald-800"
                              : "bg-rose-100 text-rose-800"
                          }`}
                        >
                          {hasStock ? `Available (${stock} in stock)` : "Out of Stock"}
                        </span>
                      </div>
                    );
                  })}
                </div>

                {selectedPrescription.notes && (
                  <p className="rounded-lg bg-amber-50 p-2 text-xs text-amber-900">
                    <span className="font-bold">Doctor Notes:</span> {selectedPrescription.notes}
                  </p>
                )}

                {/* Dispense Action */}
                <div className="pt-3 border-t border-slate-100 flex items-center justify-between">
                  <span className="text-[11px] text-slate-400">
                    Authoritative API stock deduction
                  </span>
                  <Button
                    variant="primary"
                    disabled={dispenseMutation.isPending || selectedPrescription.status !== "active"}
                    isLoading={dispenseMutation.isPending}
                    onClick={handleDispense}
                  >
                    <PackageCheck className="mr-1.5 h-4 w-4" />
                    Confirm & Dispense
                  </Button>
                </div>
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
