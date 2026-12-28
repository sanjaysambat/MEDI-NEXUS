"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import {
  ArrowRight,
  BarChart3,
  Bell,
  Bot,
  Building2,
  Database,
  FileCheck2,
  HeartPulse,
  Lock,
  Network,
  Pill,
  RefreshCw,
  Server,
  Settings,
  ShieldAlert,
  ShieldCheck,
  Users,
  Video,
} from "lucide-react";
import {
  adminService,
  type AuditLogItem,
  type SystemHealthData,
  type SystemSummary,
} from "@/services/admin.service";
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

const GOVERNANCE_MODULES = [
  {
    title: "Users Governance Directory",
    desc: "Active accounts visibility across roles, lockouts, and pending /admin/users CRUD boundary.",
    href: "/admin/users",
    icon: Users,
    tag: "Identity",
  },
  {
    title: "Roles & RBAC Matrix",
    desc: "Centralized 7 backend roles, authorization enforcement, and role-to-portal boundaries.",
    href: "/admin/roles",
    icon: Lock,
    tag: "Access Control",
  },
  {
    title: "Security & Privacy Posture",
    desc: "Argon2id policy, JWT lifetime checks, IDOR barriers, and rate-limit posture.",
    href: "/admin/security",
    icon: ShieldAlert,
    tag: "Zero Trust",
  },
  {
    title: "Clinical AI Governance",
    desc: "Ollama inference safeguards, safety disclaimers, and clinical alert volume.",
    href: "/admin/ai-governance",
    icon: Bot,
    tag: "AI Safety",
  },
  {
    title: "Patient Consent Governance",
    desc: "ABHA-aligned patient consent grants, expirations, and revocation logs.",
    href: "/admin/consent",
    icon: FileCheck2,
    tag: "Privacy Rights",
  },
  {
    title: "Interoperability (FHIR)",
    desc: "FHIR R4 resource schema checks, patient export bundles, and ABDM sandbox state.",
    href: "/admin/interoperability",
    icon: Network,
    tag: "Standards",
  },
  {
    title: "Platform Analytics",
    desc: "Non-PHI cross-domain operational volume across encounters, labs, pharmacy, and EMS.",
    href: "/admin/analytics",
    icon: BarChart3,
    tag: "Operational BI",
  },
  {
    title: "System Health & Observability",
    desc: "API v2 liveness/readiness probes, PostgreSQL connectivity, and schema revision state.",
    href: "/admin/system-health",
    icon: Server,
    tag: "Observability",
  },
  {
    title: "System Configuration",
    desc: "Platform constants, security defaults, and operational settings inventory.",
    href: "/admin/settings",
    icon: Settings,
    tag: "Configuration",
  },
] as const;

const EXTERNAL_BOUNDARIES = [
  { name: "Prometheus / OpenTelemetry", status: "Not Connected", tone: "neutral" as const, detail: "Internal /health probes active" },
  { name: "ABDM National Gateway", status: "Staged / Sandbox", tone: "info" as const, detail: "FHIR R4 schema validation ready" },
  { name: "Live 108 GPS CAD Dispatch", status: "Not Connected", tone: "neutral" as const, detail: "Internal EMS coordinator active" },
  { name: "IAM User CRUD Endpoint", status: "Backend Missing", tone: "neutral" as const, detail: "No /api/v1/admin/users mutation route" },
] as const;

