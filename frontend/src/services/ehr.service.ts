import { authApi } from "@/lib/api";
import type { MedicalRecord } from "./medical-record.service";
import type { Prescription } from "./pharmacy.service";

export interface EHRPatientSummary {
  id?: string;
  fullName?: string;
  email?: string;
  dateOfBirth?: string | null;
  gender?: string | null;
  bloodGroup?: string | null;
  address?: string | null;
  emergencyNotes?: string | null;
}

export interface EHROverview {
  patient: EHRPatientSummary;
  summary: {
    totalRecords?: number;
    totalPrescriptions?: number;
    totalDiagnosticReports?: number;
    totalAppointments?: number;
    total_records?: number;
    total_prescriptions?: number;
    total_diagnostic_reports?: number;
    total_appointments?: number;
  };
  latestRecords: MedicalRecord[];
  latestReports: any[];
  recentPrescriptions: Prescription[];
  recentDiagnostics: any[];
}

export interface TimelineEvent {
  eventId: string;
  eventType: string;
  title: string;
  description?: string | null;
  eventDate: string;
  sourceTable: string;
  sourceId: string;
  doctorId?: string | null;
  doctorName?: string | null;
  status?: string | null;
  metadata?: Record<string, any> | null;
}

export const ehrService = {
  /**
   * Retrieves holistic electronic health record overview for the authenticated patient.
   */
  getOverview: async (): Promise<EHROverview> => {
    const res = await authApi<any>("/api/v1/ehr/overview");
    return (res.data ?? res) as EHROverview;
  },

  /**
   * Retrieves chronological clinical event timeline for the authenticated patient or authorized clinician.
   */
  getTimeline: async (params?: { patientId?: string; patient_id?: string; eventType?: string; skip?: number; limit?: number }): Promise<TimelineEvent[]> => {
    const q = new URLSearchParams();
    const pid = params?.patientId || params?.patient_id;
    if (pid) q.set("patient_id", pid);
    if (params?.eventType) q.set("event_type", params.eventType);
    if (params?.skip != null) q.set("skip", String(params.skip));
    if (params?.limit != null) q.set("limit", String(params.limit));
    const qs = q.toString();
    const res = await authApi<any>(`/api/v1/ehr/timeline${qs ? `?${qs}` : ""}`);
    return (res.items ?? res.data ?? (Array.isArray(res) ? res : [])) as TimelineEvent[];
  },

  /**
   * Retrieves diagnostic reports for the patient or authorized clinician.
   */
  getReports: async (params?: { patientId?: string; reportType?: string; skip?: number; limit?: number }): Promise<any[]> => {
    const q = new URLSearchParams();
    if (params?.patientId) q.set("patient_id", params.patientId);
    if (params?.reportType) q.set("report_type", params.reportType);
    if (params?.skip != null) q.set("skip", String(params.skip));
    if (params?.limit != null) q.set("limit", String(params.limit));
    const qs = q.toString();
    const res = await authApi<any>(`/api/v1/ehr/reports${qs ? `?${qs}` : ""}`);
    return (res.items ?? res.data ?? (Array.isArray(res) ? res : [])) as any[];
  },
};
