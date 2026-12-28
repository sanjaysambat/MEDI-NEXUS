"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import {
  ArrowRight,
  Award,
  Building2,
  ClipboardCheck,
  RefreshCw,
  ShieldCheck,
  Stethoscope,
  UserCheck,
  Users,
} from "lucide-react";
import {
  hrService,
  type HRSummaryMetrics,
  type StaffMember,
} from "@/services/hr.service";
import {
  PurpleRoundedBarChart,
  VioletDonutGauge,
  VioletProgressRow,
} from "@/components/charts/dashboard-visuals";
import {
  BoundaryNotice,
  EnterpriseDataTable,
  KpiCard,
  PageHeader,
  SectionCard,
  StatusPill,
  WorkspaceErrorBoundary,
  type TableColumn,
} from "@/components/ui/enterprise";

const PENDING_HRMS_MODULES = [
  {
    module: "HR Staff Directory & Credentialing (/api/v1/hr/staff)",
    status: "Database Persisted",
    detail: "Employee code, license tracking, department, and verification status are backed by PostgreSQL hr_staff_records.",
  },
  {
    module: "Recruitment & Applicant Tracking",
    status: "Backend Missing",
    detail: "No job requisition, candidate pipeline, or interview scheduling tables exist in API v2.",
  },
  {
    module: "Attendance & Shift Scheduling",
    status: "Backend Missing",
    detail: "No time-punch, shift roster, or duty-assignment persistence endpoints exist yet.",
  },
  {
    module: "Leave & Payroll Processing",
    status: "Backend Missing",
    detail: "Payroll, tax/statutory deduction, and leave-balance tables require a future backend migration.",
  },
  {
    module: "External Medical Council & PSV Registry",
    status: "Integration Deferred",
    detail: "Automated primary-source license verification against external state medical councils is deferred.",
  },
] as const;