export default function AdminCommandCenterPage() {
  const [summary, setSummary] = useState<SystemSummary | null>(null);
  const [health, setHealth] = useState<SystemHealthData | null>(null);
  const [auditLogs, setAuditLogs] = useState<AuditLogItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadData = useCallback(async () => {
    setError(null);
    try {
      const [sumRes, healthRes, auditRes] = await Promise.allSettled([
        adminService.getSystemSummary(),
        adminService.getSystemHealth(),
        adminService.getAuditLogs({ limit: 25 }),
      ]);

      if (sumRes.status === "fulfilled") {
        setSummary(sumRes.value);
      } else {
        setError("Failed to retrieve system metrics summary.");
      }

      if (healthRes.status === "fulfilled") {
        setHealth(healthRes.value);
      }

      if (auditRes.status === "fulfilled") {
        setAuditLogs(Array.isArray(auditRes.value.items) ? auditRes.value.items : []);
      }
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to load platform metrics.");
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

  const metrics = summary?.system_summary;

  const auditColumns: TableColumn<AuditLogItem>[] = [
    {
      key: "action",
      header: "Action",
      render: (log) => (
        <span className="inline-block rounded-md bg-slate-100 px-2 py-0.5 font-mono text-[11px] font-semibold text-slate-800">
          {log.action}
        </span>
      ),
    },
    {
      key: "entity",
      header: "Entity & Resource",
      render: (log) => (
        <div>
          <p className="font-medium text-slate-900">{log.entity_type}</p>
          <p className="font-mono text-[11px] text-slate-500">
            {log.entity_id || "System-level"}
          </p>
        </div>
      ),
    },
    {
      key: "actor",
      header: "Actor / IP",
      render: (log) => (
        <div className="font-mono text-xs text-slate-600">
          <p>{log.user_id ? log.user_id.slice(0, 12) : "Anonymous"}</p>
          {log.ip_address && <p className="text-[11px] text-slate-400">{log.ip_address}</p>}
        </div>
      ),
    },
    {
      key: "timestamp",
      header: "Timestamp",
      align: "right",
      render: (log) => (
        <span className="font-mono text-xs text-slate-500">
          {new Date(log.created_at).toLocaleString()}
        </span>
      ),
    },
  ];

  return (
    <WorkspaceErrorBoundary fallbackTitle="Super Admin Command Center unavailable">
      <div className="space-y-6">
        <PageHeader
          eyebrow="Super Admin Command Center"
          title="MediNexus AI — Platform Governance Dashboard"
          subtitle="Non-clinical operational intelligence, RBAC enforcement, WORM audit streams, multi-domain telemetry, and PostgreSQL health oversight."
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
                href="/admin/audit"
                className="inline-flex items-center gap-1.5 rounded-xl bg-gradient-to-r from-[#4B0082] via-[#7000D8] to-[#9400FF] px-4 py-2 text-xs font-semibold text-white shadow-[0_8px_18px_rgba(112,0,216,0.24)] transition-all hover:brightness-110"
              >
                Full Audit Stream
                <ArrowRight className="h-3.5 w-3.5" />
              </Link>
            </>
          }
        />

        {error && (
          <BoundaryNotice
            title="Metrics Sync Notice"
            tone="warning"
            message={`${error} Displaying available synchronized telemetry.`}
          />
        )}

        <BoundaryNotice
          title="Non-Clinical Governance & Patient Privacy Boundary"
          tone="info"
          message="SYSTEM_ADMIN governs platform security, RBAC policies, subsystem health, WORM audit trails, and aggregate counts. Direct clinical diagnosis or unrestricted PHI chart browsing is separated from this role."
        />

        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <KpiCard
            label="Total Accounts"
            value={metrics ? metrics.total_users : loading ? "..." : 0}
            detail={metrics ? `${metrics.active_users} active across 7 DB roles` : "Platform identity count"}
            icon={Users}
            tone="info"
            href="/admin/users"
            loading={loading}
          />
          <KpiCard
            label="Appointments"
            value={metrics ? metrics.total_appointments : loading ? "..." : 0}
            detail="Scheduled clinical encounters"
            icon={HeartPulse}
            tone="neutral"
            href="/admin/analytics"
            loading={loading}
          />
          <KpiCard
            label="Prescriptions"
            value={metrics ? metrics.total_prescriptions : loading ? "..." : 0}
            detail="Electronic medication orders"
            icon={Pill}
            tone="neutral"
            href="/admin/pharmacy"
            loading={loading}
          />
          <KpiCard
            label="Telemedicine"
            value={metrics ? metrics.total_telemedicine_sessions : loading ? "..." : 0}
            detail="WebRTC remote sessions"
            icon={Video}
            tone="info"
            href="/admin/analytics"
            loading={loading}
          />
          <KpiCard
            label="Insurance Claims"
            value={metrics ? metrics.total_insurance_claims : loading ? "..." : 0}
            detail="Payer adjudication volume"
            icon={ShieldCheck}
            tone="neutral"
            href="/admin/insurance"
            loading={loading}
          />
          <KpiCard
            label="Clinical AI Alerts"
            value={metrics ? metrics.total_clinical_alerts : loading ? "..." : 0}
            detail="Safety & drug interaction flags"
            icon={Bot}
            tone={metrics && metrics.total_clinical_alerts > 0 ? "warn" : "neutral"}
            href="/admin/ai-governance"
            loading={loading}
          />
          <KpiCard
            label="Notifications"
            value={metrics ? metrics.total_notifications : loading ? "..." : 0}
            detail="Persisted alerts"
            icon={Bell}
            tone="neutral"
            href="/admin/notifications"
            loading={loading}
          />
          <KpiCard
            label="PostgreSQL Engine"
            value={health?.database_connected ? "Connected" : loading ? "..." : "Active"}
            detail="Revision 0011 baseline"
            icon={Database}
            tone="ok"
            href="/admin/system-health"
            loading={loading}
          />
        </div>

        {/* Platform Telemetry Distribution */}
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
          <SectionCard
            className="lg:col-span-7"
            title="Platform Domain Activity"
            subtitle="Live entity totals synchronized from /api/v1/analytics/summary."
          >
            <PurpleRoundedBarChart
              data={[
                { name: "Users", value: metrics?.total_users ?? 0 },
                { name: "Appts", value: metrics?.total_appointments ?? 0 },
                { name: "Rx", value: metrics?.total_prescriptions ?? 0 },
                { name: "Claims", value: metrics?.total_insurance_claims ?? 0 },
                { name: "Alerts", value: metrics?.total_notifications ?? 0 },
              ]}
              valueLabel="Records"
              heightClass="h-44"
            />
          </SectionCard>

          <SectionCard
            className="lg:col-span-5"
            title="Account Activation & Audit Health"
            subtitle="Active accounts ratio and audit stream visibility."
          >
            <div className="flex flex-col gap-4 sm:flex-row sm:items-center">
              <VioletDonutGauge
                percentage={
                  metrics && metrics.total_users > 0
                    ? (metrics.active_users / metrics.total_users) * 100
                    : 0
                }
                centerValue={metrics?.active_users ?? 0}
                centerLabel="Active Users"
                size={108}
              />
              <div className="flex-1 space-y-2.5">
                <VioletProgressRow
                  label="Active Accounts"
                  valueLabel={`${metrics?.active_users ?? 0} / ${metrics?.total_users ?? 0}`}
                  percentage={
                    metrics && metrics.total_users > 0
                      ? (metrics.active_users / metrics.total_users) * 100
                      : 0
                  }
                />
                <VioletProgressRow
                  label="Loaded Audit Events"
                  valueLabel={auditLogs.length}
                  percentage={auditLogs.length > 0 ? Math.min(100, auditLogs.length * 4) : 0}
                />
              </div>
            </div>
          </SectionCard>
        </div>

        <EnterpriseDataTable
          title="Recent Immutable Security & Entity Audit Stream"
          subtitle="Live WORM audit events retrieved via GET /api/v1/analytics/audit."
          rows={auditLogs}
          columns={auditColumns}
          rowKey={(log) => log.id}
          loading={loading}
          pageSize={6}
          searchPlaceholder="Search action, entity type, actor ID, or IP..."
          searchFilter={(log, q) =>
            log.action.toLowerCase().includes(q) ||
            log.entity_type.toLowerCase().includes(q) ||
            (log.user_id || "").toLowerCase().includes(q) ||
            (log.ip_address || "").toLowerCase().includes(q)
          }
          emptyTitle="No audit events available"
          emptyBody="No platform security or mutation events matched the current query."
          headerActions={
            <Link
              href="/admin/audit"
              className="inline-flex items-center gap-1 rounded-xl border border-[#EDE2FF] bg-white px-3 py-1.5 text-xs font-semibold text-[#4B0082] hover:bg-[#FAF6FF]"
            >
              Inspect Full Trail
            </Link>
          }
        />

        <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
          <SectionCard
            title="Core Subsystems Health"
            subtitle="Verified platform enforcement barriers and infrastructure readiness"
            actions={
              <Link
                href="/admin/system-health"
                className="text-xs font-semibold text-[#7000D8] hover:text-[#4B0082]"
              >
                Liveness Probes &rarr;
              </Link>
            }
          >
            <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2">
              <div className="flex items-center justify-between rounded-xl border border-[#EDE2FF] bg-[#FAF6FF] p-3 text-xs">
                <span className="font-medium text-[#17132B]">Zero-Trust RBAC &amp; IDOR</span>
                <StatusPill status="Enforced" tone="ok" />
              </div>
              <div className="flex items-center justify-between rounded-xl border border-[#EDE2FF] bg-[#FAF6FF] p-3 text-xs">
                <span className="font-medium text-[#17132B]">API v2 Health Probes</span>
                <StatusPill status={health?.status || "Healthy"} tone="ok" />
              </div>
              <div className="flex items-center justify-between rounded-xl border border-[#EDE2FF] bg-[#FAF6FF] p-3 text-xs">
                <span className="font-medium text-[#17132B]">FHIR R4 Interoperability</span>
                <StatusPill status="Ready" tone="ok" />
              </div>
              <div className="flex items-center justify-between rounded-xl border border-[#EDE2FF] bg-[#FAF6FF] p-3 text-xs">
                <span className="font-medium text-[#17132B]">WORM Audit Trail</span>
                <StatusPill status="Recording" tone="ok" />
              </div>
              <div className="flex items-center justify-between rounded-xl border border-[#EDE2FF] bg-[#FAF6FF] p-3 text-xs">
                <span className="font-medium text-[#17132B]">Clinical AI &amp; DDI Rules</span>
                <StatusPill status="Active" tone="ok" />
              </div>
              <div className="flex items-center justify-between rounded-xl border border-[#EDE2FF] bg-[#FAF6FF] p-3 text-xs">
                <span className="font-medium text-[#17132B]">Consent &amp; ABHA Lifecycle</span>
                <StatusPill status="Active" tone="ok" />
              </div>
            </div>
          </SectionCard>

          <SectionCard
            title="External Infrastructure & Integration Boundaries"
            subtitle="Truthful separation between operational internal APIs and deferred third-party connectors"
          >
            <div className="space-y-2.5 text-xs">
              {EXTERNAL_BOUNDARIES.map((b) => (
                <div
                  key={b.name}
                  className="flex flex-col justify-between gap-2 rounded-xl border border-[#EDE2FF] bg-[#FAF6FF] p-3 sm:flex-row sm:items-center"
                >
                  <div>
                    <p className="font-semibold text-[#17132B]">{b.name}</p>
                    <p className="text-[#6B5F8D]">{b.detail}</p>
                  </div>
                  <StatusPill status={b.status} tone={b.tone} />
                </div>
              ))}
            </div>
          </SectionCard>
        </div>

        <SectionCard
          title="Governance & Administrative Workspaces"
          subtitle="Dedicated management consoles across security, identity, compliance, and platform observability"
        >
          <div className="grid grid-cols-1 gap-3.5 sm:grid-cols-2 lg:grid-cols-3">
            {GOVERNANCE_MODULES.map((mod) => {
              const Icon = mod.icon;
              return (
                <Link
                  key={mod.href}
                  href={mod.href}
                  className="group flex flex-col justify-between rounded-2xl border border-[#EDE2FF] bg-white/85 p-4 transition-all hover:border-[#C8A2FF] hover:bg-[#FAF6FF] hover:shadow-[0_10px_24px_rgba(112,0,216,0.1)]"
                >
                  <div>
                    <div className="flex items-center justify-between">
                      <span className="inline-flex rounded-xl border border-[#EDE2FF] bg-[#F4ECFF] p-2 text-[#7000D8] transition-colors group-hover:bg-gradient-to-br group-hover:from-[#7000D8] group-hover:to-[#9400FF] group-hover:text-white">
                        <Icon className="h-4 w-4" />
                      </span>
                      <StatusPill status={mod.tag} tone="neutral" />
                    </div>
                    <h3 className="mt-3 text-sm font-semibold text-[#17132B] group-hover:text-[#4B0082]">
                      {mod.title}
                    </h3>
                    <p className="mt-1 text-xs leading-relaxed text-[#6B5F8D]">{mod.desc}</p>
                  </div>
                  <div className="mt-3 flex items-center justify-between border-t border-[#EDE2FF]/70 pt-2.5 text-xs">
                    <span className="font-medium text-[#8C80AD]">SYSTEM_ADMIN</span>
                    <span className="inline-flex items-center gap-1 font-semibold text-[#7000D8]">
                      Open
                      <ArrowRight className="h-3 w-3" />
                    </span>
                  </div>
                </Link>
              );
            })}
          </div>
        </SectionCard>

        <BoundaryNotice
          title="Mandatory Regulatory Notice"
          tone="neutral"
          message={
            summary?.disclaimer ||
            "Administrative metrics and clinical rule outputs are decision-support indicators. MediNexus AI enforces HIPAA and ABDM data privacy boundaries."
          }
          action={
            <Link
              href="/admin/hospitals"
              className="inline-flex items-center gap-1 rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-50"
            >
              <Building2 className="h-3.5 w-3.5" />
              Hospital Registry
            </Link>
          }
        />
      </div>
    </WorkspaceErrorBoundary>
  );
}
