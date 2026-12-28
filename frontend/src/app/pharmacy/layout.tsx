"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import {
  Boxes,
  LayoutDashboard,
  PackageCheck,
  QrCode,
} from "lucide-react";
import { useAuthStore } from "@/store/auth-store";
import { isRolesAuthorizedForRoute } from "@/constants/roles";
import { isDevDemoAllowed, isStagingQaAllowed } from "@/lib/session-cookie";
import { DashboardShell, type NavGroup } from "@/components/layout/dashboard-shell";
import { DashboardShellSkeleton } from "@/components/layout/dashboard-shell-skeleton";

const pharmacyNavGroups: NavGroup[] = [
  {
    heading: "Dispensary Command",
    items: [
      { label: "Dashboard", href: "/pharmacy/dashboard", icon: LayoutDashboard },
      { label: "Prescriptions Queue", href: "/pharmacy/prescriptions", icon: QrCode },
    ],
  },
  {
    heading: "Fulfillment & Stock",
    items: [
      { label: "Dispense Station", href: "/pharmacy/dispensing", icon: PackageCheck },
      { label: "Dispensary Inventory", href: "/pharmacy/inventory", icon: Boxes },
    ],
  },
];

export default function PharmacyLayout({ children }: { children: React.ReactNode }) {
  const router = useRouter();
  const session = useAuthStore((state) => state.session);
  const [mounted, setMounted] = useState(false);

  useEffect(() => {
    setMounted(true);
  }, []);

  const isAuthorized = Boolean(
    session?.user &&
      isRolesAuthorizedForRoute(session.user.roles, session.user.role, "/pharmacy", {
        allowFrontendOnlyRoles: Boolean(session.user.isDemo && isDevDemoAllowed()),
        allowQaUnified: Boolean(session.user.qaUnified && isStagingQaAllowed()),
      }),
  );

  useEffect(() => {
    if (mounted) {
      if (!session) {
        router.replace("/login?redirect=/pharmacy");
      } else if (!isAuthorized) {
        router.replace("/unauthorized?from=/pharmacy");
      }
    }
  }, [session, isAuthorized, mounted, router]);

  if (!mounted) {
    return <DashboardShellSkeleton roleLabel="Pharmacy Portal" />;
  }

  if (!session || !isAuthorized) {
    return null;
  }

  return (
    <DashboardShell
      roleLabel="Pharmacy Portal"
      roleKey="PHARMACY_ADMIN"
      navGroups={pharmacyNavGroups}
      variant="light"
    >
      {children}
    </DashboardShell>
  );
}
