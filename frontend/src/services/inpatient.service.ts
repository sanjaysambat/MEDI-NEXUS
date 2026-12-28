import { authApi } from "@/lib/api";

export interface WardData {
  id: string;
  hospitalId: string;
  name: string;
  wardType:
    | "GENERAL"
    | "ICU"
    | "HDU"
    | "MATERNITY"
    | "PEDIATRIC"
    | "SURGICAL"
    | "ISOLATION"
    | "EMERGENCY"
    | "OTHER";
  departmentId?: string | null;
  departmentName?: string | null;
  floorLocation?: string | null;
  capacity: number;
  isActive: boolean;
  totalBeds: number;
  availableBeds: number;
  occupiedBeds: number;
  maintenanceBeds: number;
  occupancyPercentage: number;
  createdAt: string;
  updatedAt: string;
}

export interface WardInput {
  hospitalId: string;
  name: string;
  wardType?: string;
  departmentId?: string | null;
  floorLocation?: string | null;
  capacity?: number;
  isActive?: boolean;
}

export interface BedData {
  id: string;
  wardId: string;
  wardName?: string | null;
  wardType?: string | null;
  hospitalId: string;
  bedNumber: string;
  bedType:
    | "STANDARD"
    | "ICU"
    | "BARIATRIC"
    | "PEDIATRIC"
    | "ISOLATION"
    | "CRADLE"
    | "OTHER";
  status:
    | "AVAILABLE"
    | "RESERVED"
    | "OCCUPIED"
    | "CLEANING"
    | "MAINTENANCE"
    | "OUT_OF_SERVICE";
  isActive: boolean;
  currentAdmissionId?: string | null;
  currentPatientId?: string | null;
  currentPatientName?: string | null;
  allocatedAt?: string | null;
  createdAt: string;
  updatedAt: string;
}

export interface BedInput {
  wardId: string;
  bedNumber: string;
  bedType?: string;
  status?: string;
  isActive?: boolean;
}

export interface BedAllocationData {
  id: string;
  admissionId: string;
  bedId: string;
  bedNumber?: string | null;
  wardId: string;
  wardName?: string | null;
  patientId: string;
  hospitalId: string;
  allocatedAt: string;
  releasedAt?: string | null;
  isActive: boolean;
  allocationReason?: string | null;
}

export interface InpatientTransferData {
  id: string;
  admissionId: string;
  sourceWardId: string;
  sourceWardName?: string | null;
  sourceBedId: string;
  sourceBedNumber?: string | null;
  destinationWardId: string;
  destinationWardName?: string | null;
  destinationBedId: string;
  destinationBedNumber?: string | null;
  transferReason: string;
  requestedByUserId?: string | null;
  transferredAt: string;
  status: string;
}

export interface InpatientAdmissionData {
  id: string;
  admissionNumber: string;
  patientId: string;
  patientName?: string | null;
  patientGender?: string | null;
  patientBloodGroup?: string | null;
  hospitalId: string;
  hospitalName?: string | null;
  admittingDoctorId?: string | null;
  admittingDoctorName?: string | null;
  departmentId?: string | null;
  departmentName?: string | null;
  admissionDate: string;
  admissionReason: string;
  clinicalIndication?: string | null;
  admissionType: "EMERGENCY" | "ELECTIVE" | "TRANSFER" | "OBSERVATION" | "OTHER";
  priority: "ROUTINE" | "URGENT" | "STAT";
  status: "ADMITTED" | "TRANSFERRED" | "DISCHARGED" | "CANCELLED";
  dischargedAt?: string | null;
  dischargeReason?: string | null;
  dischargeNotes?: string | null;
  currentBedId?: string | null;
  currentBedNumber?: string | null;
  currentWardId?: string | null;
  currentWardName?: string | null;
  dischargeSummaryRecordId?: string | null;
  draftInvoiceId?: string | null;
  draftInvoiceNumber?: string | null;
  allocations?: BedAllocationData[];
  createdAt: string;
  updatedAt: string;
}

