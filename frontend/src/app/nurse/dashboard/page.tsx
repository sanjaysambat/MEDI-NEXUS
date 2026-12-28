"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import Link from "next/link";
import {
  Activity,
  AlertTriangle,
  BedDouble,
  Building2,
  CalendarDays,
  CheckSquare,
  FlaskConical,
  Pill,
  RefreshCw,
  Users,
} from "lucide-react";
import { nurseService, type NurseShiftSummary, type NursingTask } from "@/services/nurse.service";
import { hospitalService } from "@/services/hospital.service";
import {
  inpatientService,
  type InpatientAdmissionData,
  type WardData,
} from "@/services/inpatient.service";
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
import {
  VioletDonutGauge,
  VioletProgressRow,
} from "@/components/charts/dashboard-visuals";
import type { AppointmentDetail } from "@/types";

export default function NurseDashboardPage() {
  const [summary, setSummary] = useState<NurseShiftSummary | null>(null);
  const [appointments, setAppointments] = useState<AppointmentDetail[]>([]);
  const [tasks, setTasks] = useState<NursingTask[]>([]);
  const [wards, setWards] = useState<WardData[]>([]);
  const [admissions, setAdmissions] = useState<InpatientAdmissionData[]>([]);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);

  const loadData = useCallback(async () => {
    try {
      const [sumRes, apptRes, labRes, admRes, hospRes] = await Promise.allSettled([
        nurseService.getShiftSummary(),
        nurseService.getShiftAppointments(),
        nurseService.getLabOrders(),
        inpatientService.listAdmissions(),
        hospitalService.list({ limit: 5 }),
      ]);

      if (sumRes.status === "fulfilled") setSummary(sumRes.value);
      if (apptRes.status === "fulfilled") setAppointments(apptRes.value);
      if (admRes.status === "fulfilled") setAdmissions(Array.isArray(admRes.value) ? admRes.value : []);

      const appts = apptRes.status === "fulfilled" ? apptRes.value : [];
      const labs = labRes.status === "fulfilled" ? labRes.value : [];
      setTasks(nurseService.deriveShiftTasks(appts, labs));

      if (hospRes.status === "fulfilled" && Array.isArray(hospRes.value)) {
        const wardLists = await Promise.all(
          hospRes.value.map((h) => inpatientService.listWards({ hospitalId: h.id })),
        );
        setWards(wardLists.flat());
      }
    } catch {
      // Handled safely via empty states
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  }, []);

  useEffect(() => {
    loadData();
  }, [loadData]);

  const handleRefresh = () => {
    setRefreshing(true);
    void loadData();
  };

  const bedTotals = useMemo(() => {
    const capacity = wards.reduce((acc, w) => acc + (w.capacity || 0), 0);
    const occupied = wards.reduce((acc, w) => acc + (w.occupiedBeds || 0), 0);
    const available = wards.reduce((acc, w) => acc + (w.availableBeds || 0), 0);
    return { capacity, occupied, available };
  }, [wards]);

  const taskColumns: TableColumn<NursingTask>[] = [
    {
      key: "title",
      header: "Bedside / Clinical Task",
      sortValue: (t) => t.title,
      render: (t) => (
        <div>
          <p className="font-semibold text-slate-900">{t.title}</p>
          {t.notes && <p className="text-xs text-slate-500 line-clamp-1">{t.notes}</p>}
        </div>
      ),
    },
    {
      key: "category",
      header: "Category",
      sortValue: (t) => t.category,
      render: (t) => <StatusPill status={t.category} />,
    },
    {
      key: "priority",
      header: "Priority",
      sortValue: (t) => t.priority,
      render: (t) => <StatusPill status={t.priority} />,
    },
    {
      key: "status",
      header: "Queue Status",
      render: (t) => <StatusPill status={t.status} />,
    },
  ];

  return (
    <WorkspaceErrorBoundary fallbackTitle="Nursing station dashboard could not be rendered">
      <div className="space-y-6">
        <PageHeader
          eyebrow="Inpatient & Bedside Care Unit"
          title="Nursing Station Overview"
          subtitle="Monitor ward occupancy, coordinate bedside vitals intake, track specimen collections, and review clinical alerts."
          breadcrumbs={[
            { label: "Nurse Portal", href: "/nurse/dashboard" },
            { label: "Unit Overview" },
          ]}
          actions={
            <>
              <button
                type="button"
                onClick={handleRefresh}
                disabled={refreshing}
                className="btn-secondary gap-1.5 text-xs"
              >
                <RefreshCw className={`h-3.5 w-3.5 ${refreshing ? "animate-spin" : ""}`} />
                Refresh Shift
              </button>
              <Link href="/nurse/vitals" className="btn-primary gap-1.5 text-xs">
                <Activity className="h-3.5 w-3.5" />
                Record Patient Vitals
              </Link>
            </>
          }
        />

        <BoundaryNotice
          tone="warning"
          title="Backend Role & Nursing Persistence Boundary"
          message="NURSE is not yet in PostgreSQL's Role enum (pending migration 0016). While POST /api/v1/vitals anticipates 'NURSE', inpatient ward/bed mutations require DOCTOR/HOSPITAL_ADMIN/SYSTEM_ADMIN, and dedicated nursing MAR & shift-handover tables are not yet implemented."
        />

        {/* Unit Workload KPI Cards */}
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
          <KpiCard
            label="Ward Bed Census"
            value={`${bedTotals.occupied} / ${bedTotals.capacity}`}
            detail={`${wards.length} ward(s) · ${bedTotals.available} available`}
            icon={BedDouble}
            tone="info"
            loading={loading}
          />
          <KpiCard
            label="Active Inpatients"
            value={admissions.filter((a) => a.status === "ADMITTED" || a.status === "TRANSFERRED").length}
            detail={`${appointments.length} today clinical encounter(s)`}
            icon={Users}
            tone="ok"
            href="/nurse/patients"
            loading={loading}
          />
          <KpiCard
            label="Shift Care Tasks"
            value={tasks.length}
            detail="Derived from active encounters & lab orders"
            icon={CheckSquare}
            tone={tasks.length > 0 ? "warn" : "neutral"}
            href="/nurse/tasks"
            loading={loading}
          />
          <KpiCard
            label="Pending Lab Specimens"
            value={summary?.pendingLabOrdersCount ?? 0}
            detail={`${summary?.activePrescriptionsCount ?? 0} active prescriptions to review`}
            icon={FlaskConical}
            tone="neutral"
            href="/nurse/lab-results"
            loading={loading}
          />
        </div>

        <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
          {/* Left 8 Cols: Derived Shift Tasks + Ward Census */}
          <div className="space-y-6 lg:col-span-8">
            <EnterpriseDataTable
              title="Derived Bedside Care & Specimen Tasks"
              subtitle="Read-derived deterministically from live appointments and diagnostic laboratory orders"
              rows={tasks}
              columns={taskColumns}
              rowKey={(t) => t.id}
              searchPlaceholder="Search shift tasks..."
              searchFilter={(t, q) => t.title.toLowerCase().includes(q)}
              filterOptions={[
                { label: "Vitals", value: "VITALS" },
                { label: "Specimen", value: "SPECIMEN" },
              ]}
              filterPredicate={(t, f) => t.category === f}
              pageSize={6}
              loading={loading}
              emptyTitle="No pending shift intake or specimen tasks"
              emptyBody="New appointments and ordered diagnostic requisitions appear here automatically."
            />

            <SectionCard
              title="Configured Hospital Wards & Occupancy"
              subtitle="Live ward telemetry from /api/v1/inpatient/wards (read-only view)"
            >
              {wards.length === 0 ? (
                <p className="text-xs text-[#6B5B8E]">
                  No inpatient wards returned for your active scope. Ward configuration is managed by Hospital Admin.
                </p>
              ) : (
                <div className="flex flex-col gap-5 sm:flex-row sm:items-center">
                  <VioletDonutGauge
                    percentage={
                      bedTotals.capacity > 0
                        ? Math.round((bedTotals.occupied / bedTotals.capacity) * 100)
                        : 0
                    }
                    centerValue={
                      bedTotals.capacity > 0
                        ? `${Math.round((bedTotals.occupied / bedTotals.capacity) * 100)}%`
                        : "0%"
                    }
                    centerLabel="Occupancy"
                  />
                  <div className="grid flex-1 grid-cols-1 gap-3 sm:grid-cols-2">
                    {wards.slice(0, 6).map((w) => (
                      <div
                        key={w.id}
                        className="rounded-xl border border-purple-200/75 bg-[#FAF7FF] p-3.5 text-xs space-y-2"
                      >
                        <div className="flex items-center justify-between gap-2">
                          <span className="flex items-center gap-1.5 font-semibold text-[#17132B]">
                            <Building2 className="h-3.5 w-3.5 text-[#7000D8]" />
                            {w.name}
                          </span>
                          <StatusPill status={w.wardType} />
                        </div>
                        <VioletProgressRow
                          label={`${w.occupiedBeds} / ${w.capacity} beds`}
                          valueLabel={`${w.availableBeds} free`}
                          percentage={w.capacity > 0 ? Math.round((w.occupiedBeds / w.capacity) * 100) : 0}
                        />
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </SectionCard>
          </div>

          {/* Right 4 Cols: Bedside Quick Actions & Module Links */}
          <div className="space-y-6 lg:col-span-4">
            <SectionCard title="Bedside Workflows">
              <div className="grid grid-cols-1 gap-2 text-xs">
                <Link
                  href="/nurse/vitals"
                  className="flex items-center justify-between rounded-xl border border-purple-200 bg-purple-50/80 px-3 py-2.5 font-semibold text-[#4B0082] hover:bg-purple-100/70"
                >
                  <span className="flex items-center gap-2">
                    <Activity className="h-4 w-4 text-[#7000D8]" />
                    Vitals Monitoring & Intake
                  </span>
                  <span className="text-[11px] font-bold text-[#7000D8]">POST /vitals</span>
                </Link>
                <Link
                  href="/nurse/medications"
                  className="flex items-center justify-between rounded-xl border border-purple-200/80 bg-white/80 px-3 py-2.5 font-medium text-[#2E1065] hover:bg-purple-50"
                >
                  <span className="flex items-center gap-2">
                    <Pill className="h-4 w-4 text-[#9400FF]" />
                    Medication Schedule Review
                  </span>
                  <span className="text-[11px] text-[#6B5B8E]">Read-Only</span>
                </Link>
                <Link
                  href="/nurse/appointments"
                  className="flex items-center justify-between rounded-xl border border-purple-200/80 bg-white/80 px-3 py-2.5 font-medium text-[#2E1065] hover:bg-purple-50"
                >
                  <span className="flex items-center gap-2">
                    <CalendarDays className="h-4 w-4 text-[#5B0BA3]" />
                    Clinical Encounter Queue
                  </span>
                </Link>
                <Link
                  href="/nurse/alerts"
                  className="flex items-center justify-between rounded-xl border border-red-200 bg-red-50/60 px-3 py-2.5 font-semibold text-red-800 hover:bg-red-50"
                >
                  <span className="flex items-center gap-2">
                    <AlertTriangle className="h-4 w-4 text-red-600" />
                    Clinical Safety Alerts
                  </span>
                </Link>
              </div>
            </SectionCard>

            <BoundaryNotice
              tone="neutral"
              title="Nursing Care Plans & Shift Handover"
              message="Dedicated persisted Nursing Assessments, MAR administration logs, and Shift Handover schemas are not yet connected in PostgreSQL 0011 and are marked unavailable rather than simulated."
            />
          </div>
        </div>
      </div>
    </WorkspaceErrorBoundary>
  );
}
