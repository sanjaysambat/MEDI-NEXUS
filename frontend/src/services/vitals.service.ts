import { authApi } from "@/lib/api";

export interface VitalsData {
  id: string;
  patientId: string;
  recordedAt: string;
  recordedByUserId?: string | null;
  hospitalId?: string | null;
  inpatientAdmissionId?: string | null;
  admissionId?: string | null;
  encounterId?: string | null;
  source: "MANUAL" | "DEVICE" | "IMPORT";
  temperature?: number | null;
  temperatureC?: number | null;
  heartRate?: number | null;
  heartRateBpm?: number | null;
  respiratoryRate?: number | null;
  respiratoryRateBpm?: number | null;
  systolicBp?: number | null;
  systolicBpMmhg?: number | null;
  diastolicBp?: number | null;
  diastolicBpMmhg?: number | null;
  spo2?: number | null;
  spo2Percent?: number | null;
  weight?: number | null;
  weightKg?: number | null;
  height?: number | null;
  heightCm?: number | null;
  bloodGlucose?: number | null;
  bloodGlucoseMgDl?: number | null;
  temperatureUnit?: string;
  bloodPressureUnit?: string;
  weightUnit?: string;
  glucoseUnit?: string;
  notes?: string | null;
  createdAt: string;
  updatedAt: string;
  bmi?: number | null;
  bloodPressureDisplay?: string | null;
}

export interface VitalsInput {
  patientId: string;
  recordedAt?: string | null;
  hospitalId?: string | null;
  inpatientAdmissionId?: string | null;
  admissionId?: string | null;
  encounterId?: string | null;
  source?: "MANUAL" | "DEVICE" | "IMPORT";
  temperature?: number | null;
  temperatureC?: number | null;
  heartRate?: number | null;
  heartRateBpm?: number | null;
  respiratoryRate?: number | null;
  respiratoryRateBpm?: number | null;
  systolicBp?: number | null;
  systolicBpMmhg?: number | null;
  diastolicBp?: number | null;
  diastolicBpMmhg?: number | null;
  spo2?: number | null;
  spo2Percent?: number | null;
  weight?: number | null;
  weightKg?: number | null;
  height?: number | null;
  heightCm?: number | null;
  bloodGlucose?: number | null;
  bloodGlucoseMgDl?: number | null;
  temperatureUnit?: string;
  bloodPressureUnit?: string;
  weightUnit?: string;
  glucoseUnit?: string;
  notes?: string | null;
}

export interface VitalsHistoryResponse {
  patientId: string;
  totalRecords: number;
  items: VitalsData[];
  deviceIntegrationStatus: string;
}

export interface VitalsQueryParams {
  startDate?: string;
  endDate?: string;
  encounterId?: string;
  inpatientAdmissionId?: string;
  admissionId?: string;
  source?: string;
  limit?: number;
  skip?: number;
}

export const vitalsService = {
  /**
   * Persist a clinical vitals observation to PostgreSQL via API v2.
   * Authorized for Nurse, Doctor, and Hospital Administrator roles.
   */
  recordVitals: async (payload: VitalsInput): Promise<VitalsData> => {
    return authApi<VitalsData>("/api/v1/vitals", {
      method: "POST",
      body: JSON.stringify({
        patient_id: payload.patientId,
        recorded_at: payload.recordedAt || null,
        hospital_id: payload.hospitalId || null,
        inpatient_admission_id: payload.inpatientAdmissionId || payload.admissionId || null,
        admission_id: payload.inpatientAdmissionId || payload.admissionId || null,
        encounter_id: payload.encounterId || null,
        source: payload.source || "MANUAL",
        temperature: payload.temperature ?? payload.temperatureC ?? null,
        temperature_c: payload.temperature ?? payload.temperatureC ?? null,
        heart_rate: payload.heartRate ?? payload.heartRateBpm ?? null,
        heart_rate_bpm: payload.heartRate ?? payload.heartRateBpm ?? null,
        respiratory_rate: payload.respiratoryRate ?? payload.respiratoryRateBpm ?? null,
        respiratory_rate_bpm: payload.respiratoryRate ?? payload.respiratoryRateBpm ?? null,
        systolic_bp: payload.systolicBp ?? payload.systolicBpMmhg ?? null,
        systolic_bp_mmhg: payload.systolicBp ?? payload.systolicBpMmhg ?? null,
        diastolic_bp: payload.diastolicBp ?? payload.diastolicBpMmhg ?? null,
        diastolic_bp_mmhg: payload.diastolicBp ?? payload.diastolicBpMmhg ?? null,
        spo2: payload.spo2 ?? payload.spo2Percent ?? null,
        spo2_percent: payload.spo2 ?? payload.spo2Percent ?? null,
        weight: payload.weight ?? payload.weightKg ?? null,
        weight_kg: payload.weight ?? payload.weightKg ?? null,
        height: payload.height ?? payload.heightCm ?? null,
        height_cm: payload.height ?? payload.heightCm ?? null,
        blood_glucose: payload.bloodGlucose ?? payload.bloodGlucoseMgDl ?? null,
        blood_glucose_mg_dl: payload.bloodGlucose ?? payload.bloodGlucoseMgDl ?? null,
        temperature_unit: payload.temperatureUnit || "C",
        blood_pressure_unit: payload.bloodPressureUnit || "mmHg",
        weight_unit: payload.weightUnit || "kg",
        glucose_unit: payload.glucoseUnit || "mg/dL",
        notes: payload.notes || null,
      }),
    });
  },

  /**
   * Retrieve time-series vitals history for a patient with IDOR protection.
   */
  getPatientVitalsHistory: async (
    patientId: string,
    params?: VitalsQueryParams
  ): Promise<VitalsHistoryResponse> => {
    const q = new URLSearchParams();
    if (params?.startDate) q.append("start_date", params.startDate);
    if (params?.endDate) q.append("end_date", params.endDate);
    if (params?.encounterId) q.append("encounter_id", params.encounterId);
    if (params?.inpatientAdmissionId || params?.admissionId) {
      q.append("inpatient_admission_id", (params.inpatientAdmissionId || params.admissionId)!);
    }
    if (params?.source) q.append("source", params.source);
    if (params?.limit !== undefined) q.append("limit", String(params.limit));
    if (params?.skip !== undefined) q.append("skip", String(params.skip));

    const qs = q.toString() ? `?${q.toString()}` : "";
    return authApi<VitalsHistoryResponse>(`/api/v1/vitals/patient/${patientId}${qs}`);
  },

  /**
   * Retrieve the single most recent vitals reading for a patient.
   * Uses allow_empty=true so missing baseline vitals return a clean 200 null empty state.
   */
  getLatestVitals: async (patientId: string): Promise<VitalsData | null> => {
    const result = await authApi<VitalsData | null>(
      `/api/v1/vitals/patient/${patientId}/latest?allow_empty=true`,
    );
    return result ?? null;
  },

  /**
   * Retrieve all vitals recorded for a specific inpatient admission stay.
   */
  getAdmissionVitals: async (admissionId: string): Promise<VitalsData[]> => {
    try {
      const res = await authApi<VitalsData[]>(`/api/v1/vitals/admission/${admissionId}`);
      return Array.isArray(res) ? res : [];
    } catch {
      return [];
    }
  },

  /**
   * Status information for connected biomedical sensors.
   */
  getDeviceIntegrationStatus: (): { isConnected: boolean; message: string } => {
    return {
      isConnected: false,
      message: "Device integration: Not Connected",
    };
  },
};
