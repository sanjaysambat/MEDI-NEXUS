"use client";

import { useEffect, useState } from "react";
import {
  History,
  ShieldCheck,
  Search,
  Clock,
  Inbox,
  Filter,
  User,
  Info,
} from "lucide-react";
import {
  hrService,
} from "@/services/hr.service";
import type { AuditLogItem } from "@/services/admin.service";

export default function HrAuditPage() {
  const [logs, setLogs] = useState<AuditLogItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [filterAction, setFilterAction] = useState("");

  useEffect(() => {
    async function loadLogs() {
      setLoading(true);
      try {
        const data = await hrService.getAuditLogs({ limit: 50 });
        setLogs(data);
      } catch {
        setLogs([]);
      } finally {
        setLoading(false);
      }
    }
    loadLogs();
  }, []);

  const filteredLogs = logs.filter((l) =>
    filterAction ? l.action.toLowerCase().includes(filterAction.toLowerCase()) : true
  );

  return (
    <div className="space-y-6">
      {/* ── Page Header ── */}
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4 border-b border-slate-800 pb-4">
        <div>
          <div className="flex items-center gap-2">
            <History className="h-6 w-6 text-indigo-400" />
            <h1 className="text-xl sm:text-2xl font-black text-white tracking-tight">
              Clinical Workforce Audit Trail & Credentialing History
            </h1>
          </div>
          <p className="text-sm text-slate-400 mt-1">
            System audit stream of workforce modifications, practitioner verification changes, and access events.
          </p>
        </div>
      </div>

      {/* ── Regulatory Audit Banner ── */}
      <div className="p-3.5 rounded-xl bg-slate-950 border border-slate-800 flex items-center gap-3 text-xs text-slate-400">
        <Info className="h-5 w-5 shrink-0 text-indigo-400" />
        <span>
          Audit events are logged in the standard system audit trail. WORM / immutable compliance storage requires future infrastructure provisioning.
        </span>
      </div>

      {/* ── Filter ── */}
      <div className="flex items-center gap-3">
        <input
          type="text"
          value={filterAction}
          onChange={(e) => setFilterAction(e.target.value)}
          placeholder="Filter by audit action (e.g. UPDATE, LOGIN, CREATE)..."
          className="bg-slate-900 border border-slate-700 rounded-xl px-4 py-2.5 text-xs text-white placeholder-slate-500 focus:ring-2 focus:ring-indigo-500 max-w-sm w-full min-h-[44px]"
        />
      </div>

      {/* ── Audit Logs List ── */}
      {loading ? (
        <div className="p-12 text-center text-slate-400">
          <div className="animate-spin h-8 w-8 border-2 border-indigo-500 border-t-transparent rounded-full mx-auto mb-3" />
          <p className="text-xs">Querying audit logs ledger...</p>
        </div>
      ) : filteredLogs.length === 0 ? (
        /* Empty State */
        <div className="bg-slate-800/40 rounded-2xl p-12 border border-dashed border-slate-800 text-center">
          <History className="h-12 w-12 text-slate-600 mx-auto mb-3" />
          <h3 className="text-base font-bold text-slate-300">No HR audit logs recorded</h3>
          <p className="text-xs text-slate-500 max-w-md mx-auto mt-1">
            No audit log entries found matching your filter parameters.
          </p>
        </div>
      ) : (
        <div className="space-y-3">
          {filteredLogs.map((log) => (
            <div
              key={log.id}
              className="bg-slate-800/70 border border-slate-700/60 rounded-2xl p-4 sm:p-5 flex flex-col sm:flex-row sm:items-center justify-between gap-3 hover:border-slate-600 transition-all text-xs"
            >
              <div className="space-y-1">
                <div className="flex items-center gap-2">
                  <span className="font-mono font-bold text-white bg-slate-900 px-2 py-0.5 rounded border border-slate-700">
                    {log.action}
                  </span>
                  <span className="font-bold text-indigo-300">
                    Entity: {log.entity_type} {log.entity_id ? `(${log.entity_id.slice(0, 8)}...)` : ""}
                  </span>
                </div>
                {log.user_id && (
                  <p className="text-slate-400 font-mono text-[11px]">
                    Actor User ID: {log.user_id}
                  </p>
                )}
              </div>

              <div className="flex items-center gap-2 text-slate-500 font-mono text-[11px] shrink-0">
                <Clock className="h-3.5 w-3.5 text-slate-400" />
                <span>{new Date(log.created_at).toLocaleString()}</span>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
