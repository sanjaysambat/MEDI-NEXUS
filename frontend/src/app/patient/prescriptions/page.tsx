"use client";

import { useState } from "react";
import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import {
  AlertTriangle,
  ArrowRight,
  Bot,
  Calendar,
  Check,
  CheckCircle2,
  Clock,
  Copy,
  Download,
  Info,
  Pill,
  QrCode,
  RefreshCw,
  Search,
  ShieldAlert,
  ShieldCheck,
  Stethoscope,
} from "lucide-react";
import { fetchWithSession } from "@/lib/api";
import { prescriptionService, type Prescription } from "@/services/prescription.service";
import { Skeleton } from "@/components/ui/skeleton";
import { EmptyState } from "@/components/ui/states";
import { Modal } from "@/components/ui/modal";

export default function PatientPrescriptionsPage() {
  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState<
    "ALL" | "ACTIVE" | "DISPENSED" | "COMPLETED" | "CANCELLED" | "EXPIRED"
  >("ALL");
  const [selectedTokenRx, setSelectedTokenRx] = useState<Prescription | null>(null);
  const [copied, setCopied] = useState(false);
  const [downloadingId, setDownloadingId] = useState<string | null>(null);
  const [pdfError, setPdfError] = useState<string | null>(null);

  const handleDownloadRxPdf = async (rxId: string) => {
    try {
      setDownloadingId(rxId);
      setPdfError(null);
      const response = await fetchWithSession(`/api/v1/prescriptions/${rxId}/pdf`);
      if (!response.ok) {
        const payload = await response.json().catch(() => null);
        throw new Error(payload?.detail || `Prescription PDF unavailable (${response.status}).`);
      }
      const blob = await response.blob();
      const url = window.URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `prescription-${rxId.slice(0, 8)}.pdf`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      window.URL.revokeObjectURL(url);
    } catch (err: any) {
      setPdfError(err?.message || "Unable to download signed prescription PDF.");
    } finally {
      setDownloadingId(null);
    }
  };

  const prescriptionsQuery = useQuery({
    queryKey: ["patient-prescriptions-full"],
    queryFn: () => prescriptionService.list(),
    staleTime: 60_000,
  });

  const prescriptions = prescriptionsQuery.data ?? [];

  const filteredPrescriptions = prescriptions.filter((rx) => {
    const matchesSearch =
      (rx.doctorName && rx.doctorName.toLowerCase().includes(search.toLowerCase())) ||
      (rx.notes && rx.notes.toLowerCase().includes(search.toLowerCase())) ||
      rx.items?.some((item) =>
        (item.medicineName && item.medicineName.toLowerCase().includes(search.toLowerCase())) ||
        (item.instructions && item.instructions.toLowerCase().includes(search.toLowerCase())),
      );

    if (!matchesSearch) return false;
    if (statusFilter === "ALL") return true;
    return rx.status.toUpperCase() === statusFilter;
  });

  return (
    <div className="mx-auto max-w-7xl space-y-6">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 border-b border-slate-200/80 pb-6">
        <div>
          <div className="inline-flex items-center gap-1.5 rounded-full bg-indigo-50 px-3 py-1 text-xs font-semibold text-indigo-800 border border-indigo-200">
            <Pill className="h-3.5 w-3.5 text-indigo-600" />
            Active Clinical Prescriptions
          </div>
          <h1 className="mt-2 text-2xl sm:text-3xl font-extrabold text-slate-900">
            Prescriptions & Medications
          </h1>
          <p className="mt-1 text-sm text-slate-600">
            Track active prescribed medications, dosage instructions, and doctor treatment plans.
          </p>
        </div>

        <div className="flex items-center gap-3">
          <button
            type="button"
            onClick={() => void prescriptionsQuery.refetch()}
            className="inline-flex items-center gap-2 rounded-xl border border-slate-200 bg-white px-4 py-2.5 text-xs font-semibold text-slate-700 shadow-xs hover:bg-slate-50 transition"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${prescriptionsQuery.isFetching ? "animate-spin" : ""}`} />
            Refresh
          </button>
          <Link
            href="/patient/assistant"
            className="inline-flex items-center gap-2 rounded-xl bg-sky-600 px-4 py-2.5 text-xs font-semibold text-white shadow-xs hover:bg-sky-700 transition"
          >
            <Bot className="h-4 w-4" />
            Check Drug Interactions
          </Link>
        </div>
      </div>

      {/* Filter and Search Bar */}
      <div className="rounded-2xl border border-slate-200/80 bg-white p-4 shadow-xs flex flex-col md:flex-row md:items-center justify-between gap-4">
        <div className="relative flex-1">
          <Search className="absolute left-3.5 top-1/2 -translate-y-1/2 h-4 w-4 text-slate-400" />
          <input
            type="text"
            placeholder="Search by medication name, dosage, or clinician..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            className="w-full rounded-xl border border-slate-200 bg-slate-50/50 pl-10 pr-4 py-2.5 text-sm text-slate-900 placeholder:text-slate-400 focus:bg-white focus:border-sky-500 focus:outline-none transition"
          />
        </div>

        <div className="flex flex-wrap items-center gap-1.5 border-t md:border-t-0 pt-3 md:pt-0 border-slate-100">
          {[
            { id: "ALL", label: `All (${prescriptions.length})` },
            { id: "ACTIVE", label: "Active" },
            { id: "DISPENSED", label: "Dispensed" },
            { id: "COMPLETED", label: "Completed" },
            { id: "CANCELLED", label: "Cancelled" },
            { id: "EXPIRED", label: "Expired" },
          ].map((tab) => (
            <button
              key={tab.id}
              onClick={() => setStatusFilter(tab.id as any)}
              className={`rounded-xl px-3 py-1.5 text-xs font-semibold transition ${
                statusFilter === tab.id
                  ? "bg-indigo-50 text-indigo-800 ring-1 ring-indigo-200/80 shadow-xs"
                  : "text-slate-600 hover:bg-slate-100 hover:text-slate-900"
              }`}
            >
              {tab.label}
            </button>
          ))}
        </div>
      </div>

      {pdfError && (
        <div role="alert" className="rounded-xl border border-amber-200 bg-amber-50 px-4 py-3 text-xs font-semibold text-amber-900">
          {pdfError}
        </div>
      )}

      {/* Medication Safety Alert Box */}
      <div className="rounded-2xl border border-amber-200/70 bg-amber-50/50 p-4 text-xs text-amber-900 leading-relaxed flex items-start gap-3">
        <ShieldAlert className="h-5 w-5 text-amber-600 shrink-0 mt-0.5" />
        <div>
          <span className="font-bold">Medication Safety Guidelines: </span>
          Always follow the exact dosage and frequency prescribed by your physician. Do not discontinue antibiotics prematurely or adjust dosages without medical supervision. In case of unexpected side effects or allergies, contact your doctor or visit Emergency Support immediately.
        </div>
      </div>

      {/* Prescription Cards List */}
      {prescriptionsQuery.isError ? (
        <div className="rounded-2xl border border-rose-200 bg-rose-50 p-6 text-center space-y-3" role="alert">
          <AlertTriangle className="mx-auto h-8 w-8 text-rose-500" />
          <p className="text-sm font-semibold text-rose-800">Unable to load prescriptions from the server.</p>
          <p className="text-xs text-rose-600">Please verify your connection and try again.</p>
          <button
            type="button"
            onClick={() => void prescriptionsQuery.refetch()}
            className="inline-flex items-center gap-1.5 rounded-lg bg-rose-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-rose-700 transition"
          >
            Retry
          </button>
        </div>
      ) : prescriptionsQuery.isLoading ? (
        <div className="grid gap-4 md:grid-cols-2">
          <Skeleton className="h-52 rounded-2xl" />
          <Skeleton className="h-52 rounded-2xl" />
        </div>
      ) : filteredPrescriptions.length === 0 ? (
        <EmptyState
          title="No prescriptions found"
          body={search ? "No prescriptions match your search keyword." : "You have no prescriptions on record right now."}
          action={
            <Link
              href="/patient/doctors"
              className="inline-flex items-center gap-2 rounded-xl bg-sky-600 px-4 py-2 text-xs font-semibold text-white hover:bg-sky-700"
            >
              <Stethoscope className="h-4 w-4" /> Book Doctor Consultation
            </Link>
          }
        />
      ) : (
        <div className="grid gap-6 md:grid-cols-2">
          {filteredPrescriptions.map((rx) => {
            const isActive = rx.status.toUpperCase() === "ACTIVE";
            return (
              <div
                key={rx.id}
                className="rounded-2xl border border-slate-200/80 bg-white p-6 shadow-xs hover:border-slate-300 hover:shadow-md transition flex flex-col justify-between"
              >
                <div>
                  <div className="flex items-start justify-between gap-3 pb-4 border-b border-slate-100">
                    <div className="flex items-center gap-3">
                      <div className="grid h-10 w-10 place-items-center rounded-xl bg-indigo-50 text-indigo-600 border border-indigo-100">
                        <Pill className="h-5 w-5" />
                      </div>
                      <div>
                        <h3 className="text-base font-bold text-slate-900">
                          Prescription #{rx.id.slice(0, 8).toUpperCase()}
                        </h3>
                        <p className="text-xs text-slate-500">
                          Prescribed by Dr. {rx.doctorName || "Clinician"}
                        </p>
                      </div>
                    </div>
                    <span
                      className={`rounded-full px-3 py-1 text-xs font-semibold ${
                        isActive
                          ? "bg-emerald-50 text-emerald-800 border border-emerald-200"
                          : "bg-slate-100 text-slate-700"
                      }`}
                    >
                      {rx.status.toUpperCase()}
                    </span>
                  </div>

                  {/* Medicines List */}
                  <div className="mt-4 space-y-3">
                    <p className="text-[11px] font-bold uppercase tracking-wider text-slate-500">
                      Prescribed Medications ({rx.items?.length ?? 0})
                    </p>

                    <div className="space-y-2.5">
                      {rx.items?.map((item, idx) => (
                        <div
                          key={item.id || idx}
                          className="rounded-xl border border-slate-100 bg-slate-50/70 p-3.5 space-y-1.5"
                        >
                          <div className="flex items-center justify-between">
                            <span className="text-sm font-bold text-slate-900">
                              {item.medicineName || "Prescribed Medicine"}
                            </span>
                            {item.dosage && (
                              <span className="rounded-md bg-white px-2 py-0.5 text-xs font-semibold text-slate-700 border border-slate-200">
                                {item.dosage}
                              </span>
                            )}
                          </div>

                          <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-slate-600">
                            {item.frequency && (
                              <span className="inline-flex items-center gap-1">
                                <Clock className="h-3 w-3 text-indigo-500" />
                                {item.frequency}
                              </span>
                            )}
                            {item.duration && (
                              <span className="inline-flex items-center gap-1">
                                <Calendar className="h-3 w-3 text-sky-500" />
                                Duration: {item.duration}
                              </span>
                            )}
                            {item.route && (
                              <span className="text-slate-500">Route: {item.route}</span>
                            )}
                          </div>

                          {item.instructions && (
                            <p className="text-[11px] text-slate-500 italic pt-1 border-t border-slate-200/50">
                              Note: {item.instructions}
                            </p>
                          )}
                        </div>
                      ))}
                    </div>
                  </div>

                  {rx.notes && (
                    <div className="mt-4 rounded-xl bg-slate-50 p-3 text-xs text-slate-700">
                      <span className="font-semibold text-slate-800">Doctor&apos;s Advice: </span>
                      {rx.notes}
                    </div>
                  )}

                  {rx.verificationToken && rx.status.toUpperCase() === "ACTIVE" && (
                    <button
                      type="button"
                      onClick={() => {
                        setSelectedTokenRx(rx);
                        setCopied(false);
                      }}
                      className="mt-3 inline-flex w-full items-center justify-center gap-1.5 rounded-xl border border-indigo-200 bg-indigo-50/70 px-3 py-2 text-xs font-semibold text-indigo-700 hover:bg-indigo-100 transition"
                    >
                      <QrCode className="h-3.5 w-3.5" />
                      Show Digital Verification Token / QR
                    </button>
                  )}
                </div>

                <div className="mt-6 pt-4 border-t border-slate-100 flex flex-wrap items-center justify-between gap-2 text-xs text-slate-500">
                  <div className="flex items-center gap-1.5">
                    <ShieldCheck className="h-4 w-4 text-teal-600" />
                    <span>
                      {rx.issuedAt ? `Issued on ${new Date(rx.issuedAt).toLocaleDateString()}` : "Valid prescription"}
                    </span>
                  </div>
                  <div className="flex items-center gap-3">
                    <button
                      type="button"
                      disabled={downloadingId === rx.id}
                      onClick={() => void handleDownloadRxPdf(rx.id)}
                      className="inline-flex items-center gap-1 rounded-lg border border-slate-200 px-2.5 py-1 text-[11px] font-semibold text-slate-700 hover:bg-slate-50 disabled:opacity-50"
                    >
                      <Download className="h-3 w-3" />
                      {downloadingId === rx.id ? "Downloading..." : "Signed PDF"}
                    </button>
                    <Link
                      href="/patient/assistant"
                      className="font-semibold text-sky-700 hover:text-sky-800 hover:underline"
                    >
                      Ask AI about this rx →
                    </Link>
                  </div>
                </div>
              </div>
            );
          })}
        </div>
      )}
      {/* Verification Token Modal */}
      <Modal
        open={Boolean(selectedTokenRx)}
        onClose={() => setSelectedTokenRx(null)}
        title="Prescription Verification Token"
      >
        {selectedTokenRx && (
          <div className="space-y-4">
            <p className="text-xs text-slate-600">
              Present this tamper-proof verification token to any affiliated pharmacy to verify and dispense your digital prescription securely.
            </p>
            <div className="rounded-xl border border-slate-200 bg-slate-50 p-3">
              <div className="flex items-center justify-between pb-2 mb-2 border-b border-slate-200/60 text-xs">
                <span className="font-semibold text-slate-700">Prescription #{selectedTokenRx.id.slice(0, 8).toUpperCase()}</span>
                <span className="text-slate-500">Dr. {selectedTokenRx.doctorName || "Clinician"}</span>
              </div>
              <div className="font-mono text-[11px] text-slate-800 break-all bg-white p-2.5 rounded-lg border border-slate-200 select-all">
                {selectedTokenRx.verificationToken}
              </div>
            </div>
            <div className="flex items-center justify-end gap-2 pt-2">
              <button
                type="button"
                onClick={() => {
                  if (selectedTokenRx.verificationToken) {
                    navigator.clipboard.writeText(selectedTokenRx.verificationToken);
                    setCopied(true);
                    setTimeout(() => setCopied(false), 2000);
                  }
                }}
                className="inline-flex items-center gap-1.5 rounded-xl bg-indigo-600 px-4 py-2 text-xs font-semibold text-white shadow-xs hover:bg-indigo-700 transition"
              >
                {copied ? <Check className="h-3.5 w-3.5" /> : <Copy className="h-3.5 w-3.5" />}
                {copied ? "Copied!" : "Copy Token"}
              </button>
              <button
                type="button"
                onClick={() => setSelectedTokenRx(null)}
                className="rounded-xl border border-slate-200 bg-white px-4 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-50 transition"
              >
                Close
              </button>
            </div>
          </div>
        )}
      </Modal>
    </div>
  );
}
