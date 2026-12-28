import { authApi } from "@/lib/api";

type ApiResponse<T> = { success: boolean; data: T; message?: string };

export interface Pharmacy {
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
}

export interface Medicine {
  id: string;
  name: string;
  genericName?: string | null;
  generic_name?: string | null;
  brandName?: string | null;
  brand_name?: string | null;
  manufacturer?: string | null;
  strength?: string | null;
  dosageForm?: string | null;
  dosage_form?: string | null;
  description?: string | null;
  prescriptionRequired?: boolean;
  prescription_required?: boolean;
  createdAt?: string | null;
}

export interface PharmacyInventory {
  id: string;
  pharmacyId?: string;
  pharmacy_id?: string;
  medicineId: string;
  medicine_id?: string;
  medicineName?: string | null;
  medicine_name?: string | null;
  medicineGenericName?: string | null;
  medicine_generic_name?: string | null;
  stockQuantity: number;
  stock_quantity?: number;
  price?: number | null;
  batchNumber?: string | null;
  batch_number?: string | null;
  expiryDate?: string | null;
  expiry_date?: string | null;
}

export interface PrescriptionItem {
  id: string;
  medicineId?: string;
  medicine_id?: string;
  medicineName?: string | null;
  medicine_name?: string | null;
  dosage?: string | null;
  frequency?: string | null;
  duration?: string | null;
  route?: string | null;
  instructions?: string | null;
}

export interface Prescription {
  id: string;
  patientId?: string;
  patient_id?: string;
  doctorId?: string;
  doctor_id?: string;
  doctorName?: string | null;
  doctor_name?: string | null;
  appointmentId?: string | null;
  appointment_id?: string | null;
  status: string;
  issuedAt?: string | null;
  issued_at?: string | null;
  expiresAt?: string | null;
  expires_at?: string | null;
  notes?: string | null;
  verificationToken?: string | null;
  verification_token?: string | null;
  createdAt?: string | null;
  created_at?: string | null;
  items: PrescriptionItem[];
}

export interface CreatePrescriptionItemPayload {
  medicineId: string;
  dosage?: string;
  frequency?: string;
  duration?: string;
  route?: string;
  instructions?: string;
}

export interface CreatePrescriptionPayload {
  patientId: string;
  appointmentId?: string;
  notes?: string;
  expiresAt?: string;
  items: CreatePrescriptionItemPayload[];
}

