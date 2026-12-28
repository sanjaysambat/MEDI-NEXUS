"use client";

import { useEffect, useMemo } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import {
  Activity,
  ArrowRight,
  BedDouble,
  Bot,
  CalendarDays,
  Clock,
  FileCheck2,
  FileText,
  HeartPulse,
  Pill,
  RefreshCw,
  ShieldCheck,
  Siren,
  Sparkles,
  Stethoscope,
  Video,
} from "lucide-react";
import { useQuery } from "@tanstack/react-query";
import { useAuthStore } from "@/store/auth-store";
import { usePatientProfile } from "@/hooks/use-queries";
import { appointmentService } from "@/services/appointment.service";
import { analyticsService } from "@/services/analytics.service";
import { digitalTwinService } from "@/services/digital-twin.service";
import { ehrService } from "@/services/ehr.service";
import { inpatientService } from "@/services/inpatient.service";
import { insuranceService } from "@/services/insurance.service";
import { laboratoryService } from "@/services/laboratory.service";
import { medicalRecordService } from "@/services/medical-record.service";
import { pharmacyService } from "@/services/pharmacy.service";
import { vitalsService } from "@/services/vitals.service";
import {
  BoundaryNotice,
  KpiCard,
  PageHeader,
  SectionCard,
  StatusPill,
  WorkspaceErrorBoundary,
} from "@/components/ui/enterprise";
import { EmptyState, ErrorState } from "@/components/ui/states";
import { AiInsightCard, VioletDonutGauge } from "@/components/charts/dashboard-visuals";

