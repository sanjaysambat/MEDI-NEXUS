"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import {
  Activity,
  Building2,
  FileText,
  KeyRound,
  RefreshCw,
  Siren,
  Truck,
} from "lucide-react";
import {
  paramedicService,
  type FieldAssessmentRecord,
  type ParamedicSummary,
  type PersistedHospitalHandover,
} from "@/services/paramedic.service";
import {
  emergencyService,
  type EmergencyGrant,
  type EmergencyHospital,
} from "@/services/emergency.service";
import {
  AiInsightCard,
  VioletDonutGauge,
  VioletProgressRow,
} from "@/components/charts/dashboard-visuals";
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

export default function ParamedicDashboardPage() {
  const [summary, setSummary] = useState<ParamedicSummary>({
    activeIncidentsCount: 0,
    assignedUnitStatus: "AVAILABLE",
    activeGrantsCount: 0,
    nearbyHospitalsCount: 0,
    verifiedAmbulancesCount: 0,
    shiftStatus: "ON_DUTY",
    disclaimer: "",
  });
  const [assessments, setAssessments] = useState<FieldAssessmentRecord[]>([]);
  const [handovers, setHandovers] = useState<PersistedHospitalHandover[]>([]);
  const [activeGrants, setActiveGrants] = useState<EmergencyGrant[]>([]);
  const [hospitals, setHospitals] = useState<EmergencyHospital[]>([]);
  const [loading, setLoading] = useState(true);

  const loadData = useCallback(async () => {
    setLoading(true);
    try {
      const [sum, assessRes, handRes, grants, hospRes] = await Promise.allSettled([
        paramedicService.getSummary(),
        paramedicService.listFieldAssessments(),
        paramedicService.listHandovers(),
        emergencyService.listGrants(),
        emergencyService.hospitals({ limit: 5 }),
      ]);

      if (sum.status === "fulfilled") setSummary(sum.value);
      if (assessRes.status === "fulfilled") {
        setAssessments(Array.isArray(assessRes.value) ? assessRes.value : []);
      }
      if (handRes.status === "fulfilled") {
        setHandovers(Array.isArray(handRes.value) ? handRes.value : []);
      }
      if (grants.status === "fulfilled") {
        setActiveGrants(grants.value.filter((g) => g.active));
      }
      if (hospRes.status === "fulfilled") setHospitals(hospRes.value.data);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  const pendingHandovers = handovers.filter((h) => h.status === "SUBMITTED");

  const assessmentColumns: TableColumn<FieldAssessmentRecord>[] = [
    {
      key: "incidentReference",
      header: "Incident / Patient",
      sortValue: (a) => a.incidentReference,
      render: (a) => (
        <div>
          <p className="font-semibold text-slate-900">{a.incidentReference}</p>
          <p className="text-xs text-slate-500">
            {a.patientName || a.unidentifiedPatientLabel || "Unidentified Field Patient"}
          </p>
        </div>
      ),
    },
    {
      key: "esiLevel",
      header: "ESI",
      sortValue: (a) => a.esiLevel,
      render: (a) => (
        <StatusPill
          status={`ESI-${a.esiLevel}`}
          tone={a.esiLevel <= 2 ? "danger" : a.esiLevel === 3 ? "warn" : "ok"}
        />
      ),
    },
    {
      key: "complaint",
      header: "Presenting Complaint",
      render: (a) => (
        <span className="text-xs text-slate-700 line-clamp-1">
          {a.presentingComplaint || a.incidentLocation || "Field triage active"}
        </span>
      ),
    },
    {
      key: "status",
      header: "Status",
      render: (a) => <StatusPill status={a.status} />,
    },
    {
      key: "action",
      header: "Continuity",
      align: "right",
      render: () => (
        <Link
          href="/paramedic/triage"
          className="rounded-lg bg-gradient-to-r from-[#4B0082] to-[#7000D8] px-3 py-1.5 text-xs font-semibold text-white shadow-xs hover:brightness-110 transition-all"
        >
          Open Triage
        </Link>
      ),
    },
  ];

  return (
    <WorkspaceErrorBoundary fallbackTitle="Paramedic command console failed to load">
      <div className="space-y-6">
        <PageHeader
          eyebrow="Pre-Hospital EMS & Field Triage"
          title="Paramedic Incident Command"
          subtitle="Manage active field triage records, ESI/ABCDE assessments, break-glass emergency lookups, and SBAR hospital handovers."
          breadcrumbs={[
            { label: "Paramedic EMS", href: "/paramedic/dashboard" },
            { label: "Command Overview" },
          ]}
          actions={
            <>
              <button
                type="button"
                onClick={() => void loadData()}
                className="btn-secondary gap-1.5 text-xs"
              >
                <RefreshCw className="h-3.5 w-3.5" />
                Refresh Field Telemetry
              </button>
              <Link href="/paramedic/triage" className="btn-primary gap-1.5 text-xs">
                <Activity className="h-3.5 w-3.5" />
                New Field Assessment
              </Link>
              <Link href="/paramedic/handover" className="btn-secondary gap-1.5 text-xs">
                <FileText className="h-3.5 w-3.5" />
                SBAR Handover
              </Link>
            </>
          }
        />

        {/* Operational Boundaries */}
        <div className="grid grid-cols-1 gap-3 md:grid-cols-3">
          <BoundaryNotice
            tone="warning"
            title="Live Ambulance GPS & CAD Notice"
            message={paramedicService.getAmbulanceGpsNotice()}
          />
          <BoundaryNotice
            tone="info"
            title="Receiving ED Bed Capacity & Role Notice"
            message={`${paramedicService.getHospitalCapacityNotice()} Standalone PARAMEDIC DB accounts require governed migration 0016.`}
          />
          <BoundaryNotice
            tone="neutral"
            title="Clinical AI Safety Notice"
            message="Clinical decision support only. Final clinical decisions remain with qualified emergency professionals."
          />
        </div>

        {/* Field Command KPI Strip */}
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
          <KpiCard
            label="Persisted Field Cases"
            value={assessments.length || summary.activeIncidentsCount}
            detail="Active emergency field assessments"
            icon={Siren}
            tone="danger"
            href="/paramedic/incidents"
            loading={loading}
          />
          <KpiCard
            label="Pending SBAR Ack"
            value={pendingHandovers.length}
            detail={`${handovers.length} total hospital handover(s)`}
            icon={FileText}
            tone={pendingHandovers.length > 0 ? "warn" : "ok"}
            href="/paramedic/handover"
            loading={loading}
          />
          <KpiCard
            label="Active Break-Glass"
            value={activeGrants.length || summary.activeGrantsCount}
            detail="15-minute audited emergency grants"
            icon={KeyRound}
            tone="info"
            href="/paramedic/patients"
            loading={loading}
          />
          <KpiCard
            label="Emergency Facilities"
            value={hospitals.length || summary.nearbyHospitalsCount}
            detail={`${summary.verifiedAmbulancesCount} registered ambulance unit(s)`}
            icon={Building2}
            tone="neutral"
            href="/paramedic/hospitals"
            loading={loading}
          />
        </div>

        <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
          <div className="lg:col-span-8">
            <EnterpriseDataTable
              title="Emergency Field Assessments & Triage Queue"
              subtitle="Persisted via /api/v1/emergency/field-assessments with ABCDE/AVPU & ESI levels"
              rows={assessments}
              columns={assessmentColumns}
              rowKey={(a) => a.id}
              searchPlaceholder="Search by incident reference or patient..."
              searchFilter={(a, q) =>
                a.incidentReference.toLowerCase().includes(q) ||
                (a.patientName || "").toLowerCase().includes(q) ||
                (a.presentingComplaint || "").toLowerCase().includes(q)
              }
              filterOptions={[
                { label: "Draft", value: "DRAFT" },
                { label: "Submitted", value: "SUBMITTED" },
              ]}
              filterPredicate={(a, f) => a.status === f}
              pageSize={6}
              loading={loading}
              emptyTitle="No active emergency incident"
              emptyBody="No active field assessment is currently open. Start a field assessment under Field Triage or Incidents."
            />
          </div>

          <div className="space-y-6 lg:col-span-4">
            <SectionCard
              title="Field Response & SBAR Readiness"
              subtitle="Live field assessment vs. ED handover status"
            >
              <div className="flex items-center gap-4">
                <VioletDonutGauge
                  percentage={
                    handovers.length > 0
                      ? ((handovers.length - pendingHandovers.length) / handovers.length) * 100
                      : 0
                  }
                  centerValue={assessments.length || summary.activeIncidentsCount}
                  centerLabel="Field Cases"
                  size={104}
                />
                <div className="flex-1 space-y-2.5">
                  <VioletProgressRow
                    label="Submitted Assessments"
                    valueLabel={assessments.filter((a) => a.status === "SUBMITTED").length}
                    percentage={
                      assessments.length > 0
                        ? (assessments.filter((a) => a.status === "SUBMITTED").length /
                            assessments.length) *
                          100
                        : 0
                    }
                  />
                  <VioletProgressRow
                    label="SBAR Acknowledged"
                    valueLabel={`${handovers.length - pendingHandovers.length} / ${handovers.length}`}
                    percentage={
                      handovers.length > 0
                        ? ((handovers.length - pendingHandovers.length) / handovers.length) * 100
                        : 0
                    }
                  />
                </div>
              </div>
            </SectionCard>

            <AiInsightCard
              title="Pre-Hospital Triage Flow"
              description={
                pendingHandovers.length > 0
                  ? `${pendingHandovers.length} hospital SBAR handover(s) awaiting ED nurse or clinician acknowledgement.`
                  : "All field SBAR handovers acknowledged or standby ready for emergency dispatch."
              }
              href="/paramedic/triage"
              ctaLabel="Field Triage"
            />

            <SectionCard
              title="SBAR Handover Status"
              actions={
                <Link
                  href="/paramedic/handover"
                  className="text-xs font-semibold text-[#7000D8] hover:underline"
                >
                  Open Queue
                </Link>
              }
            >
              {handovers.length === 0 ? (
                <p className="text-xs text-[#6B5F8D]">
                  No SBAR hospital handovers submitted yet.
                </p>
              ) : (
                <ul className="space-y-2.5 text-xs">
                  {handovers.slice(0, 4).map((ho) => (
                    <li
                      key={ho.id}
                      className="flex items-center justify-between gap-2 rounded-xl border border-[#EDE2FF] bg-[#FAF6FF] p-2.5"
                    >
                      <div className="min-w-0">
                        <p className="truncate font-semibold text-[#17132B]">
                          {ho.receivingHospitalName || "Receiving ED"}
                        </p>
                        <p className="truncate text-[11px] text-[#6B5F8D]">
                          {ho.situation.slice(0, 50)}
                        </p>
                      </div>
                      <StatusPill status={ho.status} />
                    </li>
                  ))}
                </ul>
              )}
            </SectionCard>

            <SectionCard
              title="Receiving ED Facilities"
              actions={
                <Link
                  href="/paramedic/hospitals"
                  className="text-xs font-semibold text-[#7000D8] hover:underline"
                >
                  Directory
                </Link>
              }
            >
              {hospitals.length === 0 ? (
                <p className="text-xs text-[#6B5F8D]">No emergency facilities found.</p>
              ) : (
                <ul className="space-y-2 text-xs">
                  {hospitals.slice(0, 4).map((h) => (
                    <li
                      key={h.id}
                      className="flex items-center justify-between gap-2 rounded-xl border border-[#EDE2FF] bg-white/80 px-3 py-2"
                    >
                      <span className="truncate font-medium text-[#17132B]">{h.name}</span>
                      <span className="shrink-0 text-[11px] text-[#6B5F8D]">{h.city || "ED"}</span>
                    </li>
                  ))}
                </ul>
              )}
            </SectionCard>

            <SectionCard title="Ambulance & Quick Access">
              <div className="grid grid-cols-1 gap-2 text-xs">
                <Link
                  href="/paramedic/ambulances"
                  className="flex items-center justify-between rounded-xl border border-[#EDE2FF] bg-white/85 px-3 py-2.5 font-medium text-[#17132B] hover:bg-[#FAF6FF] transition-colors"
                >
                  <span className="flex items-center gap-2">
                    <Truck className="h-4 w-4 text-[#7000D8]" />
                    Ambulance Fleet Registry
                  </span>
                </Link>
                <Link
                  href="/paramedic/patients"
                  className="flex items-center justify-between rounded-lg border border-red-200 bg-red-50/40 px-3 py-2.5 font-semibold text-red-800 hover:bg-red-50"
                >
                  <span className="flex items-center gap-2">
                    <KeyRound className="h-4 w-4 text-red-600" />
                    Break-Glass Patient Lookup
                  </span>
                </Link>
              </div>
            </SectionCard>
          </div>
        </div>
      </div>
    </WorkspaceErrorBoundary>
  );
}
