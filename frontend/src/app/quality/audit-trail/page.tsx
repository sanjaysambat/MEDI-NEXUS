"use client";

import { useEffect, useState, useTransition } from "react";
import Link from "next/link";
import { qualityService } from "@/services/quality.service";
import type { AuditLogItem } from "@/services/admin.service";

export default function QualityAuditTrailPage() {
  const [logs, setLogs] = useState<AuditLogItem[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [actionFilter, setActionFilter] = useState("ALL");
  const [isPending, startTransition] = useTransition();

  useEffect(() => {
    let isMounted = true;
    startTransition(() => {
      setIsLoading(true);
      setError(null);
      qualityService
        .getAuditTrail({ limit: 100 })
        .then((items) => {
          if (isMounted) {
            setLogs(items);
            setIsLoading(false);
          }
        })
        .catch((err) => {
          if (isMounted) {
            setError(err instanceof Error ? err.message : "Failed to load audit trail");
            setIsLoading(false);
          }
        });
    });

    return () => {
      isMounted = false;
    };
  }, []);

  const filteredLogs = logs.filter((log) => {
    if (actionFilter === "ALL") return true;
    return log.action.toUpperCase().includes(actionFilter.toUpperCase());
  });

  return (
    <div className="space-y-6">
      {/* Header & Context */}
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4">
        <div>
          <div className="flex items-center gap-2 mb-1">
            <Link
              href="/quality/dashboard"
              className="text-xs text-teal-600 dark:text-teal-400 hover:underline flex items-center gap-1 font-medium"
            >
              ← Back to Quality Dashboard
            </Link>
          </div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-900 dark:text-slate-100">
            System Audit Trail & Evidence Stream
          </h1>
          <p className="text-sm text-slate-600 dark:text-slate-400 mt-1">
            Foundational system access, mutation, and break-glass event stream for clinical governance.
          </p>
        </div>

        <div className="flex items-center gap-3">
          <select
            value={actionFilter}
            onChange={(e) => setActionFilter(e.target.value)}
            className="rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 px-3 py-2 text-sm text-slate-900 dark:text-slate-100 focus:outline-none focus:ring-2 focus:ring-teal-500"
          >
            <option value="ALL">All Actions ({logs.length})</option>
            <option value="CREATE">CREATE</option>
            <option value="UPDATE">UPDATE</option>
            <option value="DELETE">DELETE</option>
            <option value="BREAK_GLASS">BREAK_GLASS / EMERGENCY</option>
            <option value="LOGIN">AUTH / LOGIN</option>
            <option value="ACCESS">READ / ACCESS</option>
          </select>
        </div>
      </div>

      {/* Conceptual Distinction Banner */}
      <div className="rounded-xl border border-teal-200 dark:border-teal-900/60 bg-teal-50/50 dark:bg-teal-950/20 p-4">
        <div className="flex items-start gap-3">
          <span className="text-lg">⚖️</span>
          <div className="text-xs text-slate-700 dark:text-slate-300 space-y-1">
            <div className="font-semibold text-teal-900 dark:text-teal-200">
              Regulatory Context: System Audit Trail vs Clinical Quality Audit
            </div>
            <p>
              The <strong>System Audit Trail</strong> records technical data access, break-glass overrides, and mutation events across platform subsystems.
              This immutable technical record serves as foundational evidence for <strong>Clinical Quality Audits</strong>, which evaluate medical protocol compliance, patient safety, and clinical outcomes.
            </p>
            <p className="text-[11px] text-slate-500 dark:text-slate-400">
              Complies with NABH Continuous Quality Improvement (CQI) and JCI Management of Information (MOI) requirements for electronic record accountability.
            </p>
          </div>
        </div>
      </div>

      {/* Audit Log Table */}
      <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 overflow-hidden shadow-sm">
        <div className="p-4 border-b border-slate-200 dark:border-slate-800 flex items-center justify-between">
          <div>
            <h2 className="text-base font-semibold text-slate-900 dark:text-slate-100">
              Audit Event Stream
            </h2>
            <p className="text-xs text-slate-500 dark:text-slate-400">
              Showing {filteredLogs.length} events from verified database audit stream
            </p>
          </div>
        </div>

        {isLoading ? (
          <div className="p-12 text-center text-slate-500 text-sm">
            <div className="inline-block animate-spin rounded-full h-6 w-6 border-2 border-teal-500 border-t-transparent mb-2" />
            <p>Querying immutable system audit logs...</p>
          </div>
        ) : error ? (
          <div className="p-8 text-center text-rose-600 dark:text-rose-400 text-sm">
            <p>Error retrieving audit stream: {error}</p>
          </div>
        ) : filteredLogs.length === 0 ? (
          <div className="p-12 text-center text-slate-500 text-sm">
            <p className="font-medium text-slate-700 dark:text-slate-300">
              No quality audit log entries recorded.
            </p>
            <p className="text-xs text-slate-500 dark:text-slate-400 mt-1">
              Events will appear as clinical users interact with the platform and execute audited operations.
            </p>
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="bg-slate-50 dark:bg-slate-800/60 text-xs uppercase text-slate-500 dark:text-slate-400 border-b border-slate-200 dark:border-slate-800">
                <tr>
                  <th className="px-4 py-3 font-semibold">Timestamp</th>
                  <th className="px-4 py-3 font-semibold">Action</th>
                  <th className="px-4 py-3 font-semibold">Entity Type</th>
                  <th className="px-4 py-3 font-semibold">Entity ID</th>
                  <th className="px-4 py-3 font-semibold">Actor User ID</th>
                  <th className="px-4 py-3 font-semibold">IP Address</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-200 dark:divide-slate-800 font-mono text-xs">
                {filteredLogs.map((log) => (
                  <tr
                    key={log.id}
                    className="hover:bg-slate-50/50 dark:hover:bg-slate-800/40 transition-colors"
                  >
                    <td className="px-4 py-3 text-slate-600 dark:text-slate-400 whitespace-nowrap">
                      {new Date(log.created_at).toLocaleString()}
                    </td>
                    <td className="px-4 py-3">
                      <span
                        className={`inline-block px-2 py-0.5 rounded text-[10px] font-semibold ${
                          log.action.includes("BREAK_GLASS") || log.action.includes("DELETE")
                            ? "bg-rose-100 text-rose-800 dark:bg-rose-950/60 dark:text-rose-300"
                            : log.action.includes("UPDATE")
                            ? "bg-amber-100 text-amber-800 dark:bg-amber-950/60 dark:text-amber-300"
                            : "bg-teal-100 text-teal-800 dark:bg-teal-950/60 dark:text-teal-300"
                        }`}
                      >
                        {log.action}
                      </span>
                    </td>
                    <td className="px-4 py-3 text-slate-700 dark:text-slate-300 font-sans">
                      {log.entity_type}
                    </td>
                    <td className="px-4 py-3 text-slate-500 dark:text-slate-400">
                      {log.entity_id || "N/A"}
                    </td>
                    <td className="px-4 py-3 text-slate-700 dark:text-slate-300">
                      {log.user_id ? `${log.user_id.slice(0, 8)}...` : "SYSTEM"}
                    </td>
                    <td className="px-4 py-3 text-slate-500 dark:text-slate-400">
                      {log.ip_address || "—"}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}
