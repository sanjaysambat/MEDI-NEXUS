import { authApi } from "@/lib/api";

type ApiResult<T> = { success: boolean; data: T; message: string };

export interface ImagingStudy {
  id: string;
  documentId: string;
  modality: string;
  bodySite: string | null;
  status: string;
  imageMetadata: Record<string, unknown>;
  fileName: string;
  fileSize: number | null;
  mimeType: string | null;
  uploadedAt: string | null;
  patientId: string | null;
  medicalRecordId: string | null;
  createdAt: string;
  updatedAt: string;
}

export interface ImagingStudyReport {
  studyId: string;
  reportType: string;
  modality: string;
  bodySite: string | null;
  findings: string[];
  impression: string;
  status: string;
  verificationStatus: string;
  clinicianNotes: string | null;
  disclaimer: string;
  createdAt: string;
}

export interface ImagingStudyResult {
  studyId: string;
  status: string;
  modelStatus: string;
  classification: string;
  clinicalDisclaimer: string;
  reviewStatus: string | null;
  reviewedBy: string | null;
  reviewedAt: string | null;
  clinicianNotes: string | null;
}

export const xrayService = {
  list: async (): Promise<ImagingStudy[]> => {
    const res = await authApi<{ items?: ImagingStudy[]; data?: ImagingStudy[] }>(
      "/api/v1/imaging/studies",
    );
    return res.data || res.items || [];
  },

  get: async (studyId: string): Promise<ImagingStudy> =>
    authApi<ImagingStudy>(`/api/v1/imaging/studies/${studyId}`),

  result: async (studyId: string): Promise<ImagingStudyResult> =>
    authApi<ImagingStudyResult>(`/api/v1/imaging/studies/${studyId}/result`),

  report: async (studyId: string): Promise<ImagingStudyReport> =>
    authApi<ImagingStudyReport>(`/api/v1/imaging/studies/${studyId}/report`),

  analyze: async (studyId: string): Promise<ApiResult<unknown>> =>
    authApi<ApiResult<unknown>>(`/api/v1/imaging/studies/${studyId}/analyze`, {
      method: "POST",
      headers: { "Idempotency-Key": crypto.randomUUID() },
    }),

  review: async (
    studyId: string,
    body: {
      decision: "ACCEPTED" | "REJECTED" | "MODIFIED";
      notes?: string;
      modifications?: Record<string, unknown>;
    },
  ): Promise<ImagingStudy> =>
    authApi<ImagingStudy>(`/api/v1/imaging/studies/${studyId}/review`, {
      method: "POST",
      body: JSON.stringify(body),
    }),
};
