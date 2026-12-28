"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import {
  Activity,
  AlertTriangle,
  CalendarDays,
  CheckSquare,
  FileText,
  FlaskConical,
  LayoutDashboard,
  Pill,
  Users,
} from "lucide-react";
import { useAuthStore } from "@/store/auth-store";
import { isRolesAuthorizedForRoute } from "@/constants/roles";
import { isDevDemoAllowed, isStagingQaAllowed } from "@/lib/session-cookie";
import { DashboardShell, type NavGroup } from "@/components/layout/dashboard-shell";
import { DashboardShellSkeleton } from "@/components/layout/dashboard-shell-skeleton";

const nurseNavGroups: NavGroup[] = [
  {
    heading: "Ward & Shift Overview",
    items: [
      { label: "Clinical Dashboard", href: "/nurse/dashboard", icon: LayoutDashboard },
      { label: "Assigned Patients", href: "/nurse/patients", icon: Users },
      { label: "Clinical Encounters", href: "/nurse/appointments", icon: CalendarDays },
      { label: "Shift Care Tasks", href: "/nurse/tasks", icon: CheckSquare },
    ],
  },
  {
    heading: "Bedside Care & Intake",
    items: [
      { label: "Vital Signs Intake", href: "/nurse/vitals", icon: Activity },
      { label: "Medication Admin", href: "/nurse/medications", icon: Pill },
      { label: "Clinical Notes", href: "/nurse/clinical-notes", icon: FileText },
    ],
  },
  {
    heading: "Diagnostics & Safety",
    items: [
      { label: "Laboratory Orders", href: "/nurse/lab-results", icon: FlaskConical },
      { label: "Clinical Safety Alerts", href: "/nurse/alerts", icon: AlertTriangle },
    ],
  },
];

export default function NurseLayout({ children }: { children: React.ReactNode }) {
  const router = useRouter();
  const session = useAuthStore((state) => state.session);
  const [mounted, setMounted] = useState(false);

  useEffect(() => {
    setMounted(true);
  }, []);

  const isAuthorized = Boolean(
    session?.user &&
      isRolesAuthorizedForRoute(session.user.roles, session.user.role, "/nurse", {
        allowFrontendOnlyRoles: Boolean(session.user.isDemo && isDevDemoAllowed()),
        allowQaUnified: Boolean(session.user.qaUnified && isStagingQaAllowed()),
      }),
  );

  useEffect(() => {
    if (mounted) {
      if (!session) {
        router.replace("/login?redirect=/nurse");
      } else if (!isAuthorized) {
        router.replace("/unauthorized?from=/nurse");
      }
    }
  }, [session, isAuthorized, mounted, router]);

  if (!mounted) {
    return <DashboardShellSkeleton roleLabel="Nurse Portal" />;
  }

  if (!session || !isAuthorized) {
    return null;
  }

  return (
    <DashboardShell
      roleLabel="Nurse / Clinical Staff Portal"
      roleKey="NURSE"
      navGroups={nurseNavGroups}
      variant="light"
    >
      {children}
    </DashboardShell>
  );
}
