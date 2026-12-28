"use client";

import { useEffect, useState } from "react";
import { usePathname, useRouter } from "next/navigation";
import {
  Award,
  Building2,
  CalendarClock,
  ClipboardCheck,
  FileText,
  History,
  LayoutDashboard,
  ShieldCheck,
  Stethoscope,
  UserCheck,
  Users,
  Wallet,
} from "lucide-react";
import { useAuthStore } from "@/store/auth-store";
import { isRolesAuthorizedForRoute } from "@/constants/roles";
import { isDevDemoAllowed, isStagingQaAllowed } from "@/lib/session-cookie";
import { DashboardShell, type NavGroup } from "@/components/layout/dashboard-shell";
import { DashboardShellSkeleton } from "@/components/layout/dashboard-shell-skeleton";

const hrNavGroups: NavGroup[] = [
  {
    heading: "Workforce Command",
    items: [
      { label: "Dashboard", href: "/hr/dashboard", icon: LayoutDashboard },
      { label: "Staff Directory", href: "/hr/staff", icon: Users },
      { label: "Doctors & Specialists", href: "/hr/doctors", icon: Stethoscope },
      { label: "Nurses & Staff", href: "/hr/nurses", icon: UserCheck },
      { label: "Departments", href: "/hr/departments", icon: Building2 },
      { label: "Workforce & Rosters", href: "/hr/workforce", icon: CalendarClock },
      { label: "Payroll & Payslips", href: "/hr/payroll", icon: Wallet },
    ],
  },
  {
    heading: "Credentialing & PSV",
    items: [
      { label: "Credentials", href: "/hr/credentials", icon: ShieldCheck },
      { label: "Medical Licenses", href: "/hr/licenses", icon: FileText },
      { label: "Certifications", href: "/hr/certifications", icon: Award },
    ],
  },
  {
    heading: "Governance & Audit",
    items: [
      { label: "Compliance Tracking", href: "/hr/compliance", icon: ClipboardCheck },
      { label: "Workforce Audit", href: "/hr/audit", icon: History },
    ],
  },
];

export default function HrLayout({ children }: { children: React.ReactNode }) {
  const router = useRouter();
  const pathname = usePathname() || "/hr";
  const session = useAuthStore((state) => state.session);
  const [mounted, setMounted] = useState(false);

  useEffect(() => {
    setMounted(true);
  }, []);

  const isAuthorized = Boolean(
    session?.user &&
      isRolesAuthorizedForRoute(session.user.roles, session.user.role, "/hr", {
        allowFrontendOnlyRoles: Boolean(session.user.isDemo && isDevDemoAllowed()),
        allowQaUnified: Boolean(session.user.qaUnified && isStagingQaAllowed()),
      }),
  );

  useEffect(() => {
    if (mounted) {
      if (!session) {
        router.replace("/login?redirect=/hr");
      } else if (!isAuthorized) {
        router.replace("/unauthorized?from=/hr");
      }
    }
  }, [session, isAuthorized, mounted, router]);

  if (!mounted) {
    return <DashboardShellSkeleton roleLabel="HR & Workforce Portal" />;
  }

  if (!session || !isAuthorized) {
    return null;
  }

  const isEnterpriseLightPage = pathname === "/hr/dashboard" || pathname === "/hr";

  return (
    <DashboardShell
      roleLabel="HR & Workforce Portal"
      roleKey="HR_ADMIN"
      navGroups={hrNavGroups}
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
