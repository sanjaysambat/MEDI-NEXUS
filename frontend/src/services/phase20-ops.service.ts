import { authApi } from "@/lib/api";

// ---------------------------------------------------------------------------
// 1. Operation Theatre (OT) Management
// ---------------------------------------------------------------------------

export interface OperationTheatre {
  id: string;
  hospitalId?: string;
  hospital_id?: string;
  name: string;
  theatreCode?: string;
  theatre_code?: string;
  theatreType?: string;
  theatre_type?: string;
  equipmentInventory?: { name: string }[];
  equipment_inventory?: { name: string }[];
  status: string;
}

export interface SurgerySchedule {
  id: string;
  hospitalId?: string;
  hospital_id?: string;
  operationTheatreId?: string;
  operation_theatre_id?: string;
  patientId?: string;
  patient_id?: string;
  leadSurgeonId?: string | null;
  lead_surgeon_id?: string | null;
  consentId?: string | null;
  consent_id?: string | null;
  procedureName?: string;
  procedure_name?: string;
  scheduledStart?: string;
  scheduled_start?: string;
  scheduledEnd?: string;
  scheduled_end?: string;
  status: string;
  priority: string;
  postOpNotes?: string | null;
  post_op_notes?: string | null;
  cancellationReason?: string | null;
  cancellation_reason?: string | null;
  version?: number;
}

export const otService = {
  listTheatres: async (): Promise<OperationTheatre[]> => {
    const res = await authApi<OperationTheatre[]>("/api/v1/ot/theatres");
    return Array.isArray(res) ? res : [];
  },
  createTheatre: async (payload: {
    name: string;
    theatreCode: string;
    theatreType?: string;
    equipmentInventory: { name: string }[];
  }): Promise<OperationTheatre> => {
    return authApi<OperationTheatre>("/api/v1/ot/theatres", {
      method: "POST",
      body: JSON.stringify({
        name: payload.name,
        theatre_code: payload.theatreCode,
        theatre_type: payload.theatreType || "GENERAL",
        equipment_inventory: payload.equipmentInventory,
      }),
    });
  },
  listSurgeries: async (statusFilter?: string): Promise<SurgerySchedule[]> => {
    const q = statusFilter ? `?status=${encodeURIComponent(statusFilter)}` : "";
    const res = await authApi<SurgerySchedule[]>(`/api/v1/ot/surgeries${q}`);
    return Array.isArray(res) ? res : [];
  },
  scheduleSurgery: async (payload: {
    operationTheatreId: string;
    patientId: string;
    leadSurgeonId: string;
    consentId?: string;
    procedureName: string;
    scheduledStart: string;
    scheduledEnd: string;
    priority: string;
  }): Promise<SurgerySchedule> => {
    return authApi<SurgerySchedule>("/api/v1/ot/surgeries", {
      method: "POST",
      body: JSON.stringify({
        operation_theatre_id: payload.operationTheatreId,
        patient_id: payload.patientId,
        lead_surgeon_id: payload.leadSurgeonId,
        consent_id: payload.consentId || null,
        procedure_name: payload.procedureName,
        scheduled_start: payload.scheduledStart,
        scheduled_end: payload.scheduledEnd,
        priority: payload.priority,
      }),
    });
  },
  transitionSurgery: async (
    surgeryId: string,
    targetStatus: string,
    notes?: string,
    expectedVersion?: number,
  ): Promise<SurgerySchedule> => {
    return authApi<SurgerySchedule>(`/api/v1/ot/surgeries/${surgeryId}/transition`, {
      method: "POST",
      body: JSON.stringify({
        status: targetStatus,
        post_op_notes: notes || null,
        expected_version: expectedVersion ?? null,
      }),
    });
  },
  cancelSurgery: async (surgeryId: string, reason: string): Promise<SurgerySchedule> => {
    return authApi<SurgerySchedule>(`/api/v1/ot/surgeries/${surgeryId}/cancel`, {
      method: "POST",
      body: JSON.stringify({ reason }),
    });
  },
};

// ---------------------------------------------------------------------------
// 2. OPD Queue Management
// ---------------------------------------------------------------------------

