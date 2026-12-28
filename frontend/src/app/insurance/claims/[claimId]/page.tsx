"use client";

import Link from "next/link";
import { use, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  FileText,
  ShieldCheck,
  Calendar,
  Building,
  CheckCircle2,
  XCircle,
  HelpCircle,
  Clock,
  ArrowLeft,
  FileCheck,
  MessageSquare,
  Lock,
} from "lucide-react";
import { insuranceService, InsuranceClaim, InsuranceTimelineEvent } from "@/services/insurance.service";
import { StatusBadge, toneFor } from "@/components/ui/badge";
import { Skeleton } from "@/components/ui/skeleton";
import { EmptyState, ErrorState } from "@/components/ui/states";

const CLAIM_ALLOWED_TRANSITIONS: Record<string, string[]> = {
  DRAFT: ["SUBMITTED", "CANCELLED"],
  SUBMITTED: ["UNDER_REVIEW", "ADDITIONAL_INFORMATION_REQUIRED", "APPROVED", "REJECTED"],
  UNDER_REVIEW: ["ADDITIONAL_INFORMATION_REQUIRED", "APPROVED", "REJECTED"],
  ADDITIONAL_INFORMATION_REQUIRED: ["UNDER_REVIEW", "APPROVED", "REJECTED"],
  APPROVED: ["SETTLED"],
  REJECTED: [],
  SETTLED: [],
  CANCELLED: [],
};

