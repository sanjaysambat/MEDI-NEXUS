"use client";

import { useState } from "react";
import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import {
  Clock,
  PackageCheck,
  Pill,
  QrCode,
  RefreshCw,
  Search,
  ShieldCheck,
  XCircle,
  ExternalLink,
  AlertTriangle,
} from "lucide-react";
import { Button } from "@/components/ui/button";
import { StatusBadge, toneFor } from "@/components/ui/badge";
import { EmptyState, ErrorState } from "@/components/ui/states";
import { Skeleton } from "@/components/ui/skeleton";
import { pharmacyService, type Prescription } from "@/services/pharmacy.service";

export default function PharmacyPrescriptionsPage() {
  const [statusFilter, setStatusFilter] = useState<string>("all");
  const [searchQuery, setSearchQuery] = useState<string>("");
  const [selectedPrescription, setSelectedPrescription] = useState<Prescription | null>(null);
  const [tokenInput, setTokenInput] = useState<string>("");
  const [isVerifyingToken, setIsVerifyingToken] = useState<boolean>(false);
  const [tokenError, setTokenError] = useState<string | null>(null);
  const [tokenSuccess, setTokenSuccess] = useState<string | null>(null);

  // Query Prescriptions from API v2
  const prescriptionsQuery = useQuery({
    queryKey: ["pharmacy-prescriptions-queue", statusFilter],
    queryFn: () =>
      pharmacyService.listPrescriptions(
        statusFilter === "all" ? undefined : { status: statusFilter },
      ),
    staleTime: 10_000,
  });

  const handleVerifyToken = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!tokenInput.trim()) return;
    setIsVerifyingToken(true);
    setTokenError(null);
    setTokenSuccess(null);
    try {
      const rx = await pharmacyService.verifyToken(tokenInput.trim());
      setSelectedPrescription(rx);
      setTokenSuccess(`Cryptographic signature verified: Prescription #${rx.id.slice(0, 8).toUpperCase()}`);
      setTokenInput("");
    } catch (err: any) {
      setTokenError(err.message || "Invalid, altered, or expired prescription verification token.");
    } finally {
      setIsVerifyingToken(false);
    }
  };

  const rawPrescriptions = prescriptionsQuery.data ?? [];
  const filteredPrescriptions = rawPrescriptions.filter((rx) => {
    if (!searchQuery.trim()) return true;
    const q = searchQuery.toLowerCase();
    const docName = (rx.doctorName || rx.doctor_name || "").toLowerCase();
    const pid = (rx.patientId || rx.patient_id || "").toLowerCase();
    const rxid = rx.id.toLowerCase();
    const medNames = rx.items?.map((it) => (it.medicineName || it.medicine_name || "").toLowerCase()).join(" ") || "";
    return docName.includes(q) || pid.includes(q) || rxid.includes(q) || medNames.includes(q);
  });

  return (
    <div className="space-y-6">
      {/* Page Header */}
      <header className="rounded-2xl border border-slate-200/90 bg-white p-6 shadow-xs">
        <div className="flex flex-col gap-3 md:flex-row md:items-center md:justify-between">
          <div>
            <div className="inline-flex items-center gap-1.5 rounded-full bg-teal-50 px-3 py-1 text-xs font-semibold text-teal-800 border border-teal-200/80">
              <Pill className="h-3.5 w-3.5 text-teal-700" />
              Dispensary Order Verification Queue
            </div>
            <h1 className="mt-2 text-2xl font-extrabold text-slate-900 tracking-tight">
              Prescription Verification & Order Queue
            </h1>
            <p className="mt-1 text-xs text-slate-500">
              Inspect doctor-issued prescriptions, verify digital cryptographic tokens, and evaluate safety guidelines prior to dispensing.
            </p>
          </div>
          <div className="flex items-center gap-2">
            <Button
              variant="secondary"
              size="sm"
              onClick={() => prescriptionsQuery.refetch()}
              isLoading={prescriptionsQuery.isFetching}
            >
              <RefreshCw className="mr-1.5 h-3.5 w-3.5" /> Refresh Queue
            </Button>
          </div>
        </div>
      </header>

      {/* Digital Cryptographic Token Verification Box */}
      <div className="rounded-2xl border border-indigo-100 bg-indigo-50/60 p-5 shadow-xs space-y-3">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2">
            <QrCode className="h-4 w-4 text-indigo-700" />
            <span className="text-xs font-bold text-indigo-950 uppercase tracking-wider">
              Cryptographic Token Authenticity Verification
            </span>
          </div>
          <span className="text-[10px] text-indigo-700 font-semibold bg-indigo-100/80 px-2.5 py-0.5 rounded-full">
            Tamper-Proof Verification
          </span>
        </div>
        <form onSubmit={handleVerifyToken} className="flex gap-2">
          <input
            type="text"
            placeholder="Paste signed prescription token string or scan physical QR payload..."
            value={tokenInput}
            onChange={(e) => setTokenInput(e.target.value)}
            className="flex-1 rounded-xl border border-indigo-200 bg-white px-3.5 py-2 text-xs text-slate-800 placeholder:text-slate-400 focus:outline-hidden focus:border-indigo-500"
          />
          <Button
            type="submit"
            size="sm"
            variant="primary"
            isLoading={isVerifyingToken}
            disabled={!tokenInput.trim() || isVerifyingToken}
          >
            Verify Signature
          </Button>
        </form>
        {tokenError && (
          <p className="text-xs text-rose-700 font-medium flex items-center gap-1.5">
            <AlertTriangle className="h-3.5 w-3.5 shrink-0" />
            {tokenError}
          </p>
        )}
        {tokenSuccess && (
          <p className="text-xs text-emerald-800 font-medium flex items-center gap-1.5">
            <ShieldCheck className="h-3.5 w-3.5 shrink-0" />
            {tokenSuccess}
          </p>
        )}
      </div>

      {/* Main Split View: Queue & Inspection */}
      <div className="grid gap-6 lg:grid-cols-12">
        {/* Prescriptions List Column */}
        <section className="lg:col-span-7 space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex items-center rounded-xl bg-slate-100 p-1 text-xs font-semibold">
              {["all", "active", "dispensed", "cancelled"].map((tab) => (
                <button
                  key={tab}
                  type="button"
                  onClick={() => setStatusFilter(tab)}
                  className={`rounded-lg px-3 py-1.5 transition-colors ${
                    statusFilter === tab
                      ? "bg-white text-slate-900 shadow-xs"
                      : "text-slate-600 hover:text-slate-900"
                  }`}
                >
                  {tab === "all" ? "All" : tab.toUpperCase()}
                </button>
              ))}
            </div>

            <div className="relative w-full sm:w-60">
              <Search className="absolute left-3 top-2.5 h-3.5 w-3.5 text-slate-400" />
              <input
                type="text"
                placeholder="Search patient, doctor, drug..."
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                className="w-full rounded-xl border border-slate-200 bg-white pl-9 pr-3 py-1.5 text-xs text-slate-800 placeholder:text-slate-400 focus:outline-hidden focus:border-teal-500"
              />
            </div>
          </div>

          {prescriptionsQuery.isLoading && (
            <div className="space-y-3">
              <Skeleton className="h-24 w-full rounded-2xl" />
              <Skeleton className="h-24 w-full rounded-2xl" />
              <Skeleton className="h-24 w-full rounded-2xl" />
            </div>
          )}

          {prescriptionsQuery.isError && (
            <ErrorState
              title="Failed to load prescriptions"
              body="Could not retrieve prescriptions from API v2. Please check your connection and retry."
              onRetry={() => prescriptionsQuery.refetch()}
            />
          )}

          {!prescriptionsQuery.isLoading && !prescriptionsQuery.isError && filteredPrescriptions.length === 0 && (
            <EmptyState
              title="No prescriptions found"
              body={
                statusFilter === "all"
                  ? "There are currently no prescriptions matching your criteria in the system."
                  : `No prescriptions currently found with status '${statusFilter}'.`
              }
            />
          )}

          <div className="space-y-3">
            {filteredPrescriptions.map((rx) => {
              const isSelected = selectedPrescription?.id === rx.id;
              const isExpired = rx.expiresAt && new Date(rx.expiresAt).getTime() < Date.now();

              return (
                <div
                  key={rx.id}
                  onClick={() => setSelectedPrescription(rx)}
                  className={`cursor-pointer rounded-2xl border p-4 transition-all ${
                    isSelected
                      ? "border-teal-500 bg-teal-50/30 shadow-md ring-2 ring-teal-500/20"
                      : "border-slate-200 bg-white hover:border-slate-300 hover:shadow-xs"
                  }`}
                >
                  <div className="flex items-start justify-between gap-2">
                    <div>
                      <div className="flex items-center gap-2">
                        <StatusBadge
                          tone={isExpired ? "danger" : toneFor(rx.status)}
                          status={isExpired ? "EXPIRED" : rx.status.toUpperCase()}
                        />
                        <span className="text-xs font-mono text-slate-400">
                          #{rx.id.slice(0, 8)}
                        </span>
                      </div>
                      <p className="mt-1.5 text-sm font-bold text-slate-900">
                        {rx.doctorName || rx.doctor_name || "Prescribing Doctor"}
                      </p>
                      <p className="text-xs text-slate-500">
                        Patient Profile ID: <span className="font-mono">{rx.patientId || rx.patient_id}</span>
                      </p>
                    </div>

                    <div className="text-right text-xs text-slate-500">
                      <span>{rx.createdAt ? new Date(rx.createdAt).toLocaleDateString() : "Recent"}</span>
                      <p className="mt-1 font-semibold text-teal-700">
                        {rx.items?.length ?? 0} medication line item{(rx.items?.length ?? 0) === 1 ? "" : "s"}
                      </p>
                    </div>
                  </div>

                  {rx.notes && (
                    <p className="mt-2.5 rounded-lg bg-slate-50 p-2 text-xs text-slate-600 line-clamp-2">
                      <span className="font-semibold text-slate-700">Clinician Notes:</span> {rx.notes}
                    </p>
                  )}
                </div>
              );
            })}
          </div>
        </section>

        {/* Prescription Inspection Column */}
        <section className="lg:col-span-5">
          <div className="sticky top-6 rounded-2xl border border-slate-200 bg-white p-5 shadow-xs">
            {!selectedPrescription ? (
              <div className="py-16 text-center">
                <div className="mx-auto grid h-12 w-12 place-items-center rounded-2xl bg-slate-100 text-slate-400">
                  <Pill className="h-6 w-6" />
                </div>
                <h3 className="mt-3 text-sm font-bold text-slate-900">Select a Prescription</h3>
                <p className="mt-1 text-xs text-slate-500">
                  Click on an incoming prescription or verify a token to inspect line items and proceed to the Dispense Station.
                </p>
              </div>
            ) : (
              <div className="space-y-4">
                <div className="flex items-start justify-between border-b border-slate-100 pb-3">
                  <div>
                    <div className="flex items-center gap-2">
                      <StatusBadge
                        tone={toneFor(selectedPrescription.status)}
                        status={selectedPrescription.status.toUpperCase()}
                      />
                      <span className="text-xs font-mono text-slate-400">
                        {selectedPrescription.id}
                      </span>
                    </div>
                    <h3 className="mt-1.5 text-base font-extrabold text-slate-900">
                      Authored by Dr. {selectedPrescription.doctorName || selectedPrescription.doctor_name || "Prescribing Clinician"}
                    </h3>
                  </div>
                  <button
                    type="button"
                    onClick={() => setSelectedPrescription(null)}
                    className="rounded-lg p-1 text-slate-400 hover:bg-slate-100 hover:text-slate-600"
                    aria-label="Close details"
                  >
                    <XCircle className="h-5 w-5" />
                  </button>
                </div>

                {/* Patient Context */}
                <div className="rounded-xl bg-slate-50 p-3 text-xs space-y-1">
                  <div>
                    <span className="text-slate-400">Target Patient Profile:</span>{" "}
                    <strong className="text-slate-800 font-mono">{selectedPrescription.patientId || selectedPrescription.patient_id}</strong>
                  </div>
                  {selectedPrescription.appointmentId && (
                    <div>
                      <span className="text-slate-400">Associated Encounter:</span>{" "}
                      <span className="font-mono text-slate-600">{selectedPrescription.appointmentId}</span>
                    </div>
                  )}
                  {selectedPrescription.expiresAt && (
                    <div>
                      <span className="text-slate-400">Valid Until:</span>{" "}
                      <span className="text-slate-700">{new Date(selectedPrescription.expiresAt).toLocaleDateString()}</span>
                    </div>
                  )}
                </div>

                {/* Prescribed Items */}
                <div className="space-y-2">
                  <h4 className="text-xs font-bold uppercase tracking-wider text-slate-600">
                    Prescribed Medications ({selectedPrescription.items?.length ?? 0})
                  </h4>
                  <div className="space-y-2 max-h-72 overflow-y-auto">
                    {selectedPrescription.items?.map((item) => (
                      <div key={item.id} className="rounded-xl border border-slate-100 bg-slate-50/70 p-3 text-xs space-y-1">
                        <strong className="text-slate-900 block font-bold">
                          {item.medicineName || item.medicine_name || "Prescribed Formulated Drug"}
                        </strong>
                        <div className="grid grid-cols-2 gap-1 text-[11px] text-slate-600">
                          <div><span className="text-slate-400">Dosage:</span> {item.dosage || "Standard"}</div>
                          <div><span className="text-slate-400">Frequency:</span> {item.frequency || "Daily"}</div>
                          <div><span className="text-slate-400">Duration:</span> {item.duration || "Course"}</div>
                          <div><span className="text-slate-400">Route:</span> {item.route || "Oral"}</div>
                        </div>
                        {item.instructions && (
                          <p className="text-[11px] text-slate-500 italic pt-1 border-t border-slate-200/60">
                            Sig: {item.instructions}
                          </p>
                        )}
                      </div>
                    ))}
                  </div>
                </div>

                {/* Clinical Notes */}
                {selectedPrescription.notes && (
                  <div className="rounded-xl bg-amber-50/70 border border-amber-100 p-3 text-xs text-amber-900">
                    <span className="font-bold block mb-0.5">Doctor Instructions / Notes:</span>
                    <p>{selectedPrescription.notes}</p>
                  </div>
                )}

                {/* Action Link to Dispense Station */}
                <div className="pt-2 border-t border-slate-100 flex items-center justify-between">
                  <span className="text-[11px] text-slate-400">
                    Doctor is sole author · Read-only verification
                  </span>
                  <Link
                    href={`/pharmacy/dispensing`}
                    className="inline-flex items-center gap-1.5 rounded-lg bg-teal-600 px-3 py-1.5 text-xs font-semibold text-white shadow-xs hover:bg-teal-700 transition"
                  >
                    <span>Proceed to Dispense</span>
                    <ExternalLink className="h-3.5 w-3.5" />
                  </Link>
                </div>
              </div>
            )}
          </div>
        </section>
      </div>
    </div>
  );
}
