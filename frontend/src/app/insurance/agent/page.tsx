"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useAuthStore } from "@/store/auth-store";
import { Button } from "@/components/ui/button";
import { StatusBadge, toneFor } from "@/components/ui/badge";
import { EmptyState, ErrorState } from "@/components/ui/states";
import {
  InsuranceClaim,
  InsurancePreauthorization,
  insuranceService,
} from "@/services/insurance.service";

const claimNextStatuses: Record<string, string[]> = {
  SUBMITTED: ["UNDER_REVIEW", "ADDITIONAL_INFORMATION_REQUIRED", "APPROVED", "REJECTED"],
  UNDER_REVIEW: ["ADDITIONAL_INFORMATION_REQUIRED", "APPROVED", "REJECTED"],
  ADDITIONAL_INFORMATION_REQUIRED: ["UNDER_REVIEW", "APPROVED", "REJECTED"],
  APPROVED: ["SETTLED"],
};

const preauthorizationNextStatuses: Record<string, string[]> = {
  SUBMITTED: ["UNDER_REVIEW", "ADDITIONAL_INFORMATION_REQUIRED", "APPROVED", "REJECTED"],
  UNDER_REVIEW: ["ADDITIONAL_INFORMATION_REQUIRED", "APPROVED", "REJECTED"],
  ADDITIONAL_INFORMATION_REQUIRED: ["UNDER_REVIEW", "APPROVED", "REJECTED"],
};

export default function InsuranceReviewPage() {
  const queryClient = useQueryClient();
  const role = useAuthStore((state) => state.session?.user.role);
  const canUpdate = ["INSURANCE_AGENT", "HOSPITAL_ADMIN", "SYSTEM_ADMIN"].includes(
    role ?? "",
  );
  const claims = useQuery({
    queryKey: ["insurance-claims"],
    queryFn: insuranceService.claims,
  });
  const preauthorizations = useQuery({
    queryKey: ["insurance-preauthorizations"],
    queryFn: insuranceService.preauthorizations,
  });
  const claimStatus = useMutation({
    mutationFn: ({ id, status }: { id: string; status: string }) =>
      insuranceService.updateClaimStatus(id, status),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ["insurance-claims"] });
    },
  });
  const preauthorizationStatus = useMutation({
    mutationFn: ({ id, status }: { id: string; status: string }) =>
      insuranceService.updatePreauthorizationStatus(id, status),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ["insurance-preauthorizations"] });
    },
  });

  if (claims.error || preauthorizations.error) {
    const error = claims.error ?? preauthorizations.error;
    return (
      <ErrorState
        title="Insurance work queue is unavailable"
        body={error instanceof Error ? error.message : "Please try again later."}
      />
    );
  }

  const claimRows = claims.data ?? [];
  const preauthRows = preauthorizations.data ?? [];
  const pendingClaims = claimRows.filter((claim) =>
    ["SUBMITTED", "UNDER_REVIEW", "ADDITIONAL_INFORMATION_REQUIRED"].includes(claim.status),
  );
  const pendingPreauths = preauthRows.filter((item) =>
    ["SUBMITTED", "UNDER_REVIEW", "ADDITIONAL_INFORMATION_REQUIRED"].includes(item.status),
  );

  return (
    <div className="mx-auto max-w-6xl space-y-7">
      <header>
        <p className="text-sm font-semibold uppercase tracking-wider text-medical-600">Scoped review queue</p>
        <h1 className="mt-1 text-3xl font-black text-navy-900">Insurance requests</h1>
        <p className="mt-2 max-w-3xl text-slate-600">
          Status updates are recorded by MediNexus and may reflect information supplied by an insurer. They are not independently verified insurer decisions.
        </p>
      </header>

      <section className="rounded-card border border-slate-200 bg-white p-5 shadow-sm">
        <h2 className="mb-4 text-xl font-bold text-navy-900">Claims</h2>
        {claims.isLoading ? <p className="text-sm text-slate-500">Loading claims…</p> : pendingClaims.length === 0 ? (
          <EmptyState title="No claims awaiting review" body="Newly submitted claims in your authorized scope will appear here." />
        ) : (
          <div className="space-y-3">
            {pendingClaims.map((claim) => (
              <ClaimReviewCard
                key={claim.id}
                claim={claim}
                canUpdate={canUpdate}
                role={role}
                onStatusChange={(status) => claimStatus.mutate({ id: claim.id, status })}
                isSaving={claimStatus.isPending}
              />
            ))}
          </div>
        )}
      </section>

      <section className="rounded-card border border-slate-200 bg-white p-5 shadow-sm">
        <h2 className="mb-4 text-xl font-bold text-navy-900">Preauthorization</h2>
        {preauthorizations.isLoading ? <p className="text-sm text-slate-500">Loading requests…</p> : pendingPreauths.length === 0 ? (
          <EmptyState title="No preauthorizations awaiting review" body="Submitted requests in your authorized scope will appear here." />
        ) : (
          <div className="space-y-3">
            {pendingPreauths.map((request) => (
              <PreauthorizationReviewCard
                key={request.id}
                request={request}
                canUpdate={canUpdate}
                role={role}
                onStatusChange={(status) => preauthorizationStatus.mutate({ id: request.id, status })}
                isSaving={preauthorizationStatus.isPending}
              />
            ))}
          </div>
        )}
        {(claimStatus.error || preauthorizationStatus.error) && (
          <p role="alert" className="mt-3 text-sm text-red-700">
            {(claimStatus.error ?? preauthorizationStatus.error) instanceof Error
              ? (claimStatus.error ?? preauthorizationStatus.error as Error).message
              : "The status update failed."}
          </p>
        )}
      </section>
    </div>
  );
}

