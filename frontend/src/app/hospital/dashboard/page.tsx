"use client";

import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import {
  AlertTriangle,
  Ambulance,
  ArrowRight,
  BarChart3,
  BedDouble,
  Briefcase,
  Building2,
  Calendar,
  Droplet,
  ExternalLink,
  FlaskConical,
  FolderTree,
  MapPin,
  Phone,
  Pill,
  RefreshCw,
  ShieldCheck,
  Users,
} from "lucide-react";
import {
  AiInsightCard,
  VioletDonutGauge,
  VioletProgressRow,
} from "@/components/charts/dashboard-visuals";
import { Button } from "@/components/ui/button";
import {
  BoundaryNotice,
  EnterpriseDataTable,
  KpiCard,
  PageHeader,
  SectionCard,
  StatusPill,
  WorkspaceErrorBoundary,
  type TableColumn,
} from "@/components/ui/enterprise";
import { emergencyService } from "@/services/emergency.service";
import { hospitalService } from "@/services/hospital.service";
import { inpatientService } from "@/services/inpatient.service";
import { laboratoryService } from "@/services/laboratory.service";
import { pharmacyService } from "@/services/pharmacy.service";
import { useAuthStore } from "@/store/auth-store";
import type { HospitalDepartment } from "@/types";

function HospitalDashboardContent() {
  const session = useAuthStore((state) => state.session);

  const {
    data: stats,
    isLoading: statsLoading,
    refetch: refetchStats,
  } = useQuery({
    queryKey: ["my-hospital-stats"],
    queryFn: () => hospitalService.getMyStats(),
  });

  const {
    data: hospital,
    isLoading: hospitalLoading,
    refetch: refetchHospital,
  } = useQuery({
    queryKey: ["my-hospital-profile"],
    queryFn: () => hospitalService.getMyHospital(),
  });

  const { data: departments = [], isLoading: departmentsLoading } = useQuery({
    queryKey: ["my-hospital-departments"],
    queryFn: () => hospitalService.getMyDepartments().catch(() => []),
  });

  const { data: occupancy, isLoading: occupancyLoading } = useQuery({
    queryKey: ["my-hospital-occupancy", hospital?.id],
    queryFn: () => inpatientService.getOccupancy(hospital!.id).catch(() => null),
    enabled: Boolean(hospital?.id),
  });

  const { data: activeAdmissions = [] } = useQuery({
    queryKey: ["my-hospital-admissions", hospital?.id],
    queryFn: () =>
      inpatientService
        .listAdmissions({ hospitalId: hospital!.id, status: "ADMITTED", limit: 100 })
        .catch(() => []),
    enabled: Boolean(hospital?.id),
  });

  const { data: emergencySummary, isLoading: emergencyLoading } = useQuery({
    queryKey: ["emergency-summary"],
    queryFn: () => emergencyService.summary(),
  });

  const { data: labOrdersData } = useQuery({
    queryKey: ["hospital-lab-orders-summary"],
    queryFn: () => laboratoryService.listOrders({ limit: 5 }).catch(() => []),
  });

  const { data: prescriptionsData } = useQuery({
    queryKey: ["hospital-prescriptions-summary"],
    queryFn: () => pharmacyService.listPrescriptions({ pageSize: 5 }).catch(() => []),
  });

  const isLoading = statsLoading || hospitalLoading || emergencyLoading;

  const departmentColumns: TableColumn<HospitalDepartment>[] = [
    {
      key: "name",
      header: "Clinical Unit",
      sortValue: (d) => d.name,
      render: (dept) => (
        <div>
          <p className="font-semibold text-slate-900">{dept.name}</p>
          {dept.description && (
            <p className="text-xs text-slate-500 truncate max-w-sm">{dept.description}</p>
          )}
        </div>
      ),
    },
    {
      key: "status",
      header: "Operational Status",
      render: (dept) => (
        <StatusPill
          tone={dept.isActive !== false ? "ok" : "neutral"}
          status={dept.isActive !== false ? "Active Unit" : "Inactive"}
        />
      ),
    },
  ];

  const quickNavModules = [
    {
      title: "Inpatient Care & Beds",
      desc: "Wards, beds, occupancy tracking, inpatient admissions, transfers, and discharges",
      href: "/hospital/inpatient",
      icon: BedDouble,
      badge:
        occupancy && occupancy.totalBeds > 0
          ? `${occupancy.availableBeds}/${occupancy.totalBeds} Available`
          : `${occupancy?.totalWards ?? 0} Wards`,
    },
    {
      title: "Clinical Departments",
      desc: "Manage hospital medical units, assigned heads, and operational status",
      href: "/hospital/departments",
      icon: FolderTree,
      badge: `${stats?.departmentCount ?? 0} Units`,
    },
    {
      title: "Doctor & Staff Directory",
      desc: "Credentialed medical practitioners, consultation modes, and availability",
      href: "/hospital/doctors",
      icon: Users,
      badge: `${stats?.doctorCount ?? 0} Clinicians`,
    },
    {
      title: "Emergency Operations",
      desc: "24/7 trauma services, audited break-glass access, and emergency triage",
      href: "/hospital/emergency",
      icon: AlertTriangle,
      badge: hospital?.emergency ? "24/7 Active" : "Standby",
    },
    {
      title: "Ambulance Fleet",
      desc: "Emergency transport directory and dispatch integration status",
      href: "/hospital/ambulances",
      icon: Ambulance,
      badge: hospital?.ambulanceAvailable ? "Available" : "Unconfigured",
    },
    {
      title: "Blood Bank & Component Inventory",
      desc: "Accredited blood banks, unit availability, and critical product stocks",
      href: "/hospital/blood-bank",
      icon: Droplet,
      badge: "Regional Registry",
    },
    {
      title: "Clinical Services Formulary",
      desc: "Diagnostic tests, surgeries, therapies, and clinical specialty offerings",
      href: "/hospital/services",
      icon: Briefcase,
      badge: `${stats?.serviceCount ?? 0} Services`,
    },
    {
      title: "Hospital Operational Analytics",
      desc: "Comprehensive activity reports, emergency volume, and utilization trends",
      href: "/hospital/analytics",
      icon: BarChart3,
      badge: "Real API Metrics",
    },
  ];

  return (
    <div className="mx-auto max-w-7xl space-y-6 pb-16">
      <PageHeader
        eyebrow="Hospital Operations Command"
        title={hospital?.name || "Healthcare Facility Operations Center"}
        subtitle={`Administrator: ${session?.user?.fullName || "Hospital Admin"} · Verification: ${hospital?.verification || "PENDING"}${hospital?.city ? ` · ${hospital.city}${hospital.state ? `, ${hospital.state}` : ""}` : ""}`}
        breadcrumbs={[
          { label: "Workspace", href: "/hospital" },
          { label: "Hospital Operations" },
        ]}
        actions={
          <div className="flex flex-wrap items-center gap-2">
            {hospital?.verification && (
              <StatusPill
                tone={hospital.verification === "VERIFIED" ? "ok" : "warn"}
                status={`${hospital.verification} FACILITY`}
              />
            )}
            <Link
              href="/hospital/profile"
              className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3.5 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-50"
            >
              <Building2 className="h-3.5 w-3.5 text-slate-500" />
              Facility Profile
            </Link>
            <Link
              href="/hospital/emergency"
              className="inline-flex items-center gap-1.5 rounded-lg bg-red-600 px-3.5 py-2 text-xs font-semibold text-white hover:bg-red-700"
            >
              <AlertTriangle className="h-3.5 w-3.5" />
              Emergency Operations
            </Link>
            <Button
              variant="secondary"
              size="sm"
              onClick={() => {
                void refetchStats();
                void refetchHospital();
              }}
            >
              <RefreshCw className="mr-1.5 h-3.5 w-3.5" /> Refresh
            </Button>
          </div>
        }
      />

      {/* Facility Metadata Pill Bar */}
      {(hospital?.city || hospital?.phone || hospital?.type) && (
        <div className="flex flex-wrap items-center gap-4 rounded-2xl border border-[#EDE2FF] bg-white/85 px-4 py-2.5 text-xs text-[#544A75] shadow-[0_6px_18px_rgba(75,0,130,0.06)] backdrop-blur-md">
          {hospital?.type && <StatusPill tone="neutral" status={hospital.type} />}
          {hospital?.city && (
            <span className="inline-flex items-center gap-1.5">
              <MapPin className="h-3.5 w-3.5 text-slate-400" />
              {hospital.city}{hospital.state ? `, ${hospital.state}` : ""}
            </span>
          )}
          {hospital?.phone && (
            <span className="inline-flex items-center gap-1.5">
              <Phone className="h-3.5 w-3.5 text-slate-400" />
              {hospital.phone}
            </span>
          )}
        </div>
      )}

      {/* Primary KPI Metrics */}
      <section aria-label="Hospital operational metrics" className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <KpiCard
          label="Clinical Departments"
          value={stats?.departmentCount ?? 0}
          detail="Configured medical units"
          icon={FolderTree}
          tone="info"
          loading={isLoading}
          href="/hospital/departments"
        />
        <KpiCard
          label="Affiliated Clinicians"
          value={stats?.doctorCount ?? 0}
          detail="Credentialed physicians"
          icon={Users}
          tone="ok"
          loading={isLoading}
          href="/hospital/doctors"
        />
        <KpiCard
          label="Inpatient Bed Capacity"
          value={
            occupancy
              ? `${occupancy.availableBeds}/${occupancy.totalBeds}`
              : "0/0"
          }
          detail={
            occupancy && occupancy.totalBeds > 0
              ? `${occupancy.overallOccupancyPercentage.toFixed(1)}% · ${activeAdmissions.length} active`
              : "Configure in Inpatient"
          }
          icon={BedDouble}
          tone={
            occupancy && occupancy.totalBeds > 0 && occupancy.availableBeds === 0
              ? "danger"
              : "info"
          }
          loading={occupancyLoading}
          href="/hospital/inpatient"
        />
        <KpiCard
          label="Facility Appointments"
          value={stats?.appointmentCount ?? 0}
          detail={`${stats?.serviceCount ?? 0} clinical services`}
          icon={Calendar}
          tone="ok"
          loading={isLoading}
          href="/hospital/appointments"
        />
      </section>

      {/* Core Operational Triad */}
      <section className="grid gap-6 lg:grid-cols-3">
        <SectionCard
          title="Inpatient Bed & Ward Occupancy"
          subtitle="Live PostgreSQL ward census & bed allocation from GET /api/v1/inpatient/occupancy."
          actions={
            <div className="flex items-center gap-2">
              <StatusPill
                tone={occupancy && occupancy.totalBeds > 0 ? "ok" : "neutral"}
                status={occupancy && occupancy.totalBeds > 0 ? "LIVE TELEMETRY" : "UNCONFIGURED"}
              />
              <Link
                href="/hospital/inpatient"
                className="inline-flex items-center gap-1 text-xs font-semibold text-[#7000D8] hover:text-[#4B0082]"
              >
                Manage Beds <ArrowRight className="h-3 w-3" />
              </Link>
            </div>
          }
        >
          <div className="flex flex-col gap-4 sm:flex-row sm:items-center">
            <VioletDonutGauge
              percentage={occupancy?.overallOccupancyPercentage ?? 0}
              centerValue={`${Math.round(occupancy?.overallOccupancyPercentage ?? 0)}%`}
              centerLabel="Occupancy"
              size={104}
            />
            <div className="flex-1 space-y-2.5">
              <VioletProgressRow
                label="Total Ward Beds Occupied"
                valueLabel={`${occupancy?.occupiedBeds ?? 0} / ${occupancy?.totalBeds ?? 0}`}
                percentage={
                  occupancy && occupancy.totalBeds > 0
                    ? (occupancy.occupiedBeds / occupancy.totalBeds) * 100
                    : 0
                }
              />
              <VioletProgressRow
                label="ICU Beds Occupied"
                valueLabel={`${(occupancy?.icuTotalBeds ?? 0) - (occupancy?.icuAvailableBeds ?? 0)} / ${occupancy?.icuTotalBeds ?? 0}`}
                percentage={
                  occupancy && occupancy.icuTotalBeds > 0
                    ? ((occupancy.icuTotalBeds - occupancy.icuAvailableBeds) / occupancy.icuTotalBeds) * 100
                    : 0
                }
              />
            </div>
          </div>
          <div className="mt-4 space-y-2 text-xs">
            <div className="flex justify-between py-1.5 border-b border-[#EDE2FF]/70">
              <span className="text-[#6B5F8D]">Active Wards:</span>
              <span className="font-semibold text-[#17132B] tabular-nums">
                {occupancy?.activeWards ?? 0} / {occupancy?.totalWards ?? 0}
              </span>
            </div>
            <div className="flex justify-between py-1.5 border-b border-[#EDE2FF]/70">
              <span className="text-[#6B5F8D]">ICU Available / Total:</span>
              <span className="font-semibold text-[#17132B] tabular-nums">
                {occupancy?.icuAvailableBeds ?? 0} / {occupancy?.icuTotalBeds ?? 0}
              </span>
            </div>
            <div className="flex justify-between py-1.5">
              <span className="text-[#6B5F8D]">Active Inpatients:</span>
              <span className="font-semibold text-[#17132B] tabular-nums">
                {activeAdmissions.length}
              </span>
            </div>
          </div>
        </SectionCard>

        <SectionCard
          title="Emergency Readiness"
          subtitle="Regional emergency capacity and active audited break-glass access grants."
          actions={
            <div className="flex items-center gap-2">
              <StatusPill
                tone={hospital?.emergency ? "danger" : "neutral"}
                status={hospital?.emergency ? "TRAUMA READY" : "BASIC"}
              />
              <Link
                href="/hospital/emergency"
                className="inline-flex items-center gap-1 text-xs font-semibold text-red-600 hover:text-red-800"
              >
                Center <ArrowRight className="h-3 w-3" />
              </Link>
            </div>
          }
        >
          <div className="space-y-2.5 text-xs">
            <div className="flex justify-between py-1.5 border-b border-slate-100">
              <span className="text-slate-500">Regional Emergency Hospitals:</span>
              <span className="font-semibold text-slate-900 tabular-nums">
                {emergencySummary?.emergency_hospitals_count ?? 0}
              </span>
            </div>
            <div className="flex justify-between py-1.5 border-b border-slate-100">
              <span className="text-slate-500">Verified Ambulances:</span>
              <span className="font-semibold text-slate-900 tabular-nums">
                {emergencySummary?.verified_ambulance_services_count ?? 0}
              </span>
            </div>
            <div className="flex justify-between py-1.5 border-b border-slate-100">
              <span className="text-slate-500">Active Break-Glass Grants:</span>
              <span className="font-semibold text-slate-900 tabular-nums">
                {emergencySummary?.active_emergency_grants_count ?? 0}
              </span>
            </div>
            <div className="flex justify-between py-1.5">
              <span className="text-slate-500">Accredited Blood Banks:</span>
              <span className="font-semibold text-slate-900 tabular-nums">
                {emergencySummary?.verified_blood_banks_count ?? 0}
              </span>
            </div>
          </div>
        </SectionCard>

        <SectionCard
          title="Diagnostics & Pharmacy Bridge"
          subtitle="Cross-portal diagnostic orders & active prescriptions in clinical registry."
          actions={<StatusPill tone="info" status="API V2 LIVE" />}
        >
          <div className="space-y-3 text-xs">
            <div className="rounded-xl border border-[#EDE2FF] bg-[#F7F1FF]/80 p-3">
              <div className="flex items-center justify-between font-semibold text-[#17132B]">
                <span className="inline-flex items-center gap-1.5">
                  <FlaskConical className="h-3.5 w-3.5 text-[#7000D8]" />
                  Diagnostic Laboratory Orders
                </span>
                <Link href="/laboratory" className="text-[#7000D8] hover:underline inline-flex items-center gap-0.5">
                  <span>Portal</span>
                  <ExternalLink className="h-3 w-3" />
                </Link>
              </div>
              <p className="mt-1 text-[11px] text-[#6B5F8D]">
                {labOrdersData?.length ?? 0} recent clinical lab order(s) logged in system queue.
              </p>
            </div>

            <div className="rounded-xl border border-[#EDE2FF] bg-[#F7F1FF]/80 p-3">
              <div className="flex items-center justify-between font-semibold text-[#17132B]">
                <span className="inline-flex items-center gap-1.5">
                  <Pill className="h-3.5 w-3.5 text-[#9400FF]" />
                  Pharmacy Dispensary
                </span>
                <Link href="/pharmacy" className="text-[#7000D8] hover:underline inline-flex items-center gap-0.5">
                  <span>Portal</span>
                  <ExternalLink className="h-3 w-3" />
                </Link>
              </div>
              <p className="mt-1 text-[11px] text-[#6B5F8D]">
                {prescriptionsData?.length ?? 0} recent prescription(s) active in dispensing registry.
              </p>
            </div>

            <AiInsightCard
              title="Capacity & Throughput Summary"
              description={
                occupancy && occupancy.totalBeds > 0
                  ? `${occupancy.availableBeds} beds available across ${occupancy.activeWards} active wards (${occupancy.overallOccupancyPercentage.toFixed(1)}% utilized).`
                  : "Configure ward beds inside Inpatient Management to monitor live occupancy trends."
              }
              href="/hospital/inpatient"
              ctaLabel="Bed Command"
            />
          </div>
        </SectionCard>
      </section>

      {/* Clinical Departments Overview + Honest External Integration Disclosure */}
      <section className="grid gap-6 lg:grid-cols-12">
        <div className="lg:col-span-7">
          <EnterpriseDataTable
            title="Clinical Departments Roster"
            subtitle="Medical units configured under your hospital facility."
            rows={departments}
            columns={departmentColumns}
            rowKey={(d) => d.id}
            loading={departmentsLoading}
            searchFilter={(d, q) =>
              d.name.toLowerCase().includes(q) ||
              (d.description || "").toLowerCase().includes(q)
            }
            searchPlaceholder="Filter departments..."
            emptyTitle="No departments configured"
            emptyBody="Create clinical specialty units inside Facility Departments."
            headerActions={
              <Link
                href="/hospital/departments"
                className="inline-flex items-center gap-1 text-xs font-semibold text-[#7000D8] hover:underline"
              >
                Manage Departments <ArrowRight className="h-3 w-3" />
              </Link>
            }
            pageSize={5}
          />
        </div>

        <div className="lg:col-span-5 space-y-4">
          <BoundaryNotice
            tone="warning"
            title="Ambulance CAD & GPS Telemetry Integration Deferred"
            message="Integration Deferred: The Ambulance Fleet directory displays registered emergency transport providers, but live ambulance GPS coordinates, CAD dispatch telemetry, and automated ETA feeds are not connected in this release."
            action={
              <Link
                href="/hospital/ambulances"
                className="inline-flex items-center gap-1 text-xs font-semibold text-amber-950 underline"
              >
                Inspect Ambulance Directory
              </Link>
            }
          />
          <BoundaryNotice
            tone="info"
            title="RBAC & Anti-IDOR Facility Containment"
            message="All facility metrics, departments, clinicians, and inpatient ward/bed operations execute strictly against your authenticated hospital scope via API v2."
            action={
              <Link
                href="/hospital/profile"
                className="inline-flex items-center gap-1 text-xs font-semibold text-[#4B0082] underline"
              >
                Facility Accreditation Details
              </Link>
            }
          />
        </div>
      </section>

      {/* Operational Modules Directory */}
      <SectionCard
        title="Hospital Operations Directory"
        subtitle="Direct operational workspaces for hospital administration"
      >
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4">
          {quickNavModules.map((item) => {
            const Icon = item.icon;
            return (
              <Link
                key={item.title}
                href={item.href}
                className="group rounded-2xl border border-[#EDE2FF] bg-white/85 p-4 transition-all duration-150 hover:border-[#C8A2FF] hover:bg-[#FAF6FF] hover:shadow-[0_10px_24px_rgba(112,0,216,0.1)] flex flex-col justify-between"
              >
                <div>
                  <div className="flex items-center justify-between gap-2">
                    <div className="grid h-9 w-9 place-items-center rounded-xl bg-[#F3EAFF] text-[#7000D8] group-hover:bg-gradient-to-br group-hover:from-[#7000D8] group-hover:to-[#9400FF] group-hover:text-white transition-colors">
                      <Icon className="h-4 w-4" />
                    </div>
                    <span className="rounded-full bg-[#EDE2FF] px-2.5 py-0.5 text-[11px] font-semibold text-[#4B0082]">
                      {item.badge}
                    </span>
                  </div>
                  <h3 className="mt-3 text-sm font-bold text-[#17132B] group-hover:text-[#4B0082]">
                    {item.title}
                  </h3>
                  <p className="mt-1 text-xs text-[#6B5F8D] line-clamp-2">{item.desc}</p>
                </div>
                <div className="mt-3 flex items-center gap-1 text-xs font-semibold text-[#7000D8] group-hover:text-[#4B0082] pt-2.5 border-t border-[#EDE2FF]/70">
                  <span>Open workspace</span>
                  <ArrowRight className="h-3 w-3 transition-transform group-hover:translate-x-0.5" />
                </div>
              </Link>
            );
          })}
        </div>
      </SectionCard>

      <footer className="flex flex-col sm:flex-row items-center justify-between gap-3 rounded-2xl border border-[#EDE2FF] bg-white/85 p-4 text-xs text-[#6B5F8D]">
        <div className="flex items-center gap-2">
          <ShieldCheck className="h-4 w-4 text-emerald-600 shrink-0" />
          <span>
            MediNexus AI Hospital Operations Center strictly enforces HIPAA/GDPR clinical role boundaries and anti-IDOR containment.
          </span>
        </div>
        <Link href="/hospital/profile" className="font-semibold text-[#7000D8] hover:underline shrink-0">
          Facility accreditation details
        </Link>
      </footer>
    </div>
  );
}

export default function HospitalDashboardPage() {
  return (
    <WorkspaceErrorBoundary fallbackTitle="Hospital Operations encountered an unexpected error">
      <HospitalDashboardContent />
    </WorkspaceErrorBoundary>
  );
}
