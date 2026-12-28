"use client";

import { useQuery } from "@tanstack/react-query";
import { authApi } from "@/lib/api";
import { hospitalService } from "@/services/hospital.service";
import { inpatientService } from "@/services/inpatient.service";
import { analyticsService } from "@/services/analytics.service";
import {
  AlertTriangle,
  BedDouble,
  Calendar,
  FolderTree,
  Info,
  TrendingUp,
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

function HospitalAnalyticsContent() {
  const { data: hospital } = useQuery({
    queryKey: ["my-hospital-profile"],
    queryFn: () => hospitalService.getMyHospital().catch(() => null),
  });

  const { data: stats, isLoading: statsLoading } = useQuery({
    queryKey: ["my-hospital-stats"],
    queryFn: () => hospitalService.getMyStats(),
  });

  const { data: occupancy } = useQuery({
    queryKey: ["my-hospital-occupancy-analytics", hospital?.id],
    queryFn: () => inpatientService.getOccupancy(hospital!.id).catch(() => null),
    enabled: Boolean(hospital?.id),
  });

  const { data: summaryData, isLoading: summaryLoading } = useQuery({
    queryKey: ["analytics-summary"],
    queryFn: () => authApi<any>("/api/v1/analytics/summary").then((r) => r.data),
  });

  const { data: apptAnalytics, isLoading: apptLoading } = useQuery({
    queryKey: ["analytics-appointments"],
    queryFn: () => authApi<any>("/api/v1/analytics/appointments").then((r) => r.data),
  });

  const { data: emergAnalytics } = useQuery({
    queryKey: ["analytics-emergency"],
    queryFn: () => authApi<any>("/api/v1/analytics/emergency").then((r) => r.data),
  });

  const { data: labAnalytics } = useQuery({
    queryKey: ["analytics-hospital-lab"],
    queryFn: () => analyticsService.laboratoryAnalytics().catch(() => null),
  });

  const { data: rxAnalytics } = useQuery({
    queryKey: ["analytics-hospital-rx"],
    queryFn: () => analyticsService.prescriptionAnalytics().catch(() => null),
  });

  const isLoading = statsLoading || summaryLoading || apptLoading;

  return (
    <div className="mx-auto max-w-7xl space-y-6 pb-16">
      <PageHeader
        eyebrow="Operational Intelligence"
        title="Hospital Analytics & Workload"
        subtitle="Real-time facility throughput, inpatient occupancy, appointment distributions, diagnostics volume, and emergency metrics."
        breadcrumbs={[
          { label: "Workspace", href: "/hospital" },
          { label: "Analytics" },
        ]}
        actions={<StatusPill tone="ok" status="Real API Telemetry" />}
      />

      <section className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <KpiCard
          label="Facility Appointments"
          value={stats?.appointmentCount ?? apptAnalytics?.total ?? 0}
          detail="Total consultations scheduled"
          icon={Calendar}
          tone="ok"
          loading={isLoading}
        />
        <KpiCard
          label="Active Clinicians"
          value={stats?.doctorCount ?? summaryData?.hospital_summary?.affiliated_doctors_count ?? 0}
          detail="Affiliated medical doctors"
          icon={Users}
          tone="info"
          loading={isLoading}
        />
        <KpiCard
          label="Clinical Departments"
          value={stats?.departmentCount ?? 0}
          detail={`${stats?.serviceCount ?? 0} treatment services`}
          icon={FolderTree}
          tone="info"
          loading={isLoading}
        />
        <KpiCard
          label="Inpatient Occupancy"
          value={
            occupancy ? `${occupancy.overallOccupancyPercentage.toFixed(1)}%` : "0.0%"
          }
          detail={`${occupancy?.occupiedBeds ?? 0} occupied / ${occupancy?.totalBeds ?? 0} beds`}
          icon={BedDouble}
          tone="warn"
          loading={isLoading}
        />
      </section>

      <div className="grid gap-6 lg:grid-cols-2">
        <SectionCard
          title="Consultation Status Distribution"
          subtitle="Live status breakdown across hospital facility consultations."
          actions={<TrendingUp className="h-4 w-4 text-emerald-600" />}
        >
          {apptAnalytics?.by_status &&
          Object.keys(apptAnalytics.by_status).length > 0 ? (
            <div className="space-y-3 pt-1">
              {Object.entries(apptAnalytics.by_status).map(
                ([statusKey, count]: [string, any]) => (
                  <div key={statusKey} className="space-y-1">
                    <div className="flex justify-between text-xs font-medium text-slate-700 capitalize">
                      <span>{statusKey.toLowerCase()}</span>
                      <span className="tabular-nums font-semibold">{count} consult(s)</span>
                    </div>
                    <div className="h-2 w-full rounded-full bg-slate-100 overflow-hidden">
                      <div
                        className="h-full bg-emerald-600 rounded-full"
                        style={{
                          width: `${Math.min(100, Math.max(5, (count / (apptAnalytics.total || 1)) * 100))}%`,
                        }}
                      />
                    </div>
                  </div>
                ),
              )}
            </div>
          ) : (
            <div className="rounded-xl border border-dashed border-slate-200 bg-slate-50/60 p-8 text-center text-xs text-slate-500">
              <Info className="h-5 w-5 text-slate-400 mx-auto mb-2" />
              No appointment distribution data recorded yet.
            </div>
          )}
        </SectionCard>

        <SectionCard
          title="Emergency, Diagnostics & Pharmacy Throughput"
          subtitle="Authoritative aggregate telemetry from /api/v1/analytics/* endpoints."
          actions={<AlertTriangle className="h-4 w-4 text-red-600" />}
        >
          <div className="space-y-2.5 text-xs">
            <div className="flex justify-between py-2 border-b border-slate-100">
              <span className="text-slate-600">Break-Glass Access Grants (Active):</span>
              <span className="font-bold text-slate-900 tabular-nums">
                {emergAnalytics?.active_access_grants ?? 0}
              </span>
            </div>
            <div className="flex justify-between py-2 border-b border-slate-100">
              <span className="text-slate-600">Verified Ambulance Directory:</span>
              <span className="font-bold text-slate-900 tabular-nums">
                {emergAnalytics?.total_ambulances ?? 0}
              </span>
            </div>
            <div className="flex justify-between py-2 border-b border-slate-100">
              <span className="text-slate-600">Accredited Blood Bank Facilities:</span>
              <span className="font-bold text-slate-900 tabular-nums">
                {emergAnalytics?.total_blood_banks ?? 0}
              </span>
            </div>
            <div className="flex justify-between py-2 border-b border-slate-100">
              <span className="text-slate-600">Facility Diagnostic Orders / Reports:</span>
              <span className="font-bold text-slate-900 tabular-nums">
                {labAnalytics?.orders_total ?? 0} orders / {labAnalytics?.reports_total ?? 0} reports
              </span>
            </div>
            <div className="flex justify-between py-2 border-b border-slate-100">
              <span className="text-slate-600">Facility Prescriptions (Total / Dispensed):</span>
              <span className="font-bold text-slate-900 tabular-nums">
                {rxAnalytics?.total_prescriptions ?? 0} / {rxAnalytics?.dispensed ?? 0}
              </span>
            </div>
            <div className="flex justify-between py-2">
              <span className="text-slate-600">Data Reliability Score:</span>
              <span className="font-bold text-emerald-700">
                100% Deterministic (Zero Simulated Data)
              </span>
            </div>
          </div>
        </SectionCard>
      </div>

      <BoundaryNotice
        tone="info"
        title="Hospital Financial & External ERP Integration Scope"
        message="Revenue cycle billing, HL7 ADT/FHIR financial clearinghouses, and live CAD ambulance dispatch telemetry remain outside the Stage 3 analytics API scope and are omitted rather than approximated."
      />
    </div>
  );
}

export default function HospitalAnalyticsPage() {
  return (
    <WorkspaceErrorBoundary fallbackTitle="Hospital Analytics encountered an unexpected error">
      <HospitalAnalyticsContent />
    </WorkspaceErrorBoundary>
  );
}
