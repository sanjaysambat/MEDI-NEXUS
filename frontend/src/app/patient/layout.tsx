"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import {
  Activity,
  Building2,
  CalendarDays,
  FileText,
  FolderOpen,
  HeartPulse,
  KeyRound,
  Landmark,
  LayoutDashboard,
  Pill,
  Receipt,
  ShieldCheck,
  Siren,
  Sparkles,
  Stethoscope,
  User,
  Video,
  Bot,
} from "lucide-react";
import { useAuthStore } from "@/store/auth-store";
import { isRolesAuthorizedForRoute } from "@/constants/roles";
import { isDevDemoAllowed, isStagingQaAllowed } from "@/lib/session-cookie";
import { DashboardShell, type NavGroup } from "@/components/layout/dashboard-shell";
import { DashboardShellSkeleton } from "@/components/layout/dashboard-shell-skeleton";

const patientNavGroups: NavGroup[] = [
  {
    heading: "Personal Care",
    items: [
      { label: "Dashboard", href: "/patient/dashboard", icon: LayoutDashboard },
      { label: "My Health", href: "/patient/my-health", icon: HeartPulse },
      { label: "Appointments", href: "/patient/appointments", icon: CalendarDays },
      { label: "Telemedicine", href: "/patient/telemedicine", icon: Video },
    ],
  },
  {
    heading: "Clinical Records & Insights",
    items: [
      { label: "Medical Records", href: "/patient/medical-records", icon: FileText },
      { label: "Prescriptions", href: "/patient/prescriptions", icon: Pill },
      { label: "Documents & Imaging", href: "/patient/medical-ai", icon: FolderOpen },
      { label: "Digital Twin", href: "/patient/digital-twin", icon: Activity },
      { label: "AI Assistant", href: "/patient/assistant", icon: Bot },
    ],
  },
  {
    heading: "Providers & Coverage",
    items: [
      { label: "Find Doctor", href: "/patient/doctors", icon: Stethoscope },
      { label: "Hospitals", href: "/patient/hospitals", icon: Building2 },
      { label: "Insurance", href: "/patient/insurance", icon: ShieldCheck },
      { label: "Billing & Invoices", href: "/patient/billing", icon: Receipt },
      { label: "Government Schemes", href: "/patient/government-schemes", icon: Landmark },
    ],
  },
  {
    heading: "Safety & Account",
    items: [
      { label: "Access & Consent", href: "/patient/consents", icon: KeyRound },
      { label: "Emergency Support", href: "/patient/emergency", icon: Siren },
      { label: "Profile", href: "/patient/profile", icon: User },
    ],
  },
];

export default function PatientLayout({ children }: { children: React.ReactNode }) {
  const router = useRouter();
  const session = useAuthStore((state) => state.session);
  const [mounted, setMounted] = useState(false);

  const isAuthorized = Boolean(
    session?.user &&
      isRolesAuthorizedForRoute(session.user.roles, session.user.role, "/patient", {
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
      router.replace("/login?redirect=/patient");
    } else if (!isAuthorized) {
      router.replace("/unauthorized?from=/patient");
    }
  }, [session, isAuthorized, mounted, router]);

  if (!mounted) {
    return <DashboardShellSkeleton roleLabel="Patient Portal" />;
  }

  if (!session || !isAuthorized) return null;

  return (
    <DashboardShell
      roleLabel="Patient Portal"
      roleKey="PATIENT"
      navGroups={patientNavGroups}
    >
      {children}
    </DashboardShell>
  );
}