export interface OpdQueueEntry {
  id: string;
  hospitalId?: string;
  hospital_id?: string;
  departmentId?: string | null;
  department_id?: string | null;
  doctorId?: string;
  doctor_id?: string;
  patientId?: string;
  patient_id?: string;
  appointmentId?: string | null;
  appointment_id?: string | null;
  queueDate?: string;
  queue_date?: string;
  tokenNumber?: number;
  token_number?: number;
  tokenDisplay?: string;
  token_display?: string;
  priorityLevel?: string;
  priority_level?: string;
  priorityJustification?: string | null;
  priority_justification?: string | null;
  status: string;
  estimatedWaitMinutes?: number;
  estimated_wait_minutes?: number;
}

export const opdQueueService = {
  listQueue: async (doctorId?: string): Promise<OpdQueueEntry[]> => {
    const q = doctorId ? `?doctor_id=${encodeURIComponent(doctorId)}` : "";
    const res = await authApi<OpdQueueEntry[]>(`/api/v1/opd-queue${q}`);
    return Array.isArray(res) ? res : [];
  },
  checkInAppointment: async (payload: {
    appointmentId: string;
    priorityLevel: "ROUTINE" | "PRIORITY" | "URGENT";
    priorityJustification?: string;
  }): Promise<OpdQueueEntry> => {
    return authApi<OpdQueueEntry>("/api/v1/opd-queue/check-in", {
      method: "POST",
      body: JSON.stringify({
        appointment_id: payload.appointmentId,
        priority_level: payload.priorityLevel,
        priority_justification: payload.priorityJustification || null,
      }),
    });
  },
  updatePriority: async (
    entryId: string,
    priorityLevel: "ROUTINE" | "PRIORITY" | "URGENT",
    priorityJustification: string,
  ): Promise<OpdQueueEntry> => {
    return authApi<OpdQueueEntry>(`/api/v1/opd-queue/${entryId}/priority`, {
      method: "POST",
      body: JSON.stringify({
        priority_level: priorityLevel,
        priority_justification: priorityJustification,
      }),
    });
  },
  callNext: async (doctorId?: string): Promise<OpdQueueEntry> => {
    return authApi<OpdQueueEntry>("/api/v1/opd-queue/call-next", {
      method: "POST",
      body: JSON.stringify({
        doctor_id: doctorId || null,
      }),
    });
  },
  completeConsultation: async (entryId: string): Promise<OpdQueueEntry> => {
    return authApi<OpdQueueEntry>(`/api/v1/opd-queue/${entryId}/complete`, {
      method: "POST",
    });
  },
};

// ---------------------------------------------------------------------------
// 3. Central Procurement & Store Integration
// ---------------------------------------------------------------------------

export interface ProcurementVendor {
  id: string;
  name: string;
  vendorCode?: string;
  vendor_code?: string;
  contactEmail?: string | null;
  contact_email?: string | null;
  phone?: string | null;
  status: string;
}

export interface PurchaseRequisition {
  id: string;
  requisitionNumber?: string;
  requisition_number?: string;
  departmentName?: string;
  department_name?: string;
  status: string;
  itemsJson?: any[];
  items_json?: any[];
  estimatedTotal?: string | number;
  estimated_total?: string | number;
  rejectionReason?: string | null;
  rejection_reason?: string | null;
}

export interface PurchaseOrder {
  id: string;
  poNumber?: string;
  po_number?: string;
  vendorId?: string;
  vendor_id?: string;
  currency?: string;
  status: string;
  totalAmount?: string | number;
  total_amount?: string | number;
  lineItems?: {
    id: string;
    itemName?: string;
    item_name?: string;
    itemType?: string;
    item_type?: string;
    orderedQty?: number;
    ordered_qty?: number;
    receivedQty?: number;
    received_qty?: number;
    returnedQty?: number;
    returned_qty?: number;
    unitPrice?: string | number;
    unit_price?: string | number;
  }[];
  line_items?: any[];
}

