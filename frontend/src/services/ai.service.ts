import { authApi } from "@/lib/api";

type ApiResult<T> = { success: boolean; data: T; message: string };

export type AssistantMode =
  | "GENERAL"
  | "PATIENT_RECORD"
  | "LAB_REPORT"
  | "MEDICATION_INFORMATION"
  | "DOCTOR_CLINICAL_DRAFT";

export interface AIProviderStatus {
  configured: boolean;
  reachable: boolean;
  available?: boolean;
  provider: string;
  baseUrl?: string | null;
  model: string | null;
  selectedModel?: string | null;
  embeddingModel: string | null;
  embeddingDimensions?: number;
  embeddingReady?: boolean;
  chatModelAvailable?: boolean;
  embeddingModelAvailable?: boolean;
  installedModels?: string[];
  retrievalReady: boolean;
  knowledgeRetrievalStatus?: string;
  verifiedKnowledgeDocuments: number;
  verifiedKnowledgeChunks?: number;
  statusDetail?: string;
  limitations: string[];
}

export interface AIConversation {
  id: string;
  topic: string | null;
  mode: AssistantMode;
  status: string;
  contextAppointmentId?: string | null;
  createdAt: string;
  updatedAt: string;
}

export interface AICitation {
  type: string;
  label?: string;
  title?: string;
  sourceUrl?: string;
  publisher?: string;
  sourceType?: string;
  publicationDate?: string | null;
  version?: string;
  sourceId?: string;
  date?: string;
  documentId?: string;
  chunkId?: string;
  chunkIndex?: number;
  relevanceScore?: number;
  passageSnippet?: string;
  snippet?: string;
}

export interface AIMessage {
  id: string;
  sender: "user" | "assistant";
  content: string;
  messageMetadata: {
    citations?: AICitation[];
    responseKind?: string;
    aiGenerated?: boolean;
    clinicalReviewRequired?: boolean;
    requiresClinicianReview?: boolean;
    provider?: string;
    model?: string | null;
    embeddingUsed?: boolean;
    groundingStatus?: string;
    insufficientEvidence?: boolean;
    safetyTriggered?: boolean;
    safetyCategory?: string;
    requiresEscalation?: boolean;
  } | null;
  createdAt: string;
}

export interface AIMessageTurn {
  conversationId: string;
  userMessage: AIMessage;
  assistantMessage: AIMessage;
}

export interface AIKnowledgeDocumentSummary {
  id: string;
  title: string;
  sourceUrl: string;
  sourceType: string;
  publisher: string;
  publicationDate: string | null;
  version: string;
  language: string;
  category: string;
  specialty: string | null;
  trustLevel: string;
  status: string;
  chunkCount: number;
  verifiedAt: string | null;
}

export const aiService = {
  status: async () =>
    (await authApi<ApiResult<AIProviderStatus>>("/api/v1/ai/assistant/status")).data,
  conversations: async () =>
    (await authApi<ApiResult<AIConversation[]>>(
      "/api/v1/ai/assistant/conversations",
    )).data,
  createConversation: async (body: {
    mode: AssistantMode;
    title?: string;
    appointmentId?: string;
  }) =>
    (await authApi<ApiResult<AIConversation>>(
      "/api/v1/ai/assistant/conversations",
      { method: "POST", body: JSON.stringify(body) },
    )).data,
  messages: async (conversationId: string) =>
    (await authApi<ApiResult<AIMessage[]>>(
      `/api/v1/ai/assistant/conversations/${conversationId}/messages`,
    )).data,
  send: async (conversationId: string, content: string) =>
    (await authApi<ApiResult<AIMessageTurn | AIMessage>>(
      `/api/v1/ai/assistant/conversations/${conversationId}/messages`,
      { method: "POST", body: JSON.stringify({ content }) },
    )).data,
  rename: async (conversationId: string, title: string) =>
    (await authApi<ApiResult<AIConversation>>(
      `/api/v1/ai/assistant/conversations/${conversationId}`,
      { method: "PATCH", body: JSON.stringify({ title }) },
    )).data,
  archive: async (conversationId: string) =>
    (await authApi<ApiResult<AIConversation>>(
      `/api/v1/ai/assistant/conversations/${conversationId}/archive`,
      { method: "POST" },
    )).data,
  remove: async (conversationId: string) =>
    authApi<ApiResult<{ status: string; id: string } | { deleted: boolean }>>(
      `/api/v1/ai/assistant/conversations/${conversationId}`,
      { method: "DELETE" },
    ),
  contextConsent: async () =>
    (await authApi<ApiResult<{ consentType?: string; granted: boolean }>>(
      "/api/v1/ai/assistant/context-consent",
    )).data,
  setContextConsent: async (granted: boolean) =>
    (await authApi<ApiResult<{ consentType?: string; granted: boolean }>>(
      "/api/v1/ai/assistant/context-consent",
      { method: "PUT", body: JSON.stringify({ granted }) },
    )).data,
  listKnowledgeDocuments: async (statusFilter?: string) =>
    (await authApi<ApiResult<{ items: AIKnowledgeDocumentSummary[]; total: number }>>(
      `/api/v1/ai/knowledge/documents${statusFilter ? `?status=${encodeURIComponent(statusFilter)}` : ""}`,
    )).data,
};
