import { authApi } from "@/lib/api";
import { emergencyService, type EmergencyHospital, type AmbulanceResource, type EmergencyGrant, type EmergencyAccessProfile } from "./emergency.service";
import { patientService, type PatientProfileData } from "./patient.service";
import { clinicalAiService, type ClinicalAlertOut } from "./clinical-ai.service";

export interface FieldIncident {
  id: string;
  incidentNumber: string;
  callTimestamp: string;
  chiefComplaint: string;
  locationAddress: string;
  patientId?: string;
  patientName?: string;
  triageLevel: "RESUSCITATION" | "EMERGENT" | "URGENT" | "LESS_URGENT" | "NON_URGENT";
  status: "DISPATCHED" | "EN_ROUTE" | "ON_SCENE" | "TRANSPORTING" | "ARRIVED_ED" | "HANDOVER_COMPLETE" | "CLOSED";
  assignedAmbulanceId?: string;
  destinationHospitalId?: string;
  destinationHospitalName?: string;
  notes?: string;
}

export interface FieldVitals {
  heartRate?: number;
  systolicBp?: number;
  diastolicBp?: number;
  respiratoryRate?: number;
  oxygenSaturation?: number;
  temperature?: number;
  gcsScore?: number; // Glasgow Coma Scale 3-15
  bloodGlucoseMgDl?: number;
  painScore?: number; // 0-10
  recordedAt: string;
}

export interface FieldTriageAssessment {
  incidentId?: string;
  patientId?: string;
  esiLevel: number; // 1 to 5
  airway: "PATENT" | "MAINTAINABLE" | "OBSTRUCTED";
  breathing: "NORMAL" | "LABORED" | "APNEIC" | "WHEEZING";
  circulation: "NORMAL_PULSE" | "WEAK_RAPID" | "ABSENT_RADIAL";
  consciousness: "ALERT" | "VOICE" | "PAIN" | "UNRESPONSIVE"; // AVPU scale
  bleedingTrauma: "NONE" | "CONTROLLED" | "SEVERE_HEMORRHAGE" | "POLYTRAUMA";
  notes?: string;
  assessedAt: string;
}

export interface HospitalHandoverRecord {
  id: string;
  incidentId: string;
  patientId?: string;
  patientName?: string;
  hospitalId: string;
  hospitalName: string;
  handoverTime: string;
  situation: string; // S in SBAR
  background: string; // B in SBAR
  assessment: string; // A in SBAR
  recommendation: string; // R in SBAR
  receivingClinicianName?: string;
  status: "DRAFT" | "SUBMITTED" | "ACKNOWLEDGED" | "REJECTED";
}

export interface ExternalBoundaryNotices {
  cad108Dispatch: string;
  ambulanceGpsTelemetry: string;
  externalEmsNetwork: string;
  hardwareMedicalDevices: string;
  deliveryChannel: string;
}

export interface FieldTriageRecord {
  id: string;
  fieldAssessmentId: string;
  revisionNumber: number;
  esiLevel: number;
  airwayStatus: FieldTriageAssessment["airway"];
  breathingStatus: FieldTriageAssessment["breathing"];
  circulationStatus: FieldTriageAssessment["circulation"];
  consciousnessAvpu: FieldTriageAssessment["consciousness"];
  bleedingTrauma: FieldTriageAssessment["bleedingTrauma"];
  gcsScore?: number | null;
  painScore?: number | null;
  triageRationale: string;
  isReassessment: boolean;
  vitalObservationId?: string | null;
  assessedByUserId: string;
  assessedByName?: string | null;
  assessedAt: string;
}

export interface FieldVitalsEntry {
  id: string;
  patientId: string;
  recordedAt: string;
  recordedByUserId?: string | null;
  hospitalId?: string | null;
  encounterId?: string | null;
  source: "MANUAL" | "DEVICE" | "IMPORT";
  temperature?: number | null;
  heartRate?: number | null;
  respiratoryRate?: number | null;
  systolicBp?: number | null;
  diastolicBp?: number | null;
  spo2?: number | null;
  bloodGlucose?: number | null;
  notes?: string | null;
  isCritical: boolean;
  criticalFlags: string[];
}

