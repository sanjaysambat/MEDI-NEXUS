"use client";

import { useEffect, useState } from "react";
import { usePathname, useRouter } from "next/navigation";
import {
  Activity,
  BarChart3,
  BookOpenCheck,
  Building2,
  CheckCircle2,
  FileCheck,
  FileText,
  Landmark,
  LayoutDashboard,
  ShieldCheck,
  Users,
} from "lucide-react";
import { useAuthStore } from "@/store/auth-store";
import { isRolesAuthorizedForRoute } from "@/constants/roles";
import { isDevDemoAllowed, isStagingQaAllowed } from "@/lib/session-cookie";
import { DashboardShell, type NavGroup } from "@/components/layout/dashboard-shell";
import { DashboardShellSkeleton } from "@/components/layout/dashboard-shell-skeleton";

const adminNavGroups: NavGroup[] = [
  {
    heading: "Public Health Oversight",
    items: [
      { label: "Gov Command Center", href: "/government/dashboard", icon: LayoutDashboard },
      { label: "Public Hub Overview", href: "/government", icon: Landmark },
      { label: "Health Schemes", href: "/government/schemes", icon: ShieldCheck },
      { label: "Public Hospitals", href: "/government/hospitals", icon: Building2 },
      { label: "Provider Directory", href: "/government/providers", icon: BookOpenCheck },
      { label: "Eligibility Station", href: "/government/eligibility", icon: CheckCircle2 },
    ],
  },
  {
    heading: "Catalog Governance & Analytics",
    items: [
      { label: "Catalog Admin", href: "/government/admin", icon: FileText },
      { label: "Document Rules", href: "/government/documents", icon: FileCheck },
      { label: "Disease Surveillance", href: "/government/surveillance", icon: Activity },
      { label: "Program Analytics", href: "/government/reports", icon: BarChart3 },
    ],
  },
  {
    heading: "Deferred External Modules",
    items: [
      { label: "Scheme Applications", href: "/government/applications", icon: FileText, badge: "Deferred" },
      { label: "Beneficiary Registry", href: "/government/beneficiaries", icon: Users, badge: "Deferred" },
    ],
  },
];

const patientNavGroups: NavGroup[] = [
  {
    heading: "Public Health Information",
    items: [
      { label: "Information Hub", href: "/government", icon: Landmark },
      { label: "Health Schemes", href: "/government/schemes", icon: ShieldCheck },
      { label: "Public Hospitals", href: "/government/hospitals", icon: Building2 },
      { label: "Provider Directory", href: "/government/providers", icon: BookOpenCheck },
      { label: "Eligibility Checker", href: "/government/eligibility", icon: CheckCircle2 },
    ],
  },
];

export default function GovernmentLayout({ children }: { children: React.ReactNode }) {
  const router = useRouter();
  const pathname = usePathname() || "/government";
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
    return <DashboardShellSkeleton roleLabel="Government Healthcare Hub" />;
  }

  if (!session || !isAuthorized) {
    return null;
  }

  const isAdmin = session.user.role === "SYSTEM_ADMIN";

  return (
    <DashboardShell
      roleLabel={isAdmin ? "Gov Health Oversight" : "Government Health"}
      roleKey="GOVERNMENT"
      navGroups={isAdmin ? adminNavGroups : patientNavGroups}
      variant="light"
    >
      {children}
    </DashboardShell>
  );
}
