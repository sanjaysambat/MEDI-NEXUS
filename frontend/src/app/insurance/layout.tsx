"use client";

import { useEffect, useState } from "react";
import { usePathname, useRouter } from "next/navigation";
import {
  AlertOctagon,
  BarChart3,
  Building,
  CalendarClock,
  ClipboardCheck,
  FileCheck,
  FileText,
  LayoutDashboard,
  ShieldCheck,
} from "lucide-react";
import { useAuthStore } from "@/store/auth-store";
import { isRolesAuthorizedForRoute } from "@/constants/roles";
import { isDevDemoAllowed, isStagingQaAllowed } from "@/lib/session-cookie";
import { DashboardShell, type NavGroup } from "@/components/layout/dashboard-shell";
import { DashboardShellSkeleton } from "@/components/layout/dashboard-shell-skeleton";

const agentNavGroups: NavGroup[] = [
  {
    heading: "Claims & Adjudication",
    items: [
      { label: "Command Dashboard", href: "/insurance/dashboard", icon: LayoutDashboard },
      { label: "Adjudication Queue", href: "/insurance/agent", icon: ClipboardCheck },
      { label: "Claims Processing", href: "/insurance/claims", icon: FileText },
      { label: "Denials & Appeals", href: "/insurance/denials", icon: AlertOctagon },
      { label: "Prior Authorizations", href: "/insurance/pre-authorizations", icon: CalendarClock },
    ],
  },
  {
    heading: "Coverage, Payers & Audit",
    items: [
      { label: "Insurance Policies", href: "/insurance/policies", icon: ShieldCheck },
      { label: "Provider Registry", href: "/insurance/providers", icon: Building },
      { label: "Clinical Evidence", href: "/insurance/evidence", icon: FileCheck },
      { label: "Reports & Analytics", href: "/insurance/reports", icon: BarChart3 },
    ],
  },
];

const patientNavGroups: NavGroup[] = [
  {
    heading: "Patient Coverage",
    items: [
      { label: "My Insurance", href: "/patient/insurance", icon: ShieldCheck },
      { label: "Patient Portal", href: "/patient/dashboard", icon: LayoutDashboard },
    ],
  },
];

export default function InsuranceLayout({ children }: { children: React.ReactNode }) {
  const router = useRouter();
  const pathname = usePathname() || "/insurance";
  const session = useAuthStore((state) => state.session);
  const [mounted, setMounted] = useState(false);

  useEffect(() => {
    setMounted(true);
  }, []);

  const isAuthorized = Boolean(
    session?.user &&
      isRolesAuthorizedForRoute(session.user.roles, session.user.role, pathname, {
        allowFrontendOnlyRoles: Boolean(session.user.isDemo && isDevDemoAllowed()),
        allowQaUnified: Boolean(session.user.qaUnified && isStagingQaAllowed()),
      }),
  );

  useEffect(() => {
    if (mounted) {
      if (!session) {
        router.replace(`/login?redirect=${encodeURIComponent(pathname)}`);
      } else if (!isAuthorized) {
        router.replace(`/unauthorized?from=${encodeURIComponent(pathname)}`);
      }
    }
  }, [session, isAuthorized, mounted, pathname, router]);

  if (!mounted) {
    return <DashboardShellSkeleton roleLabel="Insurance Adjudication Portal" />;
  }

  if (!session || !isAuthorized) {
    return null;
  }

  const isPatient = session.user.role === "PATIENT";

  return (
    <DashboardShell
      roleLabel={isPatient ? "Insurance Coverage" : "Insurance Adjudication Portal"}
      roleKey={isPatient ? "PATIENT" : "INSURANCE_AGENT"}
      navGroups={isPatient ? patientNavGroups : agentNavGroups}
      variant="light"
    >
      {children}
    </DashboardShell>
  );
}