export default function PatientDashboard() {
  const router = useRouter();
  const session = useAuthStore((state) => state.session);
  const profileQuery = usePatientProfile();

  const appointments = useQuery({
    queryKey: ["my-appointments"],
    queryFn: () => appointmentService.list(),
    staleTime: 60_000,
  });

  const medicalRecords = useQuery({
    queryKey: ["patient-medical-records"],
    queryFn: () => medicalRecordService.list(),
    staleTime: 60_000,
  });

  const labReports = useQuery({
    queryKey: ["patient-diagnostic-reports-dashboard"],
    queryFn: () => laboratoryService.listReports(),
    staleTime: 60_000,
  });

  const prescriptions = useQuery({
    queryKey: ["patient-prescriptions"],
    queryFn: () => pharmacyService.listPrescriptions(),
    staleTime: 60_000,
  });

  const analytics = useQuery({
    queryKey: ["patient-analytics-summary"],
    queryFn: analyticsService.patientSummary,
    staleTime: 60_000,
  });

  const digitalTwin = useQuery({
    queryKey: ["digital-twin", "patient-dashboard"],
    queryFn: digitalTwinService.summary,
    staleTime: 60_000,
  });

  const insurance = useQuery({
    queryKey: ["insurance-summary"],
    queryFn: insuranceService.summary,
    staleTime: 60_000,
  });

  const inpatient = useQuery({
    queryKey: ["patient-inpatient-admission"],
    queryFn: () => inpatientService.listAdmissions(),
    staleTime: 60_000,
  });

  const timeline = useQuery({
    queryKey: ["patient-ehr-timeline-dashboard"],
    queryFn: () => ehrService.getTimeline({ limit: 6 }),
    staleTime: 60_000,
  });

  const patientProfileId = profileQuery.data?.id;
  const vitalsQuery = useQuery({
    queryKey: ["patient-vitals-dashboard", patientProfileId],
    queryFn: () =>
      patientProfileId ? vitalsService.getLatestVitals(patientProfileId) : Promise.resolve(null),
    enabled: Boolean(patientProfileId),
    staleTime: 60_000,
  });

  useEffect(() => {
    if (!session) {
      router.replace("/login");
    }
  }, [session, router]);

  const upcomingAppointments = useMemo(
    () =>
      (appointments.data ?? [])
        .filter((appointment) =>
          ["PENDING", "CONFIRMED", "CHECKED_IN", "IN_PROGRESS", "RESCHEDULED"].includes(
            appointment.status,
          ),
        )
        .sort((left, right) =>
          `${left.date}T${left.time}`.localeCompare(`${right.date}T${right.time}`),
        ),
    [appointments.data],
  );

  const nextAppointment = upcomingAppointments[0];
  const latestRisk = analytics.data?.latest_risk_scores?.[0];
  const activeAdmission = useMemo(
    () =>
      (inpatient.data ?? []).find(
        (a) => a.status === "ADMITTED" || a.status === "TRANSFERRED",
      ),
    [inpatient.data],
  );

  const activeRxList = useMemo(
    () => (prescriptions.data ?? []).filter((p) => p.status !== "CANCELLED"),
    [prescriptions.data],
  );

  const latestVital = vitalsQuery.data;
  const bpText =
    latestVital?.systolicBpMmhg != null && latestVital?.diastolicBpMmhg != null
      ? `${latestVital.systolicBpMmhg}/${latestVital.diastolicBpMmhg} mmHg`
      : "No vitals recorded";

  const refreshAll = () => {
    void appointments.refetch();
    void medicalRecords.refetch();
    void labReports.refetch();
    void prescriptions.refetch();
    void digitalTwin.refetch();
    void timeline.refetch();
    if (patientProfileId) void vitalsQuery.refetch();
  };

  return (
    <WorkspaceErrorBoundary fallbackTitle="Patient overview could not be displayed">
      <div className="space-y-6">
        <PageHeader
          eyebrow="Personal Health Command"
          title={`Welcome, ${session?.user?.fullName || "Patient"}`}
          subtitle="Continuity of care across outpatient appointments, verified lab reports, medications, and read-only health insights."
          breadcrumbs={[
            { label: "Patient Portal", href: "/patient/dashboard" },
            { label: "Overview" },
          ]}
          actions={
            <>
              <button
                type="button"
                onClick={refreshAll}
                className="btn-secondary gap-1.5 text-xs"
              >
                <RefreshCw className="h-3.5 w-3.5" />
                Refresh
              </button>
              <Link href="/find-doctor" className="btn-primary gap-1.5 text-xs">
                <CalendarDays className="h-3.5 w-3.5" />
                Book Appointment
              </Link>
              <Link href="/patient/telemedicine" className="btn-secondary gap-1.5 text-xs">
                <Video className="h-3.5 w-3.5" />
                Telemedicine
              </Link>
            </>
          }
        />

        {/* Active Inpatient Admission Status Banner (preserves Task 20 & integration contract) */}
        {activeAdmission && (
          <div className="rounded-xl border border-amber-300 bg-amber-50/90 p-4 shadow-xs">
            <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
              <div className="flex items-start gap-3">
                <div className="grid h-10 w-10 shrink-0 place-items-center rounded-lg bg-amber-100 text-amber-800 border border-amber-200">
                  <BedDouble className="h-5 w-5" />
                </div>
                <div>
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="text-sm font-bold text-amber-950">
                      Active Inpatient Care
                    </span>
                    <StatusPill status={activeAdmission.status} tone="warn" />
                  </div>
                  <p className="mt-1 text-xs text-amber-900">
                    Admission #{activeAdmission.admissionNumber}
                    {activeAdmission.hospitalName ? ` · ${activeAdmission.hospitalName}` : ""}
                    {activeAdmission.currentWardName ? ` · Ward: ${activeAdmission.currentWardName}` : ""}
                    {activeAdmission.currentBedNumber ? ` · Bed: ${activeAdmission.currentBedNumber}` : ""}
                  </p>
                </div>
              </div>
              <Link href="/patient/my-health" className="btn-secondary text-xs">
                View Inpatient Summary
              </Link>
            </div>
          </div>
        )}

        {/* Primary KPI Strip */}
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
          <KpiCard
            label="Upcoming Visits"
            value={appointments.isError ? "—" : upcomingAppointments.length}
            detail={
              nextAppointment
                ? `Next: ${nextAppointment.date} at ${nextAppointment.time}`
                : "No upcoming visits scheduled"
            }
            icon={CalendarDays}
            tone="info"
            badgeText={nextAppointment ? nextAppointment.status : undefined}
            href="/patient/appointments"
            loading={appointments.isLoading}
          />
          <KpiCard
            label="Latest Blood Pressure"
            value={bpText}
            detail={
              latestVital?.heartRateBpm != null
                ? `Pulse ${latestVital.heartRateBpm} bpm · SpO2 ${latestVital.spo2Percent ?? "—"}%`
                : "Check My Health for observations"
            }
            icon={HeartPulse}
            tone="ok"
            href="/patient/my-health"
            loading={profileQuery.isLoading || vitalsQuery.isLoading}
          />
          <KpiCard
            label="Active Prescriptions"
            value={prescriptions.isError ? "—" : activeRxList.length}
            detail={`${labReports.data?.length ?? 0} diagnostic reports on file`}
            icon={Pill}
            tone="neutral"
            href="/patient/prescriptions"
            loading={prescriptions.isLoading}
          />
          <KpiCard
            label="Digital Twin Posture"
            value={
              digitalTwin.data?.status
                ? digitalTwin.data.status.replaceAll("_", " ")
                : latestRisk?.risk_category ?? "NOT ASSESSED"
            }
            detail={
              insurance.data
                ? `${insurance.data.activePolicies ?? 0} active policy · ${insurance.data.pendingClaims ?? 0} pending claims`
                : "Decision support only"
            }
            icon={Activity}
            tone={
              digitalTwin.data?.status === "AT_RISK"
                ? "danger"
                : digitalTwin.data?.status === "MONITORING"
                  ? "warn"
                  : "neutral"
            }
            href="/patient/digital-twin"
            loading={digitalTwin.isLoading}
          />
        </div>

        {/* Main Asymmetric 2-Column Clinical View */}
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
          {/* Left Column (8 cols): Appointments, Lab/Medical Reports, Care Timeline */}
          <div className="space-y-6 lg:col-span-8">
            <SectionCard
              title="My Health Overview"
              subtitle="Live vital observations and persisted EHR posture"
              actions={
                <Link
                  href="/patient/my-health"
                  className="inline-flex items-center gap-1 text-xs font-semibold text-[#7000D8] hover:underline"
                >
                  Vital History <ArrowRight className="h-3.5 w-3.5" />
                </Link>
              }
            >
              <div className="flex flex-col gap-5 sm:flex-row sm:items-center">
                <VioletDonutGauge
                  percentage={
                    latestVital
                      ? 100
                      : (digitalTwin.data?.evidenceSources?.appointments ?? 0) > 0 ||
                          (labReports.data?.length ?? 0) > 0
                        ? 65
                        : 25
                  }
                  centerValue={`${
                    (labReports.data?.length ?? 0) +
                    (medicalRecords.data?.length ?? 0) +
                    activeRxList.length
                  }`}
                  centerLabel="EHR Items"
                />
                <div className="grid flex-1 grid-cols-2 gap-2.5 text-xs">
                  <div className="rounded-xl border border-purple-200/70 bg-[#FAF7FF] p-3">
                    <p className="text-[11px] font-semibold uppercase text-[#6B5B8E]">Blood Pressure</p>
                    <p className="mt-0.5 font-bold text-[#17132B] tabular-nums">{bpText}</p>
                  </div>
                  <div className="rounded-xl border border-purple-200/70 bg-[#FAF7FF] p-3">
                    <p className="text-[11px] font-semibold uppercase text-[#6B5B8E]">SpO2</p>
                    <p className="mt-0.5 font-bold text-[#17132B] tabular-nums">
                      {latestVital?.spo2Percent != null ? `${latestVital.spo2Percent}%` : "—"}
                    </p>
                  </div>
                  <div className="rounded-xl border border-purple-200/70 bg-[#FAF7FF] p-3">
                    <p className="text-[11px] font-semibold uppercase text-[#6B5B8E]">Heart Rate</p>
                    <p className="mt-0.5 font-bold text-[#17132B] tabular-nums">
                      {latestVital?.heartRateBpm != null ? `${latestVital.heartRateBpm} bpm` : "—"}
                    </p>
                  </div>
                  <div className="rounded-xl border border-purple-200/70 bg-[#FAF7FF] p-3">
                    <p className="text-[11px] font-semibold uppercase text-[#6B5B8E]">Temperature</p>
                    <p className="mt-0.5 font-bold text-[#17132B] tabular-nums">
                      {latestVital?.temperatureC != null ? `${latestVital.temperatureC} °C` : "—"}
                    </p>
                  </div>
                </div>
              </div>
            </SectionCard>

            <SectionCard
              title="Upcoming Appointments & Consultations"
              subtitle="Book, reschedule, or enter live telemedicine rooms from your verified schedule"
              actions={
                <Link
                  href="/patient/appointments"
                  className="inline-flex items-center gap-1 text-xs font-semibold text-[#7000D8] hover:underline"
                >
                  Manage all <ArrowRight className="h-3.5 w-3.5" />
                </Link>
              }
            >
              {appointments.isLoading ? (
                <div className="space-y-3">
                  {[0, 1].map((i) => (
                    <div key={i} className="h-16 animate-pulse rounded-lg bg-slate-100" />
                  ))}
                </div>
              ) : appointments.isError ? (
                <ErrorState onRetry={() => appointments.refetch()} />
              ) : upcomingAppointments.length === 0 ? (
                <EmptyState
                  title="No upcoming appointments"
                  body="Schedule an in-person clinic visit or telemedicine consultation with a verified practitioner."
                  action={
                    <Link href="/find-doctor" className="btn-primary text-xs">
                      Find a Doctor
                    </Link>
                  }
                />
              ) : (
                <ul className="divide-y divide-slate-100">
                  {upcomingAppointments.slice(0, 4).map((appt) => (
                    <li
                      key={appt.id}
                      className="flex flex-col gap-3 py-3 first:pt-0 last:pb-0 sm:flex-row sm:items-center sm:justify-between"
                    >
                      <div className="min-w-0 space-y-0.5">
                        <div className="flex flex-wrap items-center gap-2">
                          <p className="text-sm font-semibold text-slate-900">
                            {appt.doctorName || "Assigned Practitioner"}
                          </p>
                          <StatusPill status={appt.status} />
                        </div>
                        <p className="flex items-center gap-2 text-xs text-slate-600">
                          <Clock className="h-3.5 w-3.5 text-slate-400" />
                          <span>
                            {appt.date} · {appt.time}
                          </span>
                          {appt.appointmentType && (
                            <span className="text-slate-400">· {appt.appointmentType}</span>
                          )}
                        </p>
                      </div>
                      <div className="flex items-center gap-2 shrink-0">
                        <Link
                          href="/patient/appointments"
                          className="btn-secondary px-3 py-1.5 text-xs"
                        >
                          Manage
                        </Link>
                        {appt.appointmentType === "TELEMEDICINE" && (
                          <Link
                            href="/patient/telemedicine"
                            className="btn-primary px-3 py-1.5 text-xs"
                          >
                            Join Call
                          </Link>
                        )}
                      </div>
                    </li>
                  ))}
                </ul>
              )}
            </SectionCard>

            <SectionCard
              title="Verified Laboratory & Clinical Reports"
              subtitle="Signed laboratory reports and clinician documentation persisted to your EHR"
              actions={
                <Link
                  href="/patient/medical-records"
                  className="inline-flex items-center gap-1 text-xs font-semibold text-[#7000D8] hover:underline"
                >
                  Open Records Vault <ArrowRight className="h-3.5 w-3.5" />
                </Link>
              }
            >
              {medicalRecords.isLoading || labReports.isLoading ? (
                <div className="space-y-2.5">
                  {[0, 1, 2].map((i) => (
                    <div key={i} className="h-12 animate-pulse rounded-lg bg-slate-100" />
                  ))}
                </div>
              ) : (labReports.data?.length ?? 0) === 0 && (medicalRecords.data?.length ?? 0) === 0 ? (
                <EmptyState
                  title="No medical reports uploaded yet"
                  body="Verified laboratory PDF reports and consultation records will appear here once finalized."
                />
              ) : (
                <div className="space-y-3">
                  {(labReports.data ?? []).slice(0, 3).map((rep) => (
                    <div
                      key={rep.id}
                      className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-slate-200/80 bg-slate-50/50 p-3"
                    >
                      <div className="flex items-center gap-3 min-w-0">
                        <FileCheck2 className="h-4 w-4 shrink-0 text-teal-700" />
                        <div className="min-w-0">
                          <p className="truncate text-sm font-medium text-slate-900">
                            {rep.reportType || rep.report_type || "Diagnostic Laboratory Report"}
                          </p>
                          <p className="text-xs text-slate-500">
                            {rep.laboratoryName || "Verified Laboratory"} ·{" "}
                            {rep.reviewedAt || rep.createdAt || "Date on file"}
                          </p>
                        </div>
                      </div>
                      <div className="flex items-center gap-2">
                        <StatusPill status={rep.status} />
                        <Link
                          href="/patient/medical-records"
                          className="text-xs font-semibold text-[#7000D8] hover:underline"
                        >
                          View / PDF
                        </Link>
                      </div>
                    </div>
                  ))}
                  {(medicalRecords.data ?? []).slice(0, 3).map((rec) => (
                    <div
                      key={rec.id}
                      className="flex items-center justify-between gap-3 rounded-xl border border-purple-200/75 bg-[#FAF7FF]/60 p-3"
                    >
                      <div className="flex items-center gap-3 min-w-0">
                        <FileText className="h-4 w-4 shrink-0 text-[#7000D8]" />
                        <div className="min-w-0">
                          <p className="truncate text-sm font-medium text-[#17132B]">
                            {rec.title || rec.recordType || "Clinical Encounter Note"}
                          </p>
                          <p className="text-xs text-[#6B5B8E]">
                            {rec.doctorName ? `Clinician: ${rec.doctorName}` : "Electronic Health Record"}
                          </p>
                        </div>
                      </div>
                      <Link
                        href="/patient/medical-records"
                        className="text-xs font-semibold text-[#7000D8] hover:underline shrink-0"
                      >
                        Open
                      </Link>
                    </div>
                  ))}
                </div>
              )}
            </SectionCard>

            <SectionCard
              title="Longitudinal Care Timeline"
              subtitle="Recent chronological healthcare events recorded across visits, labs, and prescriptions"
            >
              {timeline.isLoading ? (
                <div className="h-24 animate-pulse rounded-lg bg-slate-100" />
              ) : (timeline.data ?? []).length === 0 ? (
                <p className="text-xs text-slate-500">
                  No timeline events recorded yet. Events populate automatically as encounters and orders occur.
                </p>
              ) : (
                <ol className="space-y-3">
                  {(timeline.data ?? []).slice(0, 5).map((ev) => (
                    <li
                      key={ev.eventId}
                      className="flex items-start justify-between gap-3 border-l-2 border-[#7000D8] pl-3"
                    >
                      <div className="min-w-0">
                        <p className="text-sm font-medium text-[#17132B]">{ev.title}</p>
                        {ev.description && (
                          <p className="text-xs text-[#5F5282] line-clamp-1">{ev.description}</p>
                        )}
                      </div>
                      <span className="shrink-0 text-[11px] font-medium text-[#6B5B8E]">
                        {new Date(ev.eventDate).toLocaleDateString()}
                      </span>
                    </li>
                  ))}
                </ol>
              )}
            </SectionCard>
          </div>

          {/* Right Column (4 cols): Prescriptions, Digital Twin, Actions, Emergency */}
          <div className="space-y-6 lg:col-span-4">
            <SectionCard
              title="Active Prescriptions"
              actions={
                <Link
                  href="/patient/prescriptions"
                  className="text-xs font-semibold text-[#7000D8] hover:underline"
                >
                  View all
                </Link>
              }
            >
              {prescriptions.isLoading ? (
                <div className="h-20 animate-pulse rounded-xl bg-purple-100/70" />
              ) : activeRxList.length === 0 ? (
                <p className="text-xs text-[#6B5B8E]">No active prescriptions on file.</p>
              ) : (
                <ul className="space-y-2.5">
                  {activeRxList.slice(0, 4).map((rx) => (
                    <li
                      key={rx.id}
                      className="flex items-center justify-between gap-2 rounded-xl border border-purple-100 bg-[#FAF7FF] px-3 py-2.5"
                    >
                      <div className="min-w-0">
                        <p className="truncate text-xs font-semibold text-[#17132B]">
                          Rx #{rx.id.slice(0, 8)}
                        </p>
                        <p className="truncate text-[11px] text-[#6B5B8E]">
                          {rx.items?.length ?? 0} medication(s)
                        </p>
                      </div>
                      <StatusPill status={rx.status} />
                    </li>
                  ))}
                </ul>
              )}
            </SectionCard>

            <SectionCard
              title="Read-Only Digital Twin"
              subtitle="Grounded strictly in persisted MediNexus records"
              actions={
                <Link
                  href="/patient/digital-twin"
                  className="inline-flex items-center gap-1 text-xs font-semibold text-[#7000D8] hover:underline"
                >
                  Explore <Sparkles className="h-3.5 w-3.5" />
                </Link>
              }
            >
              {digitalTwin.isLoading ? (
                <div className="h-20 animate-pulse rounded-xl bg-purple-100/70" />
              ) : digitalTwin.data ? (
                <div className="space-y-3 text-xs">
                  <div className="flex items-center justify-between">
                    <span className="text-[#5F5282]">Current Posture</span>
                    <StatusPill status={digitalTwin.data.status} />
                  </div>
                  <div className="grid grid-cols-2 gap-2">
                    <div className="rounded-xl bg-[#FAF7FF] p-2.5 border border-purple-100">
                      <p className="text-[11px] text-[#6B5B8E]">Appointments</p>
                      <p className="text-sm font-bold text-[#17132B]">
                        {digitalTwin.data.evidenceSources?.appointments ?? 0}
                      </p>
                    </div>
                    <div className="rounded-xl bg-[#FAF7FF] p-2.5 border border-purple-100">
                      <p className="text-[11px] text-[#6B5B8E]">Lab Reports / Orders</p>
                      <p className="text-sm font-bold text-[#17132B]">
                        {(digitalTwin.data.evidenceSources?.labResults ?? 0)} /{" "}
                        {(digitalTwin.data.evidenceSources?.labOrders ?? 0)}
                      </p>
                    </div>
                  </div>
                  <p className="text-[11px] text-[#6B5B8E] leading-relaxed">
                    {digitalTwin.data.disclaimer}
                  </p>
                </div>
              ) : (
                <p className="text-xs text-[#6B5B8E]">
                  No statistical risk summary available yet.
                </p>
              )}
            </SectionCard>

            <SectionCard title="Quick Care Actions">
              <div className="grid grid-cols-1 gap-2 text-xs">
                <Link
                  href="/patient/doctors"
                  className="flex items-center justify-between rounded-xl border border-purple-200/80 bg-white/80 px-3 py-2.5 font-medium text-[#2E1065] hover:bg-purple-50"
                >
                  <span className="flex items-center gap-2">
                    <Stethoscope className="h-4 w-4 text-[#7000D8]" />
                    Browse Verified Doctors
                  </span>
                  <ArrowRight className="h-3.5 w-3.5 text-purple-400" />
                </Link>
                <Link
                  href="/patient/assistant"
                  className="flex items-center justify-between rounded-xl border border-purple-200/80 bg-white/80 px-3 py-2.5 font-medium text-[#2E1065] hover:bg-purple-50"
                >
                  <span className="flex items-center gap-2">
                    <Bot className="h-4 w-4 text-[#9400FF]" />
                    Ask AI Health Assistant
                  </span>
                  <ArrowRight className="h-3.5 w-3.5 text-purple-400" />
                </Link>
                <Link
                  href="/patient/consents"
                  className="flex items-center justify-between rounded-xl border border-purple-200/80 bg-white/80 px-3 py-2.5 font-medium text-[#2E1065] hover:bg-purple-50"
                >
                  <span className="flex items-center gap-2">
                    <ShieldCheck className="h-4 w-4 text-emerald-700" />
                    Manage Consent & Privacy
                  </span>
                  <ArrowRight className="h-3.5 w-3.5 text-purple-400" />
                </Link>
                <Link
                  href="/patient/emergency"
                  className="flex items-center justify-between rounded-xl border border-red-200 bg-red-50/60 px-3 py-2.5 font-semibold text-red-800 hover:bg-red-50"
                >
                  <span className="flex items-center gap-2">
                    <Siren className="h-4 w-4 text-red-600" />
                    Emergency Profile & SOS Card
                  </span>
                  <ArrowRight className="h-3.5 w-3.5 text-red-400" />
                </Link>
              </div>
            </SectionCard>

            <AiInsightCard
              title="Health Intelligence Companion"
              description="Review read-only health posture insights or ask questions grounded in your persisted records."
              href="/patient/assistant"
              ctaLabel="Open AI Care"
            />

            <BoundaryNotice
              tone="info"
              title="Privacy & Consent Protection"
              message="Your clinical records are isolated strictly to your verified account and authorized clinical encounters."
            />
          </div>
        </div>
      </div>
    </WorkspaceErrorBoundary>
  );
}