export interface HospitalStoreStock {
  id: string;
  itemName?: string;
  item_name?: string;
  itemType?: string;
  item_type?: string;
  quantityOnHand?: number;
  quantity_on_hand?: number;
  lastUnitCost?: string | number;
  last_unit_cost?: string | number;
  updatedAt?: string;
  updated_at?: string;
}

export interface GoodsReceivedNote {
  id: string;
  hospitalId?: string;
  hospital_id?: string;
  purchaseOrderId?: string;
  purchase_order_id?: string;
  pharmacyId?: string | null;
  pharmacy_id?: string | null;
  grnNumber?: string;
  grn_number?: string;
  deliveryStatus?: string;
  delivery_status?: string;
  discrepancyNotes?: string | null;
  discrepancy_notes?: string | null;
  receivedItems?: any[];
  received_items?: any[];
  receivedAt?: string;
  received_at?: string;
}

export interface PurchaseReturn {
  id: string;
  hospitalId?: string;
  hospital_id?: string;
  purchaseOrderId?: string;
  purchase_order_id?: string;
  grnId?: string | null;
  grn_id?: string | null;
  returnNumber?: string;
  return_number?: string;
  reason: string;
  returnedItems?: any[];
  returned_items?: any[];
  creditExpectedAmount?: string | number;
  credit_expected_amount?: string | number;
  status: string;
  createdAt?: string;
  created_at?: string;
}

export const procurementService = {
  listVendors: async (): Promise<ProcurementVendor[]> => {
    const res = await authApi<ProcurementVendor[]>("/api/v1/procurement/vendors");
    return Array.isArray(res) ? res : [];
  },
  createVendor: async (payload: {
    name: string;
    vendorCode: string;
    contactEmail?: string;
    phone?: string;
  }): Promise<ProcurementVendor> => {
    return authApi<ProcurementVendor>("/api/v1/procurement/vendors", {
      method: "POST",
      body: JSON.stringify({
        name: payload.name,
        vendor_code: payload.vendorCode,
        contact_email: payload.contactEmail || null,
        phone: payload.phone || null,
      }),
    });
  },
  listRequisitions: async (): Promise<PurchaseRequisition[]> => {
    const res = await authApi<PurchaseRequisition[]>("/api/v1/procurement/requisitions");
    return Array.isArray(res) ? res : [];
  },
  createRequisition: async (payload: {
    departmentName: string;
    items: {
      item_name: string;
      item_type: "MEDICINE" | "CONSUMABLE" | "EQUIPMENT";
      medicine_id?: string | null;
      quantity: number;
      estimated_unit_cost: string;
    }[];
  }): Promise<PurchaseRequisition> => {
    return authApi<PurchaseRequisition>("/api/v1/procurement/requisitions", {
      method: "POST",
      body: JSON.stringify({
        department_name: payload.departmentName,
        items: payload.items,
      }),
    });
  },
  approveRequisition: async (reqId: string): Promise<PurchaseRequisition> => {
    return authApi<PurchaseRequisition>(`/api/v1/procurement/requisitions/${reqId}/approve`, {
      method: "POST",
    });
  },
  rejectRequisition: async (reqId: string, reason: string): Promise<PurchaseRequisition> => {
    return authApi<PurchaseRequisition>(`/api/v1/procurement/requisitions/${reqId}/reject`, {
      method: "POST",
      body: JSON.stringify({ reason }),
    });
  },
  listOrders: async (): Promise<PurchaseOrder[]> => {
    const res = await authApi<PurchaseOrder[]>("/api/v1/procurement/orders");
    return Array.isArray(res) ? res : [];
  },
  createOrder: async (payload: {
    vendorId: string;
    requisitionId?: string;
    items: { item_name: string; item_type: "MEDICINE" | "CONSUMABLE" | "EQUIPMENT"; ordered_qty: number; unit_price: string; medicine_id?: string }[];
  }): Promise<PurchaseOrder> => {
    return authApi<PurchaseOrder>("/api/v1/procurement/orders", {
      method: "POST",
      body: JSON.stringify({
        vendor_id: payload.vendorId,
        requisition_id: payload.requisitionId || null,
        items: payload.items,
      }),
    });
  },
  receiveGrn: async (
    poId: string,
    payload: {
      pharmacyId?: string;
      items: {
        po_item_id: string;
        received_qty: number;
        damaged_or_short_qty: number;
        batch_number?: string;
        expiry_date?: string;
      }[];
      discrepancyNotes?: string;
      idempotencyKey?: string;
    },
  ): Promise<GoodsReceivedNote> => {
    return authApi<GoodsReceivedNote>(`/api/v1/procurement/orders/${poId}/grn`, {
      method: "POST",
      body: JSON.stringify({
        pharmacy_id: payload.pharmacyId || null,
        items: payload.items,
        discrepancy_notes: payload.discrepancyNotes || null,
        idempotency_key: payload.idempotencyKey || null,
      }),
    });
  },
  listGrns: async (): Promise<GoodsReceivedNote[]> => {
    const res = await authApi<GoodsReceivedNote[]>("/api/v1/procurement/grns");
    return Array.isArray(res) ? res : [];
  },
  createReturn: async (payload: {
    purchaseOrderId: string;
    grnId?: string;
    reason: string;
    items: { po_item_id: string; return_qty: number }[];
  }): Promise<PurchaseReturn> => {
    return authApi<PurchaseReturn>("/api/v1/procurement/returns", {
      method: "POST",
      body: JSON.stringify({
        purchase_order_id: payload.purchaseOrderId,
        grn_id: payload.grnId || null,
        reason: payload.reason,
        items: payload.items,
      }),
    });
  },
  listReturns: async (): Promise<PurchaseReturn[]> => {
    const res = await authApi<PurchaseReturn[]>("/api/v1/procurement/returns");
    return Array.isArray(res) ? res : [];
  },
  listStoreStock: async (): Promise<HospitalStoreStock[]> => {
    const res = await authApi<HospitalStoreStock[]>("/api/v1/procurement/store-stock");
    return Array.isArray(res) ? res : [];
  },
};