export default function InsuranceClaimDetailPage({
  params,
}: {
  params: Promise<{ claimId: string }>;
}) {
  const { claimId } = use(params);
  const queryClient = useQueryClient();
  const [selectedStatus, setSelectedStatus] = useState<string>("");
  const [justificationMessage, setJustificationMessage] = useState<string>("");

  const claimQuery = useQuery({
    queryKey: ["insurance-claim-detail", claimId],
    queryFn: () => insuranceService.getClaim(claimId),
  });

  const timelineQuery = useQuery({
    queryKey: ["insurance-claim-timeline", claimId],
    queryFn: () => insuranceService.claimTimeline(claimId),
  });

  const updateStatusMutation = useMutation({
    mutationFn: ({ status, message }: { status: string; message?: string }) =>
      insuranceService.updateClaimStatus(claimId, status, message),
    onSuccess: async () => {
      setSelectedStatus("");
      setJustificationMessage("");
      await queryClient.invalidateQueries({ queryKey: ["insurance-claim-detail", claimId] });
      await queryClient.invalidateQueries({ queryKey: ["insurance-claim-timeline", claimId] });
      await queryClient.invalidateQueries({ queryKey: ["insurance-claims-workspace"] });
      await queryClient.invalidateQueries({ queryKey: ["insurance-summary"] });
    },
  });

  const cancelDraftMutation = useMutation({
    mutationFn: () => insuranceService.cancelDraftClaim(claimId),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ["insurance-claim-detail", claimId] });
      await queryClient.invalidateQueries({ queryKey: ["insurance-claim-timeline", claimId] });
      await queryClient.invalidateQueries({ queryKey: ["insurance-claims-workspace"] });
      await queryClient.invalidateQueries({ queryKey: ["insurance-summary"] });
    },
  });

  const submitClaimMutation = useMutation({
    mutationFn: () => insuranceService.submitClaim(claimId),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ["insurance-claim-detail", claimId] });
      await queryClient.invalidateQueries({ queryKey: ["insurance-claim-timeline", claimId] });
      await queryClient.invalidateQueries({ queryKey: ["insurance-claims-workspace"] });
      await queryClient.invalidateQueries({ queryKey: ["insurance-summary"] });
    },
  });

  const actionError =
    (submitClaimMutation.error as Error | null)?.message ||
    (cancelDraftMutation.error as Error | null)?.message ||
    (updateStatusMutation.error as Error | null)?.message ||
    null;

  if (claimQuery.isLoading) {
    return (
      <div className="mx-auto max-w-5xl space-y-4">
        <Skeleton className="h-8 w-40" />
        <Skeleton className="h-64 w-full rounded-2xl" />
      </div>
    );
  }

  const claim = (claimQuery.data as any)?.data ?? claimQuery.data;
  if (!claim) {
    return (
      <div className="mx-auto max-w-5xl space-y-4">
        <Link href="/insurance/claims" className="inline-flex items-center gap-1 text-xs text-slate-500 hover:text-slate-800">
          <ArrowLeft className="h-3.5 w-3.5" /> Back to Claims
        </Link>
        <EmptyState title="Claim not found" body="The specified insurance claim does not exist or access is restricted." />
      </div>
    );
  }

  const timeline = (timelineQuery.data as any)?.data ?? timelineQuery.data ?? [];
  const allowedNext = CLAIM_ALLOWED_TRANSITIONS[claim.status] ?? [];

  return (
    <div className="mx-auto max-w-5xl space-y-6">
      <Link
        href="/insurance/claims"
        className="inline-flex items-center gap-1 text-xs font-semibold text-slate-500 hover:text-slate-800"
      >
        <ArrowLeft className="h-3.5 w-3.5" /> Back to Claims Queue
      </Link>

      {/* Claim Summary Card */}
      <div className="rounded-2xl border border-slate-200/80 bg-white p-6 shadow-xs space-y-4">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 border-b border-slate-100 pb-4">
          <div>
            <div className="flex items-center gap-2">
              <span className="font-mono text-sm font-bold text-slate-900">
                {claim.claim_reference || claim.claimReference}
              </span>
              <StatusBadge tone={toneFor(claim.status)}>{claim.status}</StatusBadge>
              <span className="rounded-md bg-slate-100 px-2.5 py-0.5 text-2xs font-semibold text-slate-600">
                {claim.claim_type || claim.claimType}
              </span>
            </div>
            <p className="mt-1 text-xs text-slate-500">
              Payer: <strong className="text-slate-800">{claim.provider_name || claim.providerName || "Insurer"}</strong>
              {claim.hospital_name && <span> | Treating Facility: <strong>{claim.hospital_name}</strong></span>}
            </p>
          </div>

          <div className="text-right">
            <span className="text-2xs font-bold uppercase tracking-wider text-slate-400 block">
              Claim Amount
            </span>
            <span className="text-xl font-black text-slate-900">
              {claim.amount ? `₹${Number(claim.amount).toLocaleString()}` : "Pending Amount"}
            </span>
          </div>
        </div>

        {/* Claim Metadata Grid */}
        <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 text-xs">
          <div className="p-3 rounded-xl bg-slate-50 border border-slate-100">
            <span className="text-2xs uppercase tracking-wider text-slate-400 font-semibold block">Date of Service</span>
            <span className="font-medium text-slate-800 mt-0.5 block">{claim.service_date || claim.serviceDate}</span>
          </div>
          <div className="p-3 rounded-xl bg-slate-50 border border-slate-100">
            <span className="text-2xs uppercase tracking-wider text-slate-400 font-semibold block">Policy Contract</span>
            <span className="font-mono text-slate-700 mt-0.5 block truncate">
              ID: {claim.policy_id || claim.policyId}
            </span>
          </div>
          <div className="p-3 rounded-xl bg-slate-50 border border-slate-100">
            <span className="text-2xs uppercase tracking-wider text-slate-400 font-semibold block">Patient Record</span>
            <span className="font-mono text-slate-700 mt-0.5 block truncate">
              UUID: {claim.patient_id || claim.patientId}
            </span>
          </div>
        </div>

        {claim.description && (
          <div className="p-3.5 rounded-xl bg-slate-50 border border-slate-100 text-xs text-slate-700 space-y-1">
            <span className="font-bold text-slate-900">Clinical Narrative / Description:</span>
            <p className="leading-relaxed">{claim.description}</p>
          </div>
        )}
      </div>

      {/* Clinical Evidence Linkage */}
      <div className="rounded-2xl border border-slate-200/80 bg-white p-6 shadow-xs space-y-3">
        <div className="flex items-center gap-2">
          <FileCheck className="h-5 w-5 text-emerald-600" />
          <h3 className="text-sm font-bold text-slate-900">Clinical Evidence Verification</h3>
        </div>
        <p className="text-xs text-slate-500">
          Electronic medical record provenance references linked to this claim.
        </p>

        {claim.clinical_evidence ? (
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 pt-1">
            {Object.entries(claim.clinical_evidence).map(([key, val]) => (
              <div key={key} className="p-3 rounded-xl border border-slate-100 bg-slate-50/70 text-xs">
                <span className="text-2xs font-semibold text-slate-400 uppercase tracking-wider block">
                  {key.replace(/_/g, " ")}
                </span>
                <span className="font-mono text-2xs text-slate-700 mt-0.5 block truncate">
                  {String(val)}
                </span>
              </div>
            ))}
          </div>
        ) : (
          <div className="p-3.5 rounded-xl border border-dashed border-slate-200 bg-slate-50 text-xs text-slate-500">
            No external attachment files or custom clinical records linked to this claim draft.
          </div>
        )}
      </div>

      {/* Adjudication Decision Station */}
      {allowedNext.length > 0 && (
        <div className="rounded-2xl border border-indigo-200 bg-indigo-50/40 p-6 shadow-xs space-y-4">
          <div className="flex items-center justify-between">
            <div>
              <h3 className="text-sm font-bold text-slate-900">Adjudication Action Gateway</h3>
              <p className="text-xs text-slate-500">
                Advance claim through authoritative lifecycle states.
              </p>
            </div>
            <span className="rounded-full bg-indigo-100 px-2.5 py-1 text-2xs font-bold text-indigo-800">
              Authorized Adjudicator
            </span>
          </div>

          {actionError && (
            <div role="alert" className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-2.5 text-xs font-semibold text-rose-800">
              {actionError}
            </div>
          )}

          {claim.status === "DRAFT" ? (
            <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 p-3.5 rounded-xl bg-white border border-indigo-100">
              <span className="text-xs text-slate-600">Claim is currently in DRAFT status. Submit for formal review or cancel the draft.</span>
              <div className="flex items-center gap-2 shrink-0">
                <button
                  type="button"
                  disabled={cancelDraftMutation.isPending || submitClaimMutation.isPending}
                  onClick={() => cancelDraftMutation.mutate()}
                  className="rounded-xl border border-rose-200 bg-rose-50 px-3.5 py-2 text-xs font-semibold text-rose-700 hover:bg-rose-100 disabled:opacity-50"
                >
                  {cancelDraftMutation.isPending ? "Cancelling..." : "Cancel Draft"}
                </button>
                <button
                  type="button"
                  disabled={submitClaimMutation.isPending || cancelDraftMutation.isPending}
                  onClick={() => submitClaimMutation.mutate()}
                  className="rounded-xl bg-emerald-600 px-4 py-2 text-xs font-semibold text-white hover:bg-emerald-700 disabled:opacity-50"
                >
                  {submitClaimMutation.isPending ? "Submitting..." : "Submit Claim for Adjudication"}
                </button>
              </div>
            </div>
          ) : (
            <div className="space-y-3">
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <div>
                  <label className="block text-2xs font-bold uppercase tracking-wider text-slate-600 mb-1">
                    Select New Status
                  </label>
                  <select
                    value={selectedStatus}
                    onChange={(e) => setSelectedStatus(e.target.value)}
                    className="w-full rounded-xl border border-slate-200 bg-white px-3 py-2 text-xs font-semibold text-slate-800 focus:outline-none focus:border-indigo-500"
                  >
                    <option value="">-- Choose Decision --</option>
                    {allowedNext.map((st) => (
                      <option key={st} value={st}>
                        {st}
                      </option>
                    ))}
                  </select>
                </div>

                <div>
                  <label className="block text-2xs font-bold uppercase tracking-wider text-slate-600 mb-1">
                    Adjudication Justification / Comment (Optional)
                  </label>
                  <input
                    type="text"
                    placeholder="e.g. Approved per Section 4.2 of policy coverage terms."
                    value={justificationMessage}
                    onChange={(e) => setJustificationMessage(e.target.value)}
                    className="w-full rounded-xl border border-slate-200 bg-white px-3 py-2 text-xs text-slate-800 focus:outline-none focus:border-indigo-500"
                  />
                </div>
              </div>

              <div className="flex justify-end pt-2">
                <button
                  type="button"
                  disabled={!selectedStatus || updateStatusMutation.isPending}
                  onClick={() =>
                    updateStatusMutation.mutate({
                      status: selectedStatus,
                      message: justificationMessage.trim() || undefined,
                    })
                  }
                  className="rounded-xl bg-indigo-600 px-5 py-2 text-xs font-semibold text-white hover:bg-indigo-700 disabled:opacity-40 transition"
                >
                  {updateStatusMutation.isPending ? "Recording Decision..." : "Commit Adjudication Decision"}
                </button>
              </div>
            </div>
          )}
        </div>
      )}

      {/* Chronological Audit Timeline */}
      <div className="rounded-2xl border border-slate-200/80 bg-white p-6 shadow-xs space-y-4">
        <h3 className="text-sm font-bold text-slate-900">
          Claim Audit Lifecycle Timeline ({timeline.length})
        </h3>

        {timeline.length === 0 ? (
          <p className="text-xs text-slate-500 italic py-2">
            No audit events recorded yet for this claim.
          </p>
        ) : (
          <div className="space-y-3">
            {timeline.map((event: InsuranceTimelineEvent) => (
              <div
                key={event.id}
                className="flex items-start gap-3 p-3.5 rounded-xl border border-slate-100 bg-slate-50/60 text-xs"
              >
                <Clock className="h-4 w-4 text-slate-400 mt-0.5 shrink-0" />
                <div className="flex-1 space-y-0.5">
                  <div className="flex items-center justify-between">
                    <span className="font-bold text-slate-900">{event.eventType}</span>
                    <span className="text-2xs text-slate-400 font-mono">
                      {new Date(event.createdAt).toLocaleString()}
                    </span>
                  </div>
                  <p className="text-slate-600">{event.message}</p>
                  <div className="pt-0.5">
                    <StatusBadge tone={toneFor(event.status)}>{event.status}</StatusBadge>
                  </div>
                </div>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