function ClaimReviewCard({
  claim,
  canUpdate,
  role,
  onStatusChange,
  isSaving,
}: {
  claim: InsuranceClaim;
  canUpdate: boolean;
  role: string | undefined;
  onStatusChange: (status: string) => void;
  isSaving: boolean;
}) {
  return (
    <article className="flex flex-wrap items-start justify-between gap-4 rounded-xl border border-slate-200 p-4">
      <div>
        <h3 className="font-bold text-navy-900">{claim.claimReference} · {claim.providerName}</h3>
        <p className="mt-1 text-sm text-slate-500">{claim.claimType} · Service {claim.serviceDate} · {claim.amount ? `Amount reference ${claim.amount}` : "No amount reference"}</p>
        <p className="mt-1 text-xs text-slate-500">Reference only; claim documents are not connected to the secure vault.</p>
      </div>
      <div className="flex flex-wrap items-center gap-2">
        <StatusBadge tone={toneFor(claim.status)}>{pretty(claim.status)}</StatusBadge>
        {canUpdate && (claimNextStatuses[claim.status] ?? [])
          .filter((status) => role !== "HOSPITAL_ADMIN" || [
            "UNDER_REVIEW",
            "ADDITIONAL_INFORMATION_REQUIRED",
          ].includes(status))
          .map((status) => (
          <Button
            key={status}
            size="sm"
            variant="secondary"
            disabled={status === claim.status}
            isLoading={isSaving}
            onClick={() => onStatusChange(status)}
          >
            {pretty(status)}
          </Button>
        ))}
      </div>
    </article>
  );
}

function PreauthorizationReviewCard({
  request,
  canUpdate,
  role,
  onStatusChange,
  isSaving,
}: {
  request: InsurancePreauthorization;
  canUpdate: boolean;
  role: string | undefined;
  onStatusChange: (status: string) => void;
  isSaving: boolean;
}) {
  return (
    <article className="flex flex-wrap items-start justify-between gap-4 rounded-xl border border-slate-200 p-4">
      <div>
        <h3 className="font-bold text-navy-900">{request.requestReference} · {request.hospitalName}</h3>
        <p className="mt-1 text-sm text-slate-500">{request.providerName} · Planned service {request.serviceDate}</p>
      </div>
      <div className="flex flex-wrap items-center gap-2">
        <StatusBadge tone={toneFor(request.status)}>{pretty(request.status)}</StatusBadge>
        {canUpdate && (preauthorizationNextStatuses[request.status] ?? [])
          .filter((status) => role !== "HOSPITAL_ADMIN" || [
            "UNDER_REVIEW",
            "ADDITIONAL_INFORMATION_REQUIRED",
          ].includes(status))
          .map((status) => (
          <Button
            key={status}
            size="sm"
            variant="secondary"
            disabled={status === request.status}
            isLoading={isSaving}
            onClick={() => onStatusChange(status)}
          >
            {pretty(status)}
          </Button>
        ))}
      </div>
    </article>
  );
}

function pretty(value: string) {
  return value.replaceAll("_", " ").toLowerCase().replace(/\b\w/g, (letter) => letter.toUpperCase());
}