// ---------------------------------------------------------------------------
// 4 & 5. HR Workforce & Payroll Management
// ---------------------------------------------------------------------------

export interface ShiftRoster {
  id: string;
  staffId?: string;
  staff_id?: string;
  shiftDate?: string;
  shift_date?: string;
  shiftType?: string;
  shift_type?: string;
  startTime?: string;
  start_time?: string;
  endTime?: string;
  end_time?: string;
  unitOrWard?: string | null;
  unit_or_ward?: string | null;
  status: string;
}

export interface AttendanceLog {
  id: string;
  staffId?: string;
  staff_id?: string;
  attendanceDate?: string;
  attendance_date?: string;
  workedHours?: string | number;
  worked_hours?: string | number;
  status: string;
  notes?: string | null;
}

export interface LeaveRequest {
  id: string;
  staffId?: string;
  staff_id?: string;
  leaveType?: string;
  leave_type?: string;
  startDate?: string;
  start_date?: string;
  endDate?: string;
  end_date?: string;
  totalDays?: string | number;
  total_days?: string | number;
  reason: string;
  status: string;
}

export interface OvertimeRecord {
  id: string;
  staffId?: string;
  staff_id?: string;
  workDate?: string;
  work_date?: string;
  hours: string | number;
  reason: string;
  status: string;
}

export interface JobPosting {
  id: string;
  title: string;
  department: string;
  roleTitle?: string;
  role_title?: string;
  openingsCount?: number;
  openings_count?: number;
  status: string;
}

export interface JobApplicant {
  id: string;
  postingId?: string;
  posting_id?: string;
  fullName?: string;
  full_name?: string;
  email: string;
  stage: string;
  hiredStaffId?: string | null;
  hired_staff_id?: string | null;
}

export interface SalaryStructure {
  id: string;
  staffId?: string;
  staff_id?: string;
  currency: string;
  baseMonthlySalary?: string | number;
  base_monthly_salary?: string | number;
  overtimeHourlyRate?: string | number;
  overtime_hourly_rate?: string | number;
  workingDaysBasis?: number;
  working_days_basis?: number;
  taxJurisdictionNote?: string;
  tax_jurisdiction_note?: string;
}

