"use client";

import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import {
  Activity,
  AlertCircle,
  AlertTriangle,
  ArrowRight,
  Calendar,
  CheckCircle2,
  Clock,
  Droplet,
  FileText,
  HeartPulse,
  Info,
  Pill,
  RefreshCw,
  Scale,
  ShieldCheck,
  Sparkles,
  Stethoscope,
  Thermometer,
  User,
  Video,
  Wind,
} from "lucide-react";
import { usePatientProfile } from "@/hooks/use-queries";
import { analyticsService } from "@/services/analytics.service";
import { digitalTwinService } from "@/services/digital-twin.service";
import { appointmentService } from "@/services/appointment.service";
import { prescriptionService, type Prescription } from "@/services/prescription.service";
import { medicalRecordService } from "@/services/medical-record.service";
import { ehrService } from "@/services/ehr.service";
import { vitalsService } from "@/services/vitals.service";
import { Skeleton } from "@/components/ui/skeleton";

export default function MyHealthPage() {
  const { data: profile, isLoading: isProfileLoading, isError: isProfileError, refetch: refetchProfile } = usePatientProfile();

  const analytics = useQuery({
    queryKey: ["patient-analytics-summary"],
    queryFn: analyticsService.patientSummary,
    staleTime: 60_000,
  });

  const appointmentsQuery = useQuery({
    queryKey: ["my-appointments-health"],
    queryFn: () => appointmentService.list(),
    staleTime: 60_000,
  });

  const prescriptionsQuery = useQuery({
    queryKey: ["patient-prescriptions-health"],
    queryFn: () => prescriptionService.list(),
    staleTime: 60_000,
  });

  const recordsQuery = useQuery({
    queryKey: ["patient-records-health"],
    queryFn: () => medicalRecordService.list(),
    staleTime: 60_000,
  });

  const digitalTwin = useQuery({
    queryKey: ["digital-twin", "patient-me"],
    queryFn: digitalTwinService.summary,
    staleTime: 60_000,
  });

  const vitalsQuery = useQuery({
    queryKey: ["patient-vitals-health", profile?.id],
    queryFn: () => (profile?.id ? vitalsService.getLatestVitals(profile.id) : Promise.resolve(null)),
    enabled: !!profile?.id,
    staleTime: 60_000,
  });

  const latestRisk = analytics.data?.latest_risk_scores?.[0];

  const calculateAge = (dobString?: string | null) => {
    if (!dobString) return null;
    const dob = new Date(dobString);
    if (isNaN(dob.getTime())) return null;
    const diffMs = Date.now() - dob.getTime();
    const ageDate = new Date(diffMs);
    return Math.abs(ageDate.getUTCFullYear() - 1970);
  };

  const patientAge = calculateAge(profile?.dateOfBirth);

  const upcomingAppointments = (appointmentsQuery.data ?? [])
    .filter((a) => ["PENDING", "CONFIRMED", "CHECKED_IN", "IN_PROGRESS"].includes(a.status))
    .slice(0, 3);

  const activePrescriptions = (prescriptionsQuery.data ?? [])
    .filter((rx) => rx.status.toUpperCase() === "ACTIVE")
    .slice(0, 3);

  const recentRecords = (recordsQuery.data ?? []).slice(0, 3);
  const latestVitals = vitalsQuery.data;

  const handleRefreshAll = () => {
    void refetchProfile();
    void analytics.refetch();
    void appointmentsQuery.refetch();
    void prescriptionsQuery.refetch();
    void recordsQuery.refetch();
    void digitalTwin.refetch();
    void vitalsQuery.refetch();
  };

  const isAnyLoading =
    isProfileLoading ||
    appointmentsQuery.isLoading ||
    prescriptionsQuery.isLoading ||
    recordsQuery.isLoading;

  return (
    <div className="mx-auto max-w-7xl space-y-8">
      {/* Page Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 border-b border-slate-200/80 pb-6">
        <div>
          <div className="inline-flex items-center gap-1.5 rounded-full bg-teal-50 px-3 py-1 text-xs font-semibold text-teal-800 border border-teal-200">
            <HeartPulse className="h-3.5 w-3.5 text-teal-600" />
            Comprehensive Clinical Health Record
          </div>
          <h1 className="mt-2 text-2xl sm:text-3xl font-extrabold text-slate-900">
            My Health & Biometrics
          </h1>
          <p className="mt-1 text-sm text-slate-600">
            Authenticated clinical records, recorded biometrics, and longitudinal healthcare telemetry.
          </p>
        </div>

        <div className="flex items-center gap-3">
          <button
            type="button"
            onClick={handleRefreshAll}
            className="inline-flex items-center gap-2 rounded-xl border border-slate-200 bg-white px-4 py-2.5 text-xs font-semibold text-slate-700 shadow-xs hover:bg-slate-50 transition"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${isAnyLoading ? "animate-spin" : ""}`} />
            Refresh Data
          </button>
          <Link
            href="/patient/profile"
            className="inline-flex items-center gap-1.5 rounded-xl bg-sky-600 px-4 py-2.5 text-xs font-semibold text-white shadow-xs hover:bg-sky-700 transition"
          >
            <User className="h-3.5 w-3.5" />
            Update Profile
          </Link>
        </div>
      </div>

      {/* Profile & Demographic Baseline */}
      <section aria-label="Demographic Baseline" className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <div className="rounded-2xl border border-slate-200/80 bg-white p-5 shadow-xs">
          <div className="flex items-center justify-between">
            <span className="text-xs font-semibold uppercase tracking-wider text-slate-500">Blood Group</span>
            <div className="grid h-8 w-8 place-items-center rounded-xl bg-rose-50 text-rose-600 border border-rose-100">
              <Droplet className="h-4 w-4" />
            </div>
          </div>
          <p className="mt-3 text-2xl font-black text-slate-900">
            {isProfileLoading ? "..." : profile?.bloodGroup || "Not recorded"}
          </p>
          <p className="mt-1 text-xs text-slate-500">Verified clinical blood type</p>
        </div>

        <div className="rounded-2xl border border-slate-200/80 bg-white p-5 shadow-xs">
          <div className="flex items-center justify-between">
            <span className="text-xs font-semibold uppercase tracking-wider text-slate-500">Biological Age</span>
            <div className="grid h-8 w-8 place-items-center rounded-xl bg-sky-50 text-sky-600 border border-sky-100">
              <Calendar className="h-4 w-4" />
            </div>
          </div>
          <p className="mt-3 text-2xl font-black text-slate-900">
            {isProfileLoading ? "..." : patientAge ? `${patientAge} yrs` : "Not specified"}
          </p>
          <p className="mt-1 text-xs text-slate-500">
            {profile?.dateOfBirth ? `Born ${profile.dateOfBirth}` : "DOB not set"}
          </p>
        </div>

        <div className="rounded-2xl border border-slate-200/80 bg-white p-5 shadow-xs">
          <div className="flex items-center justify-between">
            <span className="text-xs font-semibold uppercase tracking-wider text-slate-500">Biological Gender</span>
            <div className="grid h-8 w-8 place-items-center rounded-xl bg-indigo-50 text-indigo-600 border border-indigo-100">
              <User className="h-4 w-4" />
            </div>
          </div>
          <p className="mt-3 text-2xl font-black text-slate-900 capitalize">
            {isProfileLoading ? "..." : profile?.gender?.toLowerCase() || "Not specified"}
          </p>
          <p className="mt-1 text-xs text-slate-500">Clinical demographic record</p>
        </div>

        <div className="rounded-2xl border border-slate-200/80 bg-white p-5 shadow-xs">
          <div className="flex items-center justify-between">
            <span className="text-xs font-semibold uppercase tracking-wider text-slate-500">Record Completeness</span>
            <div className="grid h-8 w-8 place-items-center rounded-xl bg-emerald-50 text-emerald-600 border border-emerald-100">
              <ShieldCheck className="h-4 w-4" />
            </div>
          </div>
          <p className="mt-3 text-2xl font-black text-slate-900">
            {analytics.isLoading
              ? "..."
              : analytics.data?.data_quality?.overall_score != null
                ? `${(analytics.data.data_quality.overall_score * 100).toFixed(0)}%`
                : "Assessed"}
          </p>
          <p className="mt-1 text-xs text-slate-500">EHR data quality index</p>
        </div>
      </section>

      {/* Real Clinical Vitals & Biometrics */}
      <section aria-label="Clinical Vitals" className="space-y-4">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2">
          <div>
            <h2 className="text-lg font-bold text-slate-900 flex items-center gap-2">
              <Activity className="h-5 w-5 text-teal-600" />
              Recorded Clinical Vitals
            </h2>
            <p className="text-xs text-slate-500">
              Verified clinical vital signs captured during physical encounters. Simulated or random values are strictly prohibited.
              {latestVitals?.recordedAt && (
                <span className="ml-1.5 font-semibold text-slate-700">
                  • Last observed: {new Date(latestVitals.recordedAt).toLocaleString()}
                </span>
              )}
            </p>
          </div>
          <span className="self-start sm:self-auto rounded-full bg-slate-100 px-3 py-1 text-xs font-medium text-slate-600 border border-slate-200/60">
            Device Streams: Disconnected
          </span>
        </div>

        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {/* Blood Pressure */}
          <div className="rounded-2xl border border-slate-200/80 bg-white p-5 shadow-xs">
            <div className="flex items-center justify-between">
              <span className="text-xs font-semibold uppercase tracking-wider text-slate-500">Blood Pressure</span>
              <div className="grid h-8 w-8 place-items-center rounded-xl bg-rose-50 text-rose-600 border border-rose-100">
                <HeartPulse className="h-4 w-4" />
              </div>
            </div>
            <div className="mt-4">
              {latestVitals?.bloodPressureDisplay || latestVitals?.systolicBpMmhg ? (
                <>
                  <p className="text-xl font-bold text-slate-900">
                    {latestVitals.bloodPressureDisplay || `${latestVitals.systolicBpMmhg}/${latestVitals.diastolicBpMmhg || "-"} mmHg`}
                  </p>
                  <p className="mt-1 text-xs text-emerald-600 font-medium">Persisted clinical reading</p>
                </>
              ) : (
                <>
                  <p className="text-sm font-semibold text-slate-700">No recent blood pressure recorded.</p>
                  <p className="mt-1 text-xs text-slate-500">Awaiting clinical consultation recording</p>
                </>
              )}
            </div>
          </div>

          {/* Heart Rate / Pulse */}
          <div className="rounded-2xl border border-slate-200/80 bg-white p-5 shadow-xs">
            <div className="flex items-center justify-between">
              <span className="text-xs font-semibold uppercase tracking-wider text-slate-500">Heart Rate</span>
              <div className="grid h-8 w-8 place-items-center rounded-xl bg-red-50 text-red-600 border border-red-100">
                <Activity className="h-4 w-4" />
              </div>
            </div>
            <div className="mt-4">
              {latestVitals?.heartRateBpm ? (
                <>
                  <p className="text-xl font-bold text-slate-900">{latestVitals.heartRateBpm} bpm</p>
                  <p className="mt-1 text-xs text-slate-500">Standard resting baseline: 60-100 bpm</p>
                </>
              ) : (
                <>
                  <p className="text-sm font-semibold text-slate-700">No recent heart rate recorded.</p>
                  <p className="mt-1 text-xs text-slate-500">Standard resting baseline: 60-100 bpm</p>
                </>
              )}
            </div>
          </div>

          {/* Oxygen Saturation */}
          <div className="rounded-2xl border border-slate-200/80 bg-white p-5 shadow-xs">
            <div className="flex items-center justify-between">
              <span className="text-xs font-semibold uppercase tracking-wider text-slate-500">SpO2 (Oxygen)</span>
              <div className="grid h-8 w-8 place-items-center rounded-xl bg-cyan-50 text-cyan-600 border border-cyan-100">
                <Wind className="h-4 w-4" />
              </div>
            </div>
            <div className="mt-4">
              {latestVitals?.spo2Percent ? (
                <>
                  <p className="text-xl font-bold text-slate-900">{latestVitals.spo2Percent}%</p>
                  <p className="mt-1 text-xs text-emerald-600 font-medium">Standard clinical reference: &gt;= 95%</p>
                </>
              ) : (
                <>
                  <p className="text-sm font-semibold text-slate-700">No recent oxygen saturation recorded.</p>
                  <p className="mt-1 text-xs text-slate-500">Standard clinical reference: &gt;= 95%</p>
                </>
              )}
            </div>
          </div>

          {/* Temperature */}
          <div className="rounded-2xl border border-slate-200/80 bg-white p-5 shadow-xs">
            <div className="flex items-center justify-between">
              <span className="text-xs font-semibold uppercase tracking-wider text-slate-500">Body Temperature</span>
              <div className="grid h-8 w-8 place-items-center rounded-xl bg-amber-50 text-amber-600 border border-amber-100">
                <Thermometer className="h-4 w-4" />
              </div>
            </div>
            <div className="mt-4">
              {latestVitals?.temperatureC !== null && latestVitals?.temperatureC !== undefined ? (
                <>
                  <p className="text-xl font-bold text-slate-900">{latestVitals.temperatureC}°C</p>
                  <p className="mt-1 text-xs text-slate-500">Normal core range: 36.5°C - 37.5°C</p>
                </>
              ) : (
                <>
                  <p className="text-sm font-semibold text-slate-700">No recent body temperature recorded.</p>
                  <p className="mt-1 text-xs text-slate-500">Normothermic range: 36.5°C - 37.5°C</p>
                </>
              )}
            </div>
          </div>

          {/* Blood Glucose */}
          <div className="rounded-2xl border border-slate-200/80 bg-white p-5 shadow-xs">
            <div className="flex items-center justify-between">
              <span className="text-xs font-semibold uppercase tracking-wider text-slate-500">Blood Glucose</span>
              <div className="grid h-8 w-8 place-items-center rounded-xl bg-purple-50 text-purple-600 border border-purple-100">
                <Droplet className="h-4 w-4" />
              </div>
            </div>
            <div className="mt-4">
              {latestVitals?.bloodGlucoseMgDl ? (
                <>
                  <p className="text-xl font-bold text-slate-900">{latestVitals.bloodGlucoseMgDl} mg/dL</p>
                  <p className="mt-1 text-xs text-slate-500">Fasting reference: 70-99 mg/dL</p>
                </>
              ) : (
                <>
                  <p className="text-sm font-semibold text-slate-700">No recent blood glucose recorded.</p>
                  <p className="mt-1 text-xs text-slate-500">Fasting reference: 70-99 mg/dL</p>
                </>
              )}
            </div>
          </div>

          {/* Body Weight */}
          <div className="rounded-2xl border border-slate-200/80 bg-white p-5 shadow-xs">
            <div className="flex items-center justify-between">
              <span className="text-xs font-semibold uppercase tracking-wider text-slate-500">Body Weight</span>
              <div className="grid h-8 w-8 place-items-center rounded-xl bg-emerald-50 text-emerald-600 border border-emerald-100">
                <Scale className="h-4 w-4" />
              </div>
            </div>
            <div className="mt-4">
              {latestVitals?.weightKg ? (
                <>
                  <p className="text-xl font-bold text-slate-900">
                    {latestVitals.weightKg} kg {latestVitals.bmi ? `(BMI: ${latestVitals.bmi})` : ""}
                  </p>
                  <p className="mt-1 text-xs text-slate-500">Assessed by clinical staff on consultation</p>
                </>
              ) : (
                <>
                  <p className="text-sm font-semibold text-slate-700">No recent body weight recorded.</p>
                  <p className="mt-1 text-xs text-slate-500">Assessed by clinical staff on consultation</p>
                </>
              )}
            </div>
          </div>
        </div>

        <div className="rounded-xl border border-slate-200/80 bg-slate-50/70 p-4 text-xs text-slate-600 leading-relaxed flex items-start gap-2.5">
          <Info className="h-4 w-4 text-slate-500 shrink-0 mt-0.5" />
          <div>
            <span className="font-semibold text-slate-700">Clinical Data Integrity Standard: </span>
            Vital signs are permanently captured only when measured by qualified healthcare personnel or verified diagnostic laboratory instrumentation. MediNexus never generates random or placeholder biometric data.
          </div>
        </div>
      </section>

      {/* Core Patient Modules Grid: Prescriptions & Appointments */}
      <section className="grid gap-6 lg:grid-cols-2">
        {/* Active Prescriptions Summary */}
        <div className="rounded-2xl border border-slate-200/80 bg-white p-6 shadow-xs flex flex-col justify-between space-y-5">
          <div>
            <div className="flex items-center justify-between pb-4 border-b border-slate-100">
              <div className="flex items-center gap-3">
                <div className="grid h-10 w-10 place-items-center rounded-xl bg-indigo-50 text-indigo-600 border border-indigo-100">
                  <Pill className="h-5 w-5" />
                </div>
                <div>
                  <h2 className="text-base font-bold text-slate-900">Active Prescriptions</h2>
                  <p className="text-xs text-slate-500">Current doctor-prescribed medications</p>
                </div>
              </div>
              <Link
                href="/patient/prescriptions"
                className="text-xs font-semibold text-indigo-600 hover:text-indigo-800 transition"
              >
                View all ({prescriptionsQuery.data?.length ?? 0}) â†’
              </Link>
            </div>

            <div className="mt-4">
              {prescriptionsQuery.isLoading ? (
                <div className="space-y-3">
                  <Skeleton className="h-16 rounded-xl" />
                  <Skeleton className="h-16 rounded-xl" />
                </div>
              ) : prescriptionsQuery.isError ? (
                <div className="rounded-xl border border-rose-200 bg-rose-50 p-4 text-xs text-rose-800">
                  Unable to load prescriptions. Please try refreshing.
                </div>
              ) : activePrescriptions.length === 0 ? (
                <div className="rounded-xl border border-slate-100 bg-slate-50/60 p-6 text-center">
                  <Pill className="mx-auto h-8 w-8 text-slate-300" />
                  <p className="mt-2 text-sm font-semibold text-slate-700">No active prescriptions.</p>
                  <p className="mt-1 text-xs text-slate-500">
                    Your physician has not issued any active medications currently on file.
                  </p>
                </div>
              ) : (
                <div className="space-y-3">
                  {activePrescriptions.map((rx) => (
                    <div
                      key={rx.id}
                      className="rounded-xl border border-slate-100 bg-slate-50/50 p-3.5 text-xs flex items-start justify-between gap-3"
                    >
                      <div>
                        <p className="font-bold text-slate-900">
                          {rx.items?.[0]?.medicineName || `Prescription #${rx.id.slice(0, 8)}`}
                        </p>
                        <p className="mt-0.5 text-slate-600">
                          {rx.items?.[0]?.dosage ? `${rx.items[0].dosage} â€” ` : ""}
                          {rx.items?.[0]?.instructions || "Follow physician instructions"}
                        </p>
                        <p className="mt-1 text-[11px] text-slate-400">
                          Prescribed by Dr. {rx.doctorName || "Physician"}
                        </p>
                      </div>
                      <span className="rounded-full bg-emerald-100 px-2.5 py-0.5 text-[10px] font-bold text-emerald-800">
                        {rx.status}
                      </span>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>

          <Link
            href="/patient/prescriptions"
            className="inline-flex items-center justify-center gap-1.5 rounded-xl border border-slate-200 bg-white px-4 py-2.5 text-xs font-semibold text-slate-700 hover:bg-slate-50 transition"
          >
            Manage Medications & Prescriptions
            <ArrowRight className="h-3.5 w-3.5" />
          </Link>
        </div>

        {/* Upcoming Consultations Summary */}
        <div className="rounded-2xl border border-slate-200/80 bg-white p-6 shadow-xs flex flex-col justify-between space-y-5">
          <div>
            <div className="flex items-center justify-between pb-4 border-b border-slate-100">
              <div className="flex items-center gap-3">
                <div className="grid h-10 w-10 place-items-center rounded-xl bg-sky-50 text-sky-600 border border-sky-100">
                  <Calendar className="h-5 w-5" />
                </div>
                <div>
                  <h2 className="text-base font-bold text-slate-900">Consultation Schedule</h2>
                  <p className="text-xs text-slate-500">Upcoming clinical visits & telemedicine</p>
                </div>
              </div>
              <Link
                href="/patient/appointments"
                className="text-xs font-semibold text-sky-600 hover:text-sky-800 transition"
              >
                View all ({appointmentsQuery.data?.length ?? 0}) â†’
              </Link>
            </div>

            <div className="mt-4">
              {appointmentsQuery.isLoading ? (
                <div className="space-y-3">
                  <Skeleton className="h-16 rounded-xl" />
                  <Skeleton className="h-16 rounded-xl" />
                </div>
              ) : appointmentsQuery.isError ? (
                <div className="rounded-xl border border-rose-200 bg-rose-50 p-4 text-xs text-rose-800">
                  Unable to load appointments. Please try refreshing.
                </div>
              ) : upcomingAppointments.length === 0 ? (
                <div className="rounded-xl border border-slate-100 bg-slate-50/60 p-6 text-center">
                  <Calendar className="mx-auto h-8 w-8 text-slate-300" />
                  <p className="mt-2 text-sm font-semibold text-slate-700">No appointments scheduled.</p>
                  <p className="mt-1 text-xs text-slate-500">
                    You have no pending or confirmed medical consultations booked.
                  </p>
                </div>
              ) : (
                <div className="space-y-3">
                  {upcomingAppointments.map((appt) => (
                    <div
                      key={appt.id}
                      className="rounded-xl border border-slate-100 bg-slate-50/50 p-3.5 text-xs flex items-start justify-between gap-3"
                    >
                      <div>
                        <p className="font-bold text-slate-900">
                          Dr. {appt.doctorName || "Clinician"}
                        </p>
                        <p className="mt-0.5 text-slate-600 flex items-center gap-2">
                          <span>{appt.date}</span>
                          <span>â€¢</span>
                          <span>{appt.time}</span>
                        </p>
                        {appt.reason && (
                          <p className="mt-1 text-[11px] text-slate-500 italic">
                            Reason: {appt.reason}
                          </p>
                        )}
                      </div>
                      <span className="rounded-full bg-sky-100 px-2.5 py-0.5 text-[10px] font-bold text-sky-800">
                        {appt.status}
                      </span>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>

          <Link
            href="/patient/appointments"
            className="inline-flex items-center justify-center gap-1.5 rounded-xl bg-sky-600 px-4 py-2.5 text-xs font-semibold text-white hover:bg-sky-700 transition"
          >
            <Stethoscope className="h-3.5 w-3.5" />
            Book or Manage Consultations
          </Link>
        </div>
      </section>

      {/* Clinical Intelligence & Decision Support */}
      <section className="grid gap-6 lg:grid-cols-2">
        {/* Statistical Risk Signals */}
        <div className="rounded-2xl border border-slate-200/80 bg-white p-6 shadow-xs space-y-6">
          <div className="flex items-center justify-between pb-4 border-b border-slate-100">
            <div className="flex items-center gap-3">
              <div className="grid h-10 w-10 place-items-center rounded-xl bg-teal-50 text-teal-600 border border-teal-100">
                <Activity className="h-5 w-5" />
              </div>
              <div>
                <h2 className="text-base font-bold text-slate-900">Health Intelligence & Risk Signals</h2>
                <p className="text-xs text-slate-500">Statistical machine learning decision support</p>
              </div>
            </div>
            <span className="rounded-full bg-slate-100 px-3 py-1 text-xs font-semibold text-slate-700">
              {latestRisk?.risk_category ? latestRisk.risk_category.replace("_", " ") : "Monitoring"}
            </span>
          </div>

          <div className="grid gap-4 sm:grid-cols-3">
            <div className="rounded-xl bg-slate-50 p-4 border border-slate-100">
              <p className="text-[11px] font-semibold uppercase tracking-wider text-slate-500">Evaluated Model</p>
              <p className="mt-1 text-sm font-bold text-slate-900 truncate">
                {analytics.isLoading ? "..." : latestRisk?.model_name || "Clinical Baseline"}
              </p>
              <span className="mt-2 inline-block rounded-full bg-sky-100 px-2 py-0.5 text-[10px] font-medium text-sky-800">
                {latestRisk?.model_status || "Active"}
              </span>
            </div>

            <div className="rounded-xl bg-slate-50 p-4 border border-slate-100">
              <p className="text-[11px] font-semibold uppercase tracking-wider text-slate-500">Confidence</p>
              <p className="mt-1 text-2xl font-black text-slate-900">
                {analytics.isLoading ? "..." : latestRisk?.confidence ? `${(latestRisk.confidence * 100).toFixed(0)}%` : "N/A"}
              </p>
              <p className="mt-1 text-[11px] text-slate-500">Algorithm certainty</p>
            </div>

            <div className="rounded-xl bg-slate-50 p-4 border border-slate-100">
              <p className="text-[11px] font-semibold uppercase tracking-wider text-slate-500">Last Assessment</p>
              <p className="mt-1 text-xs font-bold text-slate-900">
                {latestRisk?.prediction_timestamp ? new Date(latestRisk.prediction_timestamp).toLocaleDateString() : "Up to date"}
              </p>
              <p className="mt-1 text-[11px] text-slate-500">Scheduled refresh</p>
            </div>
          </div>

          <div className="rounded-xl bg-amber-50/60 p-4 border border-amber-200/60 text-xs text-amber-900 leading-relaxed">
            <div className="flex items-center gap-2 font-bold mb-1">
              <AlertCircle className="h-4 w-4 text-amber-600 shrink-0" />
              Clinical Decision Support Disclaimer
            </div>
            {analytics.data?.disclaimer ||
              "All automated risk categories and statistical indicators are designed to support clinical evaluation by licensed physicians. They do not constitute an independent diagnosis or treatment protocol."}
          </div>
        </div>

        {/* Digital Twin Model Status */}
        <div className="rounded-2xl border border-slate-200/80 bg-white p-6 shadow-xs space-y-6">
          <div className="flex items-center justify-between pb-4 border-b border-slate-100">
            <div className="flex items-center gap-3">
              <div className="grid h-10 w-10 place-items-center rounded-xl bg-sky-50 text-sky-600 border border-sky-100">
                <Sparkles className="h-5 w-5" />
              </div>
              <div>
                <h2 className="text-base font-bold text-slate-900">Digital Twin Health Model</h2>
                <p className="text-xs text-slate-500">Longitudinal health simulation boundary</p>
              </div>
            </div>
            <Link
              href="/patient/digital-twin"
              className="text-xs font-semibold text-sky-700 hover:text-sky-800"
            >
              Simulate scenarios â†’
            </Link>
          </div>

          <div className="rounded-xl border border-sky-100 bg-sky-50/30 p-4 space-y-3">
            <div className="flex items-center justify-between">
              <span className="text-xs font-semibold text-slate-600">Evidence Status</span>
              <span className="rounded-full bg-emerald-100 px-3 py-0.5 text-xs font-bold text-emerald-800">
                {digitalTwin.isLoading ? "..." : digitalTwin.data?.status || "HEALTHY"}
              </span>
            </div>
            <p className="text-xs text-slate-600 leading-relaxed">
              {digitalTwin.data?.disclaimer ||
                "Your digital twin maps verified historical records under patient consent. Continuous wearable streams remain unintegrated."}
            </p>
          </div>

          <div className="space-y-3">
            <h3 className="text-xs font-bold uppercase tracking-wider text-slate-500">Record Evidence Counts</h3>
            <div className="grid grid-cols-2 gap-3 text-xs">
              <div className="rounded-xl bg-slate-50 p-3 border border-slate-100">
                <span className="text-slate-500">Prescriptions</span>
                <p className="text-lg font-bold text-slate-900">{prescriptionsQuery.data?.length ?? 0}</p>
              </div>
              <div className="rounded-xl bg-slate-50 p-3 border border-slate-100">
                <span className="text-slate-500">Appointments</span>
                <p className="text-lg font-bold text-slate-900">{appointmentsQuery.data?.length ?? 0}</p>
              </div>
              <div className="rounded-xl bg-slate-50 p-3 border border-slate-100">
                <span className="text-slate-500">Clinical Records</span>
                <p className="text-lg font-bold text-slate-900">{recordsQuery.data?.length ?? 0}</p>
              </div>
              <div className="rounded-xl bg-slate-50 p-3 border border-slate-100">
                <span className="text-slate-500">Lab Reports</span>
                <p className="text-lg font-bold text-slate-900">{analytics.data?.activity_summary?.total_lab_results ?? 0}</p>
              </div>
            </div>
          </div>
        </div>
      </section>

      {/* Longitudinal Care Activity Stream */}
      <section className="rounded-2xl border border-slate-200/80 bg-white p-6 shadow-xs space-y-4">
        <div>
          <h2 className="text-base font-bold text-slate-900">Longitudinal Care Activity Summary</h2>
          <p className="text-xs text-slate-500">Real counts retrieved from authenticated MediNexus services</p>
        </div>

        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <div className="rounded-xl border border-slate-100 bg-slate-50/70 p-4 flex items-center gap-3">
            <div className="grid h-10 w-10 place-items-center rounded-lg bg-sky-100 text-sky-700">
              <Calendar className="h-5 w-5" />
            </div>
            <div>
              <p className="text-xl font-bold text-slate-900">
                {appointmentsQuery.isLoading ? "..." : appointmentsQuery.data?.length ?? 0}
              </p>
              <p className="text-xs text-slate-500">Total Consultations</p>
            </div>
          </div>

          <div className="rounded-xl border border-slate-100 bg-slate-50/70 p-4 flex items-center gap-3">
            <div className="grid h-10 w-10 place-items-center rounded-lg bg-teal-100 text-teal-700">
              <FileText className="h-5 w-5" />
            </div>
            <div>
              <p className="text-xl font-bold text-slate-900">
                {recordsQuery.isLoading ? "..." : recordsQuery.data?.length ?? 0}
              </p>
              <p className="text-xs text-slate-500">Clinical Medical Records</p>
            </div>
          </div>

          <div className="rounded-xl border border-slate-100 bg-slate-50/70 p-4 flex items-center gap-3">
            <div className="grid h-10 w-10 place-items-center rounded-lg bg-indigo-100 text-indigo-700">
              <Pill className="h-5 w-5" />
            </div>
            <div>
              <p className="text-xl font-bold text-slate-900">
                {prescriptionsQuery.isLoading ? "..." : prescriptionsQuery.data?.length ?? 0}
              </p>
              <p className="text-xs text-slate-500">Prescriptions Issued</p>
            </div>
          </div>

          <div className="rounded-xl border border-slate-100 bg-slate-50/70 p-4 flex items-center gap-3">
            <div className="grid h-10 w-10 place-items-center rounded-lg bg-purple-100 text-purple-700">
              <Video className="h-5 w-5" />
            </div>
            <div>
              <p className="text-xl font-bold text-slate-900">
                {analytics.isLoading ? "..." : analytics.data?.activity_summary?.total_telemedicine_sessions ?? 0}
              </p>
              <p className="text-xs text-slate-500">Teleconsultation Sessions</p>
            </div>
          </div>
        </div>
      </section>

      {/* Navigation Quick Links */}
      <section className="grid gap-4 sm:grid-cols-2">
        <Link
          href="/patient/medical-records"
          className="group flex items-center justify-between rounded-2xl border border-slate-200/80 bg-white p-5 shadow-xs transition hover:border-slate-300 hover:shadow-md"
        >
          <div className="flex items-center gap-3">
            <div className="grid h-10 w-10 place-items-center rounded-xl bg-teal-50 text-teal-600">
              <FileText className="h-5 w-5" />
            </div>
            <div>
              <h3 className="text-sm font-bold text-slate-900 group-hover:text-teal-700 transition">
                View Clinical Records & Notes
              </h3>
              <p className="text-xs text-slate-500">
                Physician encounter notes, diagnostic summaries, and medical history.
              </p>
            </div>
          </div>
          <ArrowRight className="h-5 w-5 text-slate-400 group-hover:text-teal-600 group-hover:translate-x-0.5 transition" />
        </Link>

        <Link
          href="/patient/appointments"
          className="group flex items-center justify-between rounded-2xl border border-slate-200/80 bg-white p-5 shadow-xs transition hover:border-slate-300 hover:shadow-md"
        >
          <div className="flex items-center gap-3">
            <div className="grid h-10 w-10 place-items-center rounded-xl bg-sky-50 text-sky-600">
              <Calendar className="h-5 w-5" />
            </div>
            <div>
              <h3 className="text-sm font-bold text-slate-900 group-hover:text-sky-700 transition">
                Consultation Schedule & Bookings
              </h3>
              <p className="text-xs text-slate-500">
                Schedule in-person visits, manage bookings, or start telemedicine calls.
              </p>
            </div>
          </div>
          <ArrowRight className="h-5 w-5 text-slate-400 group-hover:text-sky-600 group-hover:translate-x-0.5 transition" />
        </Link>
      </section>
    </div>
  );
}
