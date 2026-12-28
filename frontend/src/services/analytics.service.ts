import { authApi } from "@/lib/api";
import {
  adminService,
  type SystemSummary,
  type SystemHealthData,
  type AuditAnalyticsResponse,
  type AppointmentAnalytics,
  type PrescriptionAnalytics,
  type LaboratoryAnalytics,
  type ClinicalAIAnalytics,
  type InsuranceAnalytics,
  type EmergencyAnalytics,
  type NotificationAnalytics,
} from "./admin.service";

export interface AnalyticsSummary {
  patient_id?: string;
  activity_summary?: {
    total_appointments: number;
    total_lab_results: number;
    total_prescriptions: number;
    total_telemedicine_sessions: number;
  };
  data_quality?: {
    overall_score: number | null;
    assessed_at: string | null;
  };
  latest_risk_scores?: Array<{
    model_name: string;
    model_status: string;
    risk_category: string;
    confidence: number | null;
    prediction_timestamp: string;
  }>;
  disclaimer?: string;
}

export interface DoctorAnalyticsOverview {
  total_patients?: number;
  risk_summary?: Record<string, number>;
  active_alert_count?: number;
  pending_reviews?: number;
  disclaimer?: string;
}

export const analyticsService = {
  patientSummary: async (): Promise<AnalyticsSummary> => {
    const response = await authApi<{ success: boolean; data: AnalyticsSummary }>(
      "/api/v1/analytics/patient/me/summary",
    );
    return response.data;
  },

  doctorOverview: async (): Promise<DoctorAnalyticsOverview> => {
    const response = await authApi<{ success: boolean; data: DoctorAnalyticsOverview }>(
      "/api/v1/analytics/doctor/overview",
    );
    return response.data;
  },

  systemSummary: async (): Promise<SystemSummary> => {
    return await adminService.getSystemSummary();
  },

  systemHealth: async (): Promise<SystemHealthData> => {
    return await adminService.getSystemHealth();
  },

  auditLogs: async (params?: Parameters<typeof adminService.getAuditLogs>[0]): Promise<AuditAnalyticsResponse> => {
    return await adminService.getAuditLogs(params);
  },

  appointmentAnalytics: async (params?: Parameters<typeof adminService.getAppointmentAnalytics>[0]): Promise<AppointmentAnalytics> => {
    return await adminService.getAppointmentAnalytics(params);
  },

  prescriptionAnalytics: async (params?: Parameters<typeof adminService.getPrescriptionAnalytics>[0]): Promise<PrescriptionAnalytics> => {
    return await adminService.getPrescriptionAnalytics(params);
  },

  laboratoryAnalytics: async (params?: Parameters<typeof adminService.getLaboratoryAnalytics>[0]): Promise<LaboratoryAnalytics> => {
    return await adminService.getLaboratoryAnalytics(params);
  },

  clinicalAIAnalytics: async (params?: Parameters<typeof adminService.getClinicalAIAnalytics>[0]): Promise<ClinicalAIAnalytics> => {
    return await adminService.getClinicalAIAnalytics(params);
  },

  insuranceAnalytics: async (params?: Parameters<typeof adminService.getInsuranceAnalytics>[0]): Promise<InsuranceAnalytics> => {
    return await adminService.getInsuranceAnalytics(params);
  },

  emergencyAnalytics: async (params?: Parameters<typeof adminService.getEmergencyAnalytics>[0]): Promise<EmergencyAnalytics> => {
    return await adminService.getEmergencyAnalytics(params);
  },

  notificationAnalytics: async (params?: Parameters<typeof adminService.getNotificationAnalytics>[0]): Promise<NotificationAnalytics> => {
    return await adminService.getNotificationAnalytics(params);
  },
};
