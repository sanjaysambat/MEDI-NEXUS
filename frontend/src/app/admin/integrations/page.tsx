"use client";

import { useCallback, useEffect, useState } from "react";
import { Activity, Cpu, Database, FileCode2, Play, RefreshCw, ShieldAlert } from "lucide-react";
import {
  integrationsService,
  type BackgroundJobItem,
  type Hl7ReceiptItem,
  type IntegrationObservabilitySummary,
} from "@/services/integrations.service";
import {
  KpiCard,
  PageHeader,
  SectionCard,
  StatusPill,
  WorkspaceErrorBoundary,
} from "@/components/ui/enterprise";

const field = (obj: any, camel: string, snake: string) => obj?.[camel] ?? obj?.[snake];

export default function AdminEnterpriseIntegrationsPage() {
  const [health, setHealth] = useState<IntegrationObservabilitySummary | null>(null);
  const [jobs, setJobs] = useState<BackgroundJobItem[]>([]);
  const [receipts, setReceipts] = useState<Hl7ReceiptItem[]>([]);
  const [dicomStatus, setDicomStatus] = useState<Record<string, unknown> | null>(null);
  const [loading, setLoading] = useState(true);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [successMsg, setSuccessMsg] = useState<string | null>(null);

  // HL7 v2 ingestion test bench
  const [hospitalId, setHospitalId] = useState("");
  const [hl7Raw, setHl7Raw] = useState(
    "MSH|^~\\&|HIS_EXT|CENTRAL_LAB|MEDINEXUS|HOSP|20261221120000||ADT^A01|MSG0001|P|2.5\rPID|1||00000000-0000-0000-0000-000000000000||DOE^JOHN||19850101|M",
  );

  const loadAll = useCallback(async () => {
    setLoading(true);
    setErrorMsg(null);
    try {
      const [h, j, r, d] = await Promise.all([
        integrationsService.getObservabilityHealth(),
        integrationsService.listJobs(),
        integrationsService.listHl7Receipts(),
        integrationsService.getDicomWebStatus(),
      ]);
      setHealth(h);
      setJobs(j);
      setReceipts(r);
      setDicomStatus(d);
    } catch (err: any) {
      setErrorMsg(err?.message || "Failed to load enterprise integration observability.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadAll();
  }, [loadAll]);

  const handleProcessJobs = async () => {
    setErrorMsg(null);
    setSuccessMsg(null);
    try {
      const res = await integrationsService.processDueJobs();
      setSuccessMsg(`Processed ${res.processed} jobs (${res.completed} completed, ${res.retried} retried).`);
      await loadAll();
    } catch (err: any) {
      setErrorMsg(err?.message || "Job runner execution failed.");
    }
  };

  const handleIngestHl7 = async (e: React.FormEvent) => {
    e.preventDefault();
    setErrorMsg(null);
    setSuccessMsg(null);
    try {
      const res = await integrationsService.ingestHl7({
        hospitalId: hospitalId || undefined,
        rawMessage: hl7Raw,
      });
      setSuccessMsg(`HL7 receipt ${field(res, "validationStatus", "validation_status")} (ACK: ${field(res, "ackCode", "ack_code")}).`);
      await loadAll();
    } catch (err: any) {
      setErrorMsg(err?.message || "HL7 v2 ingestion failed.");
    }
  };

  const jobQueueMeta = (field(health, "jobQueue", "job_queue") || {}) as Record<string, any>;
  const integrationsList = health?.integrations ?? [];

  return (
    <WorkspaceErrorBoundary fallbackTitle="Enterprise Integrations console encountered an unexpected error">
      <div className="space-y-6">
        <PageHeader
          eyebrow="Phase 21 • Enterprise Integration & Scalability"
          title="Integrations, Background Jobs, HL7 v2 & DICOMweb Observability"
          subtitle="Live Redis pool diagnostics, persistent job queue retries/DLQ, HL7 v2 ACK/NACK receipts, FHIR R4 CarePlan, DICOMweb PACS, and ABDM readiness."
          breadcrumbs={[{ label: "Super Admin", href: "/admin/dashboard" }, { label: "Enterprise Integrations" }]}
          actions={
            <div className="flex flex-wrap gap-2">
              <button
                type="button"
                onClick={() => void handleProcessJobs()}
                className="inline-flex items-center gap-2 rounded-xl bg-gradient-to-r from-[#7000D8] to-[#5600B3] px-4 py-2 text-sm font-semibold text-white"
              >
                <Play className="h-4 w-4" />
                Run Due Jobs
              </button>
              <button
                type="button"
                onClick={() => void loadAll()}
                className="inline-flex items-center gap-2 rounded-xl border border-purple-200 bg-white px-4 py-2 text-sm font-semibold text-[#4B0082]"
              >
                <RefreshCw className="h-4 w-4" />
                Refresh Probes
              </button>
            </div>
          }
        />

        {errorMsg && (
          <div className="flex items-start gap-2 rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">
            <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0" />
            <span>{errorMsg}</span>
          </div>
        )}
        {successMsg && (
          <div className="rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-700">
            {successMsg}
          </div>
        )}

        <div className="grid grid-cols-1 gap-4 sm:grid-cols-4">
          <KpiCard label="Tracked Gateways" value={integrationsList.length} detail="Truthful probe state" icon={Activity} tone="info" />
          <KpiCard label="Pending / Retry Jobs" value={Number(jobQueueMeta.pending ?? 0) + Number(jobQueueMeta.retry_wait ?? 0)} detail={`Backend: ${jobQueueMeta.backend ?? "db"}`} icon={Cpu} tone="warn" />
          <KpiCard label="Dead-Letter Queue" value={Number(jobQueueMeta.dead_letter ?? 0)} detail="Requires admin review" icon={Database} tone="danger" />
          <KpiCard label="HL7 Receipts" value={receipts.length} detail="Deduplicated MSH-10" icon={FileCode2} tone="ok" />
        </div>

        <SectionCard title="External Integration Telemetry (No Fabricated HEALTHY States)" subtitle={health?.notice}>
          {loading ? (
            <p className="text-sm text-[#6B5B8E]">Probing integration endpoints...</p>
          ) : (
            <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
              {integrationsList.map((item) => {
                const key = field(item, "integrationKey", "integration_key");
                return (
                  <div key={key} className="rounded-xl border border-purple-100 bg-purple-50/40 p-4 text-xs space-y-1.5">
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-bold text-[#17132B]">{key}</span>
                      <StatusPill
                        status={item.status}
                        tone={
                          item.status === "HEALTHY"
                            ? "ok"
                            : item.status === "SANDBOX_READY"
                              ? "info"
                              : item.status === "DEGRADED"
                                ? "warn"
                                : "neutral"
                        }
                      />
                    </div>
                    <p className="text-[#5F5282]">
                      Requests: {field(item, "totalRequests", "total_requests") ?? 0} • Failures:{" "}
                      {field(item, "failedRequests", "failed_requests") ?? 0} • Retries:{" "}
                      {field(item, "retryCount", "retry_count") ?? 0}
                    </p>
                    {field(item, "configRequirements", "config_requirements") && (
                      <p className="text-[11px] text-[#6B5B8E]">
                        {field(item, "configRequirements", "config_requirements")}
                      </p>
                    )}
                  </div>
                );
              })}
            </div>
          )}
        </SectionCard>

        <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
          <SectionCard title="HL7 v2 Pipe-Delimited Validator" subtitle="Validates MSH/PID/OBR, patient/hospital ownership & ACK/NACK">
            <form onSubmit={handleIngestHl7} className="space-y-3">
              <input
                required
                placeholder="Target Hospital UUID"
                value={hospitalId}
                onChange={(e) => setHospitalId(e.target.value)}
                className="w-full rounded-xl border border-purple-200 px-3 py-2 text-sm"
              />
              <textarea
                rows={4}
                required
                value={hl7Raw}
                onChange={(e) => setHl7Raw(e.target.value)}
                className="w-full rounded-xl border border-purple-200 px-3 py-2 font-mono text-xs"
              />
              <button
                type="submit"
                className="rounded-xl bg-[#7000D8] px-4 py-2 text-sm font-semibold text-white"
              >
                Validate & Ingest HL7 Message
              </button>
            </form>
          </SectionCard>

          <SectionCard title="DICOMweb / PACS & Background Jobs" subtitle="QIDO-RS, WADO-RS, STOW-RS readiness + job queue">
            {dicomStatus && (
              <div className="mb-3 rounded-xl border border-purple-100 bg-purple-50/40 p-3 text-xs">
                <p className="font-semibold text-[#17132B]">
                  PACS Status: {String(dicomStatus.status)} • Configured: {String(dicomStatus.configured)}
                </p>
                <p className="text-[#5F5282] mt-1">{String(dicomStatus.notice)}</p>
              </div>
            )}
            <div className="space-y-2 max-h-48 overflow-y-auto">
              {jobs.length === 0 ? (
                <p className="text-xs text-[#6B5B8E]">No background jobs queued yet.</p>
              ) : (
                jobs.slice(0, 10).map((j) => (
                  <div key={j.id} className="flex items-center justify-between rounded-lg border border-purple-100 p-2.5 text-xs">
                    <span>
                      {field(j, "jobType", "job_type")} (attempt {j.attempts}/{field(j, "maxAttempts", "max_attempts")})
                    </span>
                    <StatusPill status={j.status} />
                  </div>
                ))
              )}
            </div>
          </SectionCard>
        </div>
      </div>
    </WorkspaceErrorBoundary>
  );
}