export interface PayrollRun {
  id: string;
  periodYear?: number;
  period_year?: number;
  periodMonth?: number;
  period_month?: number;
  currency: string;
  status: string;
  totalGross?: string | number;
  total_gross?: string | number;
  totalDeductions?: string | number;
  total_deductions?: string | number;
  totalNet?: string | number;
  total_net?: string | number;
}

export interface Payslip {
  id: string;
  payrollRunId?: string;
  payroll_run_id?: string;
  staffId?: string;
  staff_id?: string;
  periodYear?: number;
  period_year?: number;
  periodMonth?: number;
  period_month?: number;
  currency: string;
  attendedDays?: string | number;
  attended_days?: string | number;
  approvedLeaveDays?: string | number;
  approved_leave_days?: string | number;
  authorizedOvertimeHours?: string | number;
  authorized_overtime_hours?: string | number;
  grossPay?: string | number;
  gross_pay?: string | number;
  deductionsTotal?: string | number;
  deductions_total?: string | number;
  netPay?: string | number;
  net_pay?: string | number;
  jurisdictionComplianceNotice?: string;
  jurisdiction_compliance_notice?: string;
  status: string;
}

export const workforceService = {
  listRosters: async (selfOnly = false): Promise<ShiftRoster[]> => {
    const res = await authApi<ShiftRoster[]>(`/api/v1/workforce/rosters?self_only=${selfOnly}`);
    return Array.isArray(res) ? res : [];
  },
  createRoster: async (payload: {
    staffId: string;
    shiftDate: string;
    shiftType: "MORNING" | "EVENING" | "NIGHT" | "ON_CALL";
    startTime: string;
    endTime: string;
    scheduledHours: string;
    unitOrWard?: string;
  }): Promise<ShiftRoster> => {
    return authApi<ShiftRoster>("/api/v1/workforce/rosters", {
      method: "POST",
      body: JSON.stringify({
        staff_id: payload.staffId,
        shift_date: payload.shiftDate,
        shift_type: payload.shiftType,
        start_time: payload.startTime,
        end_time: payload.endTime,
        scheduled_hours: payload.scheduledHours,
        unit_or_ward: payload.unitOrWard || null,
      }),
    });
  },
  listAttendance: async (selfOnly = false): Promise<AttendanceLog[]> => {
    const res = await authApi<AttendanceLog[]>(`/api/v1/workforce/attendance?self_only=${selfOnly}`);
    return Array.isArray(res) ? res : [];
  },
  recordAttendance: async (payload: {
    staffId?: string;
    attendanceDate: string;
    workedHours: string;
    status: "PRESENT" | "HALF_DAY" | "REMOTE" | "LATE" | "ABSENT";
    notes?: string;
  }): Promise<AttendanceLog> => {
    return authApi<AttendanceLog>("/api/v1/workforce/attendance", {
      method: "POST",
      body: JSON.stringify({
        staff_id: payload.staffId || null,
        attendance_date: payload.attendanceDate,
        worked_hours: payload.workedHours,
        status: payload.status,
        notes: payload.notes || null,
      }),
    });
  },
  listLeaves: async (selfOnly = false): Promise<LeaveRequest[]> => {
    const res = await authApi<LeaveRequest[]>(`/api/v1/workforce/leaves?self_only=${selfOnly}`);
    return Array.isArray(res) ? res : [];
  },
  applyLeave: async (payload: {
    staffId?: string;
    leaveType: "ANNUAL" | "SICK" | "CASUAL" | "MATERNITY" | "UNPAID";
    startDate: string;
    endDate: string;
    totalDays: string;
    reason: string;
  }): Promise<LeaveRequest> => {
    return authApi<LeaveRequest>("/api/v1/workforce/leaves", {
      method: "POST",
      body: JSON.stringify({
        staff_id: payload.staffId || null,
        leave_type: payload.leaveType,
        start_date: payload.startDate,
        end_date: payload.endDate,
        total_days: payload.totalDays,
        reason: payload.reason,
      }),
    });
  },
  decideLeave: async (leaveId: string, decision: "APPROVED" | "REJECTED" | "CANCELLED", reviewerNotes?: string): Promise<LeaveRequest> => {
    return authApi<LeaveRequest>(`/api/v1/workforce/leaves/${leaveId}/decide`, {
      method: "POST",
      body: JSON.stringify({
        decision,
        reviewer_notes: reviewerNotes || null,
      }),
    });
  },
  listOvertime: async (selfOnly = false): Promise<OvertimeRecord[]> => {
    const res = await authApi<OvertimeRecord[]>(`/api/v1/workforce/overtime?self_only=${selfOnly}`);
    return Array.isArray(res) ? res : [];
  },
  recordOvertime: async (payload: {
    staffId?: string;
    workDate: string;
    hours: string;
    reason: string;
  }): Promise<OvertimeRecord> => {
    return authApi<OvertimeRecord>("/api/v1/workforce/overtime", {
      method: "POST",
      body: JSON.stringify({
        staff_id: payload.staffId || null,
        work_date: payload.workDate,
        hours: payload.hours,
        reason: payload.reason,
      }),
    });
  },
  authorizeOvertime: async (overtimeId: string, decision: "AUTHORIZED" | "REJECTED"): Promise<OvertimeRecord> => {
    return authApi<OvertimeRecord>(`/api/v1/workforce/overtime/${overtimeId}/authorize`, {
      method: "POST",
      body: JSON.stringify({ decision }),
    });
  },
  listPostings: async (): Promise<JobPosting[]> => {
    const res = await authApi<JobPosting[]>("/api/v1/workforce/recruitment/postings");
    return Array.isArray(res) ? res : [];
  },
  createPosting: async (payload: {
    title: string;
    department: string;
    roleTitle: string;
    openingsCount: number;
  }): Promise<JobPosting> => {
    return authApi<JobPosting>("/api/v1/workforce/recruitment/postings", {
      method: "POST",
      body: JSON.stringify({
        title: payload.title,
        department: payload.department,
        role_title: payload.roleTitle,
        openings_count: payload.openingsCount,
      }),
    });
  },
  listApplicants: async (): Promise<JobApplicant[]> => {
    const res = await authApi<JobApplicant[]>("/api/v1/workforce/recruitment/applicants");
    return Array.isArray(res) ? res : [];
  },
  createApplicant: async (payload: {
    postingId: string;
    fullName: string;
    email: string;
    qualification?: string;
  }): Promise<JobApplicant> => {
    return authApi<JobApplicant>("/api/v1/workforce/recruitment/applicants", {
      method: "POST",
      body: JSON.stringify({
        posting_id: payload.postingId,
        full_name: payload.fullName,
        email: payload.email,
        qualification: payload.qualification || null,
      }),
    });
  },
  advanceApplicantStage: async (
    applicantId: string,
    stage: "APPLIED" | "SCREENING" | "INTERVIEW" | "OFFERED" | "HIRED" | "REJECTED",
  ): Promise<JobApplicant> => {
    return authApi<JobApplicant>(`/api/v1/workforce/recruitment/applicants/${applicantId}/stage`, {
      method: "POST",
      body: JSON.stringify({ stage }),
    });
  },
  listSalaryStructures: async (): Promise<SalaryStructure[]> => {
    const res = await authApi<SalaryStructure[]>("/api/v1/workforce/payroll/salary-structures");
    return Array.isArray(res) ? res : [];
  },
  upsertSalaryStructure: async (payload: {
    staffId: string;
    currency: string;
    baseMonthlySalary: string;
    allowances: Record<string, string>;
    deductions: Record<string, string>;
    overtimeHourlyRate: string;
    workingDaysBasis: number;
    effectiveFrom: string;
  }): Promise<SalaryStructure> => {
    return authApi<SalaryStructure>("/api/v1/workforce/payroll/salary-structures", {
      method: "POST",
      body: JSON.stringify({
        staff_id: payload.staffId,
        currency: payload.currency,
        base_monthly_salary: payload.baseMonthlySalary,
        allowances: payload.allowances,
        deductions: payload.deductions,
        overtime_hourly_rate: payload.overtimeHourlyRate,
        working_days_basis: payload.workingDaysBasis,
        effective_from: payload.effectiveFrom,
      }),
    });
  },
  listPayrollRuns: async (): Promise<PayrollRun[]> => {
    const res = await authApi<PayrollRun[]>("/api/v1/workforce/payroll/runs");
    return Array.isArray(res) ? res : [];
  },
  generatePayrollRun: async (periodYear: number, periodMonth: number, hospitalId?: string): Promise<PayrollRun> => {
    const body: Record<string, unknown> = {
      period_year: periodYear,
      period_month: periodMonth,
    };
    if (hospitalId?.trim()) body.hospital_id = hospitalId.trim();
    return authApi<PayrollRun>("/api/v1/workforce/payroll/runs", {
      method: "POST",
      body: JSON.stringify(body),
    });
  },
  approvePayrollRun: async (runId: string): Promise<PayrollRun> => {
    return authApi<PayrollRun>(`/api/v1/workforce/payroll/runs/${runId}/approve`, {
      method: "POST",
    });
  },
  listPayslips: async (selfOnly = false): Promise<Payslip[]> => {
    const res = await authApi<Payslip[]>(`/api/v1/workforce/payroll/payslips?self_only=${selfOnly}`);
    return Array.isArray(res) ? res : [];
  },
};

