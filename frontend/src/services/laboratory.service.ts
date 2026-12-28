import { authApi, fetchWithSession } from "@/lib/api";

type ApiResponse<T> = { success: boolean; data: T; message?: string };

export interface LabTest {
  id: string;
  laboratoryId?: string | null;
  laboratory_id?: string | null;
  name: string;
  code?: string | null;
  description?: string | null;
  price?: number | null;
  createdAt?: string | null;
}

export interface LabResult {
  id: string;
  labOrderId?: string;
  lab_order_id?: string;
  labTestId?: string;
  lab_test_id?: string;
  testName?: string | null;
  test_name?: string | null;
  resultValue?: string | null;
  result_value?: string | null;
  unit?: string | null;
  referenceRange?: string | null;
  reference_range?: string | null;
  status: string;
  createdAt?: string | null;
}

export interface DiagnosticReport {
  id: string;
  patientId?: string;
  patient_id?: string;
  doctorId?: string | null;
  doctor_id?: string | null;
  documentId?: string | null;
  document_id?: string | null;
  orderId?: string | null;
  order_id?: string | null;
  reportType?: string;
  report_type?: string;
  reportText?: string | null;
  report_text?: string | null;
  status: string;
  reviewedBy?: string | null;
  reviewed_by?: string | null;
  verifiedByName?: string | null;
  verified_by_name?: string | null;
  reviewedAt?: string | null;
  reviewed_at?: string | null;
  createdAt?: string | null;
  created_at?: string | null;
  pdfAvailable?: boolean;
  pdf_available?: boolean;
  pdfSha256?: string | null;
  pdf_sha256?: string | null;
  signatureScheme?: string | null;
  signature_scheme?: string | null;
  integrityStatus?: string | null;
  integrity_status?: string | null;
  laboratoryName?: string | null;
  laboratory_name?: string | null;
  appointmentId?: string | null;
  appointment_id?: string | null;
}

export interface LabReportResultItem {
  id: string;
  labTestId?: string;
  lab_test_id?: string;
  testName?: string;
  test_name?: string;
  testCode?: string | null;
  test_code?: string | null;
  resultValue?: string | null;
  result_value?: string | null;
  unit?: string | null;
  referenceRange?: string | null;
  reference_range?: string | null;
  abnormalIndicator?: string;
  abnormal_indicator?: string;
  status: string;
}

export interface LabReportMetadata {
  reportId?: string;
  report_id?: string;
  orderId?: string;
  order_id?: string;
  patientId?: string;
  patient_id?: string;
  patientName?: string | null;
  patient_name?: string | null;
  doctorId?: string | null;
  doctor_id?: string | null;
  orderingDoctorName?: string | null;
  ordering_doctor_name?: string | null;
  appointmentId?: string | null;
  appointment_id?: string | null;
  laboratoryId?: string | null;
  laboratory_id?: string | null;
  laboratoryName?: string | null;
  laboratory_name?: string | null;
  hospitalId?: string | null;
  hospital_id?: string | null;
  hospitalName?: string | null;
  hospital_name?: string | null;
  documentId?: string | null;
  document_id?: string | null;
  status: string;
  reviewedBy?: string | null;
  reviewed_by?: string | null;
  verifiedByName?: string | null;
  verified_by_name?: string | null;
  verifiedByRole?: string | null;
  verified_by_role?: string | null;
  reviewedAt?: string | null;
  reviewed_at?: string | null;
  generatedAt?: string | null;
  generated_at?: string | null;
  pdfAvailable?: boolean;
  pdf_available?: boolean;
  pdfFilename?: string | null;
  pdf_filename?: string | null;
  pdfSizeBytes?: number | null;
  pdf_size_bytes?: number | null;
  pdfSha256?: string | null;
  pdf_sha256?: string | null;
  dataSha256?: string | null;
  data_sha256?: string | null;
  integritySealPresent?: boolean;
  integrity_seal_present?: boolean;
  signatureScheme?: string;
  signature_scheme?: string;
  pkiDigitalSignatureAvailable?: boolean;
  pki_digital_signature_available?: boolean;
  schemeNotice?: string;
  scheme_notice?: string;
  integrityStatus?: string;
  integrity_status?: string;
  specimenRecorded?: boolean;
  specimen_recorded?: boolean;
  specimenReference?: string | null;
  specimen_reference?: string | null;
  specimenType?: string | null;
  specimen_type?: string | null;
  resultCount?: number;
  result_count?: number;
  abnormalCount?: number;
  abnormal_count?: number;
  results?: LabReportResultItem[];
  downloadUrl?: string | null;
  download_url?: string | null;
}

