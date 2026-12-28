"use client";

import { useState, useEffect } from "react";
import { useSearchParams } from "next/navigation";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { emergencyService, type EmergencyGrant } from "@/services/emergency.service";
import { Button } from "@/components/ui/button";
import {
  KeyRound,
  ShieldAlert,
  Clock,
  AlertTriangle,
  CheckCircle2,
  AlertCircle,
  XCircle,
  ArrowRight,
  ShieldCheck,
  User,
  History,
} from "lucide-react";
import { Skeleton } from "@/components/ui/skeleton";
import Link from "next/link";

export default function BreakGlassWorkspacePage() {
  const searchParams = useSearchParams();
  const queryClient = useQueryClient();

  const [patientId, setPatientId] = useState("");
  const [reason, setReason] = useState("");
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [successMsg, setSuccessMsg] = useState<string | null>(null);

  useEffect(() => {
    const qPid = searchParams.get("patientId");
    if (qPid) {
      setPatientId(qPid);
    }
  }, [searchParams]);

  // Queries
  const { data: grants = [], isLoading } = useQuery({
    queryKey: ["emergency-clinician-my-grants"],
    queryFn: () => emergencyService.listGrants(),
  });

  // Mutations
  const grantMutation = useMutation({
    mutationFn: async ({ pId, rsn }: { pId: string; rsn: string }) => {
      return emergencyService.grantAccess(pId, rsn);
    },
    onSuccess: (data) => {
      setSuccessMsg(`Emergency access granted successfully for patient ${patientId}. Grant ID: ${data.id}`);
      setErrorMsg(null);
      setReason("");
      queryClient.invalidateQueries({ queryKey: ["emergency-clinician-my-grants"] });
      queryClient.invalidateQueries({ queryKey: ["emergency-clinician-summary"] });
    },
    onError: (err: any) => {
      setErrorMsg(err?.message || "Failed to create break-glass emergency access grant.");
      setSuccessMsg(null);
    },
  });

  const revokeMutation = useMutation({
    mutationFn: async (grantId: string) => {
      return emergencyService.revokeAccess(grantId);
    },
    onSuccess: () => {
      setSuccessMsg("Break-glass emergency grant revoked successfully.");
      setErrorMsg(null);
      queryClient.invalidateQueries({ queryKey: ["emergency-clinician-my-grants"] });
      queryClient.invalidateQueries({ queryKey: ["emergency-clinician-summary"] });
    },
    onError: (err: any) => {
      setErrorMsg(err?.message || "Failed to revoke emergency access grant.");
      setSuccessMsg(null);
    },
  });

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (!patientId.trim()) {
      setErrorMsg("Target patient profile ID is required.");
      return;
    }
    if (reason.trim().length < 10) {
      setErrorMsg("Clinical emergency justification must be at least 10 characters long.");
      return;
    }
    grantMutation.mutate({ pId: patientId.trim(), rsn: reason.trim() });
  };

  const activeGrants = grants.filter((g) => g.active);
  const historicGrants = grants.filter((g) => !g.active);

  return (
    <div className="mx-auto max-w-7xl space-y-8">
      {/* Header */}
      <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between rounded-2xl border border-slate-200 bg-white p-6 shadow-xs">
        <div>
          <div className="inline-flex items-center gap-1.5 rounded-full bg-red-50 px-3 py-1 text-xs font-semibold text-red-800 border border-red-200/80 mb-2">
            <KeyRound className="h-3.5 w-3.5 text-red-600" />
            Audited Clinical Break-Glass
          </div>
          <h1 className="text-2xl font-black text-slate-900 tracking-tight">
            Break-Glass Emergency Access Workspace
          </h1>
          <p className="text-xs text-slate-500 mt-1">
            Emergency clinician override station for patient critical care records with mandatory clinical justification and 15-minute TTL.
          </p>
        </div>

        <div className="flex items-center gap-2">
          <span className="rounded-xl border border-red-200 bg-red-50 px-3.5 py-2 text-xs font-semibold text-red-800 flex items-center gap-1.5">
            <Clock className="h-4 w-4" />
            15-Minute Expiry Limit
          </span>
        </div>
      </div>

      {/* Critical HIPAA / Governance Warning */}
      <div className="rounded-2xl border border-red-300 bg-red-50/70 p-6 shadow-xs space-y-3">
        <div className="flex items-start gap-3">
          <ShieldAlert className="h-6 w-6 text-red-700 shrink-0 mt-0.5" />
          <div className="space-y-1.5 text-xs text-red-950">
            <h2 className="text-sm font-bold">
              Emergency Protocol & Regulatory Warning
            </h2>
            <p className="leading-relaxed">
              Break-glass access permits immediate clinical inspection of vital patient allergies, current medications, major conditions, and emergency contacts when the patient is unable to provide express consent.
            </p>
            <p className="leading-relaxed font-semibold">
              Every request is permanently recorded in the institutional audit log with your clinician ID, target patient ID, timestamp, and clinical justification. Rate limits enforce a maximum of 5 requests per hour. Personal notes remain masked.
            </p>
          </div>
        </div>
      </div>

      {successMsg && (
        <div className="rounded-xl border border-emerald-200 bg-emerald-50 p-4 text-xs font-medium text-emerald-900 flex items-center gap-2">
          <CheckCircle2 className="h-4 w-4 text-emerald-600 shrink-0" />
          <span>{successMsg}</span>
        </div>
      )}

      {errorMsg && (
        <div className="rounded-xl border border-red-200 bg-red-50 p-4 text-xs font-medium text-red-900 flex items-center gap-2">
          <AlertCircle className="h-4 w-4 text-red-600 shrink-0" />
          <span>{errorMsg}</span>
        </div>
      )}

      {/* Request Form */}
      <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-xs space-y-5">
        <h2 className="text-base font-bold text-slate-900 flex items-center gap-2">
          <KeyRound className="h-5 w-5 text-red-600" />
          Request Break-Glass Emergency Access
        </h2>

        <form onSubmit={handleSubmit} className="space-y-4">
          <div className="grid gap-4 sm:grid-cols-2">
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">
                Target Patient Profile ID *
              </label>
              <input
                type="text"
                placeholder="UUID format (e.g. 550e8400-e29b-41d4-a716-446655440000)"
                value={patientId}
                onChange={(e) => setPatientId(e.target.value)}
                className="w-full rounded-xl border border-slate-300 p-2.5 text-xs text-slate-900 focus:border-red-500 focus:outline-hidden"
                required
              />
            </div>

            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">
                Authorized Access Scope
              </label>
              <input
                type="text"
                value="MINIMAL_EMERGENCY_PROFILE (15-Min TTL)"
                disabled
                className="w-full rounded-xl border border-slate-200 bg-slate-50 p-2.5 text-xs text-slate-500 cursor-not-allowed font-mono"
              />
            </div>
          </div>

          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">
              Clinical Emergency Justification * (Min 10 characters)
            </label>
            <textarea
              rows={3}
              placeholder="State explicit clinical emergency reason (e.g. 'Unconscious acute trauma patient with suspected opioid toxicity requiring immediate allergy and medication review')..."
              value={reason}
              onChange={(e) => setReason(e.target.value)}
              className="w-full rounded-xl border border-slate-300 p-2.5 text-xs text-slate-900 focus:border-red-500 focus:outline-hidden"
              required
            />
            <span className="text-2xs text-slate-400 mt-1 block">
              Character count: {reason.trim().length} / 10 required
            </span>
          </div>

          <div className="flex items-center justify-end gap-3 pt-2">
            <Button
              type="submit"
              disabled={grantMutation.isPending || reason.trim().length < 10 || !patientId.trim()}
              className="bg-red-600 text-white text-xs hover:bg-red-700 disabled:opacity-50 px-6 py-2.5 rounded-xl font-bold"
            >
              <KeyRound className="h-4 w-4 mr-1.5" />
              {grantMutation.isPending ? "Authenticating Grant..." : "Authorize Break-Glass Access"}
            </Button>
          </div>
        </form>
      </div>

      {/* Active Grants List */}
      <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-xs space-y-4">
        <div className="flex items-center justify-between">
          <h2 className="text-base font-bold text-slate-900 flex items-center gap-2">
            <ShieldCheck className="h-5 w-5 text-emerald-600" />
            Your Active Break-Glass Grants ({activeGrants.length})
          </h2>
          <span className="rounded-full bg-emerald-50 text-emerald-800 border border-emerald-200 px-2.5 py-0.5 text-2xs font-bold uppercase">
            LIVE ACCESS
          </span>
        </div>

        {isLoading ? (
          <Skeleton className="h-28 rounded-xl" />
        ) : activeGrants.length === 0 ? (
          <div className="rounded-xl border border-dashed border-slate-200 bg-slate-50 p-6 text-center text-xs text-slate-500">
            No active break-glass grants currently assigned to your clinician account.
          </div>
        ) : (
          <div className="space-y-3">
            {activeGrants.map((grant) => (
              <div
                key={grant.id}
                className="p-4 rounded-xl border border-emerald-200 bg-emerald-50/30 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4"
              >
                <div>
                  <div className="flex items-center gap-2">
                    <span className="font-bold text-xs text-slate-900">
                      Patient ID: {grant.patient_id || grant.patientId}
                    </span>
                    <span className="rounded-full bg-emerald-100 text-emerald-800 px-2 py-0.5 text-2xs font-bold">
                      ACTIVE (TTL 15 MIN)
                    </span>
                  </div>
                  <p className="mt-1 text-xs text-slate-600">
                    Justification: <span className="font-medium italic">{grant.reason}</span>
                  </p>
                  <p className="mt-1 text-2xs text-slate-500 flex items-center gap-2">
                    <span>Scope: {grant.scope}</span>
                    <span>•</span>
                    <span className="flex items-center gap-1 text-red-600 font-semibold">
                      <Clock className="h-3 w-3" />
                      Expires: {new Date(grant.expires_at || grant.expiresAt || "").toLocaleTimeString()}
                    </span>
                  </p>
                </div>

                <div className="flex items-center gap-2 shrink-0">
                  <Link
                    href={`/emergency-clinician/patients?grantId=${grant.id}`}
                    className="inline-flex items-center gap-1 rounded-lg bg-red-600 px-3.5 py-2 text-xs font-semibold text-white hover:bg-red-700"
                  >
                    <span>View Profile</span>
                    <ArrowRight className="h-3 w-3" />
                  </Link>

                  <Button
                    variant="secondary"
                    onClick={() => revokeMutation.mutate(grant.id)}
                    disabled={revokeMutation.isPending}
                    className="text-xs text-red-700 border-red-200 hover:bg-red-50"
                  >
                    <XCircle className="h-3.5 w-3.5 mr-1" />
                    Revoke
                  </Button>
                </div>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* Historical Grants Audit */}
      {historicGrants.length > 0 && (
        <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-xs space-y-4">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-bold text-slate-900 flex items-center gap-2">
              <History className="h-4 w-4 text-slate-400" />
              Prior Expired & Revoked Grants Audit ({historicGrants.length})
            </h2>
          </div>

          <div className="divide-y divide-slate-100 text-xs">
            {historicGrants.map((grant) => (
              <div key={grant.id} className="py-3 flex items-center justify-between gap-3 text-slate-600">
                <div>
                  <span className="font-mono text-2xs text-slate-500">ID: {grant.id.slice(0, 8)}...</span>
                  <span className="ml-2 font-medium text-slate-800">Patient: {(grant.patient_id || grant.patientId || "").slice(0, 8)}...</span>
                  <p className="text-2xs text-slate-400 mt-0.5 truncate max-w-md">Reason: {grant.reason}</p>
                </div>
                <div className="text-right shrink-0">
                  <span className="rounded-full bg-slate-100 px-2 py-0.5 text-2xs font-semibold text-slate-600">
                    {grant.revoked_at || grant.revokedAt ? "REVOKED" : "EXPIRED"}
                  </span>
                  <p className="text-3xs text-slate-400 mt-0.5">
                    {new Date(grant.created_at || grant.createdAt || "").toLocaleDateString()}
                  </p>
                </div>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
