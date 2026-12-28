"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import {
  Activity,
  Building2,
  FileText,
  History,
  Radio,
  Siren,
  Truck,
  Users,
} from "lucide-react";
import { useAuthStore } from "@/store/auth-store";
import { isRolesAuthorizedForRoute } from "@/constants/roles";
import { isDevDemoAllowed, isStagingQaAllowed } from "@/lib/session-cookie";
import { DashboardShell, type NavGroup } from "@/components/layout/dashboard-shell";
import { DashboardShellSkeleton } from "@/components/layout/dashboard-shell-skeleton";

const paramedicNavGroups: NavGroup[] = [
  {
    heading: "EMS Dispatch & Command",
    items: [
      { label: "Command", href: "/paramedic/dashboard", icon: Radio },
      { label: "Incidents", href: "/paramedic/incidents", icon: Siren },
      { label: "Incident History", href: "/paramedic/history", icon: History },
    ],
  },
  {
    heading: "Pre-Hospital Clinical Care",
    items: [
      { label: "Patients", href: "/paramedic/patients", icon: Users },
      { label: "Field Triage", href: "/paramedic/triage", icon: Activity },
    ],
  },
  {
    heading: "Transport & Handover",
    items: [
      { label: "Ambulances", href: "/paramedic/ambulances", icon: Truck },
      { label: "Hospitals", href: "/paramedic/hospitals", icon: Building2 },
      { label: "Handover", href: "/paramedic/handover", icon: FileText },
    ],
  },
];

export default function ParamedicLayout({ children }: { children: React.ReactNode }) {
  const router = useRouter();
  const session = useAuthStore((state) => state.session);
  const [mounted, setMounted] = useState(false);

  useEffect(() => {
    setMounted(true);
  }, []);

  const isAuthorized = Boolean(
    session?.user &&
      isRolesAuthorizedForRoute(session.user.roles, session.user.role, "/paramedic", {
        allowFrontendOnlyRoles: Boolean(session.user.isDemo && isDevDemoAllowed()),
        allowQaUnified: Boolean(session.user.qaUnified && isStagingQaAllowed()),
      }),
  );

  useEffect(() => {
    if (mounted) {
      if (!session) {
        router.replace("/login?redirect=/paramedic");
      } else if (!isAuthorized) {
        router.replace("/unauthorized?from=/paramedic");
      }
    }
  }, [session, isAuthorized, mounted, router]);

  if (!mounted) {
    return <DashboardShellSkeleton roleLabel="Paramedic Field Triage" />;
  }

  if (!session || !isAuthorized) {
    return null;
  }

  return (
    <DashboardShell
      roleLabel="Paramedic Field EMS"
      roleKey="PARAMEDIC"
      navGroups={paramedicNavGroups}
      variant="light"
    >
      {children}
    </DashboardShell>
  );
}
