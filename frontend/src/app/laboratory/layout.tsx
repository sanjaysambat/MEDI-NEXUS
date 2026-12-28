"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import {
  Activity,
  AlertTriangle,
  CheckCircle2,
  ClipboardList,
  LayoutDashboard,
} from "lucide-react";
import { useAuthStore } from "@/store/auth-store";
import { isRolesAuthorizedForRoute } from "@/constants/roles";
import { isDevDemoAllowed, isStagingQaAllowed } from "@/lib/session-cookie";
import { DashboardShell, type NavGroup } from "@/components/layout/dashboard-shell";
import { DashboardShellSkeleton } from "@/components/layout/dashboard-shell-skeleton";

const labNavGroups: NavGroup[] = [
  {
    heading: "Laboratory Operations",
    items: [
      { label: "Dashboard", href: "/laboratory/dashboard", icon: LayoutDashboard },
      { label: "Orders Queue", href: "/laboratory/orders", icon: ClipboardList },
    ],
  },
  {
    heading: "Bench & Verification",
    items: [
      { label: "Specimen Intake", href: "/laboratory/specimens", icon: Activity },
      { label: "Results & Verification", href: "/laboratory/results", icon: CheckCircle2 },
      { label: "Critical Values", href: "/laboratory/critical-values", icon: AlertTriangle },
    ],
  },
];

export default function LaboratoryLayout({ children }: { children: React.ReactNode }) {
  const router = useRouter();
  const session = useAuthStore((state) => state.session);
  const [mounted, setMounted] = useState(false);

  useEffect(() => {
    setMounted(true);
  }, []);

  const isAuthorized = Boolean(
    session?.user &&
      isRolesAuthorizedForRoute(session.user.roles, session.user.role, "/laboratory", {
        allowFrontendOnlyRoles: Boolean(session.user.isDemo && isDevDemoAllowed()),
        allowQaUnified: Boolean(session.user.qaUnified && isStagingQaAllowed()),
      }),
  );

  useEffect(() => {
    if (mounted) {
      if (!session) {
        router.replace("/login?redirect=/laboratory");
      } else if (!isAuthorized) {
        router.replace("/unauthorized?from=/laboratory");
      }
    }
  }, [session, isAuthorized, mounted, router]);

  if (!mounted) {
    return <DashboardShellSkeleton roleLabel="Laboratory Portal" />;
  }

  if (!session || !isAuthorized) {
    return null;
  }

  return (
    <DashboardShell
      roleLabel="Laboratory Portal"
      roleKey="LAB_ADMIN"
      navGroups={labNavGroups}
      variant="light"
    >
      {children}
    </DashboardShell>
  );
}