// ---------------------------------------------------------------------------
// 6 & 7. Insurance Denials & Disease Surveillance
// ---------------------------------------------------------------------------

export interface InsuranceDenial {
  id: string;
  claimId?: string;
  claim_id?: string;
  denialCategory?: string;
  denial_category?: string;
  denialCode?: string | null;
  denial_code?: string | null;
  denialReason?: string;
  denial_reason?: string;
  deniedAmount?: string | number;
  denied_amount?: string | number;
  status: string;
  followUpDeadline?: string | null;
  follow_up_deadline?: string | null;
  resubmissionCount?: number;
  resubmission_count?: number;
  version: number;
}

export interface DenialAnalytics {
  totalDenials?: number;
  total_denials?: number;
  openCount?: number;
  open_count?: number;
  appealedOrResubmittedCount?: number;
  appealed_or_resubmitted_count?: number;
  overturnedCount?: number;
  overturned_count?: number;
  totalDeniedAmount?: string | number;
  total_denied_amount?: string | number;
  recoveredAmount?: string | number;
  recovered_amount?: string | number;
  overdueFollowups?: number;
  overdue_followups?: number;
}

export const denialService = {
  listDenials: async (): Promise<InsuranceDenial[]> => {
    const res = await authApi<InsuranceDenial[]>("/api/v1/denials");
    return Array.isArray(res) ? res : [];
  },
  analytics: async (): Promise<DenialAnalytics> => {
    return authApi<DenialAnalytics>("/api/v1/denials/analytics");
  },
  createDenial: async (payload: {
    claimId: string;
    denialCategory: string;
    denialCode?: string;
    denialReason: string;
    deniedAmount: string;
    followUpDeadline?: string;
  }): Promise<InsuranceDenial> => {
    return authApi<InsuranceDenial>("/api/v1/denials", {
      method: "POST",
      body: JSON.stringify({
        claim_id: payload.claimId,
        denial_category: payload.denialCategory,
        denial_code: payload.denialCode || null,
        denial_reason: payload.denialReason,
        denied_amount: payload.deniedAmount,
        follow_up_deadline: payload.followUpDeadline || null,
      }),
    });
  },
  appealDenial: async (
    denialId: string,
    payload: {
      appealJustification: string;
      supportingDocumentIds: string[];
      resubmitClaim: boolean;
      expectedVersion?: number;
    },
  ): Promise<InsuranceDenial> => {
    return authApi<InsuranceDenial>(`/api/v1/denials/${denialId}/appeal`, {
      method: "POST",
      body: JSON.stringify({
        appeal_justification: payload.appealJustification,
        supporting_document_ids: payload.supportingDocumentIds,
        resubmit_claim: payload.resubmitClaim,
        expected_version: payload.expectedVersion ?? null,
      }),
    });
  },
  resolveDenial: async (
    denialId: string,
    resolution: "OVERTURNED" | "WRITTEN_OFF",
    notes?: string,
  ): Promise<InsuranceDenial> => {
    return authApi<InsuranceDenial>(`/api/v1/denials/${denialId}/resolve`, {
      method: "POST",
      body: JSON.stringify({ resolution, notes: notes || null }),
    });
  },
};

