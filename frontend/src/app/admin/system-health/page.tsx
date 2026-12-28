"use client";

import { useEffect, useState, useCallback } from "react";
import {
  Server,
  Database,
  CheckCircle2,
  XCircle,
  RefreshCw,
  Activity,
  Cpu,
  Layers,
  Clock,
  ShieldCheck,
  AlertTriangle,
  Info,
} from "lucide-react";
import {
  adminService,
  type SystemHealthData,
  type LivenessResponse,
  type ReadinessResponse,
  type HealthReportResponse,
} from "@/services/admin.service";

export default function AdminSystemHealthPage() {
  const [healthData, setHealthData] = useState<SystemHealthData | null>(null);
  const [liveness, setLiveness] = useState<LivenessResponse | null>(null);
  const [readiness, setReadiness] = useState<ReadinessResponse | null>(null);
  const [report, setReport] = useState<HealthReportResponse | null>(null);
  const [metricsSnapshot, setMetricsSnapshot] = useState<{
    uptime_seconds: number;
    requests_total: number;
    latency_summary_ms: { count: number; avg_ms: number; min_ms: number; max_ms: number };
    security_metrics: {
      auth_failures_total: number;
      authz_denials_total: number;
      rate_limit_events_total: number;
    };
    reliability_metrics: {
      database_errors_total: number;
      domain_errors_total: number;
      slow_requests_total: number;
    };
  } | null>(null);
  const [probeError, setProbeError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  const loadData = useCallback(async () => {
    setLoading(true);
    setProbeError(null);
    try {
      const [sysRes, liveRes, readyRes, repRes, metRes] = await Promise.allSettled([
        adminService.getSystemHealth(),
        adminService.getLivenessProbe(),
        adminService.getReadinessProbe(),
        adminService.getOperationalHealthReport(),
        adminService.getHealthMetrics(),
      ]);

      setHealthData(sysRes.status === "fulfilled" ? sysRes.value : null);
      setLiveness(liveRes.status === "fulfilled" ? liveRes.value : null);
      setReadiness(readyRes.status === "fulfilled" ? readyRes.value : null);
      setReport(repRes.status === "fulfilled" ? repRes.value : null);
      setMetricsSnapshot(metRes.status === "fulfilled" ? metRes.value : null);

      const failures = [sysRes, liveRes, readyRes, repRes, metRes].filter((r) => r.status === "rejected");
      if (failures.length > 0) {
        setProbeError(`${failures.length} of 5 live health probes did not succeed.`);
      }
    } catch (err: any) {
      setProbeError(err?.message || "Health probe execution failed.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadData();
  }, [loadData]);

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <div className="inline-flex items-center gap-1.5 rounded-full bg-emerald-50 px-3 py-1 text-xs font-semibold text-emerald-800 border border-emerald-200">
            <Server className="h-3.5 w-3.5 text-emerald-600" />
            Infrastructure Telemetry & Health Probes
          </div>
          <h1 className="mt-2 text-2xl font-bold tracking-tight text-slate-900">
            System Health & Infrastructure Observability
          </h1>
          <p className="mt-1 text-sm text-slate-500">
            Kubernetes-ready probes, PostgreSQL database connection pool states, and subsystem telemetry.
          </p>
        </div>

        <button
          onClick={loadData}
          disabled={loading}
          className="inline-flex items-center gap-1.5 rounded-xl border border-slate-200 bg-white px-3 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-50 transition shadow-xs disabled:opacity-50"
        >
          <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} />
          Run Health Probes
        </button>
      </div>

      {probeError && (
        <div role="alert" className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-xs font-semibold text-rose-800 flex items-center gap-2">
          <AlertTriangle className="h-4 w-4 text-rose-600 shrink-0" />
          <span>{probeError}</span>
        </div>
      )}

      {/* Real Infrastructure Health Cards */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        {/* Liveness Probe */}
        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
          <div className="flex items-center justify-between">
            <p className="text-xs font-semibold uppercase tracking-wider text-slate-500">Process Liveness</p>
            <Cpu className={`h-5 w-5 ${liveness?.status === "HEALTHY" ? "text-emerald-600" : "text-slate-400"}`} />
          </div>
          <div className="mt-2 flex items-center gap-2">
            {liveness?.status === "HEALTHY" ? (
              <CheckCircle2 className="h-6 w-6 text-emerald-600" />
            ) : (
              <XCircle className="h-6 w-6 text-rose-500" />
            )}
            <p className="text-xl font-bold text-slate-900">
              {loading ? "Checking..." : liveness?.status ?? "UNAVAILABLE"}
            </p>
          </div>
          <p className="mt-1 text-xs text-slate-500 font-mono">
            GET /api/v1/health/live
          </p>
        </div>

        {/* Readiness Probe */}
        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
          <div className="flex items-center justify-between">
            <p className="text-xs font-semibold uppercase tracking-wider text-slate-500">Traffic Readiness</p>
            <Activity className={`h-5 w-5 ${readiness?.status === "HEALTHY" ? "text-blue-600" : "text-slate-400"}`} />
          </div>
          <div className="mt-2 flex items-center gap-2">
            {readiness?.status === "HEALTHY" ? (
              <CheckCircle2 className="h-6 w-6 text-emerald-600" />
            ) : (
              <XCircle className="h-6 w-6 text-rose-500" />
            )}
            <p className="text-xl font-bold text-slate-900">
              {loading ? "Checking..." : readiness?.status ?? "UNAVAILABLE"}
            </p>
          </div>
          <p className="mt-1 text-xs text-slate-500 font-mono">
            Database: {loading ? "checking..." : readiness?.database ?? "UNKNOWN"}
          </p>
        </div>

        {/* PostgreSQL Database */}
        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
          <div className="flex items-center justify-between">
            <p className="text-xs font-semibold uppercase tracking-wider text-slate-500">Database Engine</p>
            <Database className={`h-5 w-5 ${healthData?.database_connected ? "text-indigo-600" : "text-slate-400"}`} />
          </div>
          <div className="mt-2 flex items-center gap-2">
            {healthData?.database_connected ? (
              <CheckCircle2 className="h-6 w-6 text-emerald-600" />
            ) : (
              <XCircle className="h-6 w-6 text-rose-500" />
            )}
            <p className="text-xl font-bold text-slate-900">
              {loading
                ? "Checking..."
                : healthData === null
                ? "UNKNOWN"
                : healthData.database_connected
                ? "Connected"
                : "DISCONNECTED"}
            </p>
          </div>
          <p className="mt-1 text-xs text-slate-500 font-mono">
            AsyncEngine (PostgreSQL)
          </p>
        </div>

        {/* Migration Baseline */}
        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
          <div className="flex items-center justify-between">
            <p className="text-xs font-semibold uppercase tracking-wider text-slate-500">Alembic Baseline</p>
            <Layers className="h-5 w-5 text-purple-600" />
          </div>
          <p className="mt-2 text-base font-bold font-mono text-slate-900 truncate">
            {loading ? "Checking..." : healthData?.migration_baseline ?? "UNKNOWN"}
          </p>
          <p className="mt-1 text-xs text-slate-500">
            API Version: {report?.version ?? healthData?.api_version ?? "Unknown"}
          </p>
        </div>
      </div>

      {/* Subsystem Health Status Matrix */}
      <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-xs space-y-4">
        <div>
          <h2 className="text-base font-bold text-slate-900">Subsystem Telemetry Status</h2>
          <p className="text-xs text-slate-500">
            Live dependency state from /api/v1/health and /api/v1/analytics/system-health.
          </p>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead>
              <tr className="border-b border-slate-200 bg-slate-50/70 text-slate-600 font-semibold">
                <th className="py-3 px-4">Subsystem Domain</th>
                <th className="py-3 px-4">Operational Status</th>
                <th className="py-3 px-4">Dependency / Architecture</th>
                <th className="py-3 px-4">Verification State</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              <tr className="hover:bg-slate-50/60 transition">
                <td className="py-3 px-4 font-semibold text-slate-900">PostgreSQL Relational DB</td>
                <td className="py-3 px-4">
                  <span className={`inline-flex items-center gap-1 font-semibold ${
                    healthData?.database_connected ? "text-emerald-700" : "text-rose-700"
                  }`}>
                    {healthData?.database_connected ? (
                      <CheckCircle2 className="h-3.5 w-3.5 text-emerald-600" />
                    ) : (
                      <XCircle className="h-3.5 w-3.5 text-rose-600" />
                    )}
                    {healthData === null ? "UNKNOWN" : healthData.database_connected ? "HEALTHY" : "UNAVAILABLE"}
                  </span>
                </td>
                <td className="py-3 px-4 text-slate-600 font-mono">SQLAlchemy AsyncSession</td>
                <td className="py-3 px-4 text-slate-600">
                  {report?.dependencies?.database?.status ?? (healthData === null ? "Probe unavailable" : "Live probe result")}
                </td>
              </tr>
              <tr className="hover:bg-slate-50/60 transition">
                <td className="py-3 px-4 font-semibold text-slate-900">FastAPI API v2 Core</td>
                <td className="py-3 px-4">
                  <span className={`inline-flex items-center gap-1 font-semibold ${
                    liveness?.status === "HEALTHY" ? "text-emerald-700" : "text-rose-700"
                  }`}>
                    {liveness?.status === "HEALTHY" ? (
                      <CheckCircle2 className="h-3.5 w-3.5 text-emerald-600" />
                    ) : (
                      <XCircle className="h-3.5 w-3.5 text-rose-600" />
                    )}
                    {liveness?.status ?? "UNAVAILABLE"}
                  </span>
                </td>
                <td className="py-3 px-4 text-slate-600 font-mono">FastAPI + Pydantic v2</td>
                <td className="py-3 px-4 text-slate-600">
                  {healthData?.subsystems?.api_v2_core ?? (liveness ? "Live HTTP probe responded" : "No probe response")}
                </td>
              </tr>
              <tr className="hover:bg-slate-50/60 transition">
                <td className="py-3 px-4 font-semibold text-slate-900">Next.js Edge Authentication Barrier</td>
                <td className="py-3 px-4">
                  <span className="inline-flex items-center gap-1 font-semibold text-emerald-700">
                    <CheckCircle2 className="h-3.5 w-3.5 text-emerald-600" />
                    ENFORCED
                  </span>
                </td>
                <td className="py-3 px-4 text-slate-600 font-mono">Next.js Middleware + HttpOnly BFF</td>
                <td className="py-3 px-4 text-slate-600">Server-side RBAC policy</td>
              </tr>
              <tr className="hover:bg-slate-50/60 transition">
                <td className="py-3 px-4 font-semibold text-slate-900">Clinical AI Safety Rules</td>
                <td className="py-3 px-4">
                  <span className="inline-flex items-center gap-1 font-semibold text-slate-700">
                    {healthData?.subsystems?.clinical_ai ?? "CONFIGURED"}
                  </span>
                </td>
                <td className="py-3 px-4 text-slate-600 font-mono">Deterministic Safety Inference</td>
                <td className="py-3 px-4 text-slate-600">Drug interactions &amp; contraindications</td>
              </tr>
              <tr className="hover:bg-slate-50/60 transition">
                <td className="py-3 px-4 font-semibold text-slate-900">External Notification Transports</td>
                <td className="py-3 px-4">
                  <span className="inline-flex items-center gap-1 font-semibold text-amber-700">
                    {healthData?.subsystems?.external_notification_transports ?? "NOT CONFIGURED"}
                  </span>
                </td>
                <td className="py-3 px-4 text-slate-600 font-mono">SMTP / Push / SMS</td>
                <td className="py-3 px-4 text-slate-600">In-app notifications persisted</td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>

      {/* Observability Disclosure & In-Process Metrics */}
      {metricsSnapshot && (
        <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs space-y-3">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-bold text-slate-900 flex items-center gap-2">
              <Activity className="h-4 w-4 text-purple-600" />
              In-Process API v2 Metrics Snapshot (/api/v1/metrics)
            </h2>
            <span className="text-[11px] font-mono text-slate-500">
              Uptime: {Math.round(metricsSnapshot.uptime_seconds)}s
            </span>
          </div>
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 text-xs">
            <div className="rounded-xl bg-slate-50 p-3">
              <span className="text-slate-500 block">Total HTTP Requests</span>
              <strong className="text-lg text-slate-900">{metricsSnapshot.requests_total}</strong>
            </div>
            <div className="rounded-xl bg-slate-50 p-3">
              <span className="text-slate-500 block">5xx Domain Errors</span>
              <strong className="text-lg text-rose-700">
                {metricsSnapshot.reliability_metrics.domain_errors_total}
              </strong>
            </div>
            <div className="rounded-xl bg-slate-50 p-3">
              <span className="text-slate-500 block">Avg Latency</span>
              <strong className="text-lg text-slate-900">
                {metricsSnapshot.latency_summary_ms.avg_ms.toFixed(1)} ms
              </strong>
            </div>
            <div className="rounded-xl bg-slate-50 p-3">
              <span className="text-slate-500 block">Max Latency / 403s</span>
              <strong className="text-lg text-purple-700">
                {metricsSnapshot.latency_summary_ms.max_ms.toFixed(1)} ms &middot;{" "}
                {metricsSnapshot.security_metrics.authz_denials_total} 403s
              </strong>
            </div>
          </div>
        </div>
      )}

      <div className="rounded-xl border border-slate-200 bg-slate-50 p-4 text-xs text-slate-600 flex items-start gap-2">
        <Info className="h-4 w-4 text-slate-500 shrink-0 mt-0.5" />
        <div>
          <p className="font-semibold text-slate-800">External Observability &amp; APM Disclosure:</p>
          <p className="mt-0.5 leading-relaxed text-slate-500">
            External distributed tracing (OpenTelemetry collector) and time-series metrics exporters (Prometheus / Grafana) are Not Connected. Process health is assessed through `/api/v1/health/live`, `/api/v1/health/ready`, and `/api/v1/health`.
          </p>
        </div>
      </div>
    </div>
  );
}
