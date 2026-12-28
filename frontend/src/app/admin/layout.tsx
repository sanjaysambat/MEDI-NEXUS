"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import {
  Activity,
  Ambulance,
  BarChart3,
  Bot,
  Building2,
  FileCheck2,
  FlaskConical,
  HeartPulse,
  Landmark,
  LayoutDashboard,
  Lock,
  Network,
  Pill,
  Server,
  Settings,
  ShieldAlert,
  ShieldCheck,
  Stethoscope,
  Users,
  Bell,
} from "lucide-react";
import { useAuthStore } from "@/store/auth-store";
import { isRolesAuthorizedForRoute } from "@/constants/roles";
import { isDevDemoAllowed, isStagingQaAllowed } from "@/lib/session-cookie";
import { DashboardShell, type NavGroup } from "@/components/layout/dashboard-shell";
import { DashboardShellSkeleton } from "@/components/layout/dashboard-shell-skeleton";

const adminNavGroups: NavGroup[] = [
  {
    heading: "Governance & Identity",
    items: [
      { label: "Command Center", href: "/admin/dashboard", icon: LayoutDashboard },
      { label: "Users Directory", href: "/admin/users", icon: Users },
      { label: "Roles & RBAC Matrix", href: "/admin/roles", icon: Lock },
      { label: "Security & Access", href: "/admin/security", icon: ShieldAlert },
      { label: "Consent Governance", href: "/admin/consent", icon: FileCheck2 },
      { label: "Audit & WORM Trail", href: "/admin/audit", icon: Activity },
      { label: "Clinical AI Oversight", href: "/admin/ai-governance", icon: Bot },
    ],
  },
  {
    heading: "Domain Oversight",
    items: [
      { label: "Patients Registry", href: "/admin/patients", icon: HeartPulse },
      { label: "Doctors & Staff", href: "/admin/doctors", icon: Stethoscope },
      { label: "Hospitals & Networks", href: "/admin/hospitals", icon: Building2 },
      { label: "Laboratory Operations", href: "/admin/laboratory", icon: FlaskConical },
      { label: "Pharmacy & Supply", href: "/admin/pharmacy", icon: Pill },
      { label: "Insurance Adjudication", href: "/admin/insurance", icon: ShieldCheck },
      { label: "Government Schemes", href: "/admin/government", icon: Landmark },
      { label: "Emergency Dispatch", href: "/admin/emergency", icon: Ambulance },
    ],
  },
  {
    heading: "Observability & Config",
    items: [
      { label: "Platform Analytics", href: "/admin/analytics", icon: BarChart3 },
      { label: "Interoperability (FHIR)", href: "/admin/interoperability", icon: Network },
      { label: "Enterprise Integrations", href: "/admin/integrations", icon: Activity },
      { label: "Notifications", href: "/admin/notifications", icon: Bell },
      { label: "System Health", href: "/admin/system-health", icon: Server },
      { label: "Settings", href: "/admin/settings", icon: Settings },
    ],
  },
];

export default function AdminLayout({ children }: { children: React.ReactNode }) {
  const router = useRouter();
  const session = useAuthStore((state) => state.session);
  const [mounted, setMounted] = useState(false);

  useEffect(() => {
    setMounted(true);
  }, []);

  const isAuthorized = Boolean(
    session?.user &&
      isRolesAuthorizedForRoute(session.user.roles, session.user.role, "/admin", {
        allowFrontendOnlyRoles: Boolean(session.user.isDemo && isDevDemoAllowed()),
        allowQaUnified: Boolean(session.user.qaUnified && isStagingQaAllowed()),
      }),
  );

  useEffect(() => {
    if (mounted) {
      if (!session) {
        router.replace("/login?redirect=/admin");
      } else if (!isAuthorized) {
        router.replace("/unauthorized?from=/admin");
      }
    }
  }, [session, isAuthorized, mounted, router]);

  if (!mounted) {
    return <DashboardShellSkeleton roleLabel="Super Admin Portal" />;
  }

  if (!session || !isAuthorized) {
    return null;
  }

  return (
    <DashboardShell
      roleLabel="Super Admin Portal"
      roleKey="SYSTEM_ADMIN"
      navGroups={adminNavGroups}
      variant="light"
    >
      {children}
    </DashboardShell>
  );
}
