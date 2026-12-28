"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import {
  BookOpen,
  Bot,
  CalendarDays,
  ClipboardCheck,
  ClipboardList,
  Clock,
  FileText,
  LayoutDashboard,
  ListOrdered,
  Siren,
  Users,
  Video,
} from "lucide-react";
import { useAuthStore } from "@/store/auth-store";
import { isRolesAuthorizedForRoute } from "@/constants/roles";
import { isDevDemoAllowed, isStagingQaAllowed } from "@/lib/session-cookie";
import { DashboardShell, type NavGroup } from "@/components/layout/dashboard-shell";
import { DashboardShellSkeleton } from "@/components/layout/dashboard-shell-skeleton";

const doctorNavGroups: NavGroup[] = [
  {
    heading: "Clinical Practice",
    items: [
      { label: "Dashboard", href: "/doctor/dashboard", icon: LayoutDashboard },
      { label: "Appointments", href: "/doctor/appointments", icon: CalendarDays },
      { label: "Schedule", href: "/doctor/schedule", icon: Clock },
      { label: "Telemedicine", href: "/doctor/telemedicine", icon: Video },
    ],
  },
  {
    heading: "Patient Care & Worklists",
    items: [
      { label: "Patient Directory", href: "/doctor/patients", icon: Users },
      { label: "Clinical Worklist", href: "/doctor/worklist", icon: ClipboardList },
      { label: "Care Plans", href: "/doctor/care-plans", icon: ClipboardCheck },
      { label: "Clinical Coding", href: "/doctor/clinical-coding", icon: BookOpen },
      { label: "OPD Queue", href: "/doctor/opd-queue", icon: ListOrdered },
      { label: "Emergency Care", href: "/emergency-clinician/dashboard", icon: Siren },
    ],
  },
  {
    heading: "Decision Support & AI",
    items: [
      { label: "Document Review", href: "/doctor/medical-ai", icon: FileText },
      { label: "AI Assistant", href: "/doctor/assistant", icon: Bot },
    ],
  },
];

export default function DoctorLayout({ children }: { children: React.ReactNode }) {
  const router = useRouter();
  const session = useAuthStore((state) => state.session);
  const [mounted, setMounted] = useState(false);

  const isAuthorized = Boolean(
    session?.user &&
      isRolesAuthorizedForRoute(session.user.roles, session.user.role, "/doctor", {
        allowFrontendOnlyRoles: Boolean(session.user.isDemo && isDevDemoAllowed()),
        allowQaUnified: Boolean(session.user.qaUnified && isStagingQaAllowed()),
      }),
  );

  useEffect(() => {
    setMounted(true);
  }, []);

  useEffect(() => {
    if (!mounted) return;
    if (!session) {
      router.replace("/login?redirect=/doctor");
    } else if (!isAuthorized) {
      router.replace("/unauthorized?from=/doctor");
    }
  }, [session, isAuthorized, mounted, router]);

  if (!mounted) {
    return <DashboardShellSkeleton roleLabel="Doctor Portal" />;
  }

  if (!session || !isAuthorized) return null;

  return (
    <DashboardShell
      roleLabel="Doctor Portal"
      roleKey="DOCTOR"
      navGroups={doctorNavGroups}
    >
      {children}
    </DashboardShell>
  );
}
