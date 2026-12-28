"use client";

import { useCallback, useEffect, useState } from "react";
import { CreditCard, FilePlus2, Receipt, RefreshCw, ShieldAlert } from "lucide-react";
import {
  billingService,
  type BillingTransaction,
  type ChargeCategory,
  type PatientInvoice,
  type PaymentMethod,
} from "@/services/billing.service";
import {
  KpiCard,
  PageHeader,
  SectionCard,
  StatusPill,
  WorkspaceErrorBoundary,
} from "@/components/ui/enterprise";

function formatMoney(currency: string, val?: string | number | null): string {
  const num = Number(val ?? 0);
  const symbol = currency === "INR" ? "₹" : `${currency} `;
  return `${symbol}${num.toLocaleString("en-IN", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
}

export default function HospitalBillingRcmPage() {
  const [invoices, setInvoices] = useState<PatientInvoice[]>([]);
  const [selectedInvoice, setSelectedInvoice] = useState<PatientInvoice | null>(null);
  const [transactions, setTransactions] = useState<BillingTransaction[]>([]);
  const [loading, setLoading] = useState(true);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [successMsg, setSuccessMsg] = useState<string | null>(null);

  // Create invoice form
  const [patientId, setPatientId] = useState("");
  const [currency, setCurrency] = useState("INR");
  const [taxAmount, setTaxAmount] = useState("0.00");
  const [policyId, setPolicyId] = useState("");
  const [claimId, setClaimId] = useState("");
  const [chargeCategory, setChargeCategory] = useState<ChargeCategory>("CONSULTATION");
  const [chargeDesc, setChargeDesc] = useState("");
  const [chargeQty, setChargeQty] = useState("1");
  const [chargePrice, setChargePrice] = useState("500.00");
  const [issueNow, setIssueNow] = useState(true);

  // Payment / Adjustment form
  const [payAmount, setPayAmount] = useState("");
  const [payMethod, setPayMethod] = useState<PaymentMethod>("UPI");
  const [payRef, setPayRef] = useState("");
  const [adjType, setAdjType] = useState<"CREDIT_NOTE" | "REFUND" | "ADJUSTMENT">("CREDIT_NOTE");
  const [adjAmount, setAdjAmount] = useState("");
  const [adjReason, setAdjReason] = useState("");

  // Add itemized charge onto open/draft invoice
  const [addCategory, setAddCategory] = useState<ChargeCategory>("PHARMACY");
  const [addDesc, setAddDesc] = useState("");
  const [addQty, setAddQty] = useState("1");
  const [addPrice, setAddPrice] = useState("100.00");

  const loadInvoices = useCallback(async () => {
    setLoading(true);
    setErrorMsg(null);
    try {
      const list = await billingService.listInvoices();
      setInvoices(list);
      const urlInvoiceId =
        typeof window !== "undefined"
          ? new URLSearchParams(window.location.search).get("invoiceId")
          : null;
      const targetId = selectedInvoice?.id || urlInvoiceId;
      if (targetId) {
        const refreshed = list.find((i) => i.id === targetId) ?? null;
        setSelectedInvoice(refreshed);
        if (refreshed) {
          const txns = await billingService.listTransactions(refreshed.id);
          setTransactions(txns);
        }
      }
    } catch (err: any) {
      setErrorMsg(err?.message || "Failed to load hospital billing invoices.");
    } finally {
      setLoading(false);
    }
  }, [selectedInvoice]);

  useEffect(() => {
    void loadInvoices();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const handleSelectInvoice = async (inv: PatientInvoice) => {
    setSelectedInvoice(inv);
    setErrorMsg(null);
    try {
      const txns = await billingService.listTransactions(inv.id);
      setTransactions(txns);
    } catch (err: any) {
      setErrorMsg(err?.message || "Failed to load invoice transaction ledger.");
    }
  };

  const handleCreateInvoice = async (e: React.FormEvent) => {
    e.preventDefault();
    setErrorMsg(null);
    setSuccessMsg(null);
    try {
      const created = await billingService.createInvoice({
        patientId: patientId.trim(),
        currency: currency.trim().toUpperCase(),
        taxAmount: taxAmount || "0.00",
        insurancePolicyId: policyId.trim() || null,
        insuranceClaimId: claimId.trim() || null,
        issueImmediately: issueNow,
        charges: [
          {
            chargeCategory,
            description: chargeDesc.trim(),
            quantity: chargeQty,
            unitPrice: chargePrice,
          },
        ],
      });
      setChargeDesc("");
      setSuccessMsg(`Created invoice ${created.invoiceNumber || created.invoice_number} cleanly.`);
      await loadInvoices();
      await handleSelectInvoice(created);
    } catch (err: any) {
      setErrorMsg(err?.message || "Failed to create patient invoice.");
    }
  };

  const handleRecordPayment = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedInvoice) return;
    setErrorMsg(null);
    setSuccessMsg(null);
    try {
      const updated = await billingService.recordPayment(selectedInvoice.id, {
        amount: payAmount,
        paymentMethod: payMethod,
        referenceNumber: payRef.trim() || undefined,
        idempotencyKey: `pay-${selectedInvoice.id}-v${selectedInvoice.version}-${payAmount}`,
        expectedVersion: selectedInvoice.version,
      });
      setPayAmount("");
      setPayRef("");
      setSuccessMsg(`Recorded payment; remaining balance ${formatMoney(updated.currency, updated.balanceDue ?? updated.balance_due)}.`);
      await handleSelectInvoice(updated);
      await loadInvoices();
    } catch (err: any) {
      setErrorMsg(err?.message || "Payment posting failed validation or concurrency checks.");
    }
  };

  const handleApplyAdjustment = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedInvoice) return;
    setErrorMsg(null);
    setSuccessMsg(null);
    try {
      const updated = await billingService.applyAdjustment(selectedInvoice.id, {
        transactionType: adjType,
        amount: adjAmount,
        reason: adjReason.trim(),
        idempotencyKey: `adj-${selectedInvoice.id}-v${selectedInvoice.version}-${adjType}-${adjAmount}`,
        expectedVersion: selectedInvoice.version,
      });
      setAdjAmount("");
      setAdjReason("");
      setSuccessMsg(`Recorded ${adjType} with immutable financial audit trail.`);
      await handleSelectInvoice(updated);
      await loadInvoices();
    } catch (err: any) {
      setErrorMsg(err?.message || "Failed to record financial adjustment.");
    }
  };

  const handleAddCharge = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedInvoice) return;
    setErrorMsg(null);
    setSuccessMsg(null);
    try {
      const updated = await billingService.addCharge(selectedInvoice.id, {
        chargeCategory: addCategory,
        description: addDesc.trim(),
        quantity: addQty,
        unitPrice: addPrice,
      });
      setAddDesc("");
      setSuccessMsg("Added verified billing line item and recomputed totals.");
      await handleSelectInvoice(updated);
      await loadInvoices();
    } catch (err: any) {
      setErrorMsg(err?.message || "Failed to append itemized charge.");
    }
  };

  const handleIssueInvoice = async () => {
    if (!selectedInvoice) return;
    setErrorMsg(null);
    setSuccessMsg(null);
    try {
      const updated = await billingService.issueInvoice(selectedInvoice.id);
      setSuccessMsg(`Issued invoice ${updated.invoiceNumber || updated.invoice_number} for collection.`);
      await handleSelectInvoice(updated);
      await loadInvoices();
    } catch (err: any) {
      setErrorMsg(err?.message || "Failed to issue draft invoice.");
    }
  };

  const totalOutstanding = invoices.reduce(
    (acc, inv) => acc + Number(inv.balanceDue ?? inv.balance_due ?? 0),
    0,
  );
  const totalCollected = invoices.reduce(
    (acc, inv) => acc + Number(inv.paidAmount ?? inv.paid_amount ?? 0),
    0,
  );

  return (
    <WorkspaceErrorBoundary fallbackTitle="Hospital Billing & RCM workspace failed to load">
      <div className="space-y-6">
        <PageHeader
          eyebrow="Revenue Cycle & Financial Ledger"
          title="Hospital Billing & Revenue Cycle Management"
          subtitle="Manage itemized clinical invoices, insurance claim linkages, Decimal-exact payments, credit notes, refunds, and immutable audit history."
          breadcrumbs={[
            { label: "Hospital Operations", href: "/hospital/dashboard" },
            { label: "Billing & RCM" },
          ]}
          actions={
            <button type="button" onClick={() => void loadInvoices()} className="btn-secondary gap-1.5 text-xs">
              <RefreshCw className="h-3.5 w-3.5" />
              Refresh Ledger
            </button>
          }
        />

        {errorMsg && (
          <div role="alert" className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-xs font-semibold text-rose-800">
            {errorMsg}
          </div>
        )}
        {successMsg && (
          <div className="rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-xs font-semibold text-emerald-800">
            {successMsg}
          </div>
        )}

        <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
          <KpiCard label="Total Invoices" value={invoices.length} detail="Facility billing records" icon={Receipt} tone="info" />
          <KpiCard
            label="Collected Revenue"
            value={formatMoney("INR", totalCollected)}
            detail="Confirmed payments net of refunds"
            icon={CreditCard}
            tone="ok"
          />
          <KpiCard
            label="Outstanding Balance"
            value={formatMoney("INR", totalOutstanding)}
            detail="Open receivable accounts"
            icon={ShieldAlert}
            tone={totalOutstanding > 0 ? "warn" : "neutral"}
          />
        </div>

        <SectionCard title="Create Itemized Patient Invoice">
          <form onSubmit={handleCreateInvoice} className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Patient UUID *</label>
              <input
                type="text"
                required
                value={patientId}
                onChange={(e) => setPatientId(e.target.value)}
                placeholder="Patient Profile UUID"
                className="w-full rounded-xl border border-slate-200 px-3 py-2 text-xs"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Charge Category *</label>
              <select
                value={chargeCategory}
                onChange={(e) => setChargeCategory(e.target.value as ChargeCategory)}
                className="w-full rounded-xl border border-slate-200 px-3 py-2 text-xs"
              >
                <option value="CONSULTATION">CONSULTATION</option>
                <option value="PROCEDURE">PROCEDURE</option>
                <option value="LABORATORY">LABORATORY</option>
                <option value="PHARMACY">PHARMACY</option>
                <option value="INPATIENT">INPATIENT</option>
                <option value="OTHER">OTHER</option>
              </select>
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Charge Description *</label>
              <input
                type="text"
                required
                value={chargeDesc}
                onChange={(e) => setChargeDesc(e.target.value)}
                placeholder="e.g. Specialist Consultation / Lab Panel"
                className="w-full rounded-xl border border-slate-200 px-3 py-2 text-xs"
              />
            </div>
            <div className="grid grid-cols-2 gap-2">
              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1">Qty *</label>
                <input
                  type="number"
                  step="0.01"
                  min="0.01"
                  required
                  value={chargeQty}
                  onChange={(e) => setChargeQty(e.target.value)}
                  className="w-full rounded-xl border border-slate-200 px-3 py-2 text-xs"
                />
              </div>
              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1">Unit Price *</label>
                <input
                  type="number"
                  step="0.01"
                  min="0"
                  required
                  value={chargePrice}
                  onChange={(e) => setChargePrice(e.target.value)}
                  className="w-full rounded-xl border border-slate-200 px-3 py-2 text-xs"
                />
              </div>
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Currency</label>
              <input
                type="text"
                maxLength={3}
                value={currency}
                onChange={(e) => setCurrency(e.target.value)}
                className="w-full rounded-xl border border-slate-200 px-3 py-2 text-xs"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Tax Amount</label>
              <input
                type="number"
                step="0.01"
                min="0"
                value={taxAmount}
                onChange={(e) => setTaxAmount(e.target.value)}
                className="w-full rounded-xl border border-slate-200 px-3 py-2 text-xs"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Insurance Policy UUID</label>
              <input
                type="text"
                value={policyId}
                onChange={(e) => setPolicyId(e.target.value)}
                placeholder="Optional linked policy"
                className="w-full rounded-xl border border-slate-200 px-3 py-2 text-xs"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Insurance Claim UUID</label>
              <input
                type="text"
                value={claimId}
                onChange={(e) => setClaimId(e.target.value)}
                placeholder="Optional linked claim"
                className="w-full rounded-xl border border-slate-200 px-3 py-2 text-xs"
              />
            </div>
            <div className="sm:col-span-2 lg:col-span-4 flex items-center justify-between">
              <label className="inline-flex items-center gap-2 text-xs font-semibold text-slate-700">
                <input
                  type="checkbox"
                  checked={issueNow}
                  onChange={(e) => setIssueNow(e.target.checked)}
                />
                Issue invoice immediately upon creation
              </label>
              <button type="submit" className="btn-primary gap-1.5 text-xs">
                <FilePlus2 className="h-3.5 w-3.5" />
                Create Invoice
              </button>
            </div>
          </form>
        </SectionCard>

        <div className="grid gap-6 lg:grid-cols-12">
          <div className="lg:col-span-5">
            <SectionCard title={`Invoices (${invoices.length})`}>
              {loading ? (
                <p className="text-xs text-slate-500">Loading billing ledger...</p>
              ) : invoices.length === 0 ? (
                <p className="text-xs text-slate-500">No invoices found for your hospital facility.</p>
              ) : (
                <div className="space-y-2.5">
                  {invoices.map((inv) => (
                    <button
                      key={inv.id}
                      type="button"
                      onClick={() => void handleSelectInvoice(inv)}
                      className={`w-full text-left rounded-xl border p-3.5 transition-colors ${
                        selectedInvoice?.id === inv.id
                          ? "border-purple-500 bg-purple-50/70"
                          : "border-slate-200 bg-white hover:bg-slate-50"
                      }`}
                    >
                      <div className="flex items-center justify-between">
                        <span className="font-mono text-xs font-bold text-slate-900">
                          {inv.invoiceNumber || inv.invoice_number}
                        </span>
                        <StatusPill status={inv.status} />
                      </div>
                      <div className="mt-1.5 flex items-center justify-between text-xs text-slate-600">
                        <span>Total: <strong>{formatMoney(inv.currency, inv.totalAmount ?? inv.total_amount)}</strong></span>
                        <span>Balance: <strong className="text-purple-800">{formatMoney(inv.currency, inv.balanceDue ?? inv.balance_due)}</strong></span>
                      </div>
                    </button>
                  ))}
                </div>
              )}
            </SectionCard>
          </div>

          <div className="lg:col-span-7 space-y-4">
            {!selectedInvoice ? (
              <SectionCard title="Invoice Detail & Ledger">
                <p className="text-xs text-slate-500">
                  Select an invoice to inspect itemized charges, post payments, issue credit notes/refunds, or audit financial history.
                </p>
              </SectionCard>
            ) : (
              <>
                <SectionCard
                  title={`Invoice ${selectedInvoice.invoiceNumber || selectedInvoice.invoice_number} (v${selectedInvoice.version})`}
                  actions={
                    <div className="flex items-center gap-2">
                      {selectedInvoice.status === "DRAFT" && (
                        <button
                          type="button"
                          onClick={() => void handleIssueInvoice()}
                          className="rounded-lg bg-emerald-600 px-3 py-1 text-xs font-semibold text-white hover:bg-emerald-700"
                        >
                          Issue Draft Invoice
                        </button>
                      )}
                      <StatusPill status={selectedInvoice.status} />
                    </div>
                  }
                >
                  <div className="space-y-4 text-xs">
                    <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
                      <div>
                        <span className="text-slate-500">Total</span>
                        <p className="font-bold text-slate-900">
                          {formatMoney(selectedInvoice.currency, selectedInvoice.totalAmount ?? selectedInvoice.total_amount)}
                        </p>
                      </div>
                      <div>
                        <span className="text-slate-500">Paid</span>
                        <p className="font-bold text-emerald-700">
                          {formatMoney(selectedInvoice.currency, selectedInvoice.paidAmount ?? selectedInvoice.paid_amount)}
                        </p>
                      </div>
                      <div>
                        <span className="text-slate-500">Adjustments</span>
                        <p className="font-bold text-slate-700">
                          {formatMoney(selectedInvoice.currency, selectedInvoice.adjustmentAmount ?? selectedInvoice.adjustment_amount)}
                        </p>
                      </div>
                      <div>
                        <span className="text-slate-500">Balance Due</span>
                        <p className="font-bold text-purple-900">
                          {formatMoney(selectedInvoice.currency, selectedInvoice.balanceDue ?? selectedInvoice.balance_due)}
                        </p>
                      </div>
                    </div>

                    <div className="space-y-1.5 border-t border-slate-100 pt-3">
                      <h4 className="font-bold text-slate-700">Itemized Charges</h4>
                      {(selectedInvoice.lineItems ?? selectedInvoice.line_items ?? []).map((li) => (
                        <div key={li.id} className="flex items-center justify-between rounded-lg bg-slate-50 px-3 py-2">
                          <div>
                            <span className="font-semibold text-purple-800 mr-2">
                              [{li.chargeCategory || li.charge_category}]
                            </span>
                            <span className="text-slate-800">{li.description}</span>
                          </div>
                          <span className="font-mono font-semibold text-slate-900">
                            {formatMoney(selectedInvoice.currency, li.lineTotal ?? li.line_total)}
                          </span>
                        </div>
                      ))}
                    </div>

                    {!["PAID", "VOIDED", "REFUNDED"].includes(selectedInvoice.status) && (
                      <form onSubmit={handleAddCharge} className="grid gap-2 border-t border-slate-100 pt-3 sm:grid-cols-5">
                        <select
                          aria-label="Line item category"
                          value={addCategory}
                          onChange={(e) => setAddCategory(e.target.value as ChargeCategory)}
                          className="rounded-xl border border-slate-200 px-2.5 py-1.5 text-xs"
                        >
                          <option value="PHARMACY">PHARMACY</option>
                          <option value="LABORATORY">LABORATORY</option>
                          <option value="PROCEDURE">PROCEDURE</option>
                          <option value="CONSULTATION">CONSULTATION</option>
                          <option value="INPATIENT">INPATIENT</option>
                          <option value="OTHER">OTHER</option>
                        </select>
                        <input
                          type="text"
                          required
                          placeholder="Add itemized charge"
                          value={addDesc}
                          onChange={(e) => setAddDesc(e.target.value)}
                          className="sm:col-span-2 rounded-xl border border-slate-200 px-3 py-1.5 text-xs"
                        />
                        <div className="grid grid-cols-2 gap-1.5">
                          <input
                            type="number"
                            step="0.01"
                            min="0.01"
                            required
                            value={addQty}
                            onChange={(e) => setAddQty(e.target.value)}
                            className="rounded-xl border border-slate-200 px-2 py-1.5 text-xs"
                          />
                          <input
                            type="number"
                            step="0.01"
                            min="0"
                            required
                            value={addPrice}
                            onChange={(e) => setAddPrice(e.target.value)}
                            className="rounded-xl border border-slate-200 px-2 py-1.5 text-xs"
                          />
                        </div>
                        <button type="submit" className="btn-secondary text-xs">
                          Add Charge
                        </button>
                      </form>
                    )}

                    <form onSubmit={handleRecordPayment} className="grid gap-3 border-t border-slate-100 pt-3 sm:grid-cols-4">
                      <input
                        type="number"
                        step="0.01"
                        min="0.01"
                        required
                        value={payAmount}
                        onChange={(e) => setPayAmount(e.target.value)}
                        placeholder="Payment amount"
                        className="rounded-xl border border-slate-200 px-3 py-1.5 text-xs"
                      />
                      <select
                        value={payMethod}
                        onChange={(e) => setPayMethod(e.target.value as PaymentMethod)}
                        className="rounded-xl border border-slate-200 px-3 py-1.5 text-xs"
                      >
                        <option value="UPI">UPI</option>
                        <option value="CARD">CARD</option>
                        <option value="BANK_TRANSFER">BANK_TRANSFER</option>
                        <option value="CASH">CASH</option>
                        <option value="INSURANCE">INSURANCE</option>
                      </select>
                      <input
                        type="text"
                        value={payRef}
                        onChange={(e) => setPayRef(e.target.value)}
                        placeholder="Payment Ref #"
                        className="rounded-xl border border-slate-200 px-3 py-1.5 text-xs"
                      />
                      <button type="submit" className="btn-primary text-xs">
                        Post Payment
                      </button>
                    </form>

                    <form onSubmit={handleApplyAdjustment} className="grid gap-3 border-t border-slate-100 pt-3 sm:grid-cols-4">
                      <select
                        value={adjType}
                        onChange={(e) => setAdjType(e.target.value as "CREDIT_NOTE" | "REFUND" | "ADJUSTMENT")}
                        className="rounded-xl border border-slate-200 px-3 py-1.5 text-xs"
                      >
                        <option value="CREDIT_NOTE">CREDIT_NOTE</option>
                        <option value="REFUND">REFUND</option>
                        <option value="ADJUSTMENT">ADJUSTMENT</option>
                      </select>
                      <input
                        type="number"
                        step="0.01"
                        min="0.01"
                        required
                        value={adjAmount}
                        onChange={(e) => setAdjAmount(e.target.value)}
                        placeholder="Amount"
                        className="rounded-xl border border-slate-200 px-3 py-1.5 text-xs"
                      />
                      <input
                        type="text"
                        required
                        minLength={5}
                        value={adjReason}
                        onChange={(e) => setAdjReason(e.target.value)}
                        placeholder="Authorized reason (min 5 chars)"
                        className="rounded-xl border border-slate-200 px-3 py-1.5 text-xs"
                      />
                      <button type="submit" className="btn-secondary text-xs">
                        Record Credit / Refund
                      </button>
                    </form>
                  </div>
                </SectionCard>

                <SectionCard title={`Immutable Transaction Ledger (${transactions.length})`}>
                  {transactions.length === 0 ? (
                    <p className="text-xs text-slate-500">No financial transactions posted yet.</p>
                  ) : (
                    <div className="space-y-2 text-xs">
                      {transactions.map((txn) => (
                        <div key={txn.id} className="flex items-center justify-between rounded-xl border border-slate-200 p-3">
                          <div>
                            <span className="font-bold text-purple-900">
                              {txn.transactionType || txn.transaction_type}
                            </span>
                            {txn.reason && <span className="ml-2 text-slate-600">({txn.reason})</span>}
                            <p className="text-[11px] text-slate-400">
                              {new Date(txn.createdAt || txn.created_at || "").toLocaleString()}
                            </p>
                          </div>
                          <div className="text-right font-mono">
                            <p className="font-bold text-slate-900">
                              {formatMoney(txn.currency, txn.amount)}
                            </p>
                            <p className="text-[11px] text-slate-500">
                              Bal: {formatMoney(txn.currency, txn.newBalance ?? txn.new_balance)}
                            </p>
                          </div>
                        </div>
                      ))}
                    </div>
                  )}
                </SectionCard>
              </>
            )}
          </div>
        </div>
      </div>
    </WorkspaceErrorBoundary>
  );
}