export interface SurveillanceCaseDefinition {
  id: string;
  code: string;
  title: string;
  clinicalCriteria?: string;
  clinical_criteria?: string;
  severityTier?: string;
  severity_tier?: string;
  isActive?: boolean;
}

export interface SurveillanceAggregate {
  id: string;
  hospitalId?: string;
  hospital_id?: string;
  caseDefinitionId?: string;
  case_definition_id?: string;
  reportingPeriodStart?: string;
  reporting_period_start?: string;
  reportingPeriodEnd?: string;
  reporting_period_end?: string;
  confirmedCaseCount?: number;
  confirmed_case_count?: number;
  suspectedCaseCount?: number;
  suspected_case_count?: number;
  hospitalizedCount?: number;
  hospitalized_count?: number;
  deidentificationStatus?: string;
  deidentification_status?: string;
}

export interface SurveillanceSummaryExport {
  generatedAt?: string;
  generated_at?: string;
  deidentificationStatus?: string;
  deidentification_status?: string;
  externalGatewayConnected?: boolean;
  external_gateway_connected?: boolean;
  externalGatewayNotice?: string;
  external_gateway_notice?: string;
  totalReports?: number;
  total_reports?: number;
  totalConfirmedCases?: number;
  total_confirmed_cases?: number;
  totalSuspectedCases?: number;
  total_suspected_cases?: number;
  totalHospitalizedCases?: number;
  total_hospitalized_cases?: number;
  items: SurveillanceAggregate[];
}