export interface FieldVitalsWithAlerts {
  assessmentId: string;
  patientId: string;
  totalRecords: number;
  deviceIntegrationStatus: string;
  latest?: FieldVitalsEntry | null;
  items: FieldVitalsEntry[];
}

export interface HandoverEventRecord {
  id: string;
  handoverId: string;
  eventType: string;
  fromStatus?: string | null;
  toStatus: string;
  actorUserId: string;
  actorName?: string | null;
  notes?: string | null;
  occurredAt: string;
}

export interface PersistedHospitalHandover {
  id: string;
  handoverReference: string;
  fieldAssessmentId: string;
  incidentReference?: string | null;
  patientId?: string | null;
  patientName?: string | null;
  unidentifiedPatientLabel?: string | null;
  receivingHospitalId: string;
  receivingHospitalName?: string | null;
  createdByUserId: string;
  createdByName?: string | null;
  status: "DRAFT" | "SUBMITTED" | "ACKNOWLEDGED" | "REJECTED";
  esiLevelAtHandover: number;
  situation: string;
  background: string;
  assessment: string;
  recommendation: string;
  receivingClinicianName?: string | null;
  submittedAt?: string | null;
  submittedByUserId?: string | null;
  acknowledgedAt?: string | null;
  acknowledgedByUserId?: string | null;
  acknowledgedByName?: string | null;
  acknowledgementNotes?: string | null;
  rejectedAt?: string | null;
  rejectedByUserId?: string | null;
  rejectedByName?: string | null;
  rejectionReason?: string | null;
  medicalRecordId?: string | null;
  deliveryChannel: string;
  externalDispatchStatus: string;
  events: HandoverEventRecord[];
  createdAt: string;
  updatedAt: string;
}

export interface FieldAssessmentRecord {
  id: string;
  incidentReference: string;
  patientId?: string | null;
  patientName?: string | null;
  unidentifiedPatientLabel?: string | null;
  breakGlassGrantId?: string | null;
  destinationHospitalId?: string | null;
  destinationHospitalName?: string | null;
  ambulanceServiceId?: string | null;
  createdByUserId: string;
  createdByName?: string | null;
  updatedByUserId?: string | null;
  submittedByUserId?: string | null;
  status: "DRAFT" | "SUBMITTED";
  submittedAt?: string | null;
  incidentLocation?: string | null;
  presentingComplaint?: string | null;
  airwayStatus: FieldTriageAssessment["airway"];
  breathingStatus: FieldTriageAssessment["breathing"];
  circulationStatus: FieldTriageAssessment["circulation"];
  consciousnessAvpu: FieldTriageAssessment["consciousness"];
  bleedingTrauma: FieldTriageAssessment["bleedingTrauma"];
  gcsScore?: number | null;
  painScore?: number | null;
  esiLevel: number;
  triageRationale?: string | null;
  allergiesSummary?: string | null;
  relevantHistorySummary?: string | null;
  interventionsSummary?: string | null;
  clinicalNotes?: string | null;
  latestTriageAt?: string | null;
  latestTriageByUserId?: string | null;
  latestTriageByName?: string | null;
  medicalRecordId?: string | null;
  triageRecords: FieldTriageRecord[];
  vitals: FieldVitalsEntry[];
  handovers: PersistedHospitalHandover[];
  boundaries: ExternalBoundaryNotices;
  createdAt: string;
  updatedAt: string;
}

export interface PatientEmergencyFieldSummary {
  patientId: string;
  assessments: FieldAssessmentRecord[];
  handovers: PersistedHospitalHandover[];
  boundaries: ExternalBoundaryNotices;
}

export interface ParamedicSummary {
  activeIncidentsCount: number;
  assignedUnitStatus: string;
  activeGrantsCount: number;
  nearbyHospitalsCount: number;
  verifiedAmbulancesCount: number;
  shiftStatus: "ON_DUTY" | "STANDBY" | "OFF_DUTY";
  disclaimer: string;
}

