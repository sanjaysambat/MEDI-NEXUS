"use client";

import { useCallback, useEffect, useState } from "react";
import { CreditCard, Receipt, RefreshCw } from "lucide-react";
import {
  billingService,
  type BillingTransaction,
  type PatientInvoice,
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

export default function PatientBillingInvoicesPage() {
  const [invoices, setInvoices] = useState<PatientInvoice[]>([]);
  const [selected, setSelected] = useState<PatientInvoice | null>(null);
  const [transactions, setTransactions] = useState<BillingTransaction[]>([]);
  const [loading, setLoading] = useState(true);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const loadInvoices = useCallback(async () => {
    setLoading(true);
    setErrorMsg(null);
    try {
      const list = await billingService.listInvoices();
      setInvoices(list);
    } catch (err: any) {
      setErrorMsg(err?.message || "Unable to load billing statements.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadInvoices();
  }, [loadInvoices]);

  const handleInspect = async (inv: PatientInvoice) => {
    setSelected(inv);
    setErrorMsg(null);
    try {
      const txns = await billingService.listTransactions(inv.id);
      setTransactions(txns);
    } catch (err: any) {
      setErrorMsg(err?.message || "Unable to load payment transaction history.");
    }
  };

  const totalDue = invoices.reduce((acc, i) => acc + Number(i.balanceDue ?? i.balance_due ?? 0), 0);
  const totalPaid = invoices.reduce((acc, i) => acc + Number(i.paidAmount ?? i.paid_amount ?? 0), 0);

  return (
    <WorkspaceErrorBoundary fallbackTitle="Patient Billing Statements could not be loaded">
      <div className="space-y-6">
        <PageHeader
          eyebrow="Patient Financial Statements"
          title="Billing, Itemized Invoices & Payment History"
          subtitle="Review verified hospital charges, insurance linkages, paid receipts, and remaining account balances."
          breadcrumbs={[
            { label: "Patient Portal", href: "/patient/dashboard" },
            { label: "Billing & Invoices" },
          ]}
          actions={
            <button type="button" onClick={() => void loadInvoices()} className="btn-secondary gap-1.5 text-xs">
              <RefreshCw className="h-3.5 w-3.5" />
              Refresh Statements
            </button>
          }
        />

        {errorMsg && (
          <div role="alert" className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-xs font-semibold text-rose-800">
            {errorMsg}
          </div>
        )}

        <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
          <KpiCard label="Invoices" value={invoices.length} detail="Hospital statements" icon={Receipt} tone="info" />
          <KpiCard label="Total Paid" value={formatMoney("INR", totalPaid)} detail="Verified settlements" icon={CreditCard} tone="ok" />
          <KpiCard label="Balance Due" value={formatMoney("INR", totalDue)} detail="Remaining balance" icon={Receipt} tone={totalDue > 0 ? "warn" : "neutral"} />
        </div>

        <div className="grid gap-6 lg:grid-cols-12">
          <div className="lg:col-span-5">
            <SectionCard title="Your Invoices">
              {loading ? (
                <p className="text-xs text-slate-500">Loading billing statements...</p>
              ) : invoices.length === 0 ? (
                <p className="text-xs text-slate-500">No invoices issued for your profile.</p>
              ) : (
                <div className="space-y-2.5">
                  {invoices.map((inv) => (
                    <button
                      key={inv.id}
                      type="button"
                      onClick={() => void handleInspect(inv)}
                      className={`w-full text-left rounded-xl border p-3.5 ${
                        selected?.id === inv.id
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
                      <p className="mt-1 text-xs text-slate-600">
                        Total: <strong>{formatMoney(inv.currency, inv.totalAmount ?? inv.total_amount)}</strong> • Due:{" "}
                        <strong className="text-purple-800">{formatMoney(inv.currency, inv.balanceDue ?? inv.balance_due)}</strong>
                      </p>
                    </button>
                  ))}
                </div>
              )}
            </SectionCard>
          </div>

          <div className="lg:col-span-7">
            <SectionCard title={selected ? `Statement ${selected.invoiceNumber || selected.invoice_number}` : "Statement Details"}>
              {!selected ? (
                <p className="text-xs text-slate-500">Select an invoice to view itemized charges and receipts.</p>
              ) : (
                <div className="space-y-4 text-xs">
                  <div className="space-y-1.5">
                    <h4 className="font-bold text-slate-700">Itemized Charges</h4>
                    {(selected.lineItems ?? selected.line_items ?? []).map((li) => (
                      <div key={li.id} className="flex items-center justify-between rounded-lg bg-slate-50 px-3 py-2">
                        <span>
                          <strong className="text-purple-800">[{li.chargeCategory || li.charge_category}]</strong>{" "}
                          {li.description}
                        </span>
                        <span className="font-mono font-bold">
                          {formatMoney(selected.currency, li.lineTotal ?? li.line_total)}
                        </span>
                      </div>
                    ))}
                  </div>
                  <div className="space-y-1.5 border-t border-slate-100 pt-3">
                    <h4 className="font-bold text-slate-700">Receipts &amp; Adjustments ({transactions.length})</h4>
                    {transactions.length === 0 ? (
                      <p className="text-slate-500">No payments or adjustments recorded.</p>
                    ) : (
                      transactions.map((t) => (
                        <div key={t.id} className="flex items-center justify-between rounded-lg border border-slate-200 px-3 py-2">
                          <span>{t.transactionType || t.transaction_type}</span>
                          <span className="font-mono font-semibold">{formatMoney(t.currency, t.amount)}</span>
                        </div>
                      ))
                    )}
                  </div>
                </div>
              )}
            </SectionCard>
          </div>
        </div>
      </div>
    </WorkspaceErrorBoundary>
  );
}