export interface LabReportVerification {
  reportId?: string;
  report_id?: string;
  orderId?: string | null;
  order_id?: string | null;
  status: string;
  verified: boolean;
  integrityStatus?: string;
  integrity_status?: string;
  signatureScheme?: string;
  signature_scheme?: string;
  pkiDigitalSignatureAvailable?: boolean;
  pki_digital_signature_available?: boolean;
  schemeNotice?: string;
  scheme_notice?: string;
  reviewedBy?: string | null;
  reviewed_by?: string | null;
  verifiedByName?: string | null;
  verified_by_name?: string | null;
  reviewedAt?: string | null;
  reviewed_at?: string | null;
  recordedPdfSha256?: string | null;
  recorded_pdf_sha256?: string | null;
  actualPdfSha256?: string | null;
  actual_pdf_sha256?: string | null;
  recordedDataSha256?: string | null;
  recorded_data_sha256?: string | null;
  actualDataSha256?: string | null;
  actual_data_sha256?: string | null;
  hmacSealValid?: boolean;
  hmac_seal_valid?: boolean;
  dataDigestValid?: boolean;
  data_digest_valid?: boolean;
  pdfChecksumValid?: boolean;
  pdf_checksum_valid?: boolean;
  suppliedFileMatch?: boolean | null;
  supplied_file_match?: boolean | null;
  failureReasons?: string[];
  failure_reasons?: string[];
  verifiedCheckedAt?: string;
  verified_checked_at?: string;
}

export interface LabOrder {
  id: string;
  patientId?: string;
  patient_id?: string;
  doctorId?: string | null;
  doctor_id?: string | null;
  laboratoryId?: string | null;
  laboratory_id?: string | null;
  laboratoryName?: string | null;
  laboratory_name?: string | null;
  status: string;
  orderNotes?: string | null;
  order_notes?: string | null;
  createdAt?: string | null;
  created_at?: string | null;
  results: LabResult[];
}

export interface Laboratory {
  id: string;
  name: string;
  registrationNumber?: string | null;
  registration_number?: string | null;
  address?: string | null;
  city?: string | null;
  state?: string | null;
  phone?: string | null;
  email?: string | null;
  verificationStatus?: string;
  verification_status?: string;
  createdAt?: string | null;
  tests?: LabTest[];
}

export interface CreateLabOrderPayload {
  laboratoryId: string;
  patientId?: string;
  appointmentId?: string;
  testIds: string[];
  orderNotes?: string;
}

export interface SpecimenCollectionPayload {
  specimenType: string;
  collectionNotes?: string;
}

export interface SpecimenCollectionResult {
  order_id: string;
  specimen_type: string;
  status: string;
  collected_at: string;
  notes?: string | null;
}

export function normalizeLabOrderStatus(status?: string | null): string {
  return String(status || "").trim().toUpperCase();
}

export function isLabOrderPending(status?: string | null): boolean {
  const s = normalizeLabOrderStatus(status);
  return s !== "" && !["COMPLETED", "VERIFIED", "CANCELLED"].includes(s);
}

export function isLabOrderCompleted(status?: string | null): boolean {
  const s = normalizeLabOrderStatus(status);
  return s === "COMPLETED" || s === "VERIFIED";
}

