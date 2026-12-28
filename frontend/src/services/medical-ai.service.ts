import { authApi, fetchWithSession } from "@/lib/api";

type ApiResult<T> = { success: boolean; data: T; message: string };

export interface MedicalAIStatus {
  encryptedStorageReady: boolean;
  ocrEngineConfigured: boolean;
  imagingModelConfigured: boolean;
  limitations: string[];
}

export interface MedicalAIJob {
  id: string;
  documentId: string;
  jobType: "OCR" | "IMAGE_ANALYSIS";
  status: "QUEUED" | "PROCESSING" | "COMPLETED" | "FAILED";
  stage: string;
  attempts: number;
  errorCode: string | null;
  createdAt: string;
  updatedAt: string;
}

export interface MedicalDocument {
  id: string;
  fileName: string;
  documentType: string;
  mimeType: string | null;
  fileSize: number | null;
  uploadedAt: string | null;
  status: string;
  isImage: boolean;
  latestJob: MedicalAIJob | null;
}

export interface MedicalOCRData {
  extractedText: string;
  pages: Array<{
    pageNumber: number;
    text: string;
    confidence: number | null;
    engine: string;
    regions: Array<{
      text: string;
      confidence: number | null;
      box: { x: number; y: number; width: number; height: number };
    }>;
  }>;
  language: string;
  engine: string;
  overallConfidence: number | null;
  warnings: string[];
  entities: Array<{
    id: string;
    entityType: string;
    value: string;
    unit: string | null;
    sourcePage: number | null;
    confidence: number | null;
    sourceExcerpt: string;
    verificationStatus: string;
  }>;
}

export interface MedicalAIResult {
  id: string;
  documentId: string;
  resultType: string;
  classification: string;
  summary: string | null;
  status: string;
  modelName: string | null;
  provenance: Record<string, unknown>;
  limitations: string[];
}

export interface MedicalReportSignal {
  label: string;
  value: number;
  unit: string;
  severity: number;
  explanation: string;
}

export interface MedicalReportInsight {
  documentId: string;
  summary: string;
  riskLevel: "LOW" | "MODERATE" | "HIGH";
  confidence: number;
  signals: MedicalReportSignal[];
  followUpQuestions: string[];
  disclaimer: string;
}

export interface MedicalReportChatAnswer {
  answer: string;
  riskLevel: string;
  relevantSignals: string[];
  disclaimer: string;
}

export interface PendingMedicalReview {
  id: string;
  documentId: string;
  fileName: string;
  classification: string;
  summary: string | null;
  createdAt: string;
  status: string;
}

async function downloadError(response: Response): Promise<Error> {
  try {
    const payload = await response.json();
    if (payload?.error?.message) return new Error(payload.error.message);
  } catch {
    // Fall back to a status-based message for non-JSON errors.
  }
  return new Error(`Download failed (${response.status})`);
}

export const medicalAIService = {
  status: async () =>
    (await authApi<ApiResult<MedicalAIStatus>>("/api/v1/medical-ai/status")).data,

  documents: async () =>
    (await authApi<ApiResult<MedicalDocument[]>>("/api/v1/medical-ai/documents")).data,

  upload: async (file: File) => {
    const form = new FormData();
    form.append("document", file);
    return (
      await authApi<ApiResult<MedicalDocument>>("/api/v1/medical-ai/documents", {
        method: "POST",
        body: form,
      })
    ).data;
  },

  process: async (documentId: string) =>
    (
      await authApi<ApiResult<MedicalAIJob>>(
        `/api/v1/medical-ai/documents/${documentId}/process`,
        {
          method: "POST",
          headers: { "Idempotency-Key": crypto.randomUUID() },
        },
      )
    ).data,

  analyzeImage: async (documentId: string) =>
    (
      await authApi<ApiResult<MedicalAIJob>>(
        `/api/v1/medical-ai/images/${documentId}/analyze`,
        {
          method: "POST",
          headers: { "Idempotency-Key": crypto.randomUUID() },
        },
      )
    ).data,

  job: async (jobId: string) =>
    (await authApi<ApiResult<MedicalAIJob>>(`/api/v1/medical-ai/jobs/${jobId}`)).data,

  retry: async (jobId: string) =>
    (
      await authApi<ApiResult<MedicalAIJob>>(
        `/api/v1/medical-ai/jobs/${jobId}/retry`,
        { method: "POST" },
      )
    ).data,

  ocr: async (documentId: string) =>
    (
      await authApi<ApiResult<MedicalOCRData>>(
        `/api/v1/medical-ai/documents/${documentId}/ocr`,
      )
    ).data,

  result: async (documentId: string) =>
    (
      await authApi<ApiResult<MedicalAIResult>>(
        `/api/v1/medical-ai/documents/${documentId}/result`,
      )
    ).data,

  intelligence: async (documentId: string) =>
    (
      await authApi<ApiResult<MedicalReportInsight>>(
        `/api/v1/medical-ai/documents/${documentId}/intelligence`,
      )
    ).data,

  chat: async (documentId: string, question: string) =>
    (
      await authApi<ApiResult<MedicalReportChatAnswer>>(
        `/api/v1/medical-ai/documents/${documentId}/chat`,
        {
          method: "POST",
          body: JSON.stringify({ question }),
        },
      )
    ).data,

  pendingReviews: async () =>
    (
      await authApi<ApiResult<PendingMedicalReview[]>>(
        "/api/v1/medical-ai/reviews/pending",
      )
    ).data,

  review: async (
    resultId: string,
    body: {
      decision: "ACCEPTED" | "REJECTED" | "MODIFIED";
      notes?: string;
      modifications?: Record<string, unknown>;
    },
  ) =>
    (
      await authApi<ApiResult<{ id: string; status: string }>>(
        `/api/v1/medical-ai/results/${resultId}/review`,
        { method: "POST", body: JSON.stringify(body) },
      )
    ).data,

  download: async (documentId: string) => {
    const response = await fetchWithSession(`/api/v1/medical-ai/documents/${documentId}/download`);
    if (!response.ok) throw await downloadError(response);
    return response.blob();
  },
};
