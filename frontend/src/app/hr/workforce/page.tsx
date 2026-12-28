"use client";

import { useCallback, useEffect, useState } from "react";
import { Briefcase, CalendarClock, Clock, PlusCircle, RefreshCw, ShieldAlert, Users } from "lucide-react";
import {
  workforceService,
  type AttendanceLog,
  type JobApplicant,
  type JobPosting,
  type LeaveRequest,
  type OvertimeRecord,
  type ShiftRoster,
} from "@/services/phase20-ops.service";
import { hrService } from "@/services/hr.service";
import {
  KpiCard,
  PageHeader,
  SectionCard,
  StatusPill,
  WorkspaceErrorBoundary,
} from "@/components/ui/enterprise";

const field = (obj: any, camel: string, snake: string) => obj?.[camel] ?? obj?.[snake];

export default function HrWorkforcePage() {
  const [rosters, setRosters] = useState<ShiftRoster[]>([]);
  const [attendance, setAttendance] = useState<AttendanceLog[]>([]);
  const [leaves, setLeaves] = useState<LeaveRequest[]>([]);
  const [overtime, setOvertime] = useState<OvertimeRecord[]>([]);
  const [postings, setPostings] = useState<JobPosting[]>([]);
  const [applicants, setApplicants] = useState<JobApplicant[]>([]);
  const [staffRoster, setStaffRoster] = useState<Array<{ id: string; fullName: string; employeeCode: string; department: string }>>([]);
  const [loading, setLoading] = useState(true);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [successMsg, setSuccessMsg] = useState<string | null>(null);

  // Roster form
  const [staffId, setStaffId] = useState("");
  const [shiftDate, setShiftDate] = useState("");
  const [shiftType, setShiftType] = useState<"MORNING" | "EVENING" | "NIGHT" | "ON_CALL">("MORNING");
  const [startTime, setStartTime] = useState("08:00");
  const [endTime, setEndTime] = useState("16:00");

  // Posting form
  const [jobTitle, setJobTitle] = useState("");
  const [jobDept, setJobDept] = useState("");
  const [jobRole, setJobRole] = useState("");

  const loadAll = useCallback(async () => {
    setLoading(true);
    setErrorMsg(null);
    try {
      const [r, a, l, o, p, app, hrRes] = await Promise.all([
        workforceService.listRosters(),
        workforceService.listAttendance(),
        workforceService.listLeaves(),
        workforceService.listOvertime(),
        workforceService.listPostings(),
        workforceService.listApplicants(),
        hrService.listPersistedStaff({ limit: 100 }).catch(() => ({ items: [] })),
      ]);
      setRosters(r);
      setAttendance(a);
      setLeaves(l);
      setOvertime(o);
      setPostings(p);
      setApplicants(app);
      setStaffRoster(Array.isArray(hrRes?.items) ? hrRes.items : []);
    } catch (err: any) {
      setErrorMsg(err?.message || "Failed to load HR workforce data.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadAll();
  }, [loadAll]);

  const handleAssignRoster = async (e: React.FormEvent) => {
    e.preventDefault();
    setErrorMsg(null);
    setSuccessMsg(null);
    try {
      await workforceService.createRoster({
        staffId,
        shiftDate,
        shiftType,
        startTime,
        endTime,
        scheduledHours: "8.00",
      });
      setSuccessMsg("Shift roster assigned.");
      await loadAll();
    } catch (err: any) {
      setErrorMsg(err?.message || "Failed to assign shift roster.");
    }
  };

  const handleCreatePosting = async (e: React.FormEvent) => {
    e.preventDefault();
    setErrorMsg(null);
    setSuccessMsg(null);
    try {
      await workforceService.createPosting({
        title: jobTitle,
        department: jobDept,
        roleTitle: jobRole,
        openingsCount: 1,
      });
      setJobTitle("");
      setJobDept("");
      setJobRole("");
      setSuccessMsg("Recruitment requisition opened.");
      await loadAll();
    } catch (err: any) {
      setErrorMsg(err?.message || "Failed to create job posting.");
    }
  };

  const handleDecideLeave = async (id: string, decision: "APPROVED" | "REJECTED") => {
    setErrorMsg(null);
    try {
      await workforceService.decideLeave(id, decision);
      setSuccessMsg(`Leave request ${decision}.`);
      await loadAll();
    } catch (err: any) {
      setErrorMsg(err?.message || "Leave decision failed.");
    }
  };

  const handleAuthorizeOt = async (id: string, decision: "AUTHORIZED" | "REJECTED") => {
    setErrorMsg(null);
    try {
      await workforceService.authorizeOvertime(id, decision);
      setSuccessMsg(`Overtime record ${decision}.`);
      await loadAll();
    } catch (err: any) {
      setErrorMsg(err?.message || "Overtime authorization failed.");
    }
  };

  const handleHireApplicant = async (id: string) => {
    setErrorMsg(null);
    try {
      await workforceService.advanceApplicantStage(id, "HIRED");
      setSuccessMsg("Applicant marked HIRED and onboarded to HR staff records.");
      await loadAll();
    } catch (err: any) {
      setErrorMsg(err?.message || "Onboarding failed.");
    }
  };

  return (
    <WorkspaceErrorBoundary fallbackTitle="HR Workforce module encountered an unexpected error">
      <div className="space-y-6">
        <PageHeader
          eyebrow="Phase 20 • HR Workforce Management"
          title="Rosters, Attendance, Leaves, Overtime & Recruitment"
          subtitle="Manage facility shift schedules, attendance logs, leave/overtime approvals, and applicant onboarding."
          breadcrumbs={[{ label: "HR Admin", href: "/hr/dashboard" }, { label: "Workforce" }]}
          actions={
            <button
              type="button"
              onClick={() => void loadAll()}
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
          <KpiCard label="Shift Rosters" value={rosters.length} detail="Scheduled assignments" icon={CalendarClock} tone="info" />
          <KpiCard label="Attendance Logs" value={attendance.length} detail="Recorded check-ins" icon={Clock} tone="ok" />
          <KpiCard label="Pending Leaves" value={leaves.filter((l) => l.status === "PENDING").length} detail="Awaiting approval" icon={Users} tone="warn" />
          <KpiCard label="Open Postings" value={postings.filter((p) => p.status === "OPEN").length} detail={`${applicants.length} total applicants`} icon={Briefcase} tone="neutral" />
        </div>

        <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
          <SectionCard title="Assign Shift Roster" subtitle="Link HR Staff record UUID to scheduled shift">
            <form onSubmit={handleAssignRoster} className="space-y-3">
              {staffRoster.length > 0 && (
                <select
                  aria-label="Select HR Staff Member for Roster"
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
                <input
                  required
                  type="date"
                  value={shiftDate}
                  onChange={(e) => setShiftDate(e.target.value)}
                  className="rounded-xl border border-purple-200 px-3 py-2 text-sm"
                />
                <select
                  value={shiftType}
                  onChange={(e) => setShiftType(e.target.value as any)}
                  className="rounded-xl border border-purple-200 px-3 py-2 text-sm"
                >
                  <option value="MORNING">MORNING</option>
                  <option value="EVENING">EVENING</option>
                  <option value="NIGHT">NIGHT</option>
                  <option value="ON_CALL">ON_CALL</option>
                </select>
              </div>
              <div className="grid grid-cols-2 gap-3">
                <input required value={startTime} onChange={(e) => setStartTime(e.target.value)} className="rounded-xl border border-purple-200 px-3 py-2 text-sm" />
                <input required value={endTime} onChange={(e) => setEndTime(e.target.value)} className="rounded-xl border border-purple-200 px-3 py-2 text-sm" />
              </div>
              <button type="submit" className="inline-flex items-center gap-2 rounded-xl bg-[#7000D8] px-4 py-2 text-sm font-semibold text-white">
                <PlusCircle className="h-4 w-4" />
                Assign Shift
              </button>
            </form>
          </SectionCard>

          <SectionCard title="Open Recruitment Position" subtitle="Create vacancy for applicant tracking">
            <form onSubmit={handleCreatePosting} className="space-y-3">
              <input
                required
                placeholder="Job Title (e.g. ICU Staff Nurse)"
                value={jobTitle}
                onChange={(e) => setJobTitle(e.target.value)}
                className="w-full rounded-xl border border-purple-200 px-3 py-2 text-sm"
              />
              <div className="grid grid-cols-2 gap-3">
                <input
                  required
                  placeholder="Department"
                  value={jobDept}
                  onChange={(e) => setJobDept(e.target.value)}
                  className="rounded-xl border border-purple-200 px-3 py-2 text-sm"
                />
                <input
                  required
                  placeholder="Role Title"
                  value={jobRole}
                  onChange={(e) => setJobRole(e.target.value)}
                  className="rounded-xl border border-purple-200 px-3 py-2 text-sm"
                />
              </div>
              <button type="submit" className="inline-flex items-center gap-2 rounded-xl bg-[#7000D8] px-4 py-2 text-sm font-semibold text-white">
                <PlusCircle className="h-4 w-4" />
                Create Job Posting
              </button>
            </form>
          </SectionCard>
        </div>

        <SectionCard title="Leave, Overtime & Applicant Actions" subtitle="Authorize leave/overtime for payroll integration and onboard hired candidates">
          {loading ? (
            <p className="text-sm text-[#6B5B8E]">Loading workforce queues...</p>
          ) : (
            <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
              <div className="space-y-2">
                <h3 className="text-sm font-semibold text-[#2E1065]">Leave Requests</h3>
                {leaves.map((l) => (
                  <div key={l.id} className="rounded-xl border border-purple-100 p-3 text-xs space-y-2">
                    <div className="flex items-center justify-between">
                      <span className="font-semibold">{field(l, "leaveType", "leave_type")} ({field(l, "totalDays", "total_days")}d)</span>
                      <StatusPill status={l.status} />
                    </div>
                    <p className="text-[#5F5282]">{l.reason}</p>
                    {l.status === "PENDING" && (
                      <div className="flex gap-2">
                        <button type="button" onClick={() => void handleDecideLeave(l.id, "APPROVED")} className="rounded bg-emerald-600 px-2.5 py-1 text-white font-semibold">Approve</button>
                        <button type="button" onClick={() => void handleDecideLeave(l.id, "REJECTED")} className="rounded bg-red-600 px-2.5 py-1 text-white font-semibold">Reject</button>
                      </div>
                    )}
                  </div>
                ))}
              </div>

              <div className="space-y-2">
                <h3 className="text-sm font-semibold text-[#2E1065]">Overtime Authorization</h3>
                {overtime.map((o) => (
                  <div key={o.id} className="rounded-xl border border-purple-100 p-3 text-xs space-y-2">
                    <div className="flex items-center justify-between">
                      <span className="font-semibold">{o.hours} hrs • {field(o, "workDate", "work_date")}</span>
                      <StatusPill status={o.status} />
                    </div>
                    <p className="text-[#5F5282]">{o.reason}</p>
                    {o.status === "PENDING" && (
                      <div className="flex gap-2">
                        <button type="button" onClick={() => void handleAuthorizeOt(o.id, "AUTHORIZED")} className="rounded bg-emerald-600 px-2.5 py-1 text-white font-semibold">Authorize</button>
                        <button type="button" onClick={() => void handleAuthorizeOt(o.id, "REJECTED")} className="rounded bg-red-600 px-2.5 py-1 text-white font-semibold">Reject</button>
                      </div>
                    )}
                  </div>
                ))}
              </div>

              <div className="space-y-2">
                <h3 className="text-sm font-semibold text-[#2E1065]">Applicants</h3>
                {applicants.map((a) => (
                  <div key={a.id} className="rounded-xl border border-purple-100 p-3 text-xs space-y-2">
                    <div className="flex items-center justify-between">
                      <span className="font-semibold">{field(a, "fullName", "full_name")}</span>
                      <StatusPill status={a.stage} />
                    </div>
                    <p className="text-[#5F5282]">{a.email}</p>
                    {a.stage !== "HIRED" && a.stage !== "REJECTED" && (
                      <button type="button" onClick={() => void handleHireApplicant(a.id)} className="rounded bg-[#7000D8] px-2.5 py-1 text-white font-semibold">
                        Hire & Onboard
                      </button>
                    )}
                  </div>
                ))}
              </div>
            </div>
          )}
        </SectionCard>
      </div>
    </WorkspaceErrorBoundary>
  );
}