export const laboratoryService = {
  /**
   * List registered laboratories catalogue with optional location and verification filters.
   * Endpoint: GET /api/v1/laboratories
   */
  list: async (params?: { city?: string; search?: string; verificationStatus?: string; skip?: number; limit?: number }): Promise<Laboratory[]> => {
    const searchParams = new URLSearchParams();
    if (params?.city) searchParams.append("city", params.city);
    if (params?.search) searchParams.append("search", params.search);
    if (params?.verificationStatus) searchParams.append("verification_status", params.verificationStatus);
    if (params?.skip != null) searchParams.append("skip", String(params.skip));
    if (params?.limit != null) searchParams.append("limit", String(params.limit));
    const qs = searchParams.toString();
    const res = await authApi<any>(`/api/v1/laboratories${qs ? `?${qs}` : ""}`);
    return (res.items ?? res.data ?? (Array.isArray(res) ? res : [])) as Laboratory[];
  },

  /**
   * Alias for listing registered diagnostic laboratories.
   */
  listLaboratories: async (params?: { city?: string; search?: string; verificationStatus?: string; skip?: number; limit?: number }): Promise<Laboratory[]> => {
    return laboratoryService.list(params);
  },

  /**
   * Retrieve a specific laboratory and its available tests.
   * Endpoint: GET /api/v1/laboratories/{laboratoryId}
   */
  get: async (laboratoryId: string): Promise<Laboratory> => {
    const res = await authApi<any>(`/api/v1/laboratories/${laboratoryId}`);
    return (res.data ?? res) as Laboratory;
  },

  /**
   * List tests offered by a specific laboratory.
   * Endpoint: GET /api/v1/laboratories/{laboratoryId}/tests
   */
  listTests: async (laboratoryId: string): Promise<LabTest[]> => {
    const res = await authApi<any>(`/api/v1/laboratories/${laboratoryId}/tests`);
    return (res.items ?? res.data ?? (Array.isArray(res) ? res : [])) as LabTest[];
  },

  /**
   * Search diagnostic tests catalogue across laboratories by name or standard code.
   * Endpoint: GET /api/v1/laboratories/tests
   */
  searchLabTests: async (params?: { search?: string; code?: string; skip?: number; limit?: number }): Promise<LabTest[]> => {
    const q = new URLSearchParams();
    if (params?.search) q.set("search", params.search);
    if (params?.code) q.set("code", params.code);
    if (params?.skip != null) q.set("skip", String(params.skip));
    if (params?.limit != null) q.set("limit", String(params.limit));
    const qs = q.toString();

    const res = await authApi<any>(`/api/v1/laboratories/tests${qs ? `?${qs}` : ""}`);
    return (res.items ?? res.data ?? (Array.isArray(res) ? res : [])) as LabTest[];
  },

  /**
   * Add a diagnostic test to a registered laboratory's catalogue (Lab / Admin).
   * Exact snake_case serialization enforced for Pydantic v2 ConfigDict(extra="forbid").
   * Endpoint: POST /api/v1/laboratories/{laboratoryId}/tests
   */
  createLabTest: async (
    laboratoryId: string,
    payload: { name: string; code?: string; description?: string; price?: number },
  ): Promise<LabTest> => {
    const body: Record<string, any> = {
      name: payload.name.trim(),
    };
    if (payload.code?.trim()) body.code = payload.code.trim();
    if (payload.description?.trim()) body.description = payload.description.trim();
    if (payload.price != null && !Number.isNaN(payload.price)) body.price = Number(payload.price);

    const res = await authApi<any>(`/api/v1/laboratories/${laboratoryId}/tests`, {
      method: "POST",
      body: JSON.stringify(body),
    });
    return (res.data ?? res) as LabTest;
  },

  /**
   * Alias for searching diagnostic laboratory test catalog.
   */
  getTestCatalog: async (params?: { search?: string; code?: string; skip?: number; limit?: number }): Promise<LabTest[]> => {
    return laboratoryService.searchLabTests(params);
  },

  /**
   * List laboratory orders and results for authenticated patient, doctor, or staff.
   * Endpoint: GET /api/v1/diagnostics/orders
   */
  listOrders: async (params?: { patientId?: string; status?: string; laboratoryId?: string; skip?: number; limit?: number } | string): Promise<LabOrder[]> => {
    const searchParams = new URLSearchParams();
    if (typeof params === "string") {
      searchParams.append("patient_id", params);
    } else if (params) {
      if (params.patientId) searchParams.append("patient_id", params.patientId);
      if (params.status) searchParams.append("status", params.status);
      if (params.laboratoryId) searchParams.append("laboratory_id", params.laboratoryId);
      if (params.skip != null) searchParams.append("skip", String(params.skip));
      if (params.limit != null) searchParams.append("limit", String(params.limit));
    }
    const qs = searchParams.toString();
    const res = await authApi<any>(`/api/v1/diagnostics/orders${qs ? `?${qs}` : ""}`);
    return (res.items ?? res.data ?? (Array.isArray(res) ? res : [])) as LabOrder[];
  },

  /**
   * Retrieve details and results of a specific laboratory order.
   * Endpoint: GET /api/v1/diagnostics/orders/{orderId}
   */
  getOrder: async (orderId: string): Promise<LabOrder> => {
    const res = await authApi<any>(`/api/v1/diagnostics/orders/${orderId}`);
    return (res.data ?? res) as LabOrder;
  },

  /**
   * List verified formal diagnostic reports for the caller.
   * Endpoint: GET /api/v1/diagnostics/reports
   */
  listReports: async (params?: { patientId?: string }): Promise<DiagnosticReport[]> => {
    const q = new URLSearchParams();
    if (params?.patientId) q.set("patient_id", params.patientId);
    const qs = q.toString();
    const res = await authApi<any>(`/api/v1/diagnostics/reports${qs ? `?${qs}` : ""}`);
    return (res.items ?? res.data ?? (Array.isArray(res) ? res : [])) as DiagnosticReport[];
  },

  /**
   * Retrieve a specific verified diagnostic report by UUID.
   * Endpoint: GET /api/v1/diagnostics/reports/{reportId}
   */
  getReport: async (reportId: string): Promise<DiagnosticReport> => {
    const res = await authApi<any>(`/api/v1/diagnostics/reports/${reportId}`);
    return (res.data ?? res) as DiagnosticReport;
  },

  /**
   * Place a new diagnostic laboratory order (authorized doctors / clinicians).
   * Exact snake_case serialization is enforced for Pydantic v2 ConfigDict(extra="forbid").
   * Endpoint: POST /api/v1/diagnostics/orders
   */
  createOrder: async (payload: CreateLabOrderPayload): Promise<LabOrder> => {
    const body: Record<string, any> = {
      laboratory_id: payload.laboratoryId,
      test_ids: payload.testIds,
    };
    if (payload.patientId) body.patient_id = payload.patientId;
    if (payload.appointmentId) body.appointment_id = payload.appointmentId;
    if (payload.orderNotes) body.order_notes = payload.orderNotes;

    const res = await authApi<any>("/api/v1/diagnostics/orders", {
      method: "POST",
      body: JSON.stringify(body),
    });
    return (res.data ?? res) as LabOrder;
  },

  /**
   * Record biological specimen collection/intake event, advancing order status to IN_PROGRESS.
   * Exact snake_case serialization is enforced for Pydantic v2 ConfigDict(extra="forbid").
   * Endpoint: POST /api/v1/diagnostics/orders/{orderId}/specimen
   */
  recordSpecimenCollection: async (orderId: string, payload: SpecimenCollectionPayload): Promise<SpecimenCollectionResult> => {
    const body: Record<string, any> = {
      specimen_type: payload.specimenType,
    };
    if (payload.collectionNotes) {
      body.collection_notes = payload.collectionNotes;
    }
    const res = await authApi<any>(`/api/v1/diagnostics/orders/${orderId}/specimen`, {
      method: "POST",
      body: JSON.stringify(body),
    });
    return (res.data ?? res) as SpecimenCollectionResult;
  },

  /**
   * Update the status of a laboratory order (Lab Staff / Admin).
   * Exact snake_case serialization is enforced for Pydantic v2 ConfigDict(extra="forbid").
   * Endpoint: PATCH /api/v1/diagnostics/orders/{orderId}/status
   */
  updateOrderStatus: async (orderId: string, status: string): Promise<LabOrder> => {
    const res = await authApi<any>(`/api/v1/diagnostics/orders/${orderId}/status`, {
      method: "PATCH",
      body: JSON.stringify({ status: status.trim().toLowerCase() }),
    });
    return (res.data ?? res) as LabOrder;
  },

  /**
   * Enter or review laboratory test findings (Lab Staff / Admin).
   * Exact snake_case serialization is enforced for Pydantic v2 ConfigDict(extra="forbid").
   * Endpoint: PUT /api/v1/diagnostics/orders/{orderId}/results
   */
  enterResults: async (
    orderId: string,
    results: Array<{
      resultId: string;
      resultValue?: string;
      unit?: string;
      referenceRange?: string;
      status?: string;
    }>,
  ): Promise<LabOrder> => {
    const payloadResults = results.map((r) => {
      const item: Record<string, any> = {
        result_id: r.resultId,
        status: r.status || "completed",
      };
      if (r.resultValue != null) item.result_value = r.resultValue.trim();
      if (r.unit != null) item.unit = r.unit.trim();
      if (r.referenceRange != null) item.reference_range = r.referenceRange.trim();
      return item;
    });

    const res = await authApi<any>(`/api/v1/diagnostics/orders/${orderId}/results`, {
      method: "PUT",
      body: JSON.stringify({ results: payloadResults }),
    });
    return (res.data ?? res) as LabOrder;
  },

  /**
   * Verify all recorded findings and publish completed diagnostic report to EHR (Lab Staff / Admin).
   * Endpoint: POST /api/v1/diagnostics/orders/{orderId}/publish
   */
  publishReport: async (orderId: string): Promise<LabOrder> => {
    const res = await authApi<any>(`/api/v1/diagnostics/orders/${orderId}/publish`, {
      method: "POST",
    });
    return (res.data ?? res) as LabOrder;
  },

  /**
   * Verify recorded results and finalize/generate the cryptographically sealed PDF laboratory report.
   * Endpoint: POST /api/v1/diagnostics/orders/{orderId}/report
   */
  finalizeOrderReport: async (orderId: string): Promise<LabReportMetadata> => {
    const res = await authApi<any>(`/api/v1/diagnostics/orders/${orderId}/report`, {
      method: "POST",
    });
    return (res.data ?? res) as LabReportMetadata;
  },

  /**
   * Retrieve finalized report metadata and verification details for an order.
   * Endpoint: GET /api/v1/diagnostics/orders/{orderId}/report
   */
  getOrderReportMetadata: async (orderId: string): Promise<LabReportMetadata> => {
    const res = await authApi<any>(`/api/v1/diagnostics/orders/${orderId}/report`);
    return (res.data ?? res) as LabReportMetadata;
  },

  /**
   * Retrieve finalized report metadata by report ID.
   * Endpoint: GET /api/v1/diagnostics/reports/{reportId}/metadata
   */
  getReportMetadata: async (reportId: string): Promise<LabReportMetadata> => {
    const res = await authApi<any>(`/api/v1/diagnostics/reports/${reportId}/metadata`);
    return (res.data ?? res) as LabReportMetadata;
  },

  /**
   * Verify report cryptographic integrity (SHA-256 + HMAC-SHA256 seal).
   * Endpoint: GET /api/v1/diagnostics/reports/{reportId}/verify
   */
  verifyReportIntegrity: async (reportId: string, pdfSha256?: string): Promise<LabReportVerification> => {
    const query = pdfSha256 ? `?pdf_sha256=${encodeURIComponent(pdfSha256)}` : "";
    const res = await authApi<any>(`/api/v1/diagnostics/reports/${reportId}/verify${query}`);
    return (res.data ?? res) as LabReportVerification;
  },

  /**
   * Retrieve verified diagnostic reports linked to a specific clinical encounter/appointment.
   * Endpoint: GET /api/v1/diagnostics/encounters/{encounterId}/reports
   */
  listEncounterReports: async (encounterId: string): Promise<DiagnosticReport[]> => {
    const res = await authApi<any>(`/api/v1/diagnostics/encounters/${encounterId}/reports`);
    return (res.items ?? res.data ?? (Array.isArray(res) ? res : [])) as DiagnosticReport[];
  },

  /**
   * Securely download finalized laboratory report PDF by report ID.
   * Endpoint: GET /api/v1/diagnostics/reports/{reportId}/pdf
   */
  downloadReportPdf: async (reportId: string): Promise<{ blob: Blob; filename: string; sha256?: string | null }> => {
    const response = await fetchWithSession(`/api/v1/diagnostics/reports/${reportId}/pdf`);
    if (!response.ok) {
      let msg = `PDF download failed (${response.status})`;
      try {
        const err = await response.json();
        if (err?.detail) msg = typeof err.detail === "string" ? err.detail : msg;
      } catch {
        // Ignore parse fallback
      }
      throw new Error(msg);
    }
    const blob = await response.blob();
    const disp = response.headers.get("Content-Disposition") || "";
    const match = disp.match(/filename="?([^"]+)"?/i);
    const filename = match?.[1] || `medinexus-lab-report-${reportId.slice(0, 8)}.pdf`;
    const sha256 = response.headers.get("X-Report-SHA256");
    return { blob, filename, sha256 };
  },

  /**
   * Securely download finalized laboratory report PDF directly by order ID.
   * Endpoint: GET /api/v1/diagnostics/orders/{orderId}/report/pdf
   */
  downloadOrderReportPdf: async (orderId: string): Promise<{ blob: Blob; filename: string; sha256?: string | null }> => {
    const response = await fetchWithSession(`/api/v1/diagnostics/orders/${orderId}/report/pdf`);
    if (!response.ok) {
      let msg = `PDF download failed (${response.status})`;
      try {
        const err = await response.json();
        if (err?.detail) msg = typeof err.detail === "string" ? err.detail : msg;
      } catch {
        // Ignore parse fallback
      }
      throw new Error(msg);
    }
    const blob = await response.blob();
    const disp = response.headers.get("Content-Disposition") || "";
    const match = disp.match(/filename="?([^"]+)"?/i);
    const filename = match?.[1] || `medinexus-lab-report-${orderId.slice(0, 8)}.pdf`;
    const sha256 = response.headers.get("X-Report-SHA256");
    return { blob, filename, sha256 };
  },

  /**
   * Trigger client browser file save dialog cleanly from downloaded Blob.
   */
  triggerPdfBrowserDownload: (blob: Blob, filename: string): void => {
    if (typeof window === "undefined") return;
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
