import { authApi } from "@/lib/api";

export type ChargeCategory =
  | "CONSULTATION"
  | "PROCEDURE"
  | "LABORATORY"
  | "PHARMACY"
  | "INPATIENT"
  | "OTHER";

export type PaymentMethod =
  | "CASH"
  | "CARD"
  | "UPI"
  | "BANK_TRANSFER"
  | "INSURANCE"
  | "OTHER";

export interface InvoiceLineItem {
  id: string;
  invoiceId?: string;
  chargeCategory?: ChargeCategory;
  charge_category?: ChargeCategory;
  billingCode?: string | null;
  description: string;
  quantity: string | number;
  unitPrice?: string | number;
  unit_price?: string | number;
  lineTotal?: string | number;
  line_total?: string | number;
}

export interface BillingTransaction {
  id: string;
  invoiceId?: string;
  transactionType?: string;
  transaction_type?: string;
  amount: string | number;
  currency: string;
  paymentMethod?: string | null;
  referenceNumber?: string | null;
  reason?: string | null;
  previousBalance?: string | number;
  newBalance?: string | number;
  new_balance?: string | number;
  createdAt?: string;
  created_at?: string;
}

export interface PatientInvoice {
  id: string;
  invoiceNumber?: string;
  invoice_number?: string;
  patientId?: string;
  patient_id?: string;
  hospitalId?: string | null;
  insurancePolicyId?: string | null;
  insuranceClaimId?: string | null;
  preauthorizationId?: string | null;
  currency: string;
  status: string;
  subtotalAmount?: string | number;
  subtotal_amount?: string | number;
  taxAmount?: string | number;
  tax_amount?: string | number;
  adjustmentAmount?: string | number;
  adjustment_amount?: string | number;
  totalAmount?: string | number;
  total_amount?: string | number;
  paidAmount?: string | number;
  paid_amount?: string | number;
  balanceDue?: string | number;
  balance_due?: string | number;
  dueDate?: string | null;
  issuedAt?: string | null;
  notes?: string | null;
  version: number;
  lineItems?: InvoiceLineItem[];
  line_items?: InvoiceLineItem[];
  transactions?: BillingTransaction[];
  createdAt?: string;
}

export const billingService = {
  listInvoices: async (params?: { patientId?: string; status?: string }): Promise<PatientInvoice[]> => {
    const q = new URLSearchParams();
    if (params?.patientId) q.set("patient_id", params.patientId);
    if (params?.status && params.status !== "ALL") q.set("status", params.status);
    const qs = q.toString();
    const res = await authApi<PatientInvoice[]>(`/api/v1/billing/invoices${qs ? `?${qs}` : ""}`);
    return Array.isArray(res) ? res : [];
  },

  createInvoice: async (payload: {
    patientId: string;
    hospitalId?: string | null;
    insurancePolicyId?: string | null;
    insuranceClaimId?: string | null;
    preauthorizationId?: string | null;
    currency?: string;
    taxAmount?: string | number;
    dueDate?: string;
    notes?: string;
    issueImmediately?: boolean;
    charges: Array<{
      chargeCategory: ChargeCategory;
      description: string;
      billingCode?: string;
      quantity: string | number;
      unitPrice: string | number;
    }>;
  }): Promise<PatientInvoice> => {
    return authApi<PatientInvoice>("/api/v1/billing/invoices", {
      method: "POST",
      body: JSON.stringify({
        patient_id: payload.patientId,
        hospital_id: payload.hospitalId ?? null,
        insurance_policy_id: payload.insurancePolicyId ?? null,
        insurance_claim_id: payload.insuranceClaimId ?? null,
        preauthorization_id: payload.preauthorizationId ?? null,
        currency: payload.currency || "INR",
        tax_amount: String(payload.taxAmount ?? "0.00"),
        due_date: payload.dueDate || null,
        notes: payload.notes || null,
        issue_immediately: Boolean(payload.issueImmediately),
        charges: payload.charges.map((c) => ({
          charge_category: c.chargeCategory,
          description: c.description,
          billing_code: c.billingCode || null,
          quantity: String(c.quantity),
          unit_price: String(c.unitPrice),
        })),
      }),
    });
  },

  addCharge: async (
    invoiceId: string,
    payload: {
      chargeCategory: ChargeCategory;
      description: string;
      billingCode?: string;
      quantity: string | number;
      unitPrice: string | number;
    },
  ): Promise<PatientInvoice> => {
    return authApi<PatientInvoice>(`/api/v1/billing/invoices/${invoiceId}/charges`, {
      method: "POST",
      body: JSON.stringify({
        charge_category: payload.chargeCategory,
        description: payload.description,
        billing_code: payload.billingCode || null,
        quantity: String(payload.quantity),
        unit_price: String(payload.unitPrice),
      }),
    });
  },

  issueInvoice: async (invoiceId: string): Promise<PatientInvoice> => {
    return authApi<PatientInvoice>(`/api/v1/billing/invoices/${invoiceId}/issue`, {
      method: "POST",
    });
  },

  recordPayment: async (
    invoiceId: string,
    payload: {
      amount: string | number;
      paymentMethod: PaymentMethod;
      referenceNumber?: string;
      idempotencyKey?: string;
      notes?: string;
      expectedVersion?: number;
    },
  ): Promise<PatientInvoice> => {
    return authApi<PatientInvoice>(`/api/v1/billing/invoices/${invoiceId}/payments`, {
      method: "POST",
      body: JSON.stringify({
        amount: String(payload.amount),
        payment_method: payload.paymentMethod,
        reference_number: payload.referenceNumber || null,
        idempotency_key: payload.idempotencyKey || null,
        notes: payload.notes || null,
        expected_version: payload.expectedVersion ?? null,
      }),
    });
  },

  applyAdjustment: async (
    invoiceId: string,
    payload: {
      transactionType: "CREDIT_NOTE" | "REFUND" | "ADJUSTMENT";
      amount: string | number;
      reason: string;
      referenceNumber?: string;
      idempotencyKey?: string;
      expectedVersion?: number;
    },
  ): Promise<PatientInvoice> => {
    return authApi<PatientInvoice>(`/api/v1/billing/invoices/${invoiceId}/adjustments`, {
      method: "POST",
      body: JSON.stringify({
        transaction_type: payload.transactionType,
        amount: String(payload.amount),
        reason: payload.reason,
        reference_number: payload.referenceNumber || null,
        idempotency_key: payload.idempotencyKey || null,
        expected_version: payload.expectedVersion ?? null,
      }),
    });
  },

  listTransactions: async (invoiceId: string): Promise<BillingTransaction[]> => {
    const res = await authApi<BillingTransaction[]>(
      `/api/v1/billing/invoices/${invoiceId}/transactions`,
    );
    return Array.isArray(res) ? res : [];
  },
};
