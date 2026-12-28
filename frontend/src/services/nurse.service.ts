import { useAuthStore } from "@/store/auth-store";
import { authApi } from "@/lib/api";
import { appointmentService } from "./appointment.service";
import { patientService, type PatientProfileData } from "./patient.service";
import { pharmacyService, type Prescription } from "./pharmacy.service";
import { laboratoryService, type LabOrder } from "./laboratory.service";
import { clinicalAiService, type ClinicalAlertOut } from "./clinical-ai.service";
import { ehrService, type TimelineEvent } from "./ehr.service";
import { vitalsService } from "./vitals.service";
import type { AppointmentDetail } from "@/types";

export interface VitalsMeasurement {
  id?: string;
  patientId: string;
  patientName?: string;
  systolicBp: number;
  diastolicBp: number;
  heartRate: number;
  temperature: number; // in Celsius
  temperatureUnit: "C" | "F";
  respiratoryRate: number;
  oxygenSaturation: number; // SpO2 %
  recordedAt: string;
  recordedBy?: string;
  notes?: string;
  isAbnormal?: boolean;
  abnormalFlags?: string[];
}

export interface VitalsInput {
  patientId: string;
  systolicBp?: number;
  diastolicBp?: number;
  heartRate?: number;
  temperature?: number;
  temperatureUnit?: "C" | "F";
  respiratoryRate?: number;
  oxygenSaturation?: number;
  weightKg?: number;
  heightCm?: number;
  bloodGlucoseMgDl?: number;
  notes?: string;
}

export interface NursingTask {
  id: string;
  title: string;
  category: "VITALS" | "MEDICATION" | "SPECIMEN" | "TRIAGE" | "HANDOFF" | "DOCUMENTATION";
  patientId?: string;
  patientName?: string;
  appointmentId?: string;
  priority: "ROUTINE" | "URGENT" | "STAT";
  status: "PENDING" | "IN_PROGRESS" | "COMPLETED";
  dueTime?: string;
  notes?: string;
}

export interface NurseShiftSummary {
  todayAppointmentsCount: number;
  assignedPatientsCount: number;
  pendingLabOrdersCount: number;
  activePrescriptionsCount: number;
  activeAlertsCount: number;
  shiftStatus: "ON_DUTY" | "HANDOFF_PENDING" | "OFF_DUTY";
  unitName: string;
  disclaimer: string;
}

export interface NursePatientRecord {
  id: string;
  fullName: string;
  email?: string;
  dateOfBirth?: string | null;
  gender?: string | null;
  bloodGroup?: string | null;
  allergies: string[];
  medicalHistory: string[];
  lastEncounterDate?: string;
  activeAppointments: AppointmentDetail[];
}