export default function HrDashboardPage() {
  const [metrics, setMetrics] = useState<HRSummaryMetrics>({
    totalStaffCount: 0,
    doctorsCount: 0,
    nursingStaffCount: 0,
    departmentsCount: 0,
    hospitalsCount: 0,
    verifiedCredentialsCount: 0,
    pendingVerificationCount: 0,
    expiringCredentialsCount: 0,
    inactiveStaffCount: 0,
    disclaimer: "",
  });
  const [staffRoster, setStaffRoster] = useState<StaffMember[]>([]);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);

  const loadData = useCallback(async () => {
    try {
      const [m, roster] = await Promise.all([
        hrService.getDashboardMetrics(),
        hrService.listStaff(),
      ]);
      setMetrics(m);
      setStaffRoster(roster);
    } catch {
      setStaffRoster([]);
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  }, []);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  const handleRefresh = () => {
    setRefreshing(true);
    void loadData();
  };

  const disclaimer = hrService.getClinicalSafetyDisclaimer();

  const staffColumns: TableColumn<StaffMember>[] = [
    {
      key: "name",
      header: "Practitioner",
      render: (staff) => (
        <div className="min-w-[180px]">
          <p className="font-semibold text-slate-900">{staff.fullName}</p>
          <p className="font-mono text-xs text-slate-500">
            {staff.registrationNumber || "Reg. No. Not Recorded"}
          </p>
        </div>
      ),
    },
    {
      key: "role",
      header: "Role & Specialty",
      render: (staff) => (
        <div>
          <span className="inline-block rounded-md bg-indigo-50 px-2 py-0.5 text-[11px] font-semibold text-indigo-800 ring-1 ring-inset ring-indigo-200">
            {staff.role}
          </span>
          <p className="mt-1 text-xs text-slate-600">{staff.specialty || "General Practice"}</p>
        </div>
      ),
    },
    {
      key: "facility",
      header: "Affiliated Facility",
      render: (staff) => (
        <span className="text-sm text-slate-700">{staff.hospitalName || "Unassigned"}</span>
      ),
    },
    {
      key: "verification",
      header: "Verification",
      render: (staff) => (
        <StatusPill
          status={staff.verificationStatus || "PENDING_VERIFICATION"}
          tone={staff.verificationStatus === "VERIFIED" ? "ok" : "warn"}
        />
      ),
    },
    {
      key: "action",
      header: "Profile",
      align: "right",
      render: (staff) => (
        <Link
          href={`/hr/staff/${staff.id}`}
          className="inline-flex items-center gap-1 rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs font-semibold text-slate-700 transition-colors hover:bg-slate-50"
        >
          Inspect
          <ArrowRight className="h-3.5 w-3.5" />
        </Link>
      ),
    },
  ];

  return (
    <WorkspaceErrorBoundary fallbackTitle="HR & Workforce Command Center unavailable">
      <div className="space-y-6">
        <PageHeader
          eyebrow="Workforce & Credentialing"
          title="HR & Clinical Workforce Dashboard"
          subtitle="Live practitioner directories, credential verification state, and hospital staffing footprint sourced from PostgreSQL practitioner & facility catalogs."
          actions={
            <>
              <button
                type="button"
                onClick={handleRefresh}
                disabled={refreshing}
                className="inline-flex items-center gap-2 rounded-lg border border-slate-200 bg-white px-3.5 py-2 text-xs font-semibold text-slate-700 shadow-xs transition-colors hover:bg-slate-50 disabled:opacity-50"
              >
                <RefreshCw className={`h-3.5 w-3.5 ${refreshing ? "animate-spin" : ""}`} />
                Refresh Roster
              </button>
              <Link
                href="/hr/staff"
                className="inline-flex items-center gap-1.5 rounded-xl bg-gradient-to-r from-[#4B0082] via-[#7000D8] to-[#9400FF] px-4 py-2 text-xs font-semibold text-white shadow-[0_8px_18px_rgba(112,0,216,0.24)] transition-all hover:brightness-110"
              >
                Full Staff Directory
                <ArrowRight className="h-3.5 w-3.5" />
              </Link>
            </>
          }
        />

        <BoundaryNotice
          title="Workforce Data Provenance & Governance Scope"
          tone="info"
          message={disclaimer}
          action={
            <Link
              href="/hr/compliance"
              className="inline-flex items-center gap-1 rounded-xl border border-[#C8A2FF] bg-white px-3 py-1.5 text-xs font-semibold text-[#4B0082] hover:bg-[#FAF6FF]"
            >
              Compliance Matrix
            </Link>
          }
        />

        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
          <KpiCard
            label="Active Clinical Staff"
            value={loading ? "..." : metrics.totalStaffCount}
            detail="Network clinicians"
            icon={Users}
            tone="info"
            href="/hr/staff"
            loading={loading}
          />
          <KpiCard
            label="Verified Physicians"
            value={loading ? "..." : metrics.doctorsCount}
            detail="Specialty profiles"
            icon={Stethoscope}
            tone="ok"
            href="/hr/doctors"
            loading={loading}
          />
          <KpiCard
            label="Nursing Directory"
            value={loading ? "..." : metrics.nursingStaffCount}
            detail="Nursing DB pending"
            icon={UserCheck}
            tone="neutral"
            href="/hr/nurses"
            loading={loading}
          />
          <KpiCard
            label="Verified Credentials"
            value={loading ? "..." : metrics.verifiedCredentialsCount}
            detail={`${metrics.pendingVerificationCount} pending review`}
            icon={ShieldCheck}
            tone="ok"
            href="/hr/credentials"
            loading={loading}
          />
          <KpiCard
            label="Affiliated Hospitals"
            value={loading ? "..." : metrics.hospitalsCount}
            detail={`${metrics.departmentsCount} clinical units`}
            icon={Building2}
            tone="info"
            href="/hr/departments"
            loading={loading}
          />
        </div>

        {/* Workforce & Credential Analytics */}
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
          <SectionCard
            className="lg:col-span-7"
            title="Clinical Workforce Distribution"
            subtitle="Live counts across registered staff, physicians, verified credentials, and departments."
          >
            <PurpleRoundedBarChart
              data={[
                { name: "Staff", value: metrics.totalStaffCount },
                { name: "Doctors", value: metrics.doctorsCount },
                { name: "Verified", value: metrics.verifiedCredentialsCount },
                { name: "Pending", value: metrics.pendingVerificationCount },
                { name: "Units", value: metrics.departmentsCount },
              ]}
              valueLabel="Count"
              heightClass="h-44"
            />
          </SectionCard>

          <SectionCard
            className="lg:col-span-5"
            title="Credential Verification Rate"
            subtitle="Primary-source practitioner verification completion."
          >
            <div className="flex flex-col gap-4 sm:flex-row sm:items-center">
              <VioletDonutGauge
                percentage={
                  metrics.totalStaffCount > 0
                    ? (metrics.verifiedCredentialsCount / metrics.totalStaffCount) * 100
                    : 0
                }
                centerValue={metrics.verifiedCredentialsCount}
                centerLabel="Verified"
                size={108}
              />
              <div className="flex-1 space-y-2.5">
                <VioletProgressRow
                  label="Verified Credentials"
                  valueLabel={`${metrics.verifiedCredentialsCount} / ${metrics.totalStaffCount}`}
                  percentage={
                    metrics.totalStaffCount > 0
                      ? (metrics.verifiedCredentialsCount / metrics.totalStaffCount) * 100
                      : 0
                  }
                />
                <VioletProgressRow
                  label="Pending Review"
                  valueLabel={metrics.pendingVerificationCount}
                  percentage={
                    metrics.totalStaffCount > 0
                      ? (metrics.pendingVerificationCount / metrics.totalStaffCount) * 100
                      : 0
                  }
                />
              </div>
            </div>
          </SectionCard>
        </div>

        <EnterpriseDataTable
          title="Active Clinical Staff Roster"
          subtitle="Live practitioner records retrieved from /api/v1/doctors (hrService.listStaff)."
          rows={staffRoster}
          columns={staffColumns}
          rowKey={(s) => s.id}
          loading={loading}
          pageSize={8}
          searchPlaceholder="Search practitioner, specialty, hospital, or registration..."
          searchFilter={(staff, q) =>
            staff.fullName.toLowerCase().includes(q) ||
            (staff.specialty || "").toLowerCase().includes(q) ||
            (staff.hospitalName || "").toLowerCase().includes(q) ||
            (staff.registrationNumber || "").toLowerCase().includes(q)
          }
          filterOptions={[
            { label: "Verified", value: "VERIFIED" },
            { label: "Pending Review", value: "PENDING_VERIFICATION" },
            { label: "Unverified", value: "UNVERIFIED" },
          ]}
          filterPredicate={(staff, val) => staff.verificationStatus === val}
          emptyTitle="No staff records available"
          emptyBody="No medical staff or practitioner records matched the current directory query."
          headerActions={
            <Link
              href="/hr/licenses"
              className="inline-flex items-center gap-1 rounded-xl border border-[#EDE2FF] bg-white px-3 py-1.5 text-xs font-semibold text-[#4B0082] hover:bg-[#FAF6FF]"
            >
              License Registry
            </Link>
          }
        />

        <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
          <SectionCard
            title="HR & Credentialing Sub-Workspaces"
            subtitle="Direct access to directory, primary source verification, and audit modules"
          >
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              <Link
                href="/hr/credentials"
                className="flex items-start gap-3 rounded-xl border border-[#EDE2FF] bg-white/85 p-3.5 transition-all hover:border-[#C8A2FF] hover:bg-[#FAF6FF]"
              >
                <ShieldCheck className="mt-0.5 h-5 w-5 shrink-0 text-[#7000D8]" />
                <div>
                  <p className="text-sm font-semibold text-[#17132B]">Credential Verification</p>
                  <p className="text-xs text-[#6B5F8D]">Medical council IDs &amp; verification state</p>
                </div>
              </Link>
              <Link
                href="/hr/certifications"
                className="flex items-start gap-3 rounded-xl border border-[#EDE2FF] bg-white/85 p-3.5 transition-all hover:border-[#C8A2FF] hover:bg-[#FAF6FF]"
              >
                <Award className="mt-0.5 h-5 w-5 shrink-0 text-amber-600" />
                <div>
                  <p className="text-sm font-semibold text-[#17132B]">Board Certifications</p>
                  <p className="text-xs text-[#6B5F8D]">Qualifications &amp; specialty boards</p>
                </div>
              </Link>
              <Link
                href="/hr/departments"
                className="flex items-start gap-3 rounded-xl border border-[#EDE2FF] bg-white/85 p-3.5 transition-all hover:border-[#C8A2FF] hover:bg-[#FAF6FF]"
              >
                <Building2 className="mt-0.5 h-5 w-5 shrink-0 text-[#9400FF]" />
                <div>
                  <p className="text-sm font-semibold text-[#17132B]">Clinical Departments</p>
                  <p className="text-xs text-[#6B5F8D]">Departmental rosters by hospital</p>
                </div>
              </Link>
              <Link
                href="/hr/audit"
                className="flex items-start gap-3 rounded-xl border border-[#EDE2FF] bg-white/85 p-3.5 transition-all hover:border-[#C8A2FF] hover:bg-[#FAF6FF]"
              >
                <ClipboardCheck className="mt-0.5 h-5 w-5 shrink-0 text-[#7000D8]" />
                <div>
                  <p className="text-sm font-semibold text-[#17132B]">Workforce Audit Trail</p>
                  <p className="text-xs text-[#6B5F8D]">Identity &amp; access event disposition</p>
                </div>
              </Link>
            </div>
          </SectionCard>

          <SectionCard
            title="HRMS Capability & Backend Boundary Ledger"
            subtitle="Truthful separation between active directories and pending enterprise HRMS schemas"
          >
            <div className="space-y-2.5">
              {PENDING_HRMS_MODULES.map((item) => (
                <div
                  key={item.module}
                  className="flex flex-col justify-between gap-2 rounded-xl border border-[#EDE2FF] bg-[#FAF6FF] p-3.5 sm:flex-row sm:items-center"
                >
                  <div>
                    <p className="text-xs font-semibold text-[#17132B]">{item.module}</p>
                    <p className="mt-0.5 text-xs text-[#6B5F8D]">{item.detail}</p>
                  </div>
                  <StatusPill
                    status={item.status}
                    tone={
                      item.status === "Database Persisted"
                        ? "ok"
                        : item.status === "Integration Deferred"
                        ? "info"
                        : "neutral"
                    }
                  />
                </div>
              ))}
            </div>
          </SectionCard>
        </div>
      </div>
    </WorkspaceErrorBoundary>
  );
}
