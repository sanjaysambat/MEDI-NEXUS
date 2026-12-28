"use client";

import { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AlertTriangle,
  CheckCircle2,
  Download,
  FileCheck,
  FlaskConical,
  RefreshCw,
  ShieldAlert,
  ShieldCheck,
  XCircle,
} from "lucide-react";
import { Button } from "@/components/ui/button";
import { StatusBadge, toneFor } from "@/components/ui/badge";
import { EmptyState, ErrorState } from "@/components/ui/states";
import { Skeleton } from "@/components/ui/skeleton";
import {
  laboratoryService,
  type LabOrder,
  type LabReportMetadata,
  type LabReportVerification,
  type LabResult,
} from "@/services/laboratory.service";
import { criticalValueService } from "@/services/critical-value.service";

type ResultFormValues = Record<
  string,
  { resultValue: string; unit: string; referenceRange: string; status: string }
>;

export default function LaboratoryResultsPage() {
  const queryClient = useQueryClient();
  const [selectedOrderId, setSelectedOrderId] = useState<string>("");
  const [resultForms, setResultForms] = useState<ResultFormValues>({});
  const [validationError, setValidationError] = useState<string | null>(null);
  const [actionSuccess, setActionSuccess] = useState<string | null>(null);
  const [integrityCheck, setIntegrityCheck] = useState<LabReportVerification | null>(null);
  const [isDownloadingPdf, setIsDownloadingPdf] = useState(false);

  // 1. Fetch Diagnostic Orders
  const ordersQuery = useQuery({
    queryKey: ["laboratory-results-orders"],
    queryFn: () => laboratoryService.listOrders(),
    staleTime: 10_000,
  });

  const orders = ordersQuery.data ?? [];
  const selectedOrder = orders.find((o) => o.id === selectedOrderId);

  // 1b. Fetch Report Metadata for Completed Order
  const reportMetadataQuery = useQuery({
    queryKey: ["laboratory-order-report-metadata", selectedOrderId],
    queryFn: () => laboratoryService.getOrderReportMetadata(selectedOrderId),
    enabled: Boolean(selectedOrderId && selectedOrder?.status === "completed"),
    retry: false,
  });

  const orderCriticalAlertsQuery = useQuery({
    queryKey: ["laboratory-order-critical-alerts", selectedOrderId],
    queryFn: () => criticalValueService.listAlerts({ orderId: selectedOrderId }),
    enabled: Boolean(selectedOrderId),
    retry: false,
  });

  // Initialize result forms when an order is selected
  useEffect(() => {
    if (selectedOrder) {
      const initial: ResultFormValues = {};
      for (const res of selectedOrder.results) {
        initial[res.id] = {
          resultValue: res.resultValue || (res as any).result_value || "",
          unit: res.unit || "",
          referenceRange: res.referenceRange || (res as any).reference_range || "",
          status: res.status || "completed",
        };
      }
      setResultForms(initial);
      setValidationError(null);
      setActionSuccess(null);
      setIntegrityCheck(null);
    }
  }, [selectedOrder]);

  // Results submission mutation
  const resultsMutation = useMutation({
    mutationFn: async ({
      orderId,
      results,
    }: {
      orderId: string;
      results: Array<{
        resultId: string;
        resultValue?: string;
        unit?: string;
        referenceRange?: string;
        status?: string;
      }>;
    }) => {
      return laboratoryService.enterResults(orderId, results);
    },
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["laboratory-results-orders"] });
      void queryClient.invalidateQueries({ queryKey: ["laboratory-orders-queue"] });
      void queryClient.invalidateQueries({ queryKey: ["laboratory-order-critical-alerts", selectedOrderId] });
      setActionSuccess("Diagnostic test findings recorded successfully.");
      setValidationError(null);
    },
    onError: (err: any) => {
      setValidationError(err.message || "Failed to record lab test findings.");
    },
  });

  // Report verification, sealed PDF generation & EHR publishing mutation
  const publishMutation = useMutation({
    mutationFn: async (orderId: string) => {
      return laboratoryService.publishReport(orderId);
    },
    onSuccess: (updated) => {
      void queryClient.invalidateQueries({ queryKey: ["laboratory-results-orders"] });
      void queryClient.invalidateQueries({ queryKey: ["laboratory-orders-queue"] });
      void queryClient.invalidateQueries({ queryKey: ["laboratory-order-report-metadata", updated.id] });
      void queryClient.invalidateQueries({ queryKey: ["laboratory-order-critical-alerts", updated.id] });
      setActionSuccess(
        `Diagnostic report verified, PDF generated & sealed, and published to patient EHR (Order #${updated.id.slice(0, 8).toUpperCase()}).`,
      );
      setValidationError(null);
    },
    onError: (err: any) => {
      setValidationError(err.message || "Failed to publish verified diagnostic report.");
    },
  });

  const verifyIntegrityMutation = useMutation({
    mutationFn: async (reportId: string) => {
      return laboratoryService.verifyReportIntegrity(reportId);
    },
    onSuccess: (res) => {
      setIntegrityCheck(res);
      setValidationError(null);
    },
    onError: (err: any) => {
      setValidationError(err.message || "Failed to verify report cryptographic integrity.");
    },
  });

  const handleDownloadPdf = async (orderId: string) => {
    try {
      setIsDownloadingPdf(true);
      setValidationError(null);
      const { blob, filename } = await laboratoryService.downloadOrderReportPdf(orderId);
      laboratoryService.triggerPdfBrowserDownload(blob, filename);
    } catch (err: any) {
      setValidationError(err.message || "Failed to download finalized laboratory report PDF.");
    } finally {
      setIsDownloadingPdf(false);
    }
  };

  const handleSaveResults = (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedOrder) return;

    const payload = selectedOrder.results.map((res) => {
      const f = resultForms[res.id];
      return {
        resultId: res.id,
        resultValue: f?.resultValue ?? "",
        unit: f?.unit || undefined,
        referenceRange: f?.referenceRange || undefined,
        status: f?.status || "completed",
      };
    });

    resultsMutation.mutate({ orderId: selectedOrder.id, results: payload });
  };

  const handleVerifyAndPublish = () => {
    if (!selectedOrder) return;
    setValidationError(null);
    setActionSuccess(null);

    // Validate that all test items have recorded values
    const hasMissing = selectedOrder.results.some((r) => {
      const val = resultForms[r.id]?.resultValue || r.resultValue || (r as any).result_value;
      return !val || val.trim().length === 0;
    });

    if (hasMissing) {
      setValidationError("All test findings must be recorded prior to formal verification and EHR publication.");
      return;
    }

    publishMutation.mutate(selectedOrder.id);
  };

  return (
    <div className="space-y-6">
      {/* Header */}
      <header className="rounded-2xl border border-slate-200/90 bg-white p-6 shadow-xs">
        <div className="flex flex-col gap-3 md:flex-row md:items-center md:justify-between">
          <div>
            <div className="inline-flex items-center gap-1.5 rounded-full bg-sky-50 px-3 py-1 text-xs font-semibold text-sky-800 border border-sky-200/80">
              <FileCheck className="h-3.5 w-3.5 text-sky-700" />
              Analytical Results Entry & Clinical Verification
            </div>
            <h1 className="mt-2 text-2xl font-extrabold text-slate-900 tracking-tight">
              Diagnostic Test Results & Verification
            </h1>
            <p className="mt-1 text-xs text-slate-500">
              Enter structured laboratory findings, standard measurement units, demographic reference ranges, and publish verified reports to patient EHRs.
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

      {validationError && (
        <div className="rounded-2xl border border-rose-200 bg-rose-50 p-4 text-xs text-rose-800 flex items-center gap-2">
          <AlertTriangle className="h-4 w-4 text-rose-600 shrink-0" />
          <span>{validationError}</span>
        </div>
      )}

      {(orderCriticalAlertsQuery.data ?? []).length > 0 && (
        <div className="rounded-2xl border border-rose-300 bg-rose-50 p-4 text-xs text-rose-900 space-y-1">
          <div className="flex items-center gap-2 font-bold">
            <ShieldAlert className="h-4 w-4 text-rose-700 shrink-0" />
            <span>
              Critical-Value Panic Alert(s) Detected ({orderCriticalAlertsQuery.data!.length}) — Clinician Escalation Triggered
            </span>
          </div>
          {orderCriticalAlertsQuery.data!.map((ca) => (
            <p key={ca.id} className="text-[11px] text-rose-800">
              • {ca.parameterName || ca.parameter_name}: {ca.observedValue || ca.observed_value} {ca.unit || ""} ({ca.triggerDirection || ca.trigger_direction}) — Status: <strong>{ca.status}</strong>
            </p>
          ))}
        </div>
      )}

      {/* Main Workspace Layout */}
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
                    setValidationError(null);
                    setActionSuccess(null);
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
                  <span className="text-slate-500">Facility:</span>{" "}
                  <strong>{selectedOrder.laboratoryName || selectedOrder.laboratory_name || "Diagnostic Laboratory"}</strong>
                </div>
                <div>
                  <span className="text-slate-500">Diagnostic Tests:</span>{" "}
                  <span>{selectedOrder.results?.map((r) => r.testName || r.test_name).join(", ") || "Standard"}</span>
                </div>
                <div className="pt-2 border-t border-slate-200/80 flex items-center justify-between">
                  <span className="text-slate-500">Report Readiness:</span>
                  {selectedOrder.status === "completed" ? (
                    <span className="inline-flex items-center gap-1 rounded-full bg-emerald-100 px-2 py-0.5 text-[10px] font-bold text-emerald-800">
                      <ShieldCheck className="h-3 w-3" /> Finalized PDF Ready
                    </span>
                  ) : selectedOrder.status === "cancelled" ? (
                    <span className="rounded-full bg-rose-100 px-2 py-0.5 text-[10px] font-bold text-rose-800">
                      Cancelled
                    </span>
                  ) : selectedOrder.results?.every((r) => Boolean((resultForms[r.id]?.resultValue || r.resultValue || (r as any).result_value || "").trim())) ? (
                    <span className="rounded-full bg-sky-100 px-2 py-0.5 text-[10px] font-bold text-sky-800">
                      Ready to Verify & Finalize
                    </span>
                  ) : (
                    <span className="rounded-full bg-amber-100 px-2 py-0.5 text-[10px] font-bold text-amber-800">
                      Pending Result Values
                    </span>
                  )}
                </div>
              </div>
            )}

            {/* Finalized Report Metadata & Integrity Verification Card */}
            {selectedOrder?.status === "completed" && reportMetadataQuery.data && (
              <div className="rounded-xl border border-emerald-200 bg-emerald-50/50 p-3.5 text-xs space-y-2.5">
                <div className="flex items-center justify-between">
                  <span className="font-bold text-emerald-950 flex items-center gap-1.5">
                    <ShieldCheck className="h-4 w-4 text-emerald-600" />
                    Report Integrity & Seal
                  </span>
                  <span
                    className={`rounded-full px-2 py-0.5 text-[10px] font-bold uppercase ${
                      (reportMetadataQuery.data.integrityStatus || reportMetadataQuery.data.integrity_status) === "VALID"
                        ? "bg-emerald-600 text-white"
                        : "bg-rose-600 text-white"
                    }`}
                  >
                    {reportMetadataQuery.data.integrityStatus || reportMetadataQuery.data.integrity_status}
                  </span>
                </div>

                <div className="space-y-1 text-[11px] text-slate-700">
                  <div>
                    <span className="text-slate-500">Report ID:</span>{" "}
                    <span className="font-mono">{reportMetadataQuery.data.reportId || reportMetadataQuery.data.report_id}</span>
                  </div>
                  {(reportMetadataQuery.data.verifiedByName || reportMetadataQuery.data.verified_by_name) && (
                    <div>
                      <span className="text-slate-500">Verified By:</span>{" "}
                      <strong>{reportMetadataQuery.data.verifiedByName || reportMetadataQuery.data.verified_by_name}</strong>
                    </div>
                  )}
                  {(reportMetadataQuery.data.reviewedAt || reportMetadataQuery.data.reviewed_at) && (
                    <div>
                      <span className="text-slate-500">Verified At:</span>{" "}
                      <span>{new Date((reportMetadataQuery.data.reviewedAt || reportMetadataQuery.data.reviewed_at)!).toLocaleString()}</span>
                    </div>
                  )}
                  {(reportMetadataQuery.data.pdfSha256 || reportMetadataQuery.data.pdf_sha256) && (
                    <div className="break-all">
                      <span className="text-slate-500">PDF SHA-256:</span>{" "}
                      <span className="font-mono text-[10px]">
                        {(reportMetadataQuery.data.pdfSha256 || reportMetadataQuery.data.pdf_sha256)!.slice(0, 24)}…
                      </span>
                    </div>
                  )}
                  <p className="text-[10px] text-slate-500 italic pt-1">
                    {reportMetadataQuery.data.schemeNotice || reportMetadataQuery.data.scheme_notice}
                  </p>
                </div>

                <div className="flex flex-wrap gap-2 pt-1">
                  <Button
                    type="button"
                    size="sm"
                    variant="primary"
                    isLoading={isDownloadingPdf}
                    onClick={() => void handleDownloadPdf(selectedOrder.id)}
                    className="bg-emerald-700 hover:bg-emerald-800 text-white text-xs"
                  >
                    <Download className="mr-1.5 h-3.5 w-3.5" />
                    Download PDF
                  </Button>
                  <Button
                    type="button"
                    size="sm"
                    variant="secondary"
                    isLoading={verifyIntegrityMutation.isPending}
                    onClick={() => {
                      const rid = reportMetadataQuery.data.reportId || reportMetadataQuery.data.report_id;
                      if (rid) verifyIntegrityMutation.mutate(rid);
                    }}
                    className="text-xs"
                  >
                    <ShieldCheck className="mr-1.5 h-3.5 w-3.5" />
                    Verify Integrity
                  </Button>
                </div>

                {integrityCheck && (
                  <div
                    className={`rounded-lg p-2.5 text-[11px] border ${
                      integrityCheck.verified
                        ? "bg-white border-emerald-200 text-emerald-900"
                        : "bg-rose-50 border-rose-200 text-rose-900"
                    }`}
                  >
                    <div className="font-bold flex items-center gap-1">
                      {integrityCheck.verified ? (
                        <CheckCircle2 className="h-3.5 w-3.5 text-emerald-600" />
                      ) : (
                        <ShieldAlert className="h-3.5 w-3.5 text-rose-600" />
                      )}
                      <span>
                        Check Result: {integrityCheck.integrityStatus || integrityCheck.integrity_status}
                      </span>
                    </div>
                    <p className="mt-0.5 text-[10px] text-slate-600">
                      HMAC Seal: {integrityCheck.hmacSealValid || integrityCheck.hmac_seal_valid ? "PASS" : "FAIL"} ·
                      Data Digest: {integrityCheck.dataDigestValid || integrityCheck.data_digest_valid ? "PASS" : "FAIL"} ·
                      PDF Checksum: {integrityCheck.pdfChecksumValid || integrityCheck.pdf_checksum_valid ? "PASS" : "FAIL"}
                    </p>
                  </div>
                )}
              </div>
            )}
          </div>
        </div>

        {/* Right Column: Structured Results Form & Verification */}
        <div className="lg:col-span-7">
          <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs space-y-5">
            <h3 className="text-sm font-bold text-slate-900 border-b border-slate-100 pb-2">
              2. Analytical Findings Entry & Verification
            </h3>

            {!selectedOrder ? (
              <div className="py-12 text-center text-xs text-slate-400">
                Select a diagnostic order from the queue to enter test findings.
              </div>
            ) : selectedOrder.status === "cancelled" ? (
              <div className="py-12 text-center text-xs text-rose-700 bg-rose-50 rounded-xl p-4">
                This diagnostic order is cancelled. Result entry is locked.
              </div>
            ) : (
              <form onSubmit={handleSaveResults} className="space-y-4">
                {selectedOrder.results.map((res) => {
                  const f = resultForms[res.id] || {
                    resultValue: "",
                    unit: "",
                    referenceRange: "",
                    status: "completed",
                  };
                  const isVerified = res.status === "verified";

                  return (
                    <div
                      key={res.id}
                      className="rounded-2xl border border-slate-200/80 bg-slate-50/40 p-4 space-y-3"
                    >
                      <div className="flex items-center justify-between">
                        <strong className="text-xs font-bold text-slate-900">
                          {res.testName || (res as any).test_name || "Diagnostic Test Item"}
                        </strong>
                        <span
                          className={`rounded-full px-2 py-0.5 text-[10px] font-bold uppercase ${
                            isVerified
                              ? "bg-emerald-100 text-emerald-800"
                              : "bg-sky-100 text-sky-800"
                          }`}
                        >
                          {res.status}
                        </span>
                      </div>

                      <div className="grid gap-3 sm:grid-cols-3">
                        <div>
                          <label className="block text-[11px] font-semibold text-slate-600 mb-1">
                            Measured Value *
                          </label>
                          <input
                            type="text"
                            disabled={isVerified}
                            value={f.resultValue}
                            onChange={(e) =>
                              setResultForms({
                                ...resultForms,
                                [res.id]: { ...f, resultValue: e.target.value },
                              })
                            }
                            placeholder="e.g. 13.5, Negative, 98"
                            className="w-full rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs text-slate-800 disabled:bg-slate-100 focus:outline-hidden focus:border-sky-500"
                          />
                        </div>

                        <div>
                          <label className="block text-[11px] font-semibold text-slate-600 mb-1">
                            Unit
                          </label>
                          <input
                            type="text"
                            disabled={isVerified}
                            value={f.unit}
                            onChange={(e) =>
                              setResultForms({
                                ...resultForms,
                                [res.id]: { ...f, unit: e.target.value },
                              })
                            }
                            placeholder="e.g. mg/dL, g/L, %"
                            className="w-full rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs text-slate-800 disabled:bg-slate-100 focus:outline-hidden focus:border-sky-500"
                          />
                        </div>

                        <div>
                          <label className="block text-[11px] font-semibold text-slate-600 mb-1">
                            Reference Range
                          </label>
                          <input
                            type="text"
                            disabled={isVerified}
                            value={f.referenceRange}
                            onChange={(e) =>
                              setResultForms({
                                ...resultForms,
                                [res.id]: { ...f, referenceRange: e.target.value },
                              })
                            }
                            placeholder="e.g. 12.0 - 16.0, Negative"
                            className="w-full rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs text-slate-800 disabled:bg-slate-100 focus:outline-hidden focus:border-sky-500"
                          />
                        </div>
                      </div>
                    </div>
                  );
                })}

                {/* Clinical Boundary Disclaimer */}
                <p className="text-[11px] text-slate-400 italic">
                  MediNexus Laboratory Services: Analytical test findings are recorded and verified by laboratory staff. Definitive clinical diagnoses and treatment regimens remain under the supervision of treating physicians.
                </p>

                {/* Action Buttons */}
                <div className="flex flex-wrap items-center justify-between gap-3 pt-2 border-t border-slate-100">
                  <Button
                    type="submit"
                    variant="secondary"
                    disabled={resultsMutation.isPending || selectedOrder.status === "completed"}
                    isLoading={resultsMutation.isPending}
                  >
                    Save Findings Draft
                  </Button>

                  {selectedOrder.status !== "completed" ? (
                    <Button
                      type="button"
                      variant="primary"
                      disabled={publishMutation.isPending}
                      isLoading={publishMutation.isPending}
                      onClick={handleVerifyAndPublish}
                      className="bg-emerald-600 hover:bg-emerald-700 text-white"
                    >
                      <CheckCircle2 className="mr-1.5 h-4 w-4" />
                      Verify & Finalize PDF Report
                    </Button>
                  ) : (
                    <div className="flex flex-wrap items-center gap-3">
                      <div className="flex items-center gap-1.5 text-xs font-semibold text-emerald-700">
                        <ShieldCheck className="h-4 w-4 text-emerald-600" />
                        Verified & Finalized PDF published to EHR.
                      </div>
                      <Button
                        type="button"
                        size="sm"
                        variant="secondary"
                        isLoading={isDownloadingPdf}
                        onClick={() => void handleDownloadPdf(selectedOrder.id)}
                      >
                        <Download className="mr-1.5 h-3.5 w-3.5" />
                        Download Report PDF
                      </Button>
                    </div>
                  )}
                </div>
              </form>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
