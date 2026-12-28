"use client";

import { useCallback, useEffect, useState } from "react";
import { CalendarClock, Clock, PlusCircle, RefreshCw, ShieldAlert, Wallet } from "lucide-react";
import {
  workforceService,
  type AttendanceLog,
  type LeaveRequest,
  type OvertimeRecord,
  type Payslip,
  type ShiftRoster,
} from "@/services/phase20-ops.service";
import {
  KpiCard,
  PageHeader,
  SectionCard,
  StatusPill,
  WorkspaceErrorBoundary,
} from "@/components/ui/enterprise";

const field = (obj: any, camel: string, snake: string) => obj?.[camel] ?? obj?.[snake];

export default function EmployeeWorkforceSelfServicePage() {
  const [rosters, setRosters] = useState<ShiftRoster[]>([]);
  const [attendance, setAttendance] = useState<AttendanceLog[]>([]);
  const [leaves, setLeaves] = useState<LeaveRequest[]>([]);
  const [overtime, setOvertime] = useState<OvertimeRecord[]>([]);
  const [payslips, setPayslips] = useState<Payslip[]>([]);
  const [loading, setLoading] = useState(true);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [successMsg, setSuccessMsg] = useState<string | null>(null);

  // Leave form
  const [leaveType, setLeaveType] = useState<"ANNUAL" | "SICK" | "CASUAL" | "MATERNITY" | "UNPAID">("ANNUAL");
  const [startDate, setStartDate] = useState("");
  const [endDate, setEndDate] = useState("");
  const [totalDays, setTotalDays] = useState("1");
  const [leaveReason, setLeaveReason] = useState("");

  // Attendance form
  const [attDate, setAttDate] = useState(() => new Date().toISOString().slice(0, 10));
  const [workedHours, setWorkedHours] = useState("8.00");

  // Overtime form
  const [otDate, setOtDate] = useState("");
  const [otHours, setOtHours] = useState("2.00");
  const [otReason, setOtReason] = useState("");

  const loadMine = useCallback(async () => {
    setLoading(true);
    setErrorMsg(null);
    try {
      const [r, a, l, o, p] = await Promise.all([
        workforceService.listRosters(true),
        workforceService.listAttendance(true),
        workforceService.listLeaves(true),
        workforceService.listOvertime(true),
        workforceService.listPayslips(true),
      ]);
      setRosters(r);
      setAttendance(a);
      setLeaves(l);
      setOvertime(o);
      setPayslips(p);
    } catch (err: any) {
      setErrorMsg(err?.message || "Unable to load your employee workforce records.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadMine();
  }, [loadMine]);

  const handleClockIn = async (e: React.FormEvent) => {
    e.preventDefault();
    setErrorMsg(null);
    setSuccessMsg(null);
    try {
      await workforceService.recordAttendance({
        attendanceDate: attDate,
        workedHours,
        status: "PRESENT",
      });
      setSuccessMsg("Attendance recorded.");
      await loadMine();
    } catch (err: any) {
      setErrorMsg(err?.message || "Failed to record attendance.");
    }
  };

  const handleApplyLeave = async (e: React.FormEvent) => {
    e.preventDefault();
    setErrorMsg(null);
    setSuccessMsg(null);
    try {
      await workforceService.applyLeave({
        leaveType,
        startDate,
        endDate,
        totalDays,
        reason: leaveReason,
      });
      setLeaveReason("");
      setSuccessMsg("Leave request submitted for approval.");
      await loadMine();
    } catch (err: any) {
      setErrorMsg(err?.message || "Leave application failed.");
    }
  };

  const handleSubmitOvertime = async (e: React.FormEvent) => {
    e.preventDefault();
    setErrorMsg(null);
    setSuccessMsg(null);
    try {
      await workforceService.recordOvertime({
        workDate: otDate,
        hours: otHours,
        reason: otReason,
      });
      setOtReason("");
      setSuccessMsg("Overtime submitted for HR authorization.");
      await loadMine();
    } catch (err: any) {
      setErrorMsg(err?.message || "Overtime submission failed.");
    }
  };

  return (
    <WorkspaceErrorBoundary fallbackTitle="Employee Workforce portal encountered an unexpected error">
      <div className="space-y-6">
        <PageHeader
          eyebrow="Phase 20 • Employee Self-Service"
          title="My Shifts, Attendance, Leave, Overtime & Payslips"
          subtitle="Strict self-service portal bound to your authenticated HR staff profile."
          breadcrumbs={[{ label: "Employee", href: "/employee/dashboard" }, { label: "Workforce & Payslips" }]}
          actions={
            <button
              type="button"
              onClick={() => void loadMine()}
              className="inline-flex items-center gap-2 rounded-xl border border-purple-200 bg-white px-4 py-2 text-sm font-semibold text-[#4B0082]"
            >
              <RefreshCw className="h-4 w-4" />
              Refresh
            </button>
          }
        />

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

        <div className="grid grid-cols-1 gap-4 sm:grid-cols-4">
          <KpiCard label="My Shifts" value={rosters.length} detail="Assigned roster slots" icon={CalendarClock} tone="info" />
          <KpiCard label="Attendance Days" value={attendance.length} detail="Logged check-ins" icon={Clock} tone="ok" />
          <KpiCard label="Leave Requests" value={leaves.length} detail="Pending & decided" icon={CalendarClock} tone="warn" />
          <KpiCard label="My Payslips" value={payslips.length} detail="Issued & draft" icon={Wallet} tone="neutral" />
        </div>

        <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
          <SectionCard title="Record Attendance" subtitle="Daily clock-in log">
            <form onSubmit={handleClockIn} className="space-y-3">
              <input required type="date" value={attDate} onChange={(e) => setAttDate(e.target.value)} className="w-full rounded-xl border border-purple-200 px-3 py-2 text-sm" />
              <input required placeholder="Worked Hours" value={workedHours} onChange={(e) => setWorkedHours(e.target.value)} className="w-full rounded-xl border border-purple-200 px-3 py-2 text-sm" />
              <button type="submit" className="inline-flex items-center gap-2 rounded-xl bg-[#7000D8] px-4 py-2 text-sm font-semibold text-white">
                <PlusCircle className="h-4 w-4" />
                Log Attendance
              </button>
            </form>
          </SectionCard>

          <SectionCard title="Apply for Leave" subtitle="Routes to HR approval">
            <form onSubmit={handleApplyLeave} className="space-y-3">
              <select value={leaveType} onChange={(e) => setLeaveType(e.target.value as any)} className="w-full rounded-xl border border-purple-200 px-3 py-2 text-sm">
                <option value="ANNUAL">ANNUAL</option>
                <option value="SICK">SICK</option>
                <option value="CASUAL">CASUAL</option>
                <option value="MATERNITY">MATERNITY</option>
                <option value="UNPAID">UNPAID</option>
              </select>
              <div className="grid grid-cols-2 gap-2">
                <input required type="date" value={startDate} onChange={(e) => setStartDate(e.target.value)} className="rounded-xl border border-purple-200 px-3 py-2 text-sm" />
                <input required type="date" value={endDate} onChange={(e) => setEndDate(e.target.value)} className="rounded-xl border border-purple-200 px-3 py-2 text-sm" />
              </div>
              <input required placeholder="Total Days" value={totalDays} onChange={(e) => setTotalDays(e.target.value)} className="w-full rounded-xl border border-purple-200 px-3 py-2 text-sm" />
              <input required placeholder="Reason" value={leaveReason} onChange={(e) => setLeaveReason(e.target.value)} className="w-full rounded-xl border border-purple-200 px-3 py-2 text-sm" />
              <button type="submit" className="inline-flex items-center gap-2 rounded-xl bg-[#7000D8] px-4 py-2 text-sm font-semibold text-white">
                Submit Leave
              </button>
            </form>
          </SectionCard>

          <SectionCard title="Submit Overtime" subtitle="Requires HR authorization for payroll">
            <form onSubmit={handleSubmitOvertime} className="space-y-3">
              <input required type="date" value={otDate} onChange={(e) => setOtDate(e.target.value)} className="w-full rounded-xl border border-purple-200 px-3 py-2 text-sm" />
              <input required placeholder="Hours (max 24)" value={otHours} onChange={(e) => setOtHours(e.target.value)} className="w-full rounded-xl border border-purple-200 px-3 py-2 text-sm" />
              <input required placeholder="Clinical / Shift Reason" value={otReason} onChange={(e) => setOtReason(e.target.value)} className="w-full rounded-xl border border-purple-200 px-3 py-2 text-sm" />
              <button type="submit" className="inline-flex items-center gap-2 rounded-xl bg-[#7000D8] px-4 py-2 text-sm font-semibold text-white">
                Submit Overtime
              </button>
            </form>
          </SectionCard>
        </div>

        <SectionCard title="My Payslips & Overtime Status" subtitle="View your authorized overtime and payroll breakdown">
          {loading ? (
            <p className="text-sm text-[#6B5B8E]">Loading your workforce history...</p>
          ) : (
            <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
              <div className="space-y-2">
                <h3 className="text-sm font-semibold text-[#2E1065]">My Payslips</h3>
                {payslips.length === 0 ? (
                  <p className="text-xs text-[#6B5B8E]">No payslips available yet.</p>
                ) : (
                  payslips.map((p) => (
                    <div key={p.id} className="flex items-center justify-between rounded-xl border border-purple-100 p-3 text-xs">
                      <div>
                        <p className="font-semibold">
                          {field(p, "periodYear", "period_year")}-{String(field(p, "periodMonth", "period_month")).padStart(2, "0")}
                        </p>
                        <StatusPill status={p.status} />
                      </div>
                      <span className="text-sm font-bold text-[#4B0082]">
                        {p.currency} {field(p, "netPay", "net_pay")}
                      </span>
                    </div>
                  ))
                )}
              </div>
              <div className="space-y-2">
                <h3 className="text-sm font-semibold text-[#2E1065]">My Overtime Requests</h3>
                {overtime.length === 0 ? (
                  <p className="text-xs text-[#6B5B8E]">No overtime submitted.</p>
                ) : (
                  overtime.map((o) => (
                    <div key={o.id} className="flex items-center justify-between rounded-xl border border-purple-100 p-3 text-xs">
                      <span>{field(o, "workDate", "work_date")} • {o.hours}h</span>
                      <StatusPill status={o.status} />
                    </div>
                  ))
                )}
              </div>
            </div>
          )}
        </SectionCard>
      </div>
    </WorkspaceErrorBoundary>
  );
}
