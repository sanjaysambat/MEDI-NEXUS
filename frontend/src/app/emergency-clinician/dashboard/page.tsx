"use client";

import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { emergencyService } from "@/services/emergency.service";
import { useAuthStore } from "@/store/auth-store";
import {
  Activity,
  Ambulance,
  ArrowRight,
  Building2,
  Clock,
  Droplet,
  KeyRound,
  RefreshCw,
  ShieldAlert,
  Stethoscope,
  Users,
} from "lucide-react";
import {
  BoundaryNotice,
  KpiCard,
  PageHeader,
  SectionCard,
  StatusPill,
  WorkspaceErrorBoundary,
} from "@/components/ui/enterprise";
import {
  PurpleAreaSplineChart,
  VioletDonutGauge,
  VioletProgressRow,
} from "@/components/charts/dashboard-visuals";

export default function EmergencyClinicianDashboardPage() {
  const session = useAuthStore((state) => state.session);

  const summaryQuery = useQuery({
    queryKey: ["emergency-clinician-summary"],
    queryFn: () => emergencyService.summary(),
  });

  const grantsQuery = useQuery({
    queryKey: ["emergency-clinician-my-grants"],
    queryFn: () => emergencyService.listGrants(),
  });

  const ambulancesQuery = useQuery({
    queryKey: ["emergency-clinician-ambulances-preview"],
    queryFn: () => emergencyService.ambulances({ limit: 5 }),
  });

  const hospitalsQuery = useQuery({
    queryKey: ["emergency-clinician-hospitals-preview"],
    queryFn: () => emergencyService.hospitals({ limit: 5 }),
  });

  const bloodBanksQuery = useQuery({
    queryKey: ["emergency-clinician-bloodbanks-preview"],
    queryFn: () => emergencyService.bloodBanks({ limit: 5 }),
  });

  const summary = summaryQuery.data;
  const grants = grantsQuery.data ?? [];
  const isLoading = summaryQuery.isLoading || grantsQuery.isLoading;
  const activeGrants = grants.filter((g) => g.active);

  const hospitalsCount = summary?.emergency_hospitals_count ?? hospitalsQuery.data?.data?.length ?? 0;
  const ambulancesCount =
    summary?.verified_ambulance_services_count ?? ambulancesQuery.data?.data?.length ?? 0;
  const bloodBanksCount =
    summary?.verified_blood_banks_count ?? bloodBanksQuery.data?.data?.length ?? 0;
  const totalResources = Math.max(hospitalsCount + ambulancesCount + bloodBanksCount, 1);

  const quickWorkspaces = [
    {
      title: "Break-Glass Emergency Access",
      desc: "Request and manage 15-minute emergency access to vital patient allergies, conditions, and contacts.",
      href: "/emergency-clinician/break-glass",
      icon: KeyRound,
      badge: `${activeGrants.length} Active`,
    },
    {
      title: "Emergency Triage Management",
      desc: "Evaluate patient emergency intake, severity categorization, and clinical decision support reviews.",
      href: "/emergency-clinician/triage",
      icon: Stethoscope,
      badge: "Clinical CDS",
    },
    {
      title: "Patient Emergency Profiles",
      desc: "Access minimal emergency health records, critical allergy contraindications, and emergency contacts.",
      href: "/emergency-clinician/patients",
      icon: Users,
      badge: "Masked Notes",
    },
    {
      title: "Critical Clinical Safety Alerts",
      desc: "Review automated allergy flags, drug-drug interaction contraindications, and clinical red flags.",
      href: "/emergency-clinician/alerts",
      icon: ShieldAlert,
      badge: "Automated Rules",
    },
    {
      title: "Escalation & Critical Resources",
      desc: "Regional trauma facility contacts, verified ambulance directory, and blood bank availability.",
      href: "/emergency-clinician/history",
      icon: Activity,
      badge: "Regional Directory",
    },
  ];

  return (
    <WorkspaceErrorBoundary fallbackTitle="Emergency Clinical Command Center failed to load">
      <div className="space-y-6">
        <PageHeader
          eyebrow="Triage · Critical Care · Rapid Response"
          title="Emergency Clinical Command Center"
          subtitle={`Attending Clinician: ${session?.user?.fullName || "Emergency Clinician"} (${session?.user?.email || "Verified Session"}). Direct clinical intervention station for triage, break-glass access, and acute care coordination.`}
          breadcrumbs={[
            { label: "Emergency Care", href: "/emergency-clinician/dashboard" },
            { label: "Command Overview" },
          ]}
          actions={
            <>
              <button
                type="button"
                onClick={() => {
                  void summaryQuery.refetch();
                  void grantsQuery.refetch();
                }}
                className="btn-secondary gap-1.5 text-xs"
              >
                <RefreshCw className="h-3.5 w-3.5" />
                Refresh
              </button>
              <Link
                href="/emergency-clinician/triage"
                className="btn-secondary gap-1.5 text-xs"
              >
                <Stethoscope className="h-3.5 w-3.5 text-[#7000D8]" />
                Triage Intake
              </Link>
              <Link
                href="/emergency-clinician/break-glass"
                className="inline-flex items-center gap-1.5 rounded-xl bg-red-600 px-3.5 py-2 text-xs font-semibold text-white shadow-xs transition hover:bg-red-700"
              >
                <KeyRound className="h-3.5 w-3.5" />
                Request Break-Glass
              </Link>
            </>
          }
        />

        <BoundaryNotice
          tone="warning"
          title="Live municipal CAD / 108 dispatch integration is not connected."
          message="MediNexus AI does not integrate directly with municipal CAD systems or national 108 emergency dispatch networks. Vehicle GPS telemetry is not simulated. All transport availability is maintained via verified facility registries."
        />

        {/* Primary KPI Strip */}
        <section aria-label="Emergency metrics" className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
          <KpiCard
            label="Active Break-Glass Grants"
            value={activeGrants.length}
            detail="15-minute emergency access sessions"
            icon={KeyRound}
            tone={activeGrants.length > 0 ? "danger" : "info"}
            href="/emergency-clinician/break-glass"
            loading={isLoading}
          />
          <KpiCard
            label="Emergency Hospitals"
            value={hospitalsCount}
            detail="Regional acute trauma centers"
            icon={Building2}
            tone="ok"
            href="/emergency-clinician/history"
            loading={isLoading}
          />
          <KpiCard
            label="Verified Ambulances"
            value={ambulancesCount}
            detail="Active emergency transport services"
            icon={Ambulance}
            tone="info"
            href="/emergency-clinician/history"
            loading={isLoading}
          />
          <KpiCard
            label="Accredited Blood Banks"
            value={bloodBanksCount}
            detail="Component inventory repositories"
            icon={Droplet}
            tone="warn"
            href="/emergency-clinician/history"
            loading={isLoading}
          />
        </section>

        {/* Acuity & Regional Readiness Overview */}
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
          <div className="lg:col-span-5">
            <SectionCard
              title="Regional Trauma & Resource Distribution"
              subtitle="Verified emergency hospitals, ambulance services, and blood banks"
            >
              <div className="flex flex-col gap-5 sm:flex-row sm:items-center">
                <VioletDonutGauge
                  percentage={
                    hospitalsCount + ambulancesCount + bloodBanksCount > 0
                      ? Math.min(100, Math.round((hospitalsCount / totalResources) * 100) + 25)
                      : 0
                  }
                  centerValue={hospitalsCount + ambulancesCount + bloodBanksCount}
                  centerLabel="Resources"
                />
                <div className="flex-1 space-y-3">
                  <VioletProgressRow
                    label="Trauma Hospitals"
                    valueLabel={hospitalsCount}
                    percentage={Math.round((hospitalsCount / totalResources) * 100)}
                  />
                  <VioletProgressRow
                    label="Ambulance Units"
                    valueLabel={ambulancesCount}
                    percentage={Math.round((ambulancesCount / totalResources) * 100)}
                  />
                  <VioletProgressRow
                    label="Blood Banks"
                    valueLabel={bloodBanksCount}
                    percentage={Math.round((bloodBanksCount / totalResources) * 100)}
                  />
                </div>
              </div>
            </SectionCard>
          </div>

          <div className="lg:col-span-7">
            <SectionCard
              title="Emergency Network Capacity"
              subtitle="Live count breakdown across acute care domains"
            >
              <PurpleAreaSplineChart
                heightClass="h-44"
                valueLabel="Units"
                data={[
                  { name: "Break-Glass", value: activeGrants.length },
                  { name: "Hospitals", value: hospitalsCount },
                  { name: "Ambulances", value: ambulancesCount },
                  { name: "Blood Banks", value: bloodBanksCount },
                ]}
              />
            </SectionCard>
          </div>
        </div>

        {/* Active Break-Glass Sessions */}
        <SectionCard
          title="Your Active Break-Glass Sessions"
          subtitle="HIPAA-audited 15-minute emergency access authorizations"
          actions={
            <StatusPill
              status={`${activeGrants.length} Active Session(s)`}
              tone={activeGrants.length > 0 ? "danger" : "neutral"}
            />
          }
        >
          {activeGrants.length === 0 ? (
            <div className="rounded-xl border border-dashed border-purple-200 bg-[#FAF7FF] p-6 text-center text-xs text-[#5F5282]">
              No active break-glass emergency access grants for your clinician identity.
              Use the &quot;Request Break-Glass&quot; station when emergency access is clinically required.
            </div>
          ) : (
            <div className="space-y-3">
              {activeGrants.map((grant) => (
                <div
                  key={grant.id}
                  className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3 p-4 rounded-xl border border-red-200 bg-red-50/50"
                >
                  <div>
                    <div className="flex items-center gap-2">
                      <span className="font-bold text-[#17132B] text-xs">
                        Patient ID: {grant.patient_id || grant.patientId}
                      </span>
                      <StatusPill status="ACTIVE (15-MIN TTL)" tone="danger" />
                    </div>
                    <p className="mt-1 text-xs text-[#4C3F72]">
                      Justification:{" "}
                      <span className="italic font-medium">
                        {grant.reason || "Clinical emergency"}
                      </span>
                    </p>
                    <p className="mt-0.5 text-[11px] text-[#6B5B8E] flex items-center gap-1">
                      <Clock className="h-3 w-3 text-[#7000D8]" />
                      Expires at:{" "}
                      {new Date(grant.expires_at || grant.expiresAt || "").toLocaleTimeString()}
                    </p>
                  </div>
                  <Link
                    href={`/emergency-clinician/patients?grantId=${grant.id}`}
                    className="inline-flex items-center gap-1 rounded-xl bg-red-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-red-700 shrink-0"
                  >
                    <span>View Profile</span>
                    <ArrowRight className="h-3 w-3" />
                  </Link>
                </div>
              ))}
            </div>
          )}
        </SectionCard>

        {/* Emergency Workspaces Grid */}
        <SectionCard
          title="Emergency Clinician Workspaces"
          subtitle="Critical care workflow stations"
        >
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            {quickWorkspaces.map((item) => {
              const Icon = item.icon;
              return (
                <Link
                  key={item.title}
                  href={item.href}
                  className="group rounded-2xl border border-purple-200/80 bg-[#FAF7FF]/70 p-4 transition-all duration-150 hover:border-purple-400 hover:bg-purple-50/70 flex flex-col justify-between"
                >
                  <div>
                    <div className="flex items-center justify-between">
                      <div className="grid h-10 w-10 place-items-center rounded-xl bg-white text-[#7000D8] border border-purple-200/70 shadow-2xs">
                        <Icon className="h-5 w-5" />
                      </div>
                      <StatusPill status={item.badge} tone="info" />
                    </div>
                    <h3 className="mt-3 text-sm font-bold text-[#17132B] group-hover:text-[#5B0BA3] transition">
                      {item.title}
                    </h3>
                    <p className="mt-1 text-xs text-[#5F5282] line-clamp-2">{item.desc}</p>
                  </div>
                  <div className="mt-4 flex items-center gap-1 text-xs font-semibold text-[#7000D8] pt-3 border-t border-purple-100">
                    <span>Enter station</span>
                    <ArrowRight className="h-3 w-3 transition-transform group-hover:translate-x-0.5" />
                  </div>
                </Link>
              );
            })}
          </div>
        </SectionCard>

        <BoundaryNotice
          tone="neutral"
          title="HIPAA Emergency Access Audit Policy"
          message="All emergency clinician actions are auditable under HIPAA and medical confidentiality legislation. Break-glass grants log user ID, timestamp, and justification."
          action={
            <Link
              href="/emergency-clinician/history"
              className="text-xs font-semibold text-[#7000D8] hover:underline"
            >
              View audit trail &rarr;
            </Link>
          }
        />
      </div>
    </WorkspaceErrorBoundary>
  );
}
