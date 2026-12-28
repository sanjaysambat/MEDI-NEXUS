"use client";

import { useCallback, useEffect, useState } from "react";
import { CheckCircle2, Info, PlusCircle, RefreshCw, ShieldAlert, Wallet } from "lucide-react";
import {
  workforceService,
  type PayrollRun,
  type Payslip,
  type SalaryStructure,
} from "@/services/phase20-ops.service";
import { hospitalService } from "@/services/hospital.service";
import { hrService } from "@/services/hr.service";
import {
  KpiCard,
  PageHeader,
  SectionCard,
  StatusPill,
  WorkspaceErrorBoundary,
} from "@/components/ui/enterprise";

const field = (obj: any, camel: string, snake: string) => obj?.[camel] ?? obj?.[snake];

export default function HrPayrollPage() {
  const [structures, setStructures] = useState<SalaryStructure[]>([]);
  const [runs, setRuns] = useState<PayrollRun[]>([]);
  const [payslips, setPayslips] = useState<Payslip[]>([]);
  const [hospitals, setHospitals] = useState<Array<{ id: string; name: string }>>([]);
  const [staffRoster, setStaffRoster] = useState<Array<{ id: string; fullName: string; employeeCode: string; department: string; userId?: string | null }>>([]);
  const [loading, setLoading] = useState(true);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [successMsg, setSuccessMsg] = useState<string | null>(null);

  // Salary structure form
  const [staffId, setStaffId] = useState("");
  const [baseSalary, setBaseSalary] = useState("60000.00");
  const [hraAllowance, setHraAllowance] = useState("10000.00");
  const [fixedDeduction, setFixedDeduction] = useState("1500.00");
  const [otRate, setOtRate] = useState("500.00");
  const [workingDays, setWorkingDays] = useState("26");
  const [effectiveFrom, setEffectiveFrom] = useState("2026-01-01");

  // Run generation form
  const [hospitalId, setHospitalId] = useState("");
  const [periodYear, setPeriodYear] = useState(2026);
  const [periodMonth, setPeriodMonth] = useState(12);

  const loadData = useCallback(async () => {
    setLoading(true);
    setErrorMsg(null);
    try {
      const [s, r, p, hosps, hrRes] = await Promise.all([
        workforceService.listSalaryStructures(),
        workforceService.listPayrollRuns(),
        workforceService.listPayslips(false),
        hospitalService.list({ limit: 50 }).catch(() => []),
        hrService.listPersistedStaff({ limit: 100 }).catch(() => ({ items: [] })),
      ]);
      setStructures(s);
      setRuns(r);
      setPayslips(p);
      setHospitals(Array.isArray(hosps) ? hosps : []);
      setStaffRoster(Array.isArray(hrRes?.items) ? hrRes.items : []);
    } catch (err: any) {
      setErrorMsg(err?.message || "Failed to load payroll data.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  const handleSaveStructure = async (e: React.FormEvent) => {
    e.preventDefault();
    setErrorMsg(null);
    setSuccessMsg(null);
    try {
      await workforceService.upsertSalaryStructure({
        staffId,
        currency: "INR",
        baseMonthlySalary: baseSalary,
        allowances: hraAllowance ? { HRA: hraAllowance } : {},
        deductions: fixedDeduction ? { EmployerConfiguredDeduction: fixedDeduction } : {},
        overtimeHourlyRate: otRate,
        workingDaysBasis: Number(workingDays) || 26,
        effectiveFrom,
      });
      setSuccessMsg("Salary structure saved.");
      await loadData();
    } catch (err: any) {
      setErrorMsg(err?.message || "Failed to save salary structure.");
    }
  };

  const handleGenerateRun = async (e: React.FormEvent) => {
    e.preventDefault();
    setErrorMsg(null);
    setSuccessMsg(null);
    try {
      await workforceService.generatePayrollRun(
        Number(periodYear),
        Number(periodMonth),
        hospitalId || undefined,
      );
      setSuccessMsg(`Payroll draft generated for ${periodYear}-${String(periodMonth).padStart(2, "0")}.`);
      await loadData();
    } catch (err: any) {
      setErrorMsg(err?.message || "Payroll generation failed.");
    }
  };

  const handleApproveRun = async (runId: string) => {
    setErrorMsg(null);
    try {
      await workforceService.approvePayrollRun(runId);
      setSuccessMsg("Payroll run approved and payslips issued.");
      await loadData();
    } catch (err: any) {
      setErrorMsg(err?.message || "Payroll approval failed.");
    }
  };

  return (
    <WorkspaceErrorBoundary fallbackTitle="HR Payroll workspace encountered an unexpected error">
      <div className="space-y-6">
        <PageHeader
          eyebrow="Phase 20 • Payroll & Compensation"
          title="Salary Structures, Attendance-Linked Payroll & Payslips"
          subtitle="Decimal-precision proration driven by attendance logs, approved paid leave, and authorized overtime."
          breadcrumbs={[{ label: "HR Admin", href: "/hr/dashboard" }, { label: "Payroll" }]}
          actions={
            <button
              type="button"
              onClick={() => void loadData()}
              className="inline-flex items-center gap-2 rounded-xl border border-purple-200 bg-white px-4 py-2 text-sm font-semibold text-[#4B0082]"
            >
              <RefreshCw className="h-4 w-4" />
              Refresh
            </button>
          }
        />

        <div className="flex items-start gap-2 rounded-xl border border-amber-200 bg-amber-50 px-4 py-3 text-xs text-amber-900">
          <Info className="mt-0.5 h-4 w-4 shrink-0" />
          <span>
            <strong>Statutory Tax & Labour-Law Boundary:</strong> Jurisdiction-specific statutory payroll withholdings
            (income tax/TDS/PAYE, social security/PF/ESI) are not auto-computed; configure verified employer deductions
            explicitly on each salary structure.
          </span>
        </div>

        {errorMsg && (
          <div className="flex items-start gap-2 rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">
            <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0" />
            <span>{errorMsg}</span>
          </div>
        )}
        {successMsg && (
          <div className="rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-700">
            {successMsg}
          </div>
        )}

        <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
          <KpiCard label="Salary Structures" value={structures.length} detail="Configured staff templates" icon={Wallet} tone="info" />
          <KpiCard label="Payroll Batches" value={runs.length} detail="Monthly period runs" icon={CheckCircle2} tone="neutral" />
          <KpiCard label="Generated Payslips" value={payslips.length} detail="Duplicate-protected per period" icon={Wallet} tone="ok" />
        </div>

        <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
          <SectionCard title="Configure Salary Structure" subtitle="Decimal base salary, allowances, employer deductions & OT rate">
            <form onSubmit={handleSaveStructure} className="space-y-3">
              {staffRoster.length > 0 && (
                <select
                  aria-label="Select HR Staff Member"
                  value={staffId}
                  onChange={(e) => setStaffId(e.target.value)}
                  className="w-full rounded-xl border border-purple-200 px-3 py-2 text-sm bg-white"
                >
                  <option value="">-- Select Staff Member --</option>
                  {staffRoster.map((st) => (
                    <option key={st.id} value={st.id}>
                      {st.fullName} ({st.employeeCode} • {st.department})
                    </option>
                  ))}
                </select>
              )}
              <input
                required
                placeholder="HR Staff Record UUID"
                value={staffId}
                onChange={(e) => setStaffId(e.target.value)}
                className="w-full rounded-xl border border-purple-200 px-3 py-2 text-sm"
              />
              <div className="grid grid-cols-2 gap-3">
                <input required placeholder="Base Monthly Salary" value={baseSalary} onChange={(e) => setBaseSalary(e.target.value)} className="rounded-xl border border-purple-200 px-3 py-2 text-sm" />
                <input placeholder="HRA Allowance" value={hraAllowance} onChange={(e) => setHraAllowance(e.target.value)} className="rounded-xl border border-purple-200 px-3 py-2 text-sm" />
              </div>
              <div className="grid grid-cols-3 gap-3">
                <input placeholder="Configured Deduction" value={fixedDeduction} onChange={(e) => setFixedDeduction(e.target.value)} className="rounded-xl border border-purple-200 px-3 py-2 text-sm" />
                <input placeholder="OT Rate/hr" value={otRate} onChange={(e) => setOtRate(e.target.value)} className="rounded-xl border border-purple-200 px-3 py-2 text-sm" />
                <input placeholder="Days Basis" value={workingDays} onChange={(e) => setWorkingDays(e.target.value)} className="rounded-xl border border-purple-200 px-3 py-2 text-sm" />
              </div>
              <input required type="date" value={effectiveFrom} onChange={(e) => setEffectiveFrom(e.target.value)} className="w-full rounded-xl border border-purple-200 px-3 py-2 text-sm" />
              <button type="submit" className="inline-flex items-center gap-2 rounded-xl bg-[#7000D8] px-4 py-2 text-sm font-semibold text-white">
                <PlusCircle className="h-4 w-4" />
                Save Salary Structure
              </button>
            </form>
          </SectionCard>

          <SectionCard title="Generate Monthly Payroll Run" subtitle="Unique per facility + year + month">
            <form onSubmit={handleGenerateRun} className="space-y-3">
              {hospitals.length > 0 && (
                <select
                  aria-label="Target Hospital Facility (Required for System Admin)"
                  value={hospitalId}
                  onChange={(e) => setHospitalId(e.target.value)}
                  className="w-full rounded-xl border border-purple-200 px-3 py-2 text-sm bg-white"
                >
                  <option value="">Facility Scope (Auto for HR Admin / Required for System Admin)</option>
                  {hospitals.map((h) => (
                    <option key={h.id} value={h.id}>
                      {h.name}
                    </option>
                  ))}
                </select>
              )}
              <div className="grid grid-cols-2 gap-3">
                <input type="number" min={2020} max={2100} value={periodYear} onChange={(e) => setPeriodYear(Number(e.target.value))} className="rounded-xl border border-purple-200 px-3 py-2 text-sm" />
                <input type="number" min={1} max={12} value={periodMonth} onChange={(e) => setPeriodMonth(Number(e.target.value))} className="rounded-xl border border-purple-200 px-3 py-2 text-sm" />
              </div>
              <button type="submit" className="inline-flex items-center gap-2 rounded-xl bg-gradient-to-r from-[#7000D8] to-[#5600B3] px-4 py-2 text-sm font-semibold text-white">
                Generate Payroll Batch
              </button>
            </form>

            <div className="mt-4 space-y-2">
              {runs.map((r) => (
                <div key={r.id} className="flex items-center justify-between rounded-xl border border-purple-100 p-3 text-xs">
                  <div>
                    <p className="font-semibold text-[#17132B]">
                      {field(r, "periodYear", "period_year")}-{String(field(r, "periodMonth", "period_month")).padStart(2, "0")} • Net: {r.currency} {field(r, "totalNet", "total_net")}
                    </p>
                    <StatusPill status={r.status} />
                  </div>
                  {r.status === "DRAFT" && (
                    <button type="button" onClick={() => void handleApproveRun(r.id)} className="rounded bg-emerald-600 px-3 py-1 font-semibold text-white">
                      Approve & Issue
                    </button>
                  )}
                </div>
              ))}
            </div>
          </SectionCard>
        </div>

        <SectionCard title="Payslips Ledger" subtitle="Breakdown of attended days, paid leave, overtime & net pay">
          {loading ? (
            <p className="text-sm text-[#6B5B8E]">Loading payslips...</p>
          ) : payslips.length === 0 ? (
            <p className="text-sm text-[#6B5B8E]">No payslips generated yet.</p>
          ) : (
            <div className="space-y-2.5">
              {payslips.map((p) => (
                <div key={p.id} className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-purple-100 bg-purple-50/40 p-3.5 text-xs">
                  <div className="space-y-1">
                    <div className="flex items-center gap-2">
                      <span className="font-semibold text-[#17132B]">
                        Period {field(p, "periodYear", "period_year")}-{String(field(p, "periodMonth", "period_month")).padStart(2, "0")}
                      </span>
                      <StatusPill status={p.status} />
                    </div>
                    <p className="text-[#5F5282]">
                      Attended: {field(p, "attendedDays", "attended_days")}d • Paid Leave: {field(p, "approvedLeaveDays", "approved_leave_days")}d • Auth OT: {field(p, "authorizedOvertimeHours", "authorized_overtime_hours")}h
                    </p>
                  </div>
                  <div className="text-right">
                    <p className="text-sm font-bold text-[#4B0082]">
                      {p.currency} {field(p, "netPay", "net_pay")}
                    </p>
                    <p className="text-[#6B5B8E]">
                      Gross {field(p, "grossPay", "gross_pay")} − Ded {field(p, "deductionsTotal", "deductions_total")}
                    </p>
                  </div>
                </div>
              ))}
            </div>
          )}
        </SectionCard>
      </div>
    </WorkspaceErrorBoundary>
  );
}
