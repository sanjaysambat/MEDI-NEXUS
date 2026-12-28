import { authApi } from "@/lib/api";

export type ConsentScope =
  | "ALL"
  | "LAB_REPORT"
  | "PRESCRIPTION"
  | "MEDICAL_RECORD"
  | "CLINICAL"
  | "DIAGNOSIS";

export interface ConsentRecord {
  id: string;
  patientId: string;
  recipientId: string | null;
  recipientName?: string | null;
  recipientSpecialty?: string | null;
  consentType: ConsentScope | string;
  granted: boolean;
  purpose?: string | null;
  grantedAt?: string | null;
  expiresAt?: string | null;
  revokedAt?: string | null;
  isActive: boolean;
  verificationToken?: string | null;
  createdAt?: string | null;
}

export interface GrantConsentPayload {
  recipientDoctorId: string;
  consentType: ConsentScope;
  purpose?: string;
  durationDays?: number;
}

const normalizeConsent = (c: any): ConsentRecord => ({
  id: String(c.id),
  patientId: String(c.patientId ?? c.patient_id ?? ""),
  recipientId:
    c.recipientDoctorId ?? c.recipient_doctor_id ?? c.recipientId ?? c.recipient_id
      ? String(c.recipientDoctorId ?? c.recipient_doctor_id ?? c.recipientId ?? c.recipient_id)
      : null,
  recipientName:
    c.recipientDoctorName ?? c.recipient_doctor_name ?? c.recipientName ?? c.recipient_name ?? null,
  recipientSpecialty: c.recipientSpecialty ?? c.recipient_specialty ?? null,
  consentType: (c.consentType ?? c.consent_type ?? "ALL") as ConsentScope,
  granted: Boolean(c.granted),
  purpose: c.purpose ?? null,
  grantedAt: c.grantedAt ?? c.granted_at ?? null,
  expiresAt: c.expiresAt ?? c.expires_at ?? null,
  revokedAt: c.revokedAt ?? c.revoked_at ?? null,
  isActive: Boolean(c.isActive ?? c.is_active),
  verificationToken: c.verificationToken ?? c.verification_token ?? null,
  createdAt: c.createdAt ?? c.created_at ?? null,
});

export const consentService = {
  /**
   * List digital consents for the authenticated patient or recipient doctor.
   * Endpoint: GET /api/v1/consent
   */
  list: async (patientId?: string): Promise<ConsentRecord[]> => {
    const qs = patientId ? `?patient_id=${encodeURIComponent(patientId)}` : "";
    const res = await authApi<any>(`/api/v1/consent${qs}`);
    const raw = (res.items ?? res.data ?? (Array.isArray(res) ? res : [])) as any[];
    return raw.map(normalizeConsent);
  },

  /**
   * Retrieve a single consent record.
   * Endpoint: GET /api/v1/consent/{consentId}
   */
  get: async (consentId: string): Promise<ConsentRecord> => {
    const res = await authApi<any>(`/api/v1/consent/${consentId}`);
    return normalizeConsent(res.data ?? res);
  },

  /**
   * Patient grants scope-limited, time-bound consent to a recipient doctor.
   * Endpoint: POST /api/v1/consent
   */
  grant: async (payload: GrantConsentPayload): Promise<ConsentRecord> => {
    const body = {
      recipient_doctor_id: payload.recipientDoctorId,
      consent_type: payload.consentType,
      purpose: payload.purpose || "External clinical consultation",
      duration_days: payload.durationDays ?? 30,
    };
    const res = await authApi<any>("/api/v1/consent", {
      method: "POST",
      body: JSON.stringify(body),
    });
    return normalizeConsent(res.data ?? res);
  },

  /**
   * Patient immediately revokes an active consent.
   * Endpoint: POST /api/v1/consent/{consentId}/revoke
   */
  revoke: async (consentId: string): Promise<ConsentRecord> => {
    const res = await authApi<any>(`/api/v1/consent/${consentId}/revoke`, {
      method: "POST",
    });
    return normalizeConsent(res.data ?? res);
  },

  /**
   * Verify a time-bound consent access token.
   * Endpoint: POST /api/v1/consent/verify-token
   */
  verifyToken: async (token: string): Promise<ConsentRecord> => {
    const res = await authApi<any>("/api/v1/consent/verify-token", {
      method: "POST",
      body: JSON.stringify({ token }),
    });
    return normalizeConsent(res.data ?? res);
  },
};
