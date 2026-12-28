import { authApi, fetchWithSession } from "@/lib/api";

export type VaultDocumentCategory =
  | "LAB_REPORT"
  | "PRESCRIPTION"
  | "MEDICAL_RECORD"
  | "DISCHARGE_SUMMARY"
  | "CLINICAL_DOCUMENT"
  | "DIAGNOSIS"
  | "UNCLASSIFIED";

export interface VaultDocument {
  id: string;
  patientId?: string | null;
  medicalRecordId?: string | null;
  documentType: VaultDocumentCategory | string;
  fileName: string;
  mimeType?: string | null;
  fileSize?: number | null;
  checksum?: string | null;
  uploadedBy?: string | null;
  uploadedAt?: string | null;
  status: string;
  reportId?: string | null;
  reportType?: string | null;
  signatureScheme?: string | null;
  pkiDigitalSignatureAvailable: boolean;
  integritySealPresent: boolean;
  createdAt?: string | null;
}

export interface DocumentIntegrityResult {
  documentId: string;
  reportId?: string | null;
  orderId?: string | null;
  prescriptionId?: string | null;
  status: string;
  verified: boolean;
  integrityStatus: string;
  encryptionAlgorithm: string;
  signatureScheme: string;
  pkiDigitalSignatureAvailable: boolean;
  schemeNotice: string;
  recordedSha256?: string | null;
  actualSha256?: string | null;
  recordedDataSha256?: string | null;
  actualDataSha256?: string | null;
  hmacSealValid?: boolean | null;
  pdfChecksumValid: boolean;
  suppliedFileMatch?: boolean | null;
  reviewedBy?: string | null;
  verifiedByName?: string | null;
  reviewedAt?: string | null;
  failureReasons: string[];
  verifiedCheckedAt: string;
}

const normalizeDoc = (d: any): VaultDocument => ({
  id: String(d.id),
  patientId: d.patientId ?? d.patient_id ?? null,
  medicalRecordId: d.medicalRecordId ?? d.medical_record_id ?? null,
  documentType: d.documentType ?? d.document_type ?? "CLINICAL_DOCUMENT",
  fileName: d.fileName ?? d.file_name ?? "medical-document",
  mimeType: d.mimeType ?? d.mime_type ?? null,
  fileSize: d.fileSize ?? d.file_size ?? null,
  checksum: d.checksum ?? null,
  uploadedBy: d.uploadedBy ?? d.uploaded_by ?? null,
  uploadedAt: d.uploadedAt ?? d.uploaded_at ?? null,
  status: d.status ?? "ACTIVE",
  reportId: d.reportId ?? d.report_id ?? null,
  reportType: d.reportType ?? d.report_type ?? null,
  signatureScheme: d.signatureScheme ?? d.signature_scheme ?? null,
  pkiDigitalSignatureAvailable: Boolean(d.pkiDigitalSignatureAvailable ?? d.pki_digital_signature_available ?? false),
  integritySealPresent: Boolean(d.integritySealPresent ?? d.integrity_seal_present ?? false),
  createdAt: d.createdAt ?? d.created_at ?? null,
});

async function fetchAuthorizedBinary(path: string): Promise<{ blob: Blob; filename: string; sha256: string | null }> {
  const response = await fetchWithSession(path);
  if (!response.ok) {
    let msg = "Access denied. The patient's consent is missing, expired, or revoked.";
    try {
      const payload = await response.json();
      msg = payload?.error?.message || payload?.detail || msg;
    } catch {
      // Fallback
    }
    throw new Error(msg);
  }
  const blob = await response.blob();
  const disp = response.headers.get("Content-Disposition") || "";
  const match = disp.match(/filename="?([^"]+)"?/i);
  const filename = match?.[1] || "medical-document.pdf";
  const sha256 =
    response.headers.get("X-Content-SHA256") ||
    response.headers.get("X-Report-SHA256") ||
    response.headers.get("X-Prescription-SHA256");
  return { blob, filename, sha256 };
}

export const documentsService = {
  list: async (params?: { patientId?: string; documentType?: string; medicalRecordId?: string }): Promise<VaultDocument[]> => {
    const q = new URLSearchParams();
    if (params?.patientId) q.set("patient_id", params.patientId);
    if (params?.documentType) q.set("document_type", params.documentType);
    if (params?.medicalRecordId) q.set("medical_record_id", params.medicalRecordId);
    const qs = q.toString();
    const res = await authApi<any>(`/api/v1/documents${qs ? `?${qs}` : ""}`);
    const raw = (res.items ?? res.data ?? (Array.isArray(res) ? res : [])) as any[];
    return raw.map(normalizeDoc);
  },

  getMetadata: async (documentId: string): Promise<VaultDocument> => {
    const res = await authApi<any>(`/api/v1/documents/${documentId}`);
    return normalizeDoc(res.data ?? res);
  },

  upload: async (
    file: File,
    opts?: { documentType?: VaultDocumentCategory; patientId?: string; medicalRecordId?: string },
  ): Promise<VaultDocument> => {
    const form = new FormData();
    form.append("file", file);
    if (opts?.documentType) form.append("document_type", opts.documentType);
    if (opts?.patientId) form.append("patient_id", opts.patientId);
    if (opts?.medicalRecordId) form.append("medical_record_id", opts.medicalRecordId);

    const response = await fetchWithSession("/api/v1/documents", {
      method: "POST",
      body: form,
    });
    const payload = await response.json().catch(() => null);
    if (!response.ok) {
      throw new Error(payload?.error?.message || payload?.detail || `Upload failed (${response.status})`);
    }
    return normalizeDoc(payload?.data ?? payload);
  },

  verify: async (documentId: string, expectedSha256?: string): Promise<DocumentIntegrityResult> => {
    const qs = expectedSha256 ? `?expected_sha256=${encodeURIComponent(expectedSha256)}` : "";
    const res = await authApi<any>(`/api/v1/documents/${documentId}/verify${qs}`);
    return (res.data ?? res) as DocumentIntegrityResult;
  },

  preview: async (documentId: string): Promise<{ objectUrl: string; filename: string; sha256: string | null }> => {
    const { blob, filename, sha256 } = await fetchAuthorizedBinary(`/api/v1/documents/${documentId}/preview`);
    const objectUrl = window.URL.createObjectURL(blob);
    return { objectUrl, filename, sha256 };
  },

  download: async (documentId: string): Promise<void> => {
    const { blob, filename } = await fetchAuthorizedBinary(`/api/v1/documents/${documentId}/download`);
    const url = window.URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    a.remove();
    window.URL.revokeObjectURL(url);
  },
};