export const surveillanceService = {
  listDefinitions: async (): Promise<SurveillanceCaseDefinition[]> => {
    const res = await authApi<SurveillanceCaseDefinition[]>("/api/v1/surveillance/definitions");
    return Array.isArray(res) ? res : [];
  },
  createDefinition: async (payload: {
    code: string;
    title: string;
    clinicalCriteria: string;
    icd10OrLoincCodes: string[];
    severityTier: "ROUTINE" | "NOTIFIABLE" | "IMMEDIATE_ALERT";
  }): Promise<SurveillanceCaseDefinition> => {
    return authApi<SurveillanceCaseDefinition>("/api/v1/surveillance/definitions", {
      method: "POST",
      body: JSON.stringify({
        code: payload.code,
        title: payload.title,
        clinical_criteria: payload.clinicalCriteria,
        icd10_or_loinc_codes: payload.icd10OrLoincCodes,
        severity_tier: payload.severityTier,
      }),
    });
  },
  listAggregates: async (): Promise<SurveillanceAggregate[]> => {
    const res = await authApi<SurveillanceAggregate[]>("/api/v1/surveillance/aggregates");
    return Array.isArray(res) ? res : [];
  },
  submitAggregate: async (payload: {
    hospitalId?: string;
    caseDefinitionId: string;
    reportingPeriodStart: string;
    reportingPeriodEnd: string;
    confirmedCaseCount: number;
    suspectedCaseCount: number;
    hospitalizedCount: number;
  }): Promise<SurveillanceAggregate> => {
    return authApi<SurveillanceAggregate>("/api/v1/surveillance/aggregates", {
      method: "POST",
      body: JSON.stringify({
        hospital_id: payload.hospitalId || null,
        case_definition_id: payload.caseDefinitionId,
        reporting_period_start: payload.reportingPeriodStart,
        reporting_period_end: payload.reportingPeriodEnd,
        confirmed_case_count: payload.confirmedCaseCount,
        suspected_case_count: payload.suspectedCaseCount,
        hospitalized_count: payload.hospitalizedCount,
      }),
    });
  },
  exportSummary: async (): Promise<SurveillanceSummaryExport> => {
    return authApi<SurveillanceSummaryExport>("/api/v1/surveillance/export");
  },
};