export const paramedicService = {
  /**
   * Retrieves operational summary for the paramedic mobile field workstation.
   */
  getSummary: async (): Promise<ParamedicSummary> => {
    try {
      const [sum, hospitalsRes, ambulancesRes, grantsRes, assessmentsRes] = await Promise.allSettled([
        emergencyService.summary(),
        emergencyService.hospitals({ limit: 10 }),
        emergencyService.ambulances({ limit: 10 }),
        emergencyService.listGrants(),
        paramedicService.listFieldAssessments().catch(() => [] as FieldAssessmentRecord[]),
      ]);

      const summaryData = sum.status === "fulfilled" ? sum.value : null;
      const hospitals = hospitalsRes.status === "fulfilled" ? hospitalsRes.value.data : [];
      const ambulances = ambulancesRes.status === "fulfilled" ? ambulancesRes.value.data : [];
      const grants = grantsRes.status === "fulfilled" ? grantsRes.value : [];
      const activeGrants = grants.filter((g) => g.active);
      const assessments = assessmentsRes.status === "fulfilled" ? assessmentsRes.value : [];

      return {
        activeIncidentsCount: assessments.length > 0 ? assessments.length : activeGrants.length,
        assignedUnitStatus: "AVAILABLE",
        activeGrantsCount: activeGrants.length,
        nearbyHospitalsCount: hospitals.length || summaryData?.emergency_hospitals_count || 0,
        verifiedAmbulancesCount: ambulances.length || summaryData?.verified_ambulance_services_count || 0,
        shiftStatus: "ON_DUTY",
        disclaimer: "Operational emergency field metrics aggregated from active API v2 emergency coordination registries.",
      };
    } catch {
      return {
        activeIncidentsCount: 0,
        assignedUnitStatus: "STANDBY",
        activeGrantsCount: 0,
        nearbyHospitalsCount: 0,
        verifiedAmbulancesCount: 0,
        shiftStatus: "ON_DUTY",
        disclaimer: "Telemetry loaded with fallback defaults.",
      };
    }
  },

  /**
   * Evaluates field vital signs against emergency threshold alerts (Shock, Hypoxia, Severe Hypertension, etc.).
   */
  evaluateFieldVitals: (vitals: Partial<FieldVitals>): { isCritical: boolean; flags: string[] } => {
    const flags: string[] = [];

    if (vitals.systolicBp != null) {
      if (vitals.systolicBp < 90) flags.push(`Hypotension / Shock Warning (${vitals.systolicBp} mmHg)`);
      else if (vitals.systolicBp > 180) flags.push(`Severe Hypertensive Crisis (${vitals.systolicBp} mmHg)`);
    }

    if (vitals.heartRate != null) {
      if (vitals.heartRate > 130) flags.push(`Critical Tachycardia (${vitals.heartRate} bpm)`);
      else if (vitals.heartRate < 50) flags.push(`Severe Bradycardia (${vitals.heartRate} bpm)`);
    }

    if (vitals.oxygenSaturation != null) {
      if (vitals.oxygenSaturation < 90) flags.push(`Severe Hypoxia / Critical SpO2 (${vitals.oxygenSaturation}%)`);
      else if (vitals.oxygenSaturation < 95) flags.push(`Hypoxia Warning (${vitals.oxygenSaturation}%)`);
    }

    if (vitals.respiratoryRate != null) {
      if (vitals.respiratoryRate > 30) flags.push(`Severe Tachypnea (${vitals.respiratoryRate} /min)`);
      else if (vitals.respiratoryRate < 10) flags.push(`Severe Bradypnea / Respiratory Failure (${vitals.respiratoryRate} /min)`);
    }

    if (vitals.gcsScore != null) {
      if (vitals.gcsScore <= 8) flags.push(`Severe Traumatic Brain Impairment (GCS ${vitals.gcsScore}/15)`);
      else if (vitals.gcsScore <= 12) flags.push(`Moderate Neurological Impairment (GCS ${vitals.gcsScore}/15)`);
    }

    if (vitals.bloodGlucoseMgDl != null) {
      if (vitals.bloodGlucoseMgDl < 60) flags.push(`Severe Hypoglycemia (${vitals.bloodGlucoseMgDl} mg/dL)`);
      else if (vitals.bloodGlucoseMgDl > 300) flags.push(`Severe Hyperglycemia (${vitals.bloodGlucoseMgDl} mg/dL)`);
    }

    return {
      isCritical: flags.length > 0,
      flags,
    };
  },

  /**
   * Persistent Field Emergency Assessments & Triage Reassessment (API v2)
   */
  createFieldAssessment: async (payload: {
    incidentReference?: string;
    patientId?: string;
    unidentifiedPatientLabel?: string;
    breakGlassGrantId?: string;
    destinationHospitalId?: string;
    ambulanceServiceId?: string;
    incidentLocation?: string;
    presentingComplaint?: string;
    airwayStatus: FieldTriageAssessment["airway"];
    breathingStatus: FieldTriageAssessment["breathing"];
    circulationStatus: FieldTriageAssessment["circulation"];
    consciousnessAvpu: FieldTriageAssessment["consciousness"];
    bleedingTrauma: FieldTriageAssessment["bleedingTrauma"];
    gcsScore?: number;
    painScore?: number;
    esiLevel: number;
    triageRationale?: string;
    allergiesSummary?: string;
    relevantHistorySummary?: string;
    interventionsSummary?: string;
    clinicalNotes?: string;
  }): Promise<FieldAssessmentRecord> => {
    return authApi<FieldAssessmentRecord>("/api/v1/emergency/field-assessments", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },

  listFieldAssessments: async (params?: { status?: "DRAFT" | "SUBMITTED"; patientId?: string; limit?: number }): Promise<FieldAssessmentRecord[]> => {
    const qs = new URLSearchParams();
    if (params?.status) qs.set("status", params.status);
    if (params?.patientId) qs.set("patient_id", params.patientId);
    if (params?.limit) qs.set("limit", String(params.limit));
    const suffix = qs.toString() ? `?${qs.toString()}` : "";
    return authApi<FieldAssessmentRecord[]>(`/api/v1/emergency/field-assessments${suffix}`);
  },

  getFieldAssessment: async (assessmentId: string): Promise<FieldAssessmentRecord> => {
    return authApi<FieldAssessmentRecord>(`/api/v1/emergency/field-assessments/${assessmentId}`);
  },

  updateFieldAssessment: async (
    assessmentId: string,
    payload: Partial<{
      patientId: string;
      unidentifiedPatientLabel: string;
      breakGlassGrantId: string;
      destinationHospitalId: string;
      ambulanceServiceId: string;
      incidentLocation: string;
      presentingComplaint: string;
      airwayStatus: FieldTriageAssessment["airway"];
      breathingStatus: FieldTriageAssessment["breathing"];
      circulationStatus: FieldTriageAssessment["circulation"];
      consciousnessAvpu: FieldTriageAssessment["consciousness"];
      bleedingTrauma: FieldTriageAssessment["bleedingTrauma"];
      gcsScore: number;
      painScore: number;
      esiLevel: number;
      triageRationale: string;
      allergiesSummary: string;
      relevantHistorySummary: string;
      interventionsSummary: string;
      clinicalNotes: string;
    }>
  ): Promise<FieldAssessmentRecord> => {
    return authApi<FieldAssessmentRecord>(`/api/v1/emergency/field-assessments/${assessmentId}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    });
  },

  reassessFieldTriage: async (
    assessmentId: string,
    payload: {
      esiLevel: number;
      airwayStatus: FieldTriageAssessment["airway"];
      breathingStatus: FieldTriageAssessment["breathing"];
      circulationStatus: FieldTriageAssessment["circulation"];
      consciousnessAvpu: FieldTriageAssessment["consciousness"];
      bleedingTrauma: FieldTriageAssessment["bleedingTrauma"];
      gcsScore?: number;
      painScore?: number;
      triageRationale: string;
      vitalObservationId?: string;
    }
  ): Promise<FieldAssessmentRecord> => {
    return authApi<FieldAssessmentRecord>(`/api/v1/emergency/field-assessments/${assessmentId}/reassess`, {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },

  recordFieldVitals: async (
    assessmentId: string,
    payload: {
      recordedAt?: string;
      source?: "MANUAL" | "DEVICE" | "IMPORT";
      temperatureC?: number;
      heartRateBpm?: number;
      respiratoryRateBpm?: number;
      systolicBpMmhg?: number;
      diastolicBpMmhg?: number;
      spo2Percent?: number;
      bloodGlucoseMgDl?: number;
      notes?: string;
    }
  ): Promise<FieldVitalsWithAlerts> => {
    return authApi<FieldVitalsWithAlerts>(`/api/v1/emergency/field-assessments/${assessmentId}/vitals`, {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },

  getFieldVitals: async (assessmentId: string): Promise<FieldVitalsWithAlerts> => {
    return authApi<FieldVitalsWithAlerts>(`/api/v1/emergency/field-assessments/${assessmentId}/vitals`);
  },

  submitFieldAssessment: async (assessmentId: string): Promise<FieldAssessmentRecord> => {
    return authApi<FieldAssessmentRecord>(`/api/v1/emergency/field-assessments/${assessmentId}/submit`, {
      method: "POST",
    });
  },

  /**
   * Persistent SBAR Hospital Handover & ED Acknowledgement Workflow (API v2)
   */
  createHandover: async (payload: {
    fieldAssessmentId: string;
    receivingHospitalId: string;
    situation: string;
    background: string;
    assessment: string;
    recommendation: string;
    receivingClinicianName?: string;
  }): Promise<PersistedHospitalHandover> => {
    return authApi<PersistedHospitalHandover>("/api/v1/emergency/handovers", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },

  listHandovers: async (params?: { status?: "DRAFT" | "SUBMITTED" | "ACKNOWLEDGED" | "REJECTED"; limit?: number }): Promise<PersistedHospitalHandover[]> => {
    const qs = new URLSearchParams();
    if (params?.status) qs.set("status", params.status);
    if (params?.limit) qs.set("limit", String(params.limit));
    const suffix = qs.toString() ? `?${qs.toString()}` : "";
    return authApi<PersistedHospitalHandover[]>(`/api/v1/emergency/handovers${suffix}`);
  },

  listIncomingHospitalHandovers: async (params?: { hospitalId?: string; status?: "SUBMITTED" | "ACKNOWLEDGED" | "REJECTED"; limit?: number }): Promise<PersistedHospitalHandover[]> => {
    const qs = new URLSearchParams();
    if (params?.hospitalId) qs.set("hospital_id", params.hospitalId);
    if (params?.status) qs.set("status", params.status);
    if (params?.limit) qs.set("limit", String(params.limit));
    const suffix = qs.toString() ? `?${qs.toString()}` : "";
    return authApi<PersistedHospitalHandover[]>(`/api/v1/emergency/handovers/incoming${suffix}`);
  },

  getHandover: async (handoverId: string): Promise<PersistedHospitalHandover> => {
    return authApi<PersistedHospitalHandover>(`/api/v1/emergency/handovers/${handoverId}`);
  },

  updateHandoverDraft: async (
    handoverId: string,
    payload: Partial<{
      receivingHospitalId: string;
      situation: string;
      background: string;
      assessment: string;
      recommendation: string;
      receivingClinicianName: string;
    }>
  ): Promise<PersistedHospitalHandover> => {
    return authApi<PersistedHospitalHandover>(`/api/v1/emergency/handovers/${handoverId}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    });
  },

  submitHandover: async (handoverId: string): Promise<PersistedHospitalHandover> => {
    return authApi<PersistedHospitalHandover>(`/api/v1/emergency/handovers/${handoverId}/submit`, {
      method: "POST",
    });
  },

  acknowledgeHandover: async (
    handoverId: string,
    payload?: { receivingClinicianName?: string; acknowledgementNotes?: string }
  ): Promise<PersistedHospitalHandover> => {
    return authApi<PersistedHospitalHandover>(`/api/v1/emergency/handovers/${handoverId}/acknowledge`, {
      method: "POST",
      body: JSON.stringify(payload || {}),
    });
  },

  rejectHandover: async (
    handoverId: string,
    payload: { rejectionReason: string }
  ): Promise<PersistedHospitalHandover> => {
    return authApi<PersistedHospitalHandover>(`/api/v1/emergency/handovers/${handoverId}/reject`, {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },

  getPatientFieldRecords: async (patientId: string): Promise<PatientEmergencyFieldSummary> => {
    return authApi<PatientEmergencyFieldSummary>(`/api/v1/emergency/patients/${patientId}/field-records`);
  },

  /**
   * Looks up patient identity via audited emergency lookup and checks for existing active break-glass grants.
   */
  lookupEmergencyPatient: async (patientId: string): Promise<{ profile: PatientProfileData; activeGrant: EmergencyGrant | null }> => {
    const [lookupRes, grantsRes] = await Promise.all([
      authApi<any>(`/api/v1/emergency/patients/${patientId}/lookup`),
      emergencyService.listGrants(patientId),
    ]);
    const d = lookupRes?.data ?? lookupRes;
    const profile: PatientProfileData = {
      id: String(d.id),
      fullName: d.fullName || d.full_name || "Emergency Patient",
      email: "",
      dateOfBirth: d.dateOfBirth ?? d.date_of_birth ?? null,
      gender: d.gender ?? null,
      bloodGroup: d.bloodGroup ?? d.blood_group ?? null,
      city: d.city ?? null,
      allergies: [],
      medicalHistory: [],
    };
    const activeGrant = grantsRes.find((g) => g.active) || null;
    return {
      profile,
      activeGrant,
    };
  },

  /**
   * Requests audited break-glass emergency profile access with a mandatory clinical justification.
   */
  requestBreakGlass: async (patientId: string, reason: string): Promise<EmergencyGrant> => {
    return emergencyService.grantAccess(patientId, reason);
  },

  /**
   * Accesses target patient emergency clinical profile via valid break-glass grant.
   */
  getEmergencyAccessProfile: async (grantId: string): Promise<EmergencyAccessProfile> => {
    return emergencyService.accessProfile(grantId);
  },

  /**
   * Queries Clinical AI decision support alerts for an authorized patient.
   */
  getClinicalAlerts: async (patientId: string): Promise<ClinicalAlertOut[]> => {
    return clinicalAiService.getPatientAlerts(patientId);
  },

  /**
   * Retrieves accredited emergency hospital facilities with available services.
   */
  getDestinationHospitals: async (params?: { city?: string; search?: string }): Promise<EmergencyHospital[]> => {
    const res = await emergencyService.hospitals({
      limit: 50,
      city: params?.city,
      search: params?.search,
    });
    return res.data || [];
  },

  /**
   * Retrieves verified ambulance resources from directory.
   */
  getAmbulanceUnits: async (params?: { city?: string; serviceType?: string }): Promise<AmbulanceResource[]> => {
    const res = await emergencyService.ambulances({
      limit: 50,
      city: params?.city,
      serviceType: params?.serviceType,
    });
    return res.data || [];
  },

  /**
   * Truthful CAD / 108 and GPS boundary notices.
   */
  getAmbulanceGpsNotice: (): string => {
    return "Live ambulance GPS: Not Connected. Unit location is based on assigned station and crew-reported dispatch status.";
  },

  /**
   * Truthful hospital emergency capacity boundary notice.
   */
  getHospitalCapacityNotice: (): string => {
    return "Real-time capacity: Not Connected. Hospital emergency capability is verified from accredited facility directory.";
  },
};