export const pharmacyService = {
  /**
   * List registered pharmacies directory.
   * Endpoint: GET /api/v1/pharmacy
   */
  list: async (params?: { city?: string; verificationStatus?: string; skip?: number; limit?: number }): Promise<Pharmacy[]> => {
    const searchParams = new URLSearchParams();
    if (params?.city) searchParams.append("city", params.city);
    if (params?.verificationStatus) searchParams.append("verification_status", params.verificationStatus);
    if (params?.skip != null) searchParams.append("skip", String(params.skip));
    if (params?.limit != null) searchParams.append("limit", String(params.limit));
    const qs = searchParams.toString();
    const res = await authApi<any>(`/api/v1/pharmacy${qs ? `?${qs}` : ""}`);
    return (res.items ?? res.data ?? (Array.isArray(res) ? res : [])) as Pharmacy[];
  },

  /**
   * Retrieve pharmacy details by ID.
   * Endpoint: GET /api/v1/pharmacy/{pharmacyId}
   */
  get: async (pharmacyId: string): Promise<Pharmacy> => {
    const res = await authApi<any>(`/api/v1/pharmacy/${pharmacyId}`);
    return (res.data ?? res) as Pharmacy;
  },

  /**
   * Search available medicine catalog / formulary.
   * Endpoint: GET /api/v1/pharmacy/medicines
   */
  listMedicines: async (params?: { search?: string; skip?: number; limit?: number }): Promise<Medicine[]> => {
    const searchParams = new URLSearchParams();
    if (params?.search) searchParams.append("search", params.search);
    if (params?.skip != null) searchParams.append("skip", String(params.skip));
    if (params?.limit != null) searchParams.append("limit", String(params.limit));
    const qs = searchParams.toString();
    const res = await authApi<any>(`/api/v1/pharmacy/medicines${qs ? `?${qs}` : ""}`);
    return (res.items ?? res.data ?? (Array.isArray(res) ? res : [])) as Medicine[];
  },

  /**
   * Alias for listMedicines to retrieve formulary catalogue.
   */
  getCatalog: async (params?: { search?: string; skip?: number; limit?: number }): Promise<Medicine[]> => {
    return pharmacyService.listMedicines(params);
  },

  /**
   * Add a medication to the shared formulary catalogue (Pharmacy / Admin).
   * Exact snake_case serialization enforced for Pydantic v2 ConfigDict(extra="forbid").
   * Endpoint: POST /api/v1/pharmacy/medicines
   */
  createMedicine: async (payload: {
    name: string;
    genericName?: string;
    brandName?: string;
    manufacturer?: string;
    strength?: string;
    dosageForm?: string;
    description?: string;
    prescriptionRequired?: boolean;
  }): Promise<Medicine> => {
    const body: Record<string, any> = {
      name: payload.name.trim(),
      prescription_required: payload.prescriptionRequired ?? true,
    };
    if (payload.genericName?.trim()) body.generic_name = payload.genericName.trim();
    if (payload.brandName?.trim()) body.brand_name = payload.brandName.trim();
    if (payload.manufacturer?.trim()) body.manufacturer = payload.manufacturer.trim();
    if (payload.strength?.trim()) body.strength = payload.strength.trim();
    if (payload.dosageForm?.trim()) body.dosage_form = payload.dosageForm.trim();
    if (payload.description?.trim()) body.description = payload.description.trim();

    const res = await authApi<any>("/api/v1/pharmacy/medicines", {
      method: "POST",
      body: JSON.stringify(body),
    });
    return (res.data ?? res) as Medicine;
  },

  /**
   * Get inventory stock of a specific pharmacy.
   * Endpoint: GET /api/v1/pharmacy/{pharmacyId}/inventory
   */
  getInventory: async (pharmacyId: string): Promise<PharmacyInventory[]> => {
    const res = await authApi<any>(`/api/v1/pharmacy/${pharmacyId}/inventory`);
    const raw = (res.items ?? res.data ?? (Array.isArray(res) ? res : [])) as any[];
    return raw.map((item) => ({
      id: item.id,
      pharmacyId: item.pharmacy_id ?? item.pharmacyId,
      medicineId: item.medicine_id ?? item.medicineId,
      medicineName: item.medicine?.name ?? item.medicine_name ?? item.medicineName,
      medicineGenericName: item.medicine?.generic_name ?? item.medicine_generic_name ?? item.medicineGenericName,
      stockQuantity: item.stock_quantity ?? item.stockQuantity ?? 0,
      price: item.price,
      batchNumber: item.batch_number ?? item.batchNumber,
      expiryDate: item.expiry_date ?? item.expiryDate,
    }));
  },

  /**
   * Add a medicine SKU or restock an existing SKU for a pharmacy facility.
   * Endpoint: POST /api/v1/pharmacy/{pharmacyId}/inventory
   */
  addInventory: async (
    pharmacyId: string,
    payload: {
      medicineId: string;
      quantity: number;
      price?: number;
      batchNumber?: string;
      expiryDate?: string;
      reason?: string;
    },
  ): Promise<PharmacyInventory> => {
    const body: Record<string, any> = {
      medicine_id: payload.medicineId,
      quantity: payload.quantity,
    };
    if (payload.price != null) body.price = payload.price;
    if (payload.batchNumber?.trim()) body.batch_number = payload.batchNumber.trim();
    if (payload.expiryDate?.trim()) body.expiry_date = payload.expiryDate.trim();
    if (payload.reason?.trim()) body.reason = payload.reason.trim();

    const item = await authApi<any>(`/api/v1/pharmacy/${pharmacyId}/inventory`, {
      method: "POST",
      body: JSON.stringify(body),
    });
    return {
      id: item.id,
      pharmacyId: item.pharmacy_id ?? item.pharmacyId,
      medicineId: item.medicine_id ?? item.medicineId,
      medicineName: item.medicine?.name ?? item.medicine_name ?? item.medicineName,
      medicineGenericName: item.medicine?.generic_name ?? item.medicine_generic_name ?? item.medicineGenericName,
      stockQuantity: item.stock_quantity ?? item.stockQuantity ?? 0,
      price: item.price,
      batchNumber: item.batch_number ?? item.batchNumber,
      expiryDate: item.expiry_date ?? item.expiryDate,
    };
  },

  /**
   * Adjust an inventory item's stock level (+/-) or metadata safely.
   * Endpoint: PATCH /api/v1/pharmacy/{pharmacyId}/inventory/{inventoryId}
   */
  adjustInventory: async (
    pharmacyId: string,
    inventoryId: string,
    payload: {
      quantityDelta?: number;
      stockQuantity?: number;
      transactionType?: "RESTOCK" | "ADJUSTMENT" | "EXPIRY_REMOVAL" | "DAMAGE_WRITE_OFF" | "CORRECTION";
      price?: number;
      batchNumber?: string;
      expiryDate?: string;
      reason: string;
    },
  ): Promise<PharmacyInventory> => {
    const body: Record<string, any> = {
      reason: payload.reason.trim(),
    };
    if (payload.quantityDelta != null) body.quantity_delta = payload.quantityDelta;
    if (payload.stockQuantity != null) body.stock_quantity = payload.stockQuantity;
    if (payload.transactionType) body.transaction_type = payload.transactionType;
    if (payload.price != null) body.price = payload.price;
    if (payload.batchNumber?.trim()) body.batch_number = payload.batchNumber.trim();
    if (payload.expiryDate?.trim()) body.expiry_date = payload.expiryDate.trim();

    const item = await authApi<any>(`/api/v1/pharmacy/${pharmacyId}/inventory/${inventoryId}`, {
      method: "PATCH",
      body: JSON.stringify(body),
    });
    return {
      id: item.id,
      pharmacyId: item.pharmacy_id ?? item.pharmacyId,
      medicineId: item.medicine_id ?? item.medicineId,
      medicineName: item.medicine?.name ?? item.medicine_name ?? item.medicineName,
      medicineGenericName: item.medicine?.generic_name ?? item.medicine_generic_name ?? item.medicineGenericName,
      stockQuantity: item.stock_quantity ?? item.stockQuantity ?? 0,
      price: item.price,
      batchNumber: item.batch_number ?? item.batchNumber,
      expiryDate: item.expiry_date ?? item.expiryDate,
    };
  },

  /**
   * List pharmacy inventory transaction ledger (restocks, adjustments, dispenses).
   * Endpoint: GET /api/v1/pharmacy/{pharmacyId}/inventory/transactions
   */
  listInventoryTransactions: async (pharmacyId: string, limit = 50): Promise<{ items: any[]; total: number }> => {
    const res = await authApi<any>(`/api/v1/pharmacy/${pharmacyId}/inventory/transactions?limit=${limit}`);
    return {
      items: res.items ?? res.data ?? [],
      total: res.total ?? 0,
    };
  },

  /**
   * List prescriptions for authenticated patient, doctor, or pharmacy staff.
   * Endpoint: GET /api/v1/prescriptions
   */
  listPrescriptions: async (params?: { patientId?: string; status?: string; page?: number; pageSize?: number } | string): Promise<Prescription[]> => {
    const searchParams = new URLSearchParams();
    if (typeof params === "string") {
      searchParams.append("patient_id", params);
    } else if (params) {
      if (params.patientId) searchParams.append("patient_id", params.patientId);
      if (params.status) searchParams.append("status", params.status);
      if (params.page) searchParams.append("page", String(params.page));
      if (params.pageSize) searchParams.append("page_size", String(params.pageSize));
    }
    const qs = searchParams.toString();
    const res = await authApi<any>(`/api/v1/prescriptions${qs ? `?${qs}` : ""}`);
    return (res.items ?? res.data ?? (Array.isArray(res) ? res : [])) as Prescription[];
  },

  /**
   * Retrieve prescription details with prescribed items.
   * Endpoint: GET /api/v1/prescriptions/{prescriptionId}
   */
  getPrescription: async (prescriptionId: string): Promise<Prescription> => {
    const res = await authApi<any>(`/api/v1/prescriptions/${prescriptionId}`);
    return (res.data ?? res) as Prescription;
  },

  /**
   * Doctor issues a new prescription for a patient.
   * Endpoint: POST /api/v1/pharmacy/prescriptions
   */
  createPrescription: async (payload: CreatePrescriptionPayload): Promise<Prescription> => {
    const body: Record<string, any> = {
      patient_id: payload.patientId,
      items: payload.items.map((item) => ({
        medicine_id: item.medicineId,
        dosage: item.dosage || null,
        frequency: item.frequency || null,
        duration: item.duration || null,
        route: item.route || null,
        instructions: item.instructions || null,
      })),
    };
    if (payload.appointmentId) body.appointment_id = payload.appointmentId;
    if (payload.notes) body.notes = payload.notes;
    if (payload.expiresAt) body.expires_at = payload.expiresAt;

    const res = await authApi<any>("/api/v1/pharmacy/prescriptions", {
      method: "POST",
      body: JSON.stringify(body),
    });
    return (res.data ?? res) as Prescription;
  },

  /**
   * Dispense a prescription with safe duplicate prevention and authoritative inventory deduction.
   * Exact snake_case serialization is enforced for Pydantic v2 ConfigDict(extra="forbid").
   * Endpoint: POST /api/v1/pharmacy/prescriptions/{prescriptionId}/dispense
   */
  dispensePrescription: async (prescriptionId: string, pharmacyId?: string): Promise<Prescription> => {
    const body: Record<string, any> = {};
    if (pharmacyId) {
      body.pharmacy_id = pharmacyId;
    }
    const res = await authApi<any>(`/api/v1/pharmacy/prescriptions/${prescriptionId}/dispense`, {
      method: "POST",
      body: JSON.stringify(body),
    });
    return (res.data ?? res) as Prescription;
  },

  /**
   * Verify prescription by secure digital cryptographic token (Pharmacy Staff / Admin).
   * Exact snake_case serialization is enforced for Pydantic v2 ConfigDict(extra="forbid").
   * Endpoint: POST /api/v1/pharmacy/prescriptions/verify-token
   */
  verifyToken: async (token: string): Promise<Prescription> => {
    const res = await authApi<any>("/api/v1/pharmacy/prescriptions/verify-token", {
      method: "POST",
      body: JSON.stringify({ token: token.trim() }),
    });
    return (res.data ?? res) as Prescription;
  },

  /**
   * Update prescription status (Pharmacy Staff / Admin).
   * Exact snake_case serialization is enforced for Pydantic v2 ConfigDict(extra="forbid").
   * Endpoint: PATCH /api/v1/pharmacy/prescriptions/{prescriptionId}/status
   */
  updatePrescriptionStatus: async (prescriptionId: string, status: string): Promise<Prescription> => {
    const res = await authApi<any>(`/api/v1/pharmacy/prescriptions/${prescriptionId}/status`, {
      method: "PATCH",
      body: JSON.stringify({ status: status.trim().toLowerCase() }),
    });
    return (res.data ?? res) as Prescription;
  },
};
