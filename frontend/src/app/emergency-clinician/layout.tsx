"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { useAuthStore } from "@/store/auth-store";
import { isRolesAuthorizedForRoute } from "@/constants/roles";
import { isDevDemoAllowed, isStagingQaAllowed } from "@/lib/session-cookie";
import { DashboardShell } from "@/components/layout/dashboard-shell";
import { DashboardShellSkeleton } from "@/components/layout/dashboard-shell-skeleton";
import {
  Activity,
  Stethoscope,
  KeyRound,
  Users,
  ShieldAlert,
  Clock,
  AlertTriangle,
} from "lucide-react";

export default function EmergencyClinicianLayout({ children }: { children: React.ReactNode }) {
  const router = useRouter();
  const session = useAuthStore((state) => state.session);
  const [mounted, setMounted] = useState(false);

  useEffect(() => {
    setMounted(true);
  }, []);

  const isAuthorized = Boolean(
    session?.user &&
      isRolesAuthorizedForRoute(
        session.user.roles,
        session.user.role,
        "/emergency-clinician",
        {
          allowFrontendOnlyRoles: Boolean(session.user.isDemo && isDevDemoAllowed()),
          allowQaUnified: Boolean(session.user.qaUnified && isStagingQaAllowed()),
        },
      ),
  );

  useEffect(() => {
    if (mounted) {
      if (!session) {
        router.replace("/login?redirect=/emergency-clinician");
      } else if (!isAuthorized) {
        router.replace("/unauthorized?from=/emergency-clinician");
      }
    }
  }, [session, isAuthorized, mounted, router]);

  if (!mounted) {
    return <DashboardShellSkeleton roleLabel="Emergency & Critical Care" />;
  }

  if (!session || !isAuthorized) {
    return null;
  }

  const emergencyNav = [
    { label: "Emergency Command", href: "/emergency-clinician/dashboard", icon: Activity },
    { label: "Triage Management", href: "/emergency-clinician/triage", icon: Stethoscope },
    { label: "Break-Glass Access", href: "/emergency-clinician/break-glass", icon: KeyRound },
    { label: "Emergency Patients", href: "/emergency-clinician/patients", icon: Users },
    { label: "Critical Safety Alerts", href: "/emergency-clinician/alerts", icon: ShieldAlert },
    { label: "Escalation & History", href: "/emergency-clinician/history", icon: Clock },
  ];

  return (
    <DashboardShell
      roleLabel="Emergency & Critical Care"
      roleKey="DOCTOR"
      nav={emergencyNav}
      variant="light"
    >
      {children}
    </DashboardShell>
  );
}
