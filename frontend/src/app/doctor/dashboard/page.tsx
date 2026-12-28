"use client";

import { useEffect, useMemo } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import dynamic from "next/dynamic";
import {
  Activity,
  ArrowRight,
  BedDouble,
  Bot,
  CalendarCheck2,
  CalendarDays,
  ClipboardList,
  Clock,
  FileText,
  FlaskConical,
  RefreshCw,
  ShieldCheck,
  Stethoscope,
  Users,
  Video,
} from "lucide-react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useAuthStore } from "@/store/auth-store";
import { isRolesAuthorizedForRoute } from "@/constants/roles";
import { isDevDemoAllowed, isStagingQaAllowed } from "@/lib/session-cookie";
import { analyticsService } from "@/services/analytics.service";
import { appointmentService } from "@/services/appointment.service";
import { doctorService } from "@/services/doctor.service";
import { inpatientService } from "@/services/inpatient.service";
import { isLabOrderPending, laboratoryService } from "@/services/laboratory.service";
import { medicalAIService } from "@/services/medical-ai.service";
import { telemedicineService } from "@/services/telemedicine.service";
import { vitalsService } from "@/services/vitals.service";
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
import { AiInsightCard } from "@/components/charts/dashboard-visuals";
import type { AppointmentDetail } from "@/types";

const PatientVolumeChart = dynamic(
  () => import("./patient-volume-chart").then((mod) => mod.PatientVolumeChart),
  {
    ssr: false,
    loading: () => (
      <div className="h-64 animate-pulse rounded-2xl bg-purple-100/60 border border-purple-200/70" />
    ),
  },
);