export interface AdmissionInput {
  patientId: string;
  hospitalId: string;
  admittingDoctorId?: string | null;
  departmentId?: string | null;
  admissionReason: string;
  clinicalIndication?: string | null;
  admissionType?: string;
  priority?: string;
  bedId?: string | null;
}

export interface WardOccupancyStats {
  wardId: string;
  wardName: string;
  wardType: string;
  totalBeds: number;
  availableBeds: number;
  occupiedBeds: number;
  reservedBeds: number;
  maintenanceBeds: number;
  occupancyPercentage: number;
}

export interface HospitalOccupancyData {
  hospitalId: string;
  hospitalName?: string | null;
  totalWards: number;
  activeWards: number;
  totalBeds: number;
  availableBeds: number;
  occupiedBeds: number;
  reservedBeds: number;
  maintenanceBeds: number;
  overallOccupancyPercentage: number;
  icuTotalBeds: number;
  icuAvailableBeds: number;
  icuOccupiedBeds: number;
  icuOccupancyPercentage: number;
  wards: WardOccupancyStats[];
  calculatedAt: string;
}

export const inpatientService = {
  // ─── Wards ─────────────────────────────────────────────────────────────
  listWards: async (params: {
    hospitalId: string;
    wardType?: string;
    isActive?: boolean;
  }): Promise<WardData[]> => {
    try {
      const q = new URLSearchParams();
      q.append("hospital_id", params.hospitalId);
      if (params.wardType) q.append("ward_type", params.wardType);
      if (params.isActive !== undefined) q.append("is_active", String(params.isActive));
      const res = await authApi<any>(`/api/v1/inpatient/wards?${q.toString()}`);
      return Array.isArray(res) ? res : res.items || res.data || [];
    } catch {
      return [];
    }
  },

  createWard: async (payload: WardInput): Promise<WardData> => {
    return authApi<WardData>("/api/v1/inpatient/wards", {
      method: "POST",
      body: JSON.stringify({
        hospital_id: payload.hospitalId,
        name: payload.name,
        ward_type: payload.wardType || "GENERAL",
        department_id: payload.departmentId || null,
        floor_location: payload.floorLocation || null,
        capacity: payload.capacity || 10,
        is_active: payload.isActive !== undefined ? payload.isActive : true,
      }),
    });
  },

  getWard: async (wardId: string): Promise<WardData> => {
    return authApi<WardData>(`/api/v1/inpatient/wards/${wardId}`);
  },

  updateWard: async (wardId: string, payload: Partial<WardInput>): Promise<WardData> => {
    return authApi<WardData>(`/api/v1/inpatient/wards/${wardId}`, {
      method: "PATCH",
      body: JSON.stringify({
        name: payload.name,
        ward_type: payload.wardType,
        department_id: payload.departmentId,
        floor_location: payload.floorLocation,
        capacity: payload.capacity,
        is_active: payload.isActive,
      }),
    });
  },

  // ─── Beds ──────────────────────────────────────────────────────────────
  listBeds: async (params?: {
    hospitalId?: string;
    wardId?: string;
    status?: string;
    isActive?: boolean;
  }): Promise<BedData[]> => {
    try {
      const q = new URLSearchParams();
      if (params?.hospitalId) q.append("hospital_id", params.hospitalId);
      if (params?.wardId) q.append("ward_id", params.wardId);
      if (params?.status) q.append("status", params.status);
      if (params?.isActive !== undefined) q.append("is_active", String(params.isActive));
      const res = await authApi<any>(`/api/v1/inpatient/beds?${q.toString()}`);
      return Array.isArray(res) ? res : res.items || res.data || [];
    } catch {
      return [];
    }
  },

  createBed: async (payload: BedInput): Promise<BedData> => {
    return authApi<BedData>("/api/v1/inpatient/beds", {
      method: "POST",
      body: JSON.stringify({
        ward_id: payload.wardId,
        bed_number: payload.bedNumber,
        bed_type: payload.bedType || "STANDARD",
        status: payload.status || "AVAILABLE",
        is_active: payload.isActive !== undefined ? payload.isActive : true,
      }),
    });
  },

  getBed: async (bedId: string): Promise<BedData> => {
    return authApi<BedData>(`/api/v1/inpatient/beds/${bedId}`);
  },

  updateBed: async (bedId: string, payload: Partial<BedInput>): Promise<BedData> => {
    return authApi<BedData>(`/api/v1/inpatient/beds/${bedId}`, {
      method: "PATCH",
      body: JSON.stringify({
        bed_number: payload.bedNumber,
        bed_type: payload.bedType,
        status: payload.status,
        is_active: payload.isActive,
      }),
    });
  },

  // ─── Admissions ────────────────────────────────────────────────────────
  listAdmissions: async (params?: {
    hospitalId?: string;
    patientId?: string;
    status?: string;
    skip?: number;
    limit?: number;
  }): Promise<InpatientAdmissionData[]> => {
    try {
      const q = new URLSearchParams();
      if (params?.hospitalId) q.append("hospital_id", params.hospitalId);
      if (params?.patientId) q.append("patient_id", params.patientId);
      if (params?.status) q.append("status", params.status);
      if (params?.skip !== undefined) q.append("skip", String(params.skip));
      if (params?.limit !== undefined) q.append("limit", String(params.limit));
      const res = await authApi<any>(`/api/v1/inpatient/admissions?${q.toString()}`);
      return Array.isArray(res) ? res : res.items || res.data || [];
    } catch {
      return [];
    }
  },

  createAdmission: async (payload: AdmissionInput): Promise<InpatientAdmissionData> => {
    return authApi<InpatientAdmissionData>("/api/v1/inpatient/admissions", {
      method: "POST",
      body: JSON.stringify({
        patient_id: payload.patientId,
        hospital_id: payload.hospitalId,
        admitting_doctor_id: payload.admittingDoctorId || null,
        department_id: payload.departmentId || null,
        admission_reason: payload.admissionReason,
        clinical_indication: payload.clinicalIndication || null,
        admission_type: payload.admissionType || "EMERGENCY",
        priority: payload.priority || "ROUTINE",
        bed_id: payload.bedId || null,
      }),
    });
  },

  getAdmission: async (admissionId: string): Promise<InpatientAdmissionData> => {
    return authApi<InpatientAdmissionData>(`/api/v1/inpatient/admissions/${admissionId}`);
  },

  // ─── Bed Allocation, Transfer & Discharge ──────────────────────────────
  allocateBed: async (
    admissionId: string,
    payload: { bedId: string; allocationReason?: string }
  ): Promise<InpatientAdmissionData> => {
    return authApi<InpatientAdmissionData>(
      `/api/v1/inpatient/admissions/${admissionId}/allocate-bed`,
      {
        method: "POST",
        body: JSON.stringify({
          bed_id: payload.bedId,
          allocation_reason: payload.allocationReason || null,
        }),
      }
    );
  },

  transferPatient: async (
    admissionId: string,
    payload: { destinationBedId: string; transferReason: string }
  ): Promise<InpatientTransferData> => {
    return authApi<InpatientTransferData>(
      `/api/v1/inpatient/admissions/${admissionId}/transfer`,
      {
        method: "POST",
        body: JSON.stringify({
          destination_bed_id: payload.destinationBedId,
          transfer_reason: payload.transferReason,
        }),
      }
    );
  },

  dischargePatient: async (
    admissionId: string,
    payload: { dischargeReason: string; dischargeNotes?: string }
  ): Promise<InpatientAdmissionData> => {
    return authApi<InpatientAdmissionData>(
      `/api/v1/inpatient/admissions/${admissionId}/discharge`,
      {
        method: "POST",
        body: JSON.stringify({
          discharge_reason: payload.dischargeReason,
          discharge_notes: payload.dischargeNotes || null,
        }),
      }
    );
  },

  // ─── Occupancy Analytics ───────────────────────────────────────────────
  getOccupancy: async (hospitalId: string): Promise<HospitalOccupancyData> => {
    return authApi<HospitalOccupancyData>(
      `/api/v1/inpatient/occupancy?hospital_id=${hospitalId}`
    );
  },
};