export const nurseService = {
  /**
   * Evaluates vital sign values against physiological thresholds and returns clinical abnormality flags.
   */
  evaluateVitalsRanges: (vitals: Partial<VitalsInput>): { isAbnormal: boolean; flags: string[] } => {
    const flags: string[] = [];

    if (vitals.systolicBp != null) {
      if (vitals.systolicBp > 140) flags.push(`Systolic Hypertension (${vitals.systolicBp} mmHg)`);
      else if (vitals.systolicBp < 90) flags.push(`Systolic Hypotension (${vitals.systolicBp} mmHg)`);
    }

    if (vitals.diastolicBp != null) {
      if (vitals.diastolicBp > 90) flags.push(`Diastolic Hypertension (${vitals.diastolicBp} mmHg)`);
      else if (vitals.diastolicBp < 60) flags.push(`Diastolic Hypotension (${vitals.diastolicBp} mmHg)`);
    }

    if (vitals.heartRate != null) {
      if (vitals.heartRate > 100) flags.push(`Tachycardia (${vitals.heartRate} bpm)`);
      else if (vitals.heartRate < 60) flags.push(`Bradycardia (${vitals.heartRate} bpm)`);
    }

    if (vitals.oxygenSaturation != null) {
      if (vitals.oxygenSaturation < 95) flags.push(`Hypoxia / Low SpO2 (${vitals.oxygenSaturation}%)`);
    }

    if (vitals.temperature != null) {
      const tempC = vitals.temperatureUnit === "F" ? ((vitals.temperature - 32) * 5) / 9 : vitals.temperature;
      if (tempC >= 38.0) flags.push(`Febrile / High Temp (${vitals.temperature}°${vitals.temperatureUnit || "C"})`);
      else if (tempC < 35.5) flags.push(`Hypothermia (${vitals.temperature}°${vitals.temperatureUnit || "C"})`);
    }

    if (vitals.respiratoryRate != null) {
      if (vitals.respiratoryRate > 20) flags.push(`Tachypnea (${vitals.respiratoryRate} /min)`);
      else if (vitals.respiratoryRate < 12) flags.push(`Bradypnea (${vitals.respiratoryRate} /min)`);
    }

    return {
      isAbnormal: flags.length > 0,
      flags,
    };
  },

  /**
   * Retrieves operational summary for the nurse shift dashboard.
   */
  getShiftSummary: async (): Promise<NurseShiftSummary> => {
    try {
      const todayStr = new Date().toISOString().split("T")[0];
      const [appointmentsRes, labRes, rxRes] = await Promise.allSettled([
        appointmentService.list({ date: todayStr }),
        laboratoryService.listOrders({ limit: 50 }),
        pharmacyService.listPrescriptions({ pageSize: 50 }),
      ]);

      const appointments = appointmentsRes.status === "fulfilled" ? appointmentsRes.value : [];
      const labOrders = labRes.status === "fulfilled" ? labRes.value : [];
      const prescriptions = rxRes.status === "fulfilled" ? rxRes.value : [];

      const uniquePatients = new Set<string>();
      appointments.forEach((a) => {
        if (a.patientId) uniquePatients.add(a.patientId);
      });

      const pendingLabs = labOrders.filter((o) =>
        ["ordered", "collected", "in_progress"].includes(String(o.status || "").toLowerCase()),
      );
      const activeRx = prescriptions.filter((p) => p.status?.toLowerCase() === "active");

      return {
        todayAppointmentsCount: appointments.length,
        assignedPatientsCount: uniquePatients.size,
        pendingLabOrdersCount: pendingLabs.length,
        activePrescriptionsCount: activeRx.length,
        activeAlertsCount: 0,
        shiftStatus: "ON_DUTY",
        unitName: "Inpatient & Ambulatory Care Unit",
        disclaimer: "Empirical operational telemetry based on active backend clinical schedules and orders.",
      };
    } catch {
      return {
        todayAppointmentsCount: 0,
        assignedPatientsCount: 0,
        pendingLabOrdersCount: 0,
        activePrescriptionsCount: 0,
        activeAlertsCount: 0,
        shiftStatus: "ON_DUTY",
        unitName: "Clinical Nursing Station",
        disclaimer: "Telemetry loaded with fallback defaults.",
      };
    }
  },

  /**
   * Retrieves clinical appointments for today or active shift.
   */
  getShiftAppointments: async (params?: { date?: string; status?: string }): Promise<AppointmentDetail[]> => {
    const todayStr = params?.date || new Date().toISOString().split("T")[0];
    return appointmentService.list({ date: todayStr, status: params?.status });
  },

  /**
   * Updates clinical encounter triage status (e.g., check-in uses nurse-authorized endpoint).
   */
  updateEncounterStatus: async (appointmentId: string, status: string): Promise<AppointmentDetail> => {
    const normalized = String(status || "").toUpperCase().trim();
    const role = String(useAuthStore.getState().session?.user?.role || "").toUpperCase().trim();
    if (role === "NURSE" && (normalized === "CHECKED_IN" || normalized === "CONFIRMED")) {
      return appointmentService.checkIn(appointmentId);
    }
    return appointmentService.updateStatus(appointmentId, status);
  },

  /**
   * Retrieves active patient profiles assigned to the facility clinical schedule.
   */
  getAssignedPatients: async (): Promise<NursePatientRecord[]> => {
    const [patientsRes, appointmentsRes] = await Promise.allSettled([
      patientService.list(),
      appointmentService.list(),
    ]);
    const directoryPatients = patientsRes.status === "fulfilled" ? patientsRes.value : [];
    const appointments = appointmentsRes.status === "fulfilled" ? appointmentsRes.value : [];
    const patientMap = new Map<string, NursePatientRecord>();
    const userIdToProfileId = new Map<string, string>();

    for (const p of directoryPatients) {
      if (!p.id) continue;
      if (p.userId) {
        userIdToProfileId.set(String(p.userId), String(p.id));
      }
      patientMap.set(String(p.id), {
        id: String(p.id),
        fullName: p.fullName || `Patient #${String(p.id).slice(0, 8)}`,
        email: p.email,
        dateOfBirth: p.dateOfBirth,
        gender: p.gender,
        bloodGroup: p.bloodGroup,
        allergies: p.allergies || [],
        medicalHistory: p.medicalHistory || [],
        activeAppointments: [],
      });
    }

    for (const appt of appointments) {
      const mappedPid =
        (appt.patientUserId && userIdToProfileId.get(String(appt.patientUserId))) ||
        (appt.patientId && userIdToProfileId.get(String(appt.patientId))) ||
        appt.patientId;
      if (!mappedPid) continue;
      if (!patientMap.has(mappedPid)) {
        patientMap.set(mappedPid, {
          id: mappedPid,
          fullName: appt.patientName || `Patient #${mappedPid.slice(0, 8)}`,
          allergies: [],
          medicalHistory: [],
          lastEncounterDate: appt.date,
          activeAppointments: [appt],
        });
      } else {
        const p = patientMap.get(mappedPid)!;
        p.activeAppointments.push(appt);
        if (!p.lastEncounterDate || (appt.date && appt.date > p.lastEncounterDate)) {
          p.lastEncounterDate = appt.date;
        }
      }
    }

    return Array.from(patientMap.values());
  },

  /**
   * Retrieves dedicated patient profile and clinical information for nurse view.
   */
  getPatientDetails: async (patientId: string): Promise<PatientProfileData> => {
    return patientService.getPatientById(patientId);
  },

  /**
   * Reads laboratory diagnostic orders and pathology findings for nurse review.
   */
  getLabOrders: async (patientId?: string): Promise<LabOrder[]> => {
    return laboratoryService.listOrders(patientId ? { patientId } : undefined);
  },

  /**
   * Reads active and historical prescriptions for medication administration tracking.
   */
  getPrescriptions: async (patientId?: string): Promise<Prescription[]> => {
    return pharmacyService.listPrescriptions(patientId ? { patientId } : undefined);
  },

  /**
   * Reads multi-disciplinary clinical event timeline and encounter notes.
   */
  getClinicalTimeline: async (patientId?: string): Promise<TimelineEvent[]> => {
    return ehrService.getTimeline(patientId ? { patientId } : undefined);
  },

  /**
   * Queries real clinical alerts and contraindication warnings.
   */
  getClinicalAlerts: async (patientId: string): Promise<ClinicalAlertOut[]> => {
    return clinicalAiService.getPatientAlerts(patientId);
  },

  /**
   * Real authenticated vitals recording with physiological screening and persistent storage.
   * Calls API v2 /api/v1/vitals for persistent PostgreSQL storage.
   */
  recordVitalsSafe: async (
    input: VitalsInput,
  ): Promise<{
    success: boolean;
    evaluation: { isAbnormal: boolean; flags: string[] };
    capabilityNotice: string;
    errorStatus?: number;
    persistedVitals?: any;
  }> => {
    const evaluation = nurseService.evaluateVitalsRanges(input);

    try {
      // Temperature conversion to Celsius if entered in Fahrenheit
      let tempC: number | undefined = undefined;
      if (input.temperature !== undefined) {
        tempC = input.temperatureUnit === "F"
          ? (input.temperature - 32) * (5 / 9)
          : input.temperature;
        tempC = Math.round(tempC * 10) / 10;
      }

      const persistedVitals = await vitalsService.recordVitals({
        patientId: input.patientId,
        temperatureC: tempC,
        heartRateBpm: input.heartRate,
        respiratoryRateBpm: input.respiratoryRate,
        systolicBpMmhg: input.systolicBp,
        diastolicBpMmhg: input.diastolicBp,
        spo2Percent: input.oxygenSaturation,
        weightKg: input.weightKg,
        heightCm: input.heightCm,
        bloodGlucoseMgDl: input.bloodGlucoseMgDl,
        notes: input.notes,
        source: "MANUAL",
      });
      return {
        success: true,
        evaluation,
        capabilityNotice: `Vitals observation #${persistedVitals.id.slice(0, 8)} successfully persisted to PostgreSQL database with clinical timestamp.`,
        persistedVitals,
      };
    } catch (err: any) {
      const errorStatus = typeof err?.status === "number" ? err.status : undefined;
      const detail = err?.message || "Failed to persist vitals observation to server.";
      return {
        success: false,
        evaluation,
        capabilityNotice: detail,
        errorStatus,
        persistedVitals: undefined,
      };
    }
  },

  /**
   * Derives real shift nursing care tasks from scheduled appointments and orders.
   */
  deriveShiftTasks: (appointments: AppointmentDetail[], labOrders: LabOrder[]): NursingTask[] => {
    const tasks: NursingTask[] = [];

    // Appointments generate intake & vitals tasks
    appointments.forEach((appt, idx) => {
      if (appt.status === "PENDING" || appt.status === "CONFIRMED") {
        tasks.push({
          id: `task-vitals-${appt.id}`,
          title: `Intake & Baseline Vitals: ${appt.patientName || `Patient #${appt.patientId?.slice(0, 8)}`}`,
          category: "VITALS",
          patientId: appt.patientId,
          patientName: appt.patientName || "Patient",
          appointmentId: appt.id,
          priority: "ROUTINE",
          status: "PENDING",
          dueTime: appt.time || "Scheduled Slot",
          notes: `Reason for encounter: ${appt.reason || "General Consultation"}`,
        });
      }
    });

    // Diagnostic orders generate specimen collection tasks
    labOrders.forEach((order) => {
      if (String(order.status || "").toUpperCase() === "ORDERED") {
        tasks.push({
          id: `task-specimen-${order.id}`,
          title: `Biological Specimen Intake: Order #${order.id.slice(0, 8)}`,
          category: "SPECIMEN",
          patientId: order.patient_id,
          priority: "URGENT",
          status: "PENDING",
          notes: `Requisition contains ${(order as any).tests?.length || order.results?.length || 1} diagnostic tests.`,
        });
      }
    });

    return tasks;
  },
};
