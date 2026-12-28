"use client";

import { useEffect, useState } from "react";
import {
  History,
  ShieldAlert,
  Clock,
  CheckCircle2,
  XCircle,
  AlertTriangle,
  Lock,
  Unlock,
  Filter,
  FileCheck,
} from "lucide-react";
import {
  emergencyService,
  type EmergencyGrant,
} from "@/services/emergency.service";
import { paramedicService, type PersistedHospitalHandover } from "@/services/paramedic.service";

export default function ParamedicHistoryPage() {
  const [grants, setGrants] = useState<EmergencyGrant[]>([]);
  const [handovers, setHandovers] = useState<PersistedHospitalHandover[]>([]);
  const [loading, setLoading] = useState(true);
  const [filterStatus, setFilterStatus] = useState<"ALL" | "ACTIVE" | "EXPIRED">("ALL");
  const [revokingId, setRevokingId] = useState<string | null>(null);
  const [actionFeedback, setActionFeedback] = useState<{ type: "success" | "error"; text: string } | null>(null);

  const loadGrants = async () => {
    setLoading(true);
    try {
      const [grantRes, handoverRes] = await Promise.allSettled([
        emergencyService.listGrants(),
        paramedicService.listHandovers(),
      ]);
      setGrants(grantRes.status === "fulfilled" ? grantRes.value : []);
      setHandovers(handoverRes.status === "fulfilled" ? handoverRes.value : []);
    } catch {
      setGrants([]);
      setHandovers([]);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadGrants();
  }, []);

  const handleRevoke = async (grantId: string) => {
    setRevokingId(grantId);
    try {
      await emergencyService.revokeAccess(grantId);
      setActionFeedback({ type: "success", text: `Grant #${grantId.slice(0, 8)} successfully revoked.` });
      await loadGrants();
      setTimeout(() => setActionFeedback(null), 4000);
    } catch (err: any) {
      setActionFeedback({
        type: "error",
        text: err?.message || "Failed to revoke grant. Please try again.",
      });
    } finally {
      setRevokingId(null);
    }
  };

  const filteredGrants = grants.filter((g) => {
    if (filterStatus === "ACTIVE") return g.active;
    if (filterStatus === "EXPIRED") return !g.active;
    return true;
  });

  return (
    <div className="space-y-6">
      {/* ── Page Header ── */}
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4 border-b border-slate-800 pb-4">
        <div>
          <div className="flex items-center gap-2">
            <History className="h-6 w-6 text-rose-500" />
            <h1 className="text-xl sm:text-2xl font-black text-white tracking-tight">
              Emergency Field Access Audit Log & History
            </h1>
          </div>
          <p className="text-sm text-slate-400 mt-1">
            Audited history of break-glass overrides, clinical justifications, and active emergency grants.
          </p>
        </div>
      </div>

      {/* ── Regulatory Audit Banner ── */}
      <div className="p-3.5 rounded-xl bg-slate-950 border border-slate-800 flex items-center gap-3 text-xs text-slate-400">
        <ShieldAlert className="h-5 w-5 shrink-0 text-rose-500" />
        <span>
          Under HIPAA §164.512(j) and DPDP §9(2) compliance regulations, all emergency field access events are cryptographically recorded and subject to independent clinical review.
        </span>
      </div>

      {actionFeedback && (
        <div
          role={actionFeedback.type === "error" ? "alert" : "status"}
          className={`p-3 rounded-xl text-xs font-bold flex items-center gap-2 border ${
            actionFeedback.type === "error"
              ? "bg-rose-950/60 border-rose-800/60 text-rose-300"
              : "bg-emerald-950/60 border-emerald-800/60 text-emerald-300"
          }`}
        >
          {actionFeedback.type === "error" ? (
            <AlertTriangle className="h-4 w-4 text-rose-400" />
          ) : (
            <CheckCircle2 className="h-4 w-4 text-emerald-400" />
          )}
          <span>{actionFeedback.text}</span>
        </div>
      )}

      {/* ── Filter Controls ── */}
      <div className="flex items-center gap-2">
        <button
          onClick={() => setFilterStatus("ALL")}
          className={`px-3 py-1.5 rounded-xl text-xs font-bold transition-colors ${
            filterStatus === "ALL"
              ? "bg-rose-600 text-white"
              : "bg-slate-800 text-slate-400 hover:text-white"
          }`}
        >
          All Records ({grants.length})
        </button>
        <button
          onClick={() => setFilterStatus("ACTIVE")}
          className={`px-3 py-1.5 rounded-xl text-xs font-bold transition-colors ${
            filterStatus === "ACTIVE"
              ? "bg-emerald-600 text-white"
              : "bg-slate-800 text-slate-400 hover:text-white"
          }`}
        >
          Active Grants ({grants.filter((g) => g.active).length})
        </button>
        <button
          onClick={() => setFilterStatus("EXPIRED")}
          className={`px-3 py-1.5 rounded-xl text-xs font-bold transition-colors ${
            filterStatus === "EXPIRED"
              ? "bg-slate-700 text-white"
              : "bg-slate-800 text-slate-400 hover:text-white"
          }`}
        >
          Expired / Revoked ({grants.filter((g) => !g.active).length})
        </button>
      </div>

      {/* ── Grants List ── */}
      {loading ? (
        <div className="p-12 text-center text-slate-400">
          <div className="animate-spin h-8 w-8 border-2 border-rose-500 border-t-transparent rounded-full mx-auto mb-3" />
          <p className="text-xs">Loading audit ledger...</p>
        </div>
      ) : filteredGrants.length === 0 ? (
        /* Empty State */
        <div className="bg-slate-800/40 rounded-2xl p-12 border border-dashed border-slate-800 text-center">
          <History className="h-12 w-12 text-slate-600 mx-auto mb-3" />
          <h3 className="text-base font-bold text-slate-300">
            No emergency field access grants or encounters recorded
          </h3>
          <p className="text-xs text-slate-500 max-w-md mx-auto mt-1">
            When break-glass access is initiated from the field, complete immutable audit records will appear here with timestamp and clinical justification.
          </p>
        </div>
      ) : (
        <div className="space-y-3">
          {filteredGrants.map((grant) => {
            const isActive = grant.active;
            const patientRef = grant.patientId || grant.patient_id || "Unspecified";
            const createdTime = grant.createdAt || grant.created_at;
            const expiresTime = grant.expiresAt || grant.expires_at;

            return (
              <div
                key={grant.id}
                className="bg-slate-800/70 border border-slate-700/60 rounded-2xl p-4 sm:p-5 flex flex-col sm:flex-row sm:items-center justify-between gap-4"
              >
                <div className="space-y-2 flex-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="font-mono font-bold text-xs text-white bg-slate-900 px-2.5 py-1 rounded-lg border border-slate-700">
                      Grant #{grant.id.slice(0, 8)}
                    </span>
                    <span
                      className={`text-[10px] font-bold px-2 py-0.5 rounded border ${
                        isActive
                          ? "bg-emerald-950/60 text-emerald-400 border-emerald-800/60"
                          : "bg-slate-900 text-slate-400 border-slate-800"
                      }`}
                    >
                      {isActive ? "ACTIVE EMERGENCY GRANT" : "EXPIRED / REVOKED"}
                    </span>
                    <span className="text-xs text-slate-400">
                      Patient ID: <span className="font-mono text-slate-300">{patientRef.slice(0, 8)}...</span>
                    </span>
                  </div>

                  {grant.reason && (
                    <div className="bg-slate-900/60 p-2.5 rounded-xl border border-slate-800 text-xs text-slate-300">
                      <span className="font-bold text-slate-400 block mb-0.5 text-[11px]">
                        Clinical Justification:
                      </span>
                      {grant.reason}
                    </div>
                  )}

                  <div className="flex flex-wrap items-center gap-4 text-[11px] text-slate-400">
                    {createdTime && (
                      <span className="flex items-center gap-1">
                        <Clock className="h-3.5 w-3.5 text-slate-500" />
                        Granted: {new Date(createdTime).toLocaleString()}
                      </span>
                    )}
                    {expiresTime && (
                      <span className="flex items-center gap-1">
                        <Clock className="h-3.5 w-3.5 text-slate-500" />
                        Expires: {new Date(expiresTime).toLocaleString()}
                      </span>
                    )}
                  </div>
                </div>

                {/* Revoke Action for Active Grants */}
                {isActive && (
                  <div className="shrink-0">
                    <button
                      type="button"
                      disabled={revokingId === grant.id}
                      onClick={() => handleRevoke(grant.id)}
                      className="w-full sm:w-auto inline-flex items-center justify-center gap-1.5 bg-rose-950/80 hover:bg-rose-900 text-rose-300 border border-rose-800/80 font-bold px-4 py-2 rounded-xl transition-colors text-xs min-h-[44px]"
                    >
                      <Lock className="h-3.5 w-3.5" />
                      {revokingId === grant.id ? "Revoking..." : "Revoke Access"}
                    </button>
                  </div>
                )}
              </div>
            );
          })}
        </div>
      )}

      {handovers.length > 0 && (
        <div className="space-y-3 pt-4 border-t border-slate-800">
          <h2 className="text-sm font-bold text-white">Hospital SBAR Handover Audit History ({handovers.length})</h2>
          {handovers.map((h) => (
            <div key={h.id} className="bg-slate-800/70 border border-slate-700/60 rounded-2xl p-4 text-xs space-y-1.5">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  <span className="font-mono font-bold text-white bg-slate-900 px-2 py-0.5 rounded border border-slate-700">
                    {h.handoverReference}
                  </span>
                  <span className="font-bold text-slate-200">{h.status}</span>
                  <span className="text-slate-400">· Hospital: {h.receivingHospitalName || h.receivingHospitalId}</span>
                </div>
                <span className="text-slate-400">{new Date(h.updatedAt).toLocaleString()}</span>
              </div>
              {h.acknowledgedByName && (
                <p className="text-emerald-300">Acknowledged by {h.acknowledgedByName}</p>
              )}
              {h.rejectionReason && (
                <p className="text-rose-300">Clarification requested: {h.rejectionReason}</p>
              )}
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
