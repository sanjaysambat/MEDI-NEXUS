"use client";

import { useState } from "react";
import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import {
  AlertTriangle,
  CalendarCheck2,
  ClipboardList,
  FileCheck2,
  FlaskConical,
  RefreshCw,
} from "lucide-react";
import { appointmentService } from "@/services/appointment.service";
import { criticalValueService } from "@/services/critical-value.service";
import {
  laboratoryService,
  normalizeLabOrderStatus,
  type LabOrder,
} from "@/services/laboratory.service";
import { medicalAIService } from "@/services/medical-ai.service";
import { radiologyService, type ImagingStudy, type ImagingStudyReport } from "@/services/radiology.service";
import {
  BoundaryNotice,
  EnterpriseDataTable,
  KpiCard,
  PageHeader,
  SectionCard,
  StatusPill,
  WorkspaceErrorBoundary,
  type TableColumn,
} from "@/components/ui/enterprise";

export default function DoctorClinicalWorklistPage() {
  const apptsQuery = useQuery({
    queryKey: ["doctor-worklist-appts"],
    queryFn: () => appointmentService.listDoctorAppointments(),
    staleTime: 30_000,
  });

  const labsQuery = useQuery({
    queryKey: ["doctor-worklist-labs"],
    queryFn: () => laboratoryService.listOrders(),
    staleTime: 30_000,
  });

  const pendingAiQuery = useQuery({
    queryKey: ["doctor-worklist-ai"],
    queryFn: medicalAIService.pendingReviews,
    staleTime: 30_000,
  });

  const criticalAlertsQuery = useQuery({
    queryKey: ["doctor-worklist-critical-alerts"],
    queryFn: () => criticalValueService.listAlerts(),
    staleTime: 15_000,
  });

  const imagingQuery = useQuery({
    queryKey: ["doctor-worklist-imaging"],
    queryFn: () => radiologyService.listStudies({ limit: 50 }),
    staleTime: 30_000,
  });

  const [critError, setCritError] = useState<string | null>(null);
  const [resolveNotes, setResolveNotes] = useState<Record<string, string>>({});
  const [selectedImagingReport, setSelectedImagingReport] = useState<ImagingStudyReport | null>(null);
  const [imagingActionError, setImagingActionError] = useState<string | null>(null);
  const [loadingImagingId, setLoadingImagingId] = useState<string | null>(null);

  const handleViewImagingReport = async (study: ImagingStudy) => {
    setLoadingImagingId(study.id);
    setImagingActionError(null);
    try {
      const report = await radiologyService.getStudyReport(study.id);
      setSelectedImagingReport(report);
    } catch (err: any) {
      setImagingActionError(err?.message || "Unable to load signed imaging report.");
    } finally {
      setLoadingImagingId(null);
    }
  };

  const handleDownloadImagingPayload = async (study: ImagingStudy) => {
    setImagingActionError(null);
    try {
      const blob = await radiologyService.downloadDocument(study.documentId);
      const url = window.URL.createObjectURL(blob);
      const a = window.document.createElement("a");
      a.href = url;
      a.download = study.fileName;
      a.click();
      window.URL.revokeObjectURL(url);
    } catch (err: any) {
      setImagingActionError(err?.message || "Unable to download encrypted imaging file.");
    }
  };

  const handleAcknowledgeCritical = async (alertId: string) => {
    setCritError(null);
    try {
      await criticalValueService.acknowledgeAlert(
        alertId,
        "Attending physician reviewed and acknowledged critical laboratory finding.",
      );
      await criticalAlertsQuery.refetch();
    } catch (err: any) {
      setCritError(err?.message || "Failed to acknowledge critical laboratory alert.");
    }
  };

  const handleResolveCritical = async (alertId: string) => {
    const evidence = (resolveNotes[alertId] || "").trim();
    if (evidence.length < 10) {
      setCritError("Resolution evidence must describe clinical action taken (at least 10 characters).");
      return;
    }
    setCritError(null);
    try {
      await criticalValueService.resolveAlert(alertId, evidence);
      setResolveNotes((prev) => ({ ...prev, [alertId]: "" }));
      await criticalAlertsQuery.refetch();
    } catch (err: any) {
      setCritError(err?.message || "Failed to resolve critical laboratory alert.");
    }
  };

  const criticalAlerts = criticalAlertsQuery.data ?? [];

  const pendingAppts = (apptsQuery.data ?? []).filter((a) =>
    ["PENDING", "CONFIRMED", "CHECKED_IN", "IN_PROGRESS", "RESCHEDULED"].includes(a.status),
  );
  const labOrders = labsQuery.data ?? [];
  const pendingAi = pendingAiQuery.data ?? [];

  const labColumns: TableColumn<LabOrder>[] = [
    {
      key: "order",
      header: "Order ID",
      render: (o) => <span className="font-mono text-xs font-semibold">#{o.id.slice(0, 8)}</span>,
    },
    {
      key: "urgency",
      header: "Urgency",
      sortValue: (o) => (o as { urgency?: string }).urgency || "ROUTINE",
      render: (o) => <StatusPill status={(o as { urgency?: string }).urgency || "ROUTINE"} />,
    },
    {
      key: "status",
      header: "Status",
      sortValue: (o) => o.status,
      render: (o) => <StatusPill status={o.status} />,
    },
    {
      key: "createdAt",
      header: "Ordered",
      sortValue: (o) => o.created_at || "",
      render: (o) => (
        <span className="text-xs text-slate-600">
          {o.created_at ? new Date(o.created_at).toLocaleDateString() : "—"}
        </span>
      ),
    },
  ];

  return (
    <WorkspaceErrorBoundary fallbackTitle="Doctor clinical worklist could not be loaded">
      <div className="space-y-6">
        <PageHeader
          eyebrow="Actionable Clinical Inbox"
          title="Clinical Worklist & Diagnostic Orders"
          subtitle="Consolidates active consultations, ordered laboratory diagnostics, and extracted AI documents awaiting practitioner sign-off."
          breadcrumbs={[
            { label: "Doctor Portal", href: "/doctor/dashboard" },
            { label: "Clinical Worklist" },
          ]}
          actions={
            <>
              <button
                type="button"
                onClick={() => {
                  void apptsQuery.refetch();
                  void labsQuery.refetch();
                  void pendingAiQuery.refetch();
                  void criticalAlertsQuery.refetch();
                }}
                className="btn-secondary gap-1.5 text-xs"
              >
                <RefreshCw className="h-3.5 w-3.5" />
                Refresh All
              </button>
              <Link href="/doctor/appointments" className="btn-primary gap-1.5 text-xs">
                <CalendarCheck2 className="h-3.5 w-3.5" />
                Launch Patient Workspace
              </Link>
            </>
          }
        />

        <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
          <KpiCard
            label="Active Consultations"
            value={pendingAppts.length}
            detail="Pending, confirmed, checked-in, or in-progress"
            icon={ClipboardList}
            tone="info"
            loading={apptsQuery.isLoading}
          />
          <KpiCard
            label="Laboratory Orders"
            value={labOrders.length}
            detail="Persisted diagnostic orders"
            icon={FlaskConical}
            tone="warn"
            loading={labsQuery.isLoading}
          />
          <KpiCard
            label="Document / AI Sign-Offs"
            value={pendingAi.length}
            detail="Awaiting clinician verification"
            icon={FileCheck2}
            tone={pendingAi.length > 0 ? "warn" : "neutral"}
            href="/doctor/medical-ai"
            loading={pendingAiQuery.isLoading}
          />
        </div>

        <EnterpriseDataTable
          title="Laboratory Diagnostic Requisitions"
          subtitle="Track active and completed diagnostic orders ordered through MediNexus"
          rows={labOrders}
          columns={labColumns}
          rowKey={(o) => o.id}
          searchPlaceholder="Filter orders by ID or status..."
          searchFilter={(o, q) =>
            o.id.toLowerCase().includes(q) || o.status.toLowerCase().includes(q)
          }
          filterOptions={[
            { label: "Ordered", value: "ORDERED" },
            { label: "In Progress", value: "IN_PROGRESS" },
            { label: "Completed", value: "COMPLETED" },
            { label: "Verified", value: "VERIFIED" },
          ]}
          filterPredicate={(o, f) => normalizeLabOrderStatus(o.status) === f}
          loading={labsQuery.isLoading}
          error={labsQuery.isError}
          onRetry={() => labsQuery.refetch()}
          emptyTitle="No diagnostic laboratory orders found"
          emptyBody="Lab orders created inside a patient's consultation workspace appear here for turnaround tracking."
        />

        <SectionCard
          title={`Critical Laboratory Value Alerts (${criticalAlerts.length})`}
          actions={
            <span className="inline-flex items-center gap-1 text-xs font-semibold text-rose-700">
              <AlertTriangle className="h-3.5 w-3.5" />
              Requires Clinician Acknowledgement &amp; Evidence
            </span>
          }
        >
          {critError && (
            <div role="alert" className="mb-3 rounded-xl border border-rose-200 bg-rose-50 px-3 py-2 text-xs font-semibold text-rose-800">
              {critError}
            </div>
          )}
          {criticalAlertsQuery.isLoading ? (
            <div className="h-16 animate-pulse rounded-lg bg-slate-100" />
          ) : criticalAlerts.length === 0 ? (
            <p className="text-xs text-slate-500">No active critical laboratory alerts assigned to your orders.</p>
          ) : (
            <div className="space-y-3 text-xs">
              {criticalAlerts.map((ca) => (
                <div
                  key={ca.id}
                  className="flex flex-col gap-2 rounded-xl border border-rose-200 bg-rose-50/40 p-3.5 sm:flex-row sm:items-center sm:justify-between"
                >
                  <div>
                    <div className="flex items-center gap-2">
                      <span className="font-bold text-slate-900">
                        {ca.parameterName || ca.parameter_name}: {ca.observedValue || ca.observed_value} {ca.unit || ""}
                      </span>
                      <StatusPill status={ca.status} />
                    </div>
                    <p className="text-slate-600 mt-0.5">
                      Trigger: {ca.triggerDirection || ca.trigger_direction} • Escalation Level {ca.escalationLevel ?? ca.escalation_level ?? 1}
                    </p>
                  </div>
                  <div className="flex flex-wrap items-center gap-2">
                    {ca.status !== "ACKNOWLEDGED" && ca.status !== "RESOLVED" && (
                      <button
                        type="button"
                        onClick={() => void handleAcknowledgeCritical(ca.id)}
                        className="rounded-lg bg-rose-600 px-3 py-1.5 font-semibold text-white hover:bg-rose-700"
                      >
                        Acknowledge
                      </button>
                    )}
                    {ca.status === "ACKNOWLEDGED" && (
                      <>
                        <input
                          type="text"
                          value={resolveNotes[ca.id] || ""}
                          onChange={(e) =>
                            setResolveNotes((prev) => ({ ...prev, [ca.id]: e.target.value }))
                          }
                          placeholder="Clinical resolution evidence (min 10 chars)..."
                          className="rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs"
                        />
                        <button
                          type="button"
                          onClick={() => void handleResolveCritical(ca.id)}
                          className="rounded-lg bg-emerald-600 px-3 py-1.5 font-semibold text-white hover:bg-emerald-700"
                        >
                          Resolve
                        </button>
                      </>
                    )}
                  </div>
                </div>
              ))}
            </div>
          )}
        </SectionCard>

        <SectionCard
          title="Signed & Active Diagnostic Imaging Reports"
          subtitle="Encrypted radiological studies and verified radiologist impressions for your patients"
          actions={
            <button
              type="button"
              onClick={() => void imagingQuery.refetch()}
              className="text-xs font-semibold text-sky-700 hover:underline"
            >
              Refresh Imaging
            </button>
          }
        >
          {imagingActionError && (
            <div role="alert" className="mb-3 rounded-xl border border-rose-200 bg-rose-50 px-3 py-2 text-xs font-semibold text-rose-800">
              {imagingActionError}
            </div>
          )}
          {imagingQuery.isLoading ? (
            <div className="h-16 animate-pulse rounded-lg bg-slate-100" />
          ) : (imagingQuery.data ?? []).length === 0 ? (
            <p className="text-xs text-slate-500">No authorized diagnostic imaging studies found for your patients.</p>
          ) : (
            <div className="space-y-2 text-xs">
              {(imagingQuery.data ?? []).slice(0, 10).map((study) => (
                <div
                  key={study.id}
                  className="flex flex-col gap-2 rounded-xl border border-slate-200 bg-slate-50/50 p-3 sm:flex-row sm:items-center sm:justify-between"
                >
                  <div>
                    <div className="flex items-center gap-2">
                      <span className="font-bold text-slate-900">{study.fileName}</span>
                      <StatusPill status={study.modality} tone="info" />
                      <StatusPill status={study.status} />
                    </div>
                    <p className="text-slate-600 mt-0.5">
                      Body Site: {study.bodySite || "Standard"} • Study #{study.id.slice(0, 8)}
                    </p>
                  </div>
                  <div className="flex items-center gap-2">
                    <button
                      type="button"
                      disabled={loadingImagingId === study.id}
                      onClick={() => void handleViewImagingReport(study)}
                      className="rounded-lg bg-sky-600 px-3 py-1.5 font-semibold text-white hover:bg-sky-700 disabled:opacity-50"
                    >
                      {loadingImagingId === study.id ? "Loading..." : "View Signed Report"}
                    </button>
                    <button
                      type="button"
                      onClick={() => void handleDownloadImagingPayload(study)}
                      className="rounded-lg border border-slate-200 bg-white px-3 py-1.5 font-semibold text-slate-700 hover:bg-slate-50"
                    >
                      Download Scan
                    </button>
                  </div>
                </div>
              ))}
            </div>
          )}

          {selectedImagingReport && (
            <div className="mt-4 rounded-xl border border-sky-200 bg-sky-50/40 p-4 space-y-2 text-xs">
              <div className="flex items-center justify-between">
                <h4 className="font-bold text-slate-900">
                  {selectedImagingReport.modality} Diagnostic Report ({selectedImagingReport.verificationStatus})
                </h4>
                <button
                  type="button"
                  onClick={() => setSelectedImagingReport(null)}
                  className="text-slate-500 hover:text-slate-800 font-semibold"
                >
                  Close
                </button>
              </div>
              <p className="font-semibold text-slate-800">{selectedImagingReport.impression}</p>
              {selectedImagingReport.clinicianNotes && (
                <p className="text-slate-700 bg-white rounded-lg border border-slate-200 p-2.5">
                  {selectedImagingReport.clinicianNotes}
                </p>
              )}
              <p className="text-[11px] text-slate-500 italic">{selectedImagingReport.disclaimer}</p>
            </div>
          )}
        </SectionCard>

        <SectionCard
          title="Documents Awaiting Practitioner Review"
          actions={
            <Link href="/doctor/medical-ai" className="text-xs font-semibold text-sky-700 hover:underline">
              Open Document Verification
            </Link>
          }
        >
          {pendingAiQuery.isLoading ? (
            <div className="h-20 animate-pulse rounded-lg bg-slate-100" />
          ) : pendingAi.length === 0 ? (
            <p className="text-xs text-slate-500">All uploaded clinical AI extraction tasks are reviewed.</p>
          ) : (
            <ul className="divide-y divide-slate-100 text-xs">
              {pendingAi.map((item) => (
                <li key={item.id} className="flex items-center justify-between py-2.5">
                  <span className="font-medium text-slate-900">{item.fileName}</span>
                  <Link href="/doctor/medical-ai" className="font-semibold text-sky-700 hover:underline">
                    Review Extraction
                  </Link>
                </li>
              ))}
            </ul>
          )}
        </SectionCard>

        <BoundaryNotice
          tone="neutral"
          title="Order & Prescription Safety Workflow"
          message="Prescriptions, laboratory requisitions, and clinical encounter notes are authored from each patient's consultation chart under Doctor Appointments to guarantee encounter context and allergy validation."
        />
      </div>
    </WorkspaceErrorBoundary>
  );
}
