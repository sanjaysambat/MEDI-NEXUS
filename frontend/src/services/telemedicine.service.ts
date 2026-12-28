import { authApi } from "@/lib/api";

type ApiResult<T> = { success: boolean; data: T; message: string };
type PageResult<T> = {
  success: boolean;
  data: T[];
  meta: { page: number; limit: number; total: number };
};

export interface TelemedicineAppointment {
  appointmentId: string;
  appointmentStatus: string;
  appointmentType: string;
  scheduledStart: string;
  scheduledEnd: string;
  patientName: string | null;
  doctorName: string;
  doctorSpecialty: string;
  hospitalName: string | null;
  sessionId: string | null;
  sessionStatus: string | null;
}

export interface TelemedicineSession {
  id: string;
  appointmentId: string;
  patientName: string | null;
  doctorName: string;
  doctorSpecialty: string;
  hospitalName: string | null;
  status: string;
  provider: string;
  mediaAvailable: boolean;
  scheduledStart: string;
  scheduledEnd: string;
  actualStart: string | null;
  actualEnd: string | null;
  durationSeconds: number | null;
  conversationId: string | null;
  clinicalNoteAvailable: boolean;
}

export interface IceServerConfig {
  urls: string | string[];
  username?: string;
  credential?: string;
}

export interface TelemedicineProviderStatus {
  configured: boolean;
  provider: string;
  mediaAvailable: boolean;
  mediaPlaneStatus?: string;
  attachmentsAvailable: boolean;
  realtimeTransport: string;
  signalingStatus?: string;
  stunConfigured?: boolean;
  stunStatus?: string;
  turnConfigured?: boolean;
  turnStatus?: string;
  recordingStatus?: string;
  transcriptionStatus?: string;
  postCallSummaryStatus?: string;
  externalProviderStatus?: string;
  iceServers?: IceServerConfig[];
  limitations: string[];
  disclaimer?: string;
}

export interface TelemedicineIceConfig {
  sessionId: string;
  iceServers: IceServerConfig[];
  iceTransportPolicy: "all" | "relay";
  stunConfigured: boolean;
  stunStatus: string;
  turnConfigured: boolean;
  turnStatus: string;
  credentialType: "none" | "ephemeral_hmac" | "static_env";
  ttlSeconds?: number | null;
  expiresAt?: string | null;
  notice: string;
}

export interface Conversation {
  id: string;
  appointmentId: string;
  sessionId: string | null;
  patientName: string | null;
  doctorName: string;
  doctorSpecialty: string;
  lastMessage: string | null;
  unreadCount: number;
  updatedAt: string;
}

export interface TelemedicineMessage {
  id: string;
  conversationId: string;
  senderUserId: string;
  messageType: "TEXT";
  body: string;
  createdAt: string;
  readByRecipient: boolean;
}

export interface TelemedicineMessagePage {
  items: TelemedicineMessage[];
  nextBefore: string | null;
  hasMore: boolean;
}

export interface TelemedicineClinicalNote {
  id: string;
  sessionId: string;
  appointmentId: string;
  chiefComplaint: string | null;
  symptoms: string | null;
  observations: string | null;
  assessment: string | null;
  plan: string | null;
  followUp: string | null;
  authoredByUserId: string;
  createdAt: string;
  updatedAt: string;
}

export interface TelemedicineJoinInfo {
  sessionId: string;
  roomId: string;
  role: string;
  authorized: boolean;
  mediaProvider: string;
  mediaPlaneStatus?: string;
  iceServers?: IceServerConfig[];
  stunConfigured?: boolean;
  stunStatus?: string;
  turnConfigured?: boolean;
  turnStatus?: string;
  signalingTransport?: string;
  signalingEndpoint: string;
  signalingToken?: string;
  notice?: string;
}

export const telemedicineService = {
  providerStatus: async () =>
    (await authApi<ApiResult<TelemedicineProviderStatus>>(
      "/api/v1/telemedicine/provider-status",
    )).data,
  appointments: async () =>
    (await authApi<PageResult<TelemedicineAppointment>>(
      "/api/v1/telemedicine/appointments?limit=100",
    )).data,
  sessions: async () =>
    (await authApi<PageResult<TelemedicineSession>>(
      "/api/v1/telemedicine/my-sessions?limit=100",
    )).data,
  createSession: async (appointmentId: string) =>
    (await authApi<ApiResult<TelemedicineSession>>("/api/v1/telemedicine/sessions", {
      method: "POST",
      body: JSON.stringify({ appointmentId }),
    })).data,
  session: async (id: string) =>
    (await authApi<ApiResult<TelemedicineSession>>(
      `/api/v1/telemedicine/sessions/${id}`,
    )).data,
  joinSession: async (id: string) =>
    (await authApi<ApiResult<TelemedicineJoinInfo>>(
      `/api/v1/telemedicine/sessions/${id}/join`,
      { method: "POST" },
    )).data,
  iceConfig: async (id: string) =>
    (await authApi<ApiResult<TelemedicineIceConfig>>(
      `/api/v1/telemedicine/sessions/${id}/ice-config`,
    )).data,
  endSession: async (id: string) =>
    (await authApi<ApiResult<TelemedicineSession>>(
      `/api/v1/telemedicine/sessions/${id}/end`,
      { method: "POST" },
    )).data,
  clinicalNote: async (id: string) =>
    (await authApi<ApiResult<TelemedicineClinicalNote | null>>(
      `/api/v1/telemedicine/sessions/${id}/clinical-note`,
    )).data,
  saveClinicalNote: async (
    id: string,
    note: Omit<
      TelemedicineClinicalNote,
      "id" | "sessionId" | "appointmentId" | "authoredByUserId" | "createdAt" | "updatedAt"
    >,
  ) =>
    (await authApi<ApiResult<TelemedicineClinicalNote>>(
      `/api/v1/telemedicine/sessions/${id}/clinical-note`,
      { method: "PUT", body: JSON.stringify(note) },
    )).data,
  conversations: async () =>
    (await authApi<PageResult<Conversation>>("/api/v1/telemedicine/conversations?limit=100")).data,
  createConversation: async (appointmentId: string) =>
    (await authApi<ApiResult<Conversation>>("/api/v1/telemedicine/conversations", {
      method: "POST",
      body: JSON.stringify({ appointmentId }),
    })).data,
  messages: async (conversationId: string, before?: string) => {
    const query = new URLSearchParams({ limit: "50" });
    if (before) query.set("before", before);
    return (await authApi<ApiResult<TelemedicineMessagePage>>(
      `/api/v1/telemedicine/conversations/${conversationId}/messages?${query}`,
    )).data;
  },
  sendMessage: async (conversationId: string, body: string, clientMessageId: string) =>
    (await authApi<ApiResult<TelemedicineMessage>>(
      `/api/v1/telemedicine/conversations/${conversationId}/messages`,
      {
        method: "POST",
        body: JSON.stringify({ body, clientMessageId }),
      },
    )).data,
  markRead: async (conversationId: string) =>
    authApi<ApiResult<{ conversationId: string; readAt: string }>>(
      `/api/v1/telemedicine/conversations/${conversationId}/read`,
      { method: "POST" },
    ),
};
