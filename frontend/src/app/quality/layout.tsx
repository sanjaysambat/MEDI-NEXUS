"use client";

import { useEffect, useState } from "react";
import { usePathname, useRouter } from "next/navigation";
import {
  Activity,
  AlertTriangle,
  Award,
  BarChart3,
  CheckCircle2,
  ClipboardList,
  FileCheck,
  FileText,
  History,
  LayoutDashboard,
  ShieldAlert,
} from "lucide-react";
import { useAuthStore } from "@/store/auth-store";
import { isRolesAuthorizedForRoute } from "@/constants/roles";
import { isDevDemoAllowed, isStagingQaAllowed } from "@/lib/session-cookie";
import { DashboardShell, type NavGroup } from "@/components/layout/dashboard-shell";
import { DashboardShellSkeleton } from "@/components/layout/dashboard-shell-skeleton";

const qualityNavGroups: NavGroup[] = [
  {
    heading: "Clinical Quality Overview",
    items: [
      { label: "Dashboard", href: "/quality/dashboard", icon: LayoutDashboard },
      { label: "Clinical Audits", href: "/quality/audits", icon: ClipboardList },
      { label: "Quality Indicators", href: "/quality/quality-indicators", icon: Activity },
      { label: "Quality Reports", href: "/quality/reports", icon: BarChart3 },
    ],
  },
  {
    heading: "Patient Safety & Surveillance",
    items: [
      { label: "Patient Safety", href: "/quality/patient-safety", icon: ShieldAlert },
      { label: "Safety Incidents", href: "/quality/incidents", icon: AlertTriangle },
      { label: "Infection Control", href: "/quality/infection-control", icon: FileText },
      { label: "Corrective Actions", href: "/quality/corrective-actions", icon: CheckCircle2 },
    ],
  },
  {
    heading: "Accreditation & Audit",
    items: [
      { label: "Compliance Evidence", href: "/quality/evidence", icon: FileCheck },
      { label: "Accreditation Matrix", href: "/quality/accreditation", icon: Award },
      { label: "Audit Trail", href: "/quality/audit-trail", icon: History },
    ],
  },
];

export default function QualityLayout({ children }: { children: React.ReactNode }) {
  const router = useRouter();
  const pathname = usePathname() || "/quality";
  const session = useAuthStore((state) => state.session);
  const [mounted, setMounted] = useState(false);

  useEffect(() => {
    setMounted(true);
  }, []);

  const isAuthorized = Boolean(
    session?.user &&
      isRolesAuthorizedForRoute(session.user.roles, session.user.role, "/quality", {
        allowFrontendOnlyRoles: Boolean(session.user.isDemo && isDevDemoAllowed()),
        allowQaUnified: Boolean(session.user.qaUnified && isStagingQaAllowed()),
      }),
  );

  useEffect(() => {
    if (mounted) {
      if (!session) {
        router.replace("/login?redirect=/quality");
      } else if (!isAuthorized) {
        router.replace("/unauthorized?from=/quality");
      }
    }
  }, [session, isAuthorized, mounted, router]);

  if (!mounted) {
    return <DashboardShellSkeleton roleLabel="Clinical Quality & Accreditation" />;
  }

  if (!session || !isAuthorized) {
    return null;
  }

  const isEnterpriseLightPage =
    pathname === "/quality/dashboard" ||
    pathname === "/quality/audit-trail" ||
    pathname === "/quality";

  return (
    <DashboardShell
      roleLabel="Clinical Quality & Accreditation"
      roleKey="QUALITY_ADMIN"
      navGroups={qualityNavGroups}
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