export default function DoctorDashboard() {
  const router = useRouter();
  const qc = useQueryClient();
  const session = useAuthStore((state) => state.session);
  const isDoctor = Boolean(
    session?.user &&
      isRolesAuthorizedForRoute(session.user.roles, session.user.role, "/doctor", {
        allowFrontendOnlyRoles: Boolean(session.user.isDemo && isDevDemoAllowed()),
        allowQaUnified: Boolean(session.user.qaUnified && isStagingQaAllowed()),
      }),
  );

  useEffect(() => {
    if (!session) {
      router.replace("/login");
    } else if (!isDoctor) {
      router.replace("/unauthorized?from=/doctor");
    }
  }, [session, isDoctor, router]);

  // Core physician clinical queries (real API v2 services)
  const profileQuery = useQuery({
    queryKey: ["doctor-own-profile"],
    queryFn: doctorService.getOwnProfile,
    enabled: isDoctor,
    staleTime: 60_000,
  });

  const apptsQuery = useQuery({
    queryKey: ["doctor-appointments-dashboard"],
    queryFn: () => appointmentService.listDoctorAppointments(),
    enabled: isDoctor,
  });

  const analyticsQuery = useQuery({
    queryKey: ["doctor-analytics-overview"],
    queryFn: analyticsService.doctorOverview,
    enabled: isDoctor,
    staleTime: 60_000,
  });

  const telemedQuery = useQuery({
    queryKey: ["doctor-telemedicine-overview"],
    queryFn: telemedicineService.sessions,
    enabled: isDoctor,
    staleTime: 30_000,
  });

  const inpatientQuery = useQuery({
    queryKey: ["doctor-inpatient-admissions"],
    queryFn: () => inpatientService.listAdmissions(),
    enabled: isDoctor,
    staleTime: 60_000,
  });

  const labOrdersQuery = useQuery({
    queryKey: ["doctor-lab-orders-overview"],
    queryFn: () => laboratoryService.listOrders(),
    enabled: isDoctor,
    staleTime: 60_000,
  });

  const pendingAiQuery = useQuery({
    queryKey: ["doctor-ai-pending-reviews"],
    queryFn: medicalAIService.pendingReviews,
    enabled: isDoctor,
    staleTime: 60_000,
  });

  const { mutate: confirmAppt } = useMutation({
    mutationFn: (id: string) => appointmentService.updateStatus(id, "CONFIRMED"),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ["doctor-appointments-dashboard"] });
    },
  });

  const { mutate: checkInAppt } = useMutation({
    mutationFn: (id: string) => appointmentService.checkIn(id),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ["doctor-appointments-dashboard"] });
    },
  });

  const allAppointments = useMemo(() => apptsQuery.data ?? [], [apptsQuery.data]);
  const todayStr = useMemo(() => new Date().toISOString().split("T")[0], []);

  const todayAppointments = useMemo(
    () => allAppointments.filter((a) => a.date === todayStr),
    [allAppointments, todayStr],
  );

  const upcomingAppointments = useMemo(
    () => allAppointments.filter((a) => a.status === "PENDING" || a.status === "CONFIRMED"),
    [allAppointments],
  );

  const featuredConsultation = todayAppointments[0] ?? upcomingAppointments[0] ?? allAppointments[0] ?? null;
  const featuredPatientId = featuredConsultation?.patientId || null;

  const latestVitalsQuery = useQuery({
    queryKey: ["doctor-featured-patient-vitals", featuredPatientId],
    queryFn: () => vitalsService.getLatestVitals(featuredPatientId!),
    enabled: isDoctor && Boolean(featuredPatientId),
    staleTime: 60_000,
    retry: false,
  });

  const completedAppointments = useMemo(
    () => allAppointments.filter((a) => a.status === "COMPLETED"),
    [allAppointments],
  );

  const distinctPatientCount = useMemo(() => {
    const ids = new Set(
      allAppointments.map((a) => a.patientId || a.patientUserId).filter(Boolean),
    );
    return ids.size;
  }, [allAppointments]);

  const activeInpatientsCount = useMemo(
    () =>
      (inpatientQuery.data ?? []).filter(
        (a) => a.status === "ADMITTED" || a.status === "TRANSFERRED",
      ).length,
    [inpatientQuery.data],
  );

  const pendingLabsCount = useMemo(
    () =>
      (labOrdersQuery.data ?? []).filter((o) => isLabOrderPending(o.status)).length,
    [labOrdersQuery.data],
  );

  const activeTelemedCount = useMemo(
    () =>
      (telemedQuery.data ?? []).filter(
        (t) => t.status === "WAITING" || t.status === "IN_PROGRESS",
      ).length,
    [telemedQuery.data],
  );

  const queueColumns: TableColumn<AppointmentDetail>[] = [
    {
      key: "time",
      header: "Slot",
      sortValue: (a) => `${a.date}T${a.time}`,
      render: (a) => (
        <div>
          <p className="font-semibold text-[#17132B]">{a.time}</p>
          <p className="text-[11px] text-[#6B5B8E]">{a.date}</p>
        </div>
      ),
    },
    {
      key: "patient",
      header: "Patient",
      sortValue: (a) => a.patientName || "",
      render: (a) => (
        <div>
          <p className="font-medium text-[#17132B]">
            {a.patientName || `Patient #${(a.patientId || a.patientUserId || "").slice(0, 8)}`}
          </p>
          <p className="text-xs text-[#6B5B8E] line-clamp-1">
            {a.reason || a.appointmentType || "Consultation"}
          </p>
        </div>
      ),
    },
    {
      key: "status",
      header: "Status",
      sortValue: (a) => a.status,
      render: (a) => <StatusPill status={a.status} />,
    },
    {
      key: "actions",
      header: "Action",
      align: "right",
      render: (a) => (
        <div className="inline-flex items-center gap-1.5">
          {a.status === "PENDING" && (
            <button
              type="button"
              onClick={() => confirmAppt(a.id)}
              className="rounded-lg border border-purple-200 bg-white px-2.5 py-1 text-xs font-semibold text-[#3B286B] hover:bg-purple-50"
            >
              Confirm
            </button>
          )}
          {a.status === "CONFIRMED" && (
            <button
              type="button"
              onClick={() => checkInAppt(a.id)}
              className="rounded-lg border border-purple-200 bg-purple-50 px-2.5 py-1 text-xs font-semibold text-[#5B0BA3] hover:bg-purple-100"
            >
              Check In
            </button>
          )}
          <Link
            href="/doctor/appointments"
            className="rounded-lg bg-gradient-to-r from-[#5B0BA3] to-[#9400FF] px-2.5 py-1 text-xs font-semibold text-white shadow-xs hover:brightness-105"
          >
            Open Chart
          </Link>
        </div>
      ),
    },
  ];

  const chartData = useMemo(() => {
    const countsByDate = new Map<string, number>();
    for (const appt of allAppointments) {
      if (!appt.date) continue;
      countsByDate.set(appt.date, (countsByDate.get(appt.date) ?? 0) + 1);
    }
    return Array.from(countsByDate.entries())
      .sort(([a], [b]) => a.localeCompare(b))
      .slice(-7)
      .map(([name, patients]) => ({ name: name.slice(5), patients }));
  }, [allAppointments]);

  const queueRows = todayAppointments.length > 0 ? todayAppointments : upcomingAppointments;

  return (
    <WorkspaceErrorBoundary fallbackTitle="Doctor clinical cockpit failed to load">
      <div className="space-y-6">
        <PageHeader
          eyebrow={
            profileQuery.data?.specialty
              ? `${profileQuery.data.specialty} · ${profileQuery.data.verification || "VERIFIED"}`
              : "Practitioner Clinical Cockpit"
          }
          title={`Dr. ${session?.user?.fullName?.replace(/^Dr\.\s*/i, "") || "Physician"}`}
          subtitle="Manage outpatient consultations, active inpatient admissions, diagnostic order tracking, and clinical AI review queues."
          breadcrumbs={[
            { label: "Doctor Portal", href: "/doctor/dashboard" },
            { label: "Clinical Overview" },
          ]}
          actions={
            <>
              <button
                type="button"
                onClick={() => {
                  void apptsQuery.refetch();
                  void labOrdersQuery.refetch();
                  void pendingAiQuery.refetch();
                  void inpatientQuery.refetch();
                }}
                className="btn-secondary gap-1.5 text-xs"
              >
                <RefreshCw className="h-3.5 w-3.5" />
                Refresh
              </button>
              <Link href="/doctor/patients" className="btn-secondary gap-1.5 text-xs">
                <Users className="h-3.5 w-3.5" />
                Patient Directory
              </Link>
              <Link href="/doctor/appointments" className="btn-primary gap-1.5 text-xs">
                <CalendarCheck2 className="h-3.5 w-3.5" />
                Open Consultations
              </Link>
            </>
          }
        />

        {/* Primary KPI Strip */}
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
          <KpiCard
            label="Today's Consultations"
            value={todayAppointments.length}
            detail={`${upcomingAppointments.length} upcoming · ${completedAppointments.length} completed`}
            icon={CalendarDays}
            tone="info"
            href="/doctor/appointments"
            loading={apptsQuery.isLoading}
          />
          <KpiCard
            label="Active Care Cohort"
            value={distinctPatientCount}
            detail={`${activeInpatientsCount} admitted inpatient(s)`}
            icon={Users}
            tone="ok"
            href="/doctor/patients"
            loading={apptsQuery.isLoading || inpatientQuery.isLoading}
          />
          <KpiCard
            label="Pending Diagnostics & AI"
            value={pendingLabsCount + (pendingAiQuery.data?.length ?? 0)}
            detail={`${pendingLabsCount} active lab order(s) · ${pendingAiQuery.data?.length ?? 0} AI review(s)`}
            icon={FlaskConical}
            tone={pendingLabsCount > 0 ? "warn" : "neutral"}
            href="/doctor/worklist"
            loading={labOrdersQuery.isLoading || pendingAiQuery.isLoading}
          />
          <KpiCard
            label="Live Telemedicine"
            value={activeTelemedCount}
            detail={`Analytics cohort: ${analyticsQuery.data?.total_patients ?? distinctPatientCount} patient(s) · ${analyticsQuery.data?.active_alert_count ?? 0} alert(s)`}
            icon={Video}
            tone={activeTelemedCount > 0 ? "info" : "neutral"}
            href="/doctor/telemedicine"
            loading={telemedQuery.isLoading}
          />
        </div>

        {/* Main 2-Column Clinical View */}
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
          {/* Left 8 Cols: Clinical Queue Table + Patient Volume Analytics */}
          <div className="space-y-6 lg:col-span-8">
            <EnterpriseDataTable
              title={todayAppointments.length > 0 ? "Today's Appointment Queue" : "Upcoming Clinical Queue"}
              subtitle="Check in arriving patients, confirm pending slots, or launch the structured EHR workspace"
              rows={queueRows}
              columns={queueColumns}
              rowKey={(a) => a.id}
              searchPlaceholder="Filter queue by patient or reason..."
              searchFilter={(a, q) =>
                (a.patientName || "").toLowerCase().includes(q) ||
                (a.reason || "").toLowerCase().includes(q)
              }
              filterOptions={[
                { label: "Pending", value: "PENDING" },
                { label: "Confirmed", value: "CONFIRMED" },
                { label: "Checked In", value: "CHECKED_IN" },
                { label: "Completed", value: "COMPLETED" },
              ]}
              filterPredicate={(a, f) => a.status === f}
              pageSize={6}
              loading={apptsQuery.isLoading}
              error={apptsQuery.isError}
              onRetry={() => apptsQuery.refetch()}
              emptyTitle="No consultations scheduled for today's queue."
              emptyBody="No consultations scheduled for this view. Manage leave and recurring consultation slots under Schedule."
            />

            <SectionCard
              title="Practice Workload & Patient Trends"
              subtitle="Derived strictly from your authenticated MediNexus consultation history"
            >
              {chartData.length === 0 ? (
                <p className="py-10 text-center text-xs text-[#6B5B8E]">
                  No consultation history available yet to plot volume metrics.
                </p>
              ) : (
                <div className="h-64 w-full">
                  <PatientVolumeChart data={chartData} />
                </div>
              )}
            </SectionCard>

            <AiInsightCard
              title="AI Clinical Insights"
              description={`${pendingAiQuery.data?.length ?? 0} extracted clinical document(s) awaiting physician sign-off and ${analyticsQuery.data?.active_alert_count ?? 0} active patient safety alert(s). Decision support only.`}
              href="/doctor/medical-ai"
              ctaLabel="Review AI Queue"
            />
          </div>

          {/* Right 4 Cols: Inpatient Context, Review Inbox, Quick Actions, AI Safety Notice */}
          <div className="space-y-6 lg:col-span-4">
            <SectionCard
              title="Inpatient Care & Wards"
              subtitle="Admissions under your clinical roster"
              actions={
                <Link
                  href="/doctor/worklist"
                  className="text-xs font-semibold text-[#7000D8] hover:underline"
                >
                  Worklist
                </Link>
              }
            >
              {inpatientQuery.isLoading ? (
                <div className="h-20 animate-pulse rounded-xl bg-purple-100/70" />
              ) : (inpatientQuery.data ?? []).length === 0 ? (
                <p className="text-xs text-[#6B5B8E]">
                  No inpatient admissions assigned to your service right now.
                </p>
              ) : (
                <ul className="space-y-2.5">
                  {(inpatientQuery.data ?? []).slice(0, 4).map((adm) => (
                    <li
                      key={adm.id}
                      className="flex items-center justify-between gap-2 rounded-xl border border-purple-100 bg-[#FAF7FF] p-2.5 text-xs"
                    >
                      <div className="min-w-0">
                        <p className="truncate font-semibold text-[#17132B]">
                          {adm.patientName || adm.admissionNumber}
                        </p>
                        <p className="truncate text-[11px] text-[#6B5B8E]">
                          {adm.currentWardName || "Unassigned ward"}
                          {adm.currentBedNumber ? ` · Bed ${adm.currentBedNumber}` : ""}
                        </p>
                      </div>
                      <StatusPill status={adm.status} />
                    </li>
                  ))}
                </ul>
              )}
              <div className="mt-3 pt-3 border-t border-purple-100 flex items-center justify-between text-xs">
                <span className="flex items-center gap-1.5 text-[#5F5282]">
                  <BedDouble className="h-3.5 w-3.5 text-[#7000D8]" />
                  Inpatient Care & Wards
                </span>
                <Link href="/doctor/patients" className="font-semibold text-[#7000D8] hover:underline">
                  View Patients
                </Link>
              </div>
            </SectionCard>

            <SectionCard
              title="Pending AI Document Reviews"
              actions={
                <Link
                  href="/doctor/medical-ai"
                  className="text-xs font-semibold text-[#7000D8] hover:underline"
                >
                  Open Inbox
                </Link>
              }
            >
              {pendingAiQuery.isLoading ? (
                <div className="h-16 animate-pulse rounded-xl bg-purple-100/70" />
              ) : (pendingAiQuery.data ?? []).length === 0 ? (
                <p className="text-xs text-[#6B5B8E]">
                  No extracted medical documents awaiting physician sign-off.
                </p>
              ) : (
                <ul className="space-y-2">
                  {(pendingAiQuery.data ?? []).slice(0, 4).map((rev) => (
                    <li
                      key={rev.id}
                      className="flex items-center justify-between rounded-xl border border-amber-200/70 bg-amber-50/60 px-3 py-2 text-xs"
                    >
                      <span className="truncate font-medium text-[#17132B]">
                        {rev.fileName}
                      </span>
                      <Link
                        href="/doctor/medical-ai"
                        className="shrink-0 font-semibold text-[#7000D8] hover:underline"
                      >
                        Review
                      </Link>
                    </li>
                  ))}
                </ul>
              )}
            </SectionCard>

            <SectionCard
              title="Latest Vitals Observation"
              subtitle={
                featuredConsultation?.patientName
                  ? `Active queue patient: ${featuredConsultation.patientName}`
                  : "Latest recorded vitals for next scheduled consultation"
              }
              actions={
                <Link
                  href="/doctor/patients"
                  className="text-xs font-semibold text-[#7000D8] hover:underline"
                >
                  Directory &rarr;
                </Link>
              }
            >
              {latestVitalsQuery.isLoading ? (
                <div className="h-16 animate-pulse rounded-xl bg-purple-100/70" />
              ) : !featuredPatientId ? (
                <p className="text-xs text-[#6B5B8E]">
                  No scheduled consultation patient in queue yet.
                </p>
              ) : !latestVitalsQuery.data ? (
                <p className="text-xs text-[#6B5B8E]">
                  No clinical vitals recorded yet for {featuredConsultation?.patientName || "this patient"}.
                </p>
              ) : (
                <div className="grid grid-cols-2 gap-2.5 text-xs">
                  <div className="rounded-xl border border-purple-200/70 bg-[#FAF7FF] p-2.5">
                    <p className="text-[11px] font-semibold uppercase text-[#6B5B8E]">BP</p>
                    <p className="mt-0.5 font-bold text-[#17132B] tabular-nums">
                      {latestVitalsQuery.data.systolicBp ?? latestVitalsQuery.data.systolicBpMmhg ?? "--"}/
                      {latestVitalsQuery.data.diastolicBp ?? latestVitalsQuery.data.diastolicBpMmhg ?? "--"} mmHg
                    </p>
                  </div>
                  <div className="rounded-xl border border-purple-200/70 bg-[#FAF7FF] p-2.5">
                    <p className="text-[11px] font-semibold uppercase text-[#6B5B8E]">Heart Rate</p>
                    <p className="mt-0.5 font-bold text-[#17132B] tabular-nums">
                      {latestVitalsQuery.data.heartRate ?? latestVitalsQuery.data.heartRateBpm ?? "--"} bpm
                    </p>
                  </div>
                  <div className="rounded-xl border border-purple-200/70 bg-[#FAF7FF] p-2.5">
                    <p className="text-[11px] font-semibold uppercase text-[#6B5B8E]">SpO2</p>
                    <p className="mt-0.5 font-bold text-[#17132B] tabular-nums">
                      {latestVitalsQuery.data.spo2 ?? latestVitalsQuery.data.spo2Percent ?? "--"}%
                    </p>
                  </div>
                  <div className="rounded-xl border border-purple-200/70 bg-[#FAF7FF] p-2.5">
                    <p className="text-[11px] font-semibold uppercase text-[#6B5B8E]">Temperature</p>
                    <p className="mt-0.5 font-bold text-[#17132B] tabular-nums">
                      {latestVitalsQuery.data.temperature ?? latestVitalsQuery.data.temperatureC ?? "--"} °C
                    </p>
                  </div>
                  <p className="col-span-2 text-[11px] text-[#6B5B8E]">
                    Recorded {new Date(latestVitalsQuery.data.recordedAt).toLocaleString()}
                  </p>
                </div>
              )}
            </SectionCard>

            <SectionCard title="Physician Quick Actions">
              <div className="grid grid-cols-1 gap-2 text-xs">
                <Link
                  href="/doctor/worklist"
                  className="flex items-center justify-between rounded-xl border border-purple-200/80 bg-white/80 px-3 py-2.5 font-medium text-[#2E1065] hover:bg-purple-50"
                >
                  <span className="flex items-center gap-2">
                    <ClipboardList className="h-4 w-4 text-[#7000D8]" />
                    Clinical Worklist & Lab Orders
                  </span>
                  <ArrowRight className="h-3.5 w-3.5 text-purple-400" />
                </Link>
                <Link
                  href="/doctor/schedule"
                  className="flex items-center justify-between rounded-xl border border-purple-200/80 bg-white/80 px-3 py-2.5 font-medium text-[#2E1065] hover:bg-purple-50"
                >
                  <span className="flex items-center gap-2">
                    <Clock className="h-4 w-4 text-[#9400FF]" />
                    Availability & Leave Exceptions
                  </span>
                  <ArrowRight className="h-3.5 w-3.5 text-purple-400" />
                </Link>
                <Link
                  href="/doctor/assistant"
                  className="flex items-center justify-between rounded-xl border border-purple-200/80 bg-white/80 px-3 py-2.5 font-medium text-[#2E1065] hover:bg-purple-50"
                >
                  <span className="flex items-center gap-2">
                    <Bot className="h-4 w-4 text-[#5B0BA3]" />
                    Local Clinical AI Assistant
                  </span>
                  <ArrowRight className="h-3.5 w-3.5 text-purple-400" />
                </Link>
                <Link
                  href="/emergency-clinician/dashboard"
                  className="flex items-center justify-between rounded-xl border border-red-200 bg-red-50/60 px-3 py-2.5 font-semibold text-red-800 hover:bg-red-50"
                >
                  <span className="flex items-center gap-2">
                    <Stethoscope className="h-4 w-4 text-red-600" />
                    Emergency Clinician Triage
                  </span>
                  <ArrowRight className="h-3.5 w-3.5 text-red-400" />
                </Link>
              </div>
            </SectionCard>

            <BoundaryNotice
              tone="neutral"
              title="Clinical Decision Support Boundary"
              message="AI summaries, drug checks, and risk scores assist clinical workflows only. Licensed practitioners retain sole authority for diagnoses, prescriptions, and orders."
            />
          </div>
        </div>
      </div>
    </WorkspaceErrorBoundary>
  );
}
