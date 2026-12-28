"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import {
  ClipboardCheck,
  Eye,
  FileText,
  Layers,
  LayoutDashboard,
  Scan,
  ShieldCheck,
  Users,
} from "lucide-react";
import { useAuthStore } from "@/store/auth-store";
import { isRolesAuthorizedForRoute } from "@/constants/roles";
import { isDevDemoAllowed, isStagingQaAllowed } from "@/lib/session-cookie";
import { DashboardShell, type NavGroup } from "@/components/layout/dashboard-shell";
import { DashboardShellSkeleton } from "@/components/layout/dashboard-shell-skeleton";

const radiologyNavGroups: NavGroup[] = [
  {
    heading: "Imaging Command",
    items: [
      { label: "Diagnostic Dashboard", href: "/radiology/dashboard", icon: LayoutDashboard },
      { label: "Imaging Orders", href: "/radiology/orders", icon: FileText },
      { label: "Modality Worklist", href: "/radiology/worklist", icon: Layers },
    ],
  },
  {
    heading: "Acquisition & Viewing",
    items: [
      { label: "Imaging Studies", href: "/radiology/studies", icon: Scan },
      { label: "DICOM / PACS Viewer", href: "/radiology/viewer", icon: Eye },
      { label: "Patient Imaging History", href: "/radiology/patients", icon: Users },
    ],
  },
  {
    heading: "Reporting & Governance",
    items: [
      { label: "Diagnostic Reports", href: "/radiology/reports", icon: ClipboardCheck },
      { label: "Quality Assurance", href: "/radiology/quality", icon: ShieldCheck },
    ],
  },
];

export default function RadiologyLayout({ children }: { children: React.ReactNode }) {
  const router = useRouter();
  const session = useAuthStore((state) => state.session);
  const [mounted, setMounted] = useState(false);

  useEffect(() => {
    setMounted(true);
  }, []);

  const isAuthorized = Boolean(
    session?.user &&
      isRolesAuthorizedForRoute(session.user.roles, session.user.role, "/radiology", {
        allowFrontendOnlyRoles: Boolean(session.user.isDemo && isDevDemoAllowed()),
        allowQaUnified: Boolean(session.user.qaUnified && isStagingQaAllowed()),
      }),
  );

  useEffect(() => {
    if (mounted) {
      if (!session) {
        router.replace("/login?redirect=/radiology");
      } else if (!isAuthorized) {
        router.replace("/unauthorized?from=/radiology");
      }
    }
  }, [session, isAuthorized, mounted, router]);

  if (!mounted) {
    return <DashboardShellSkeleton roleLabel="Radiology & Diagnostic Imaging" />;
  }

  if (!session || !isAuthorized) {
    return null;
  }

  return (
    <DashboardShell
      roleLabel="Radiology & Diagnostic Imaging Portal"
      roleKey="RADIOLOGIST"
      navGroups={radiologyNavGroups}
      variant="light"
    >
      {children}
    </DashboardShell>
  );
}
