import { authApi } from "@/lib/api";

export interface IntegrationHealthItem {
  integrationKey?: string;
  integration_key?: string;
  status: string;
  totalRequests?: number;
  total_requests?: number;
  failedRequests?: number;
  failed_requests?: number;
  retryCount?: number;
  retry_count?: number;
  avgLatencyMs?: number | null;
  avg_latency_ms?: number | null;
  lastLatencyMs?: number | null;
  last_latency_ms?: number | null;
  lastErrorSummary?: string | null;
  last_error_summary?: string | null;
  configRequirements?: string | null;
  config_requirements?: string | null;
}

export interface IntegrationObservabilitySummary {
  checkedAt?: string;
  checked_at?: string;
  redisPool?: Record<string, unknown>;
  redis_pool?: Record<string, unknown>;
  jobQueue?: Record<string, unknown>;
  job_queue?: Record<string, unknown>;
  integrations: IntegrationHealthItem[];
  notice: string;
}

export interface BackgroundJobItem {
  id: string;
  jobType?: string;
  job_type?: string;
  queueName?: string;
  queue_name?: string;
  status: string;
  attempts: number;
  maxAttempts?: number;
  max_attempts?: number;
  lastError?: string | null;
  last_error?: string | null;
}

export interface Hl7ReceiptItem {
  id: string;
  messageControlId?: string;
  message_control_id?: string;
  messageType?: string;
  message_type?: string;
  triggerEvent?: string;
  trigger_event?: string;
  validationStatus?: string;
  validation_status?: string;
  ackCode?: string;
  ack_code?: string;
  ackPayload?: string;
  ack_payload?: string;
  errorsJson?: string[] | null;
  errors_json?: string[] | null;
}

export const integrationsService = {
  getObservabilityHealth: async (): Promise<IntegrationObservabilitySummary> => {
    return authApi<IntegrationObservabilitySummary>("/api/v1/integrations/health");
  },
  listJobs: async (statusFilter?: string): Promise<BackgroundJobItem[]> => {
    const q = statusFilter ? `?status=${encodeURIComponent(statusFilter)}` : "";
    const res = await authApi<BackgroundJobItem[]>(`/api/v1/integrations/jobs${q}`);
    return Array.isArray(res) ? res : [];
  },
  enqueueJob: async (payload: {
    jobType: string;
    queueName?: string;
    idempotencyKey?: string;
    payload?: Record<string, unknown>;
  }): Promise<BackgroundJobItem> => {
    return authApi<BackgroundJobItem>("/api/v1/integrations/jobs", {
      method: "POST",
      body: JSON.stringify({
        job_type: payload.jobType,
        queue_name: payload.queueName || "default",
        idempotency_key: payload.idempotencyKey || null,
        payload: payload.payload || {},
      }),
    });
  },
  processDueJobs: async (): Promise<{
    processed: number;
    completed: number;
    retried: number;
    deadLettered?: number;
    dead_lettered?: number;
  }> => {
    return authApi("/api/v1/integrations/jobs/process", { method: "POST" });
  },
  retryDeadLetterJob: async (jobId: string): Promise<BackgroundJobItem> => {
    return authApi<BackgroundJobItem>(`/api/v1/integrations/jobs/${jobId}/retry-dlq`, {
      method: "POST",
    });
  },
  ingestHl7: async (payload: {
    hospitalId?: string;
    rawMessage: string;
  }): Promise<Hl7ReceiptItem> => {
    return authApi<Hl7ReceiptItem>("/api/v1/integrations/hl7/ingest", {
      method: "POST",
      body: JSON.stringify({
        hospital_id: payload.hospitalId || null,
        raw_message: payload.rawMessage,
      }),
    });
  },
  listHl7Receipts: async (): Promise<Hl7ReceiptItem[]> => {
    const res = await authApi<Hl7ReceiptItem[]>("/api/v1/integrations/hl7/receipts");
    return Array.isArray(res) ? res : [];
  },
  getDicomWebStatus: async (): Promise<Record<string, unknown>> => {
    return authApi("/api/v1/integrations/dicomweb/status");
  },
  qidoSearchStudies: async (): Promise<Record<string, unknown>> => {
    return authApi("/api/v1/integrations/dicomweb/studies/qido");
  },
  getFhirCarePlans: async (patientId: string): Promise<Record<string, unknown>> => {
    return authApi(`/api/v1/interoperability/care-plans/${encodeURIComponent(patientId)}`);
  },
};
