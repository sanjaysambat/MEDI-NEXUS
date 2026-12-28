"use client";

import { useEffect, useState } from "react";
import { usePathname, useRouter } from "next/navigation";
import {
  Award,
  Bell,
  Briefcase,
  Building2,
  CalendarClock,
  FileBadge2,
  History,
  LayoutDashboard,
  ShieldCheck,
  UserCircle2,
} from "lucide-react";
import { useAuthStore } from "@/store/auth-store";
import { isRolesAuthorizedForRoute } from "@/constants/roles";
import { isDevDemoAllowed, isStagingQaAllowed } from "@/lib/session-cookie";
import { DashboardShell, type NavGroup } from "@/components/layout/dashboard-shell";
import { DashboardShellSkeleton } from "@/components/layout/dashboard-shell-skeleton";

const employeeNavGroups: NavGroup[] = [
  {
    heading: "My Workspace",
    items: [
      { label: "Dashboard", href: "/employee/dashboard", icon: LayoutDashboard },
      { label: "My Profile", href: "/employee/profile", icon: UserCircle2 },
      { label: "Employment Context", href: "/employee/employment", icon: Briefcase },
      { label: "Department & Unit", href: "/employee/department", icon: Building2 },
      { label: "Attendance & Payslips", href: "/employee/workforce", icon: CalendarClock },
    ],
  },
  {
    heading: "Credentials & Account",
    items: [
      { label: "My Credentials", href: "/employee/credentials", icon: FileBadge2 },
      { label: "Certifications", href: "/employee/certifications", icon: Award },
      { label: "Security & Password", href: "/employee/security", icon: ShieldCheck },
      { label: "Notifications", href: "/employee/notifications", icon: Bell },
      { label: "My Audit History", href: "/employee/audit", icon: History },
    ],
  },
];

export default function EmployeeLayout({ children }: { children: React.ReactNode }) {
  const router = useRouter();
  const pathname = usePathname() || "/employee";
  const session = useAuthStore((state) => state.session);
  const [mounted, setMounted] = useState(false);

  useEffect(() => {
    setMounted(true);
  }, []);

  const allowPreview = Boolean(session?.user?.isDemo && isDevDemoAllowed());
  const allowQa = Boolean(session?.user?.qaUnified && isStagingQaAllowed());
  const isAuthorized = Boolean(
    session?.user &&
      (session.user.role !== "PATIENT" || allowQa) &&
      isRolesAuthorizedForRoute(session.user.roles, session.user.role, pathname, {
        allowFrontendOnlyRoles: allowPreview,
        allowQaUnified: allowQa,
      }),
  );

  useEffect(() => {
    if (mounted) {
      if (!session) {
        router.replace("/login?redirect=/employee");
      } else if (!isAuthorized) {
        router.replace("/unauthorized?from=/employee");
      }
    }
  }, [session, isAuthorized, mounted, router]);

  if (!mounted) {
    return <DashboardShellSkeleton roleLabel="Employee Self-Service Portal" />;
  }

  if (!session || !isAuthorized) {
    return null;
  }

  const isEnterpriseLightPage =
    pathname === "/employee/dashboard" || pathname === "/employee";

  return (
    <DashboardShell
      roleLabel="Employee Self-Service Portal"
      roleKey="EMPLOYEE"
      navGroups={employeeNavGroups}
      variant="light"
    >
      {isEnterpriseLightPage ? (
        children
      ) : (
        <div className="rounded-2xl border border-slate-800 bg-slate-950 p-4 text-slate-200 shadow-sm sm:p-6">
          {children}
        </div>
      )}
    </DashboardShell>
  );
}
