"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import {
  AlertTriangle,
  Ambulance,
  BarChart3,
  BedDouble,
  Briefcase,
  Building2,
  CalendarDays,
  Droplet,
  FolderTree,
  LayoutDashboard,
  ListOrdered,
  Package,
  Receipt,
  Scissors,
  Stethoscope,
} from "lucide-react";
import { useAuthStore } from "@/store/auth-store";
import { isRolesAuthorizedForRoute } from "@/constants/roles";
import { isDevDemoAllowed, isStagingQaAllowed } from "@/lib/session-cookie";
import { DashboardShell, type NavGroup } from "@/components/layout/dashboard-shell";
import { DashboardShellSkeleton } from "@/components/layout/dashboard-shell-skeleton";

const hospitalNavGroups: NavGroup[] = [
  {
    heading: "Facility Command",
    items: [
      { label: "Dashboard", href: "/hospital/dashboard", icon: LayoutDashboard },
      { label: "Facility Profile", href: "/hospital/profile", icon: Building2 },
      { label: "Analytics", href: "/hospital/analytics", icon: BarChart3 },
    ],
  },
  {
    heading: "Clinical Operations",
    items: [
      { label: "Inpatient Care & Beds", href: "/hospital/inpatient", icon: BedDouble },
      { label: "Departments", href: "/hospital/departments", icon: FolderTree },
      { label: "Doctors & Staff", href: "/hospital/doctors", icon: Stethoscope },
      { label: "Appointments", href: "/hospital/appointments", icon: CalendarDays },
      { label: "Clinical Services", href: "/hospital/services", icon: Briefcase },
      { label: "Billing & RCM", href: "/hospital/billing", icon: Receipt },
      { label: "Operation Theatres", href: "/hospital/ot", icon: Scissors },
      { label: "OPD Queue", href: "/hospital/opd-queue", icon: ListOrdered },
      { label: "Procurement & Store", href: "/hospital/procurement", icon: Package },
    ],
  },
  {
    heading: "Emergency & Resources",
    items: [
      { label: "Emergency", href: "/hospital/emergency", icon: AlertTriangle },
      { label: "Ambulance Fleet", href: "/hospital/ambulances", icon: Ambulance },
      { label: "Blood Bank", href: "/hospital/blood-bank", icon: Droplet },
    ],
  },
];

export default function HospitalAdminLayout({ children }: { children: React.ReactNode }) {
  const router = useRouter();
  const session = useAuthStore((state) => state.session);
  const [mounted, setMounted] = useState(false);

  useEffect(() => {
    setMounted(true);
  }, []);

  const isAuthorized = Boolean(
    session?.user &&
      isRolesAuthorizedForRoute(session.user.roles, session.user.role, "/hospital", {
        allowFrontendOnlyRoles: Boolean(session.user.isDemo && isDevDemoAllowed()),
        allowQaUnified: Boolean(session.user.qaUnified && isStagingQaAllowed()),
      }),
  );

  useEffect(() => {
    if (mounted) {
      if (!session) {
        router.replace("/login?redirect=/hospital");
      } else if (!isAuthorized) {
        router.replace("/unauthorized?from=/hospital");
      }
    }
  }, [session, isAuthorized, mounted, router]);

  if (!mounted) {
    return <DashboardShellSkeleton roleLabel="Hospital Operations" />;
  }

  if (!session || !isAuthorized) {
    return null;
  }

  return (
    <DashboardShell
      roleLabel="Hospital Operations"
      roleKey="HOSPITAL_ADMIN"
      navGroups={hospitalNavGroups}
      variant="light"
    >
      {children}
    </DashboardShell>
  );
}
