"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import {
  Activity,
  AlertTriangle,
  ArrowRight,
  Award,
  CheckCircle2,
  ClipboardList,
  FileCheck,
  RefreshCw,
  ShieldAlert,
} from "lucide-react";
import {
  qualityService,
  type ClinicalAuditItem,
  type QualityDashboardMetrics,
} from "@/services/quality.service";
import {
  PurpleRoundedBarChart,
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

const QUALITY_BOUNDARY_LEDGER = [
  {
    capability: "Audit Logs & Clinical AI Safety Alerts",
    status: "Derived Live Signal",
    tone: "ok" as const,
    detail: "Computed from live platform audit streams and clinical AI telemetry.",
  },
  {
    capability: "Clinical Audit Programs Persistence (/api/v1/quality/audits)",
    status: "Database Persisted",
    tone: "ok" as const,
    detail: "Quality audits are stored in PostgreSQL clinical_quality_audits with status tracking.",
  },
  {
    capability: "CAPA & Quality Indicators (/api/v1/quality/*)",
    status: "Database Persisted",
    tone: "ok" as const,
    detail: "CAPA remediation items and quality indicators are stored in PostgreSQL.",
  },
  {
    capability: "Infection Surveillance & Incident Reporting",
    status: "Backend Missing",
    tone: "neutral" as const,
    detail: "Dedicated epidemiological HAI surveillance and external incident export remain unimplemented.",
  },
  {
    capability: "External Accreditation Dispatch",
    status: "Integration Deferred",
    tone: "info" as const,
    detail: "Internal readiness tracking only; external regulatory submission is deferred.",
  },
] as const;

export default function QualityDashboardPage() {
  const [metrics, setMetrics] = useState<QualityDashboardMetrics>({
    totalClinicalAudits: 0,
    openAuditsCount: 0,
    completedAuditsCount: 0,
    pendingCorrectiveActionsCount: 0,
    patientSafetyAlertsCount: 0,
    qualityIndicatorsCount: 0,
    disclaimer: "",
  });
  const [audits, setAudits] = useState<ClinicalAuditItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);

  const loadData = useCallback(async () => {
    try {
      const [m, auditList] = await Promise.all([
        qualityService.getDashboardMetrics(),
        qualityService.listClinicalAudits(),
      ]);
      setMetrics(m);
      setAudits(auditList);
    } catch {
      setAudits([]);
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  }, []);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  const handleRefresh = () => {
    setRefreshing(true);
    void loadData();
  };

  const disclaimer = qualityService.getAccreditationDisclaimer();

  const auditColumns: TableColumn<ClinicalAuditItem>[] = [
    {
      key: "title",
      header: "Audit Review Program",
      render: (audit) => (
        <div className="min-w-[200px]">
          <p className="font-semibold text-slate-900">{audit.title}</p>
          <p className="mt-0.5 text-xs text-slate-500">
            Lead: {audit.auditorName || "Quality Team"} &bull; {audit.auditDate}
          </p>
        </div>
      ),
    },
    {
      key: "category",
      header: "Category & Department",
      render: (audit) => (
        <div>
          <span className="inline-block rounded-md bg-teal-50 px-2 py-0.5 text-[11px] font-semibold text-teal-800 ring-1 ring-inset ring-teal-200">
            {audit.category}
          </span>
          <p className="mt-1 text-xs text-slate-600">{audit.department || "Hospital-Wide"}</p>
        </div>
      ),
    },
    {
      key: "status",
      header: "Review State",
      render: (audit) => (
        <StatusPill
          status={audit.status}
          tone={
            audit.status === "COMPLETED"
              ? "ok"
              : audit.status === "IN_PROGRESS"
                ? "info"
                : "warn"
          }
        />
      ),
    },
    {
      key: "action",
      header: "Report",
      align: "right",
      render: (audit) => (
        <Link
          href={`/quality/audits/${audit.id}`}
          className="inline-flex items-center gap-1 rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs font-semibold text-slate-700 transition-colors hover:bg-slate-50"
        >
          Inspect Audit
          <ArrowRight className="h-3.5 w-3.5" />
        </Link>
      ),
    },
  ];

  return (
    <WorkspaceErrorBoundary fallbackTitle="Clinical Quality & Accreditation Workspace unavailable">
      <div className="space-y-6">
        <PageHeader
          eyebrow="Clinical Quality & Compliance Readiness"
          title="Clinical Quality & Accreditation Dashboard"
          subtitle="Derived audit telemetry, AI clinical safety flags, and accreditation readiness tracking across clinical operations."
          actions={
            <>
              <button
                type="button"
                onClick={handleRefresh}
                disabled={refreshing}
                className="inline-flex items-center gap-2 rounded-lg border border-slate-200 bg-white px-3.5 py-2 text-xs font-semibold text-slate-700 shadow-xs transition-colors hover:bg-slate-50 disabled:opacity-50"
              >
                <RefreshCw className={`h-3.5 w-3.5 ${refreshing ? "animate-spin" : ""}`} />
                Refresh Telemetry
              </button>
              <Link
                href="/quality/accreditation"
                className="inline-flex items-center gap-1.5 rounded-xl bg-gradient-to-r from-[#4B0082] via-[#7000D8] to-[#9400FF] px-4 py-2 text-xs font-semibold text-white shadow-[0_8px_18px_rgba(112,0,216,0.24)] transition-all hover:brightness-110"
              >
                Accreditation Matrix
                <ArrowRight className="h-3.5 w-3.5" />
              </Link>
            </>
          }
        />

        <BoundaryNotice
          title="Accreditation Readiness Tracking Boundary (Non-Certifying)"
          tone="warning"
          message={disclaimer}
          action={
            <Link
              href="/quality/audit-trail"
              className="inline-flex items-center gap-1 rounded-lg border border-amber-200 bg-white px-3 py-1.5 text-xs font-semibold text-amber-900 hover:bg-amber-50"
            >
              View Audit Trail
            </Link>
          }
        />

        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
          <KpiCard
            label="Audit Programs"
            value={loading ? "..." : metrics.totalClinicalAudits}
            detail="Derived review topics"
            icon={ClipboardList}
            tone="info"
            href="/quality/audits"
            loading={loading}
          />
          <KpiCard
            label="Open Reviews"
            value={loading ? "..." : metrics.openAuditsCount}
            detail="Active safety checks"
            icon={AlertTriangle}
            tone={metrics.openAuditsCount > 0 ? "warn" : "neutral"}
            href="/quality/incidents"
            loading={loading}
          />
          <KpiCard
            label="Completed Reviews"
            value={loading ? "..." : metrics.completedAuditsCount}
            detail="Evaluated topics"
            icon={CheckCircle2}
            tone="ok"
            href="/quality/audits"
            loading={loading}
          />
          <KpiCard
            label="AI Safety Flags"
            value={loading ? "..." : metrics.patientSafetyAlertsCount}
            detail="Clinical risk alerts"
            icon={ShieldAlert}
            tone={metrics.patientSafetyAlertsCount > 0 ? "danger" : "neutral"}
            href="/quality/patient-safety"
            loading={loading}
          />
          <KpiCard
            label="Pending CAPAs"
            value={loading ? "..." : metrics.pendingCorrectiveActionsCount}
            detail="CAPA DB pending"
            icon={Award}
            tone="neutral"
            href="/quality/corrective-actions"
            loading={loading}
          />
          <KpiCard
            label="Quality Indicators"
            value={loading ? "..." : metrics.qualityIndicatorsCount}
            detail="Benchmark KPIs"
            icon={Activity}
            tone="info"
            href="/quality/quality-indicators"
            loading={loading}
          />
        </div>

        {/* Quality Readiness Visualization */}
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
          <SectionCard
            className="lg:col-span-5"
            title="Audit Completion Ratio"
            subtitle="Evaluated clinical audit topics vs. open checks."
          >
            <div className="flex flex-col gap-4 sm:flex-row sm:items-center">
              <VioletDonutGauge
                percentage={
                  metrics.totalClinicalAudits > 0
                    ? (metrics.completedAuditsCount / metrics.totalClinicalAudits) * 100
                    : 0
                }
                centerValue={metrics.completedAuditsCount}
                centerLabel="Completed"
                size={108}
              />
              <div className="flex-1 space-y-2.5">
                <VioletProgressRow
                  label="Completed Reviews"
                  valueLabel={`${metrics.completedAuditsCount} / ${metrics.totalClinicalAudits}`}
                  percentage={
                    metrics.totalClinicalAudits > 0
                      ? (metrics.completedAuditsCount / metrics.totalClinicalAudits) * 100
                      : 0
                  }
                />
                <VioletProgressRow
                  label="Open Reviews"
                  valueLabel={metrics.openAuditsCount}
                  percentage={
                    metrics.totalClinicalAudits > 0
                      ? (metrics.openAuditsCount / metrics.totalClinicalAudits) * 100
                      : 0
                  }
                />
              </div>
            </div>
          </SectionCard>

          <SectionCard
            className="lg:col-span-7"
            title="Clinical Safety & Quality Indicators"
            subtitle="Derived counts across audits, AI safety alerts, and benchmark KPIs."
          >
            <PurpleRoundedBarChart
              data={[
                { name: "Programs", value: metrics.totalClinicalAudits },
                { name: "Open", value: metrics.openAuditsCount },
                { name: "Done", value: metrics.completedAuditsCount },
                { name: "AI Flags", value: metrics.patientSafetyAlertsCount },
                { name: "KPIs", value: metrics.qualityIndicatorsCount },
              ]}
              valueLabel="Count"
              heightClass="h-44"
            />
          </SectionCard>
        </div>

        <EnterpriseDataTable
          title="Active Clinical Audit Reviews"
          subtitle="Quality audit reviews synthesized via qualityService.listClinicalAudits()."
          rows={audits}
          columns={auditColumns}
          rowKey={(a) => a.id}
          loading={loading}
          pageSize={8}
          searchPlaceholder="Search audit program, category, or department..."
          searchFilter={(a, q) =>
            a.title.toLowerCase().includes(q) ||
            a.category.toLowerCase().includes(q) ||
            a.department.toLowerCase().includes(q)
          }
          filterOptions={[
            { label: "Completed", value: "COMPLETED" },
            { label: "In Progress", value: "IN_PROGRESS" },
            { label: "Pending Review", value: "PENDING_REVIEW" },
          ]}
          filterPredicate={(a, val) => a.status === val}
          emptyTitle="No clinical audit records available"
          emptyBody="No quality audit reviews currently recorded in the readiness workspace."
          headerActions={
            <Link
              href="/quality/evidence"
              className="inline-flex items-center gap-1 rounded-xl border border-[#EDE2FF] bg-white px-3 py-1.5 text-xs font-semibold text-[#4B0082] hover:bg-[#FAF6FF]"
            >
              Evidence Vault
            </Link>
          }
        />

        <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
          <SectionCard
            title="Quality & Patient Safety Workspaces"
            subtitle="Explore clinical indicators, safety reporting, evidence tracking, and accreditation matrices"
          >
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              <Link
                href="/quality/patient-safety"
                className="flex items-start gap-3 rounded-xl border border-[#EDE2FF] bg-white/85 p-3.5 transition-all hover:border-[#C8A2FF] hover:bg-[#FAF6FF]"
              >
                <ShieldAlert className="mt-0.5 h-5 w-5 shrink-0 text-red-600" />
                <div>
                  <p className="text-sm font-semibold text-[#17132B]">Patient Safety</p>
                  <p className="text-xs text-[#6B5F8D]">Clinical AI alerts &amp; harm flags</p>
                </div>
              </Link>
              <Link
                href="/quality/quality-indicators"
                className="flex items-start gap-3 rounded-xl border border-[#EDE2FF] bg-white/85 p-3.5 transition-all hover:border-[#C8A2FF] hover:bg-[#FAF6FF]"
              >
                <Activity className="mt-0.5 h-5 w-5 shrink-0 text-[#7000D8]" />
                <div>
                  <p className="text-sm font-semibold text-[#17132B]">Quality Indicators</p>
                  <p className="text-xs text-[#6B5F8D]">Readiness &amp; benchmark metrics</p>
                </div>
              </Link>
              <Link
                href="/quality/evidence"
                className="flex items-start gap-3 rounded-xl border border-[#EDE2FF] bg-white/85 p-3.5 transition-all hover:border-[#C8A2FF] hover:bg-[#FAF6FF]"
              >
                <FileCheck className="mt-0.5 h-5 w-5 shrink-0 text-[#9400FF]" />
                <div>
                  <p className="text-sm font-semibold text-[#17132B]">Compliance Evidence</p>
                  <p className="text-xs text-[#6B5F8D]">Standard operating artifacts</p>
                </div>
              </Link>
              <Link
                href="/quality/corrective-actions"
                className="flex items-start gap-3 rounded-xl border border-[#EDE2FF] bg-white/85 p-3.5 transition-all hover:border-[#C8A2FF] hover:bg-[#FAF6FF]"
              >
                <CheckCircle2 className="mt-0.5 h-5 w-5 shrink-0 text-[#7000D8]" />
                <div>
                  <p className="text-sm font-semibold text-[#17132B]">Corrective Actions</p>
                  <p className="text-xs text-[#6B5F8D]">CAPA tracking disposition</p>
                </div>
              </Link>
            </div>
          </SectionCard>

          <SectionCard
            title="Telemetry Provenance & Backend Persistence Status"
            subtitle="Distinguishes live derived signals from quality tables pending dedicated backend support"
          >
            <div className="space-y-2.5">
              {QUALITY_BOUNDARY_LEDGER.map((item) => (
                <div
                  key={item.capability}
                  className="flex flex-col justify-between gap-2 rounded-xl border border-[#EDE2FF] bg-[#FAF6FF] p-3.5 sm:flex-row sm:items-center"
                >
                  <div>
                    <p className="text-xs font-semibold text-[#17132B]">{item.capability}</p>
                    <p className="mt-0.5 text-xs text-[#6B5F8D]">{item.detail}</p>
                  </div>
                  <StatusPill status={item.status} tone={item.tone} />
                </div>
              ))}
            </div>
          </SectionCard>
        </div>
      </div>
    </WorkspaceErrorBoundary>
  );
}
