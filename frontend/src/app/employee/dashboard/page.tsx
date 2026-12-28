"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import {
  ArrowRight,
  Award,
  Bell,
  Briefcase,
  Building2,
  CalendarCheck,
  Clock,
  DollarSign,
  RefreshCw,
  ShieldCheck,
  UserCircle2,
} from "lucide-react";
import { useAuthStore } from "@/store/auth-store";
import {
  employeeService,
  type EmployeeProfile,
  type EmploymentInfo,
} from "@/services/employee.service";
import type { AppNotification } from "@/types";
import { VioletDonutGauge } from "@/components/charts/dashboard-visuals";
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

export default function EmployeeDashboardPage() {
  const session = useAuthStore((state) => state.session);
  const [profile, setProfile] = useState<EmployeeProfile | null>(null);
  const [employment, setEmployment] = useState<EmploymentInfo | null>(null);
  const [notifications, setNotifications] = useState<AppNotification[]>([]);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);

  const loadData = useCallback(async () => {
    try {
      const [prof, emp, notifs] = await Promise.all([
        employeeService.getMyProfile(),
        employeeService.getMyEmployment(),
        employeeService.getMyNotifications(),
      ]);
      setProfile(prof);
      setEmployment(emp);
      setNotifications(Array.isArray(notifs) ? notifs : []);
    } catch {
      setNotifications([]);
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

  const employmentNotice = employeeService.getEmploymentNotice();
  const payrollNotice = employeeService.getPayrollNotice();
  const attendanceNotice = employeeService.getAttendanceNotice();
  const leaveNotice = employeeService.getLeaveNotice();

  const unreadCount = notifications.filter((n) => !n.isRead).length;

  const notificationColumns: TableColumn<AppNotification>[] = [
    {
      key: "title",
      header: "Notification",
      render: (n) => (
        <div className="min-w-[200px]">
          <p className="font-semibold text-slate-900">{n.title || "System Notification"}</p>
          <p className="mt-0.5 line-clamp-2 text-xs text-slate-500">{n.message}</p>
        </div>
      ),
    },
    {
      key: "status",
      header: "Read State",
      render: (n) => (
        <StatusPill status={n.isRead ? "READ" : "UNREAD"} tone={n.isRead ? "neutral" : "info"} />
      ),
    },
    {
      key: "date",
      header: "Received",
      render: (n) => (
        <span className="font-mono text-xs text-slate-500">
          {new Date(
            n.createdAt || (n as unknown as { created_at?: string }).created_at || Date.now(),
          ).toLocaleDateString()}
        </span>
      ),
    },
  ];

  return (
    <WorkspaceErrorBoundary fallbackTitle="Employee Self-Service Portal unavailable">
      <div className="space-y-6">
        <PageHeader
          eyebrow="Self-Owned Workforce Portal"
          title={`Welcome, ${profile?.fullName || session?.user?.fullName || "Staff Member"}`}
          subtitle="Session-authenticated employee profile, practitioner credentials, facility affiliation, account security, and notifications."
          actions={
            <>
              <button
                type="button"
                onClick={handleRefresh}
                disabled={refreshing}
                className="inline-flex items-center gap-2 rounded-lg border border-slate-200 bg-white px-3.5 py-2 text-xs font-semibold text-slate-700 shadow-xs transition-colors hover:bg-slate-50 disabled:opacity-50"
              >
                <RefreshCw className={`h-3.5 w-3.5 ${refreshing ? "animate-spin" : ""}`} />
                Refresh Profile
              </button>
              <Link
                href="/employee/profile"
                className="inline-flex items-center gap-1.5 rounded-xl bg-gradient-to-r from-[#4B0082] via-[#7000D8] to-[#9400FF] px-4 py-2 text-xs font-semibold text-white shadow-[0_8px_18px_rgba(112,0,216,0.24)] transition-all hover:brightness-110"
              >
                Manage My Profile
                <ArrowRight className="h-3.5 w-3.5" />
              </Link>
            </>
          }
        />

        <BoundaryNotice
          title="Workforce Identity & Data Scope"
          tone="info"
          message={employmentNotice}
          action={
            <Link
              href="/employee/security"
              className="inline-flex items-center gap-1 rounded-xl border border-[#C8A2FF] bg-white px-3 py-1.5 text-xs font-semibold text-[#4B0082] hover:bg-[#FAF6FF]"
            >
              Password &amp; Security
            </Link>
          }
        />

        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <KpiCard
            label="Assigned Role"
            value={profile?.role || session?.user?.role || "STAFF"}
            detail={
              profile?.verificationStatus
                ? `Status: ${profile.verificationStatus}`
                : "Active Session Identity"
            }
            icon={UserCircle2}
            tone="info"
            href="/employee/profile"
            loading={loading}
          />
          <KpiCard
            label="Primary Facility"
            value={employment?.employerName || profile?.hospitalName || "Facility Unassigned"}
            detail={employment?.department || "General Clinical Unit"}
            icon={Building2}
            tone="neutral"
            href="/employee/employment"
            loading={loading}
          />
          <KpiCard
            label="Practitioner Record"
            value={employment?.isDoctorPractitioner ? "Linked" : "Account Only"}
            detail={employment?.clinicalSpecialty || employment?.roleTitle || "Session authenticated"}
            icon={ShieldCheck}
            tone={employment?.isDoctorPractitioner ? "ok" : "neutral"}
            href="/employee/credentials"
            loading={loading}
          />
          <KpiCard
            label="Unread Alerts"
            value={loading ? "..." : unreadCount}
            detail={`${notifications.length} total inbox notifications`}
            icon={Bell}
            tone={unreadCount > 0 ? "warn" : "neutral"}
            href="/employee/notifications"
            loading={loading}
          />
        </div>

        <SectionCard
          title="Self-Service Modules & Security"
          subtitle="Direct access to self-owned profile, credential, department, and password management tools"
          actions={
            <div className="hidden items-center gap-3 sm:flex">
              <VioletDonutGauge
                percentage={
                  notifications.length > 0
                    ? ((notifications.length - unreadCount) / notifications.length) * 100
                    : 100
                }
                centerValue={notifications.length}
                centerLabel="Inbox"
                size={64}
              />
            </div>
          }
        >
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-6">
            <Link
              href="/employee/profile"
              className="group flex flex-col items-center justify-center rounded-xl border border-[#EDE2FF] bg-[#FAF6FF] p-4 text-center transition-all hover:border-[#C8A2FF] hover:bg-white hover:shadow-[0_6px_16px_rgba(112,0,216,0.08)]"
            >
              <UserCircle2 className="mb-2 h-5 w-5 text-[#7000D8]" />
              <span className="text-xs font-semibold text-[#17132B]">My Profile</span>
              <span className="mt-0.5 text-[11px] text-[#6B5F8D]">Account Identity</span>
            </Link>
            <Link
              href="/employee/employment"
              className="group flex flex-col items-center justify-center rounded-xl border border-[#EDE2FF] bg-[#FAF6FF] p-4 text-center transition-all hover:border-[#C8A2FF] hover:bg-white hover:shadow-[0_6px_16px_rgba(112,0,216,0.08)]"
            >
              <Briefcase className="mb-2 h-5 w-5 text-[#9400FF]" />
              <span className="text-xs font-semibold text-[#17132B]">Employment</span>
              <span className="mt-0.5 text-[11px] text-[#6B5F8D]">Facility Context</span>
            </Link>
            <Link
              href="/employee/credentials"
              className="group flex flex-col items-center justify-center rounded-xl border border-[#EDE2FF] bg-[#FAF6FF] p-4 text-center transition-all hover:border-[#C8A2FF] hover:bg-white hover:shadow-[0_6px_16px_rgba(112,0,216,0.08)]"
            >
              <Award className="mb-2 h-5 w-5 text-amber-600" />
              <span className="text-xs font-semibold text-[#17132B]">Credentials</span>
              <span className="mt-0.5 text-[11px] text-[#6B5F8D]">Licenses &amp; Reg</span>
            </Link>
            <Link
              href="/employee/department"
              className="group flex flex-col items-center justify-center rounded-xl border border-[#EDE2FF] bg-[#FAF6FF] p-4 text-center transition-all hover:border-[#C8A2FF] hover:bg-white hover:shadow-[0_6px_16px_rgba(112,0,216,0.08)]"
            >
              <Building2 className="mb-2 h-5 w-5 text-[#7000D8]" />
              <span className="text-xs font-semibold text-[#17132B]">Department</span>
              <span className="mt-0.5 text-[11px] text-[#6B5F8D]">Unit Services</span>
            </Link>
            <Link
              href="/employee/notifications"
              className="group flex flex-col items-center justify-center rounded-xl border border-[#EDE2FF] bg-[#FAF6FF] p-4 text-center transition-all hover:border-[#C8A2FF] hover:bg-white hover:shadow-[0_6px_16px_rgba(112,0,216,0.08)]"
            >
              <Bell className="mb-2 h-5 w-5 text-rose-600" />
              <span className="text-xs font-semibold text-[#17132B]">Notifications</span>
              <span className="mt-0.5 text-[11px] text-[#6B5F8D]">Alerts &amp; Inbox</span>
            </Link>
            <Link
              href="/employee/security"
              className="group flex flex-col items-center justify-center rounded-xl border border-[#EDE2FF] bg-[#FAF6FF] p-4 text-center transition-all hover:border-[#C8A2FF] hover:bg-white hover:shadow-[0_6px_16px_rgba(112,0,216,0.08)]"
            >
              <ShieldCheck className="mb-2 h-5 w-5 text-emerald-700" />
              <span className="text-xs font-semibold text-[#17132B]">Security</span>
              <span className="mt-0.5 text-[11px] text-[#6B5F8D]">Password &amp; Auth</span>
            </Link>
          </div>
        </SectionCard>

        <SectionCard
          title="Workforce Modules Disposition (Backend Boundary)"
          subtitle="Modules requiring dedicated HRMS persistence tables remain cleanly disclosed without mock data"
        >
          <div className="grid grid-cols-1 gap-3 md:grid-cols-3">
            <div className="rounded-xl border border-[#EDE2FF] bg-[#FAF6FF] p-4">
              <div className="flex items-center justify-between gap-2">
                <span className="inline-flex items-center gap-1.5 text-xs font-semibold text-[#17132B]">
                  <DollarSign className="h-4 w-4 text-[#7000D8]" />
                  Payroll Processing
                </span>
                <StatusPill status="Backend Missing" tone="neutral" />
              </div>
              <p className="mt-2 font-mono text-xs text-amber-800">{payrollNotice}</p>
            </div>

            <div className="rounded-xl border border-[#EDE2FF] bg-[#FAF6FF] p-4">
              <div className="flex items-center justify-between gap-2">
                <span className="inline-flex items-center gap-1.5 text-xs font-semibold text-[#17132B]">
                  <Clock className="h-4 w-4 text-[#7000D8]" />
                  Attendance Tracking
                </span>
                <StatusPill status="Backend Missing" tone="neutral" />
              </div>
              <p className="mt-2 font-mono text-xs text-amber-800">{attendanceNotice}</p>
            </div>

            <div className="rounded-xl border border-[#EDE2FF] bg-[#FAF6FF] p-4">
              <div className="flex items-center justify-between gap-2">
                <span className="inline-flex items-center gap-1.5 text-xs font-semibold text-[#17132B]">
                  <CalendarCheck className="h-4 w-4 text-[#7000D8]" />
                  Leave Management
                </span>
                <StatusPill status="Backend Missing" tone="neutral" />
              </div>
              <p className="mt-2 font-mono text-xs text-amber-800">{leaveNotice}</p>
            </div>
          </div>
        </SectionCard>

        <EnterpriseDataTable
          title="Recent Workforce Notifications"
          subtitle="Self-owned notifications feed retrieved for the signed-in employee."
          rows={notifications}
          columns={notificationColumns}
          rowKey={(n) => n.id}
          loading={loading}
          pageSize={6}
          emptyTitle="No workforce notifications"
          emptyBody="You have no recorded system or administrative alerts at this time."
          headerActions={
            <Link
              href="/employee/notifications"
              className="inline-flex items-center gap-1 rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-50"
            >
              View All
              <ArrowRight className="h-3.5 w-3.5" />
            </Link>
          }
        />
      </div>
    </WorkspaceErrorBoundary>
  );
}
