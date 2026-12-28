"use client";

import Link from "next/link";
import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  FileText,
  Search,
  Plus,
  Filter,
  Calendar,
  Building,
  ArrowRight,
  Clock,
  CheckCircle2,
  XCircle,
  HelpCircle,
} from "lucide-react";
import { insuranceService, InsuranceClaim } from "@/services/insurance.service";
import { hospitalService } from "@/services/hospital.service";
import { StatusBadge, toneFor } from "@/components/ui/badge";
import { Skeleton } from "@/components/ui/skeleton";
import { EmptyState, ErrorState } from "@/components/ui/states";

export default function InsuranceClaimsPage() {
  const queryClient = useQueryClient();
  const [searchTerm, setSearchTerm] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [typeFilter, setTypeFilter] = useState("");
  const [showAddModal, setShowAddModal] = useState(false);

  const claimsQuery = useQuery({
    queryKey: ["insurance-claims-workspace"],
    queryFn: insuranceService.claims,
  });

  const policiesQuery = useQuery({
    queryKey: ["insurance-policies-claim-form"],
    queryFn: insuranceService.policies,
  });

  const hospitalsQuery = useQuery({
    queryKey: ["hospitals-claim-form"],
    queryFn: () => hospitalService.list({ limit: 50 }),
    enabled: showAddModal,
  });

  const patientsQuery = useQuery({
    queryKey: ["insurance-patients-claim-form"],
    queryFn: () => insuranceService.patients(),
    enabled: showAddModal,
  });

  const createClaimMutation = useMutation({
    mutationFn: insuranceService.createClaim,
    onSuccess: async () => {
      setShowAddModal(false);
      await queryClient.invalidateQueries({ queryKey: ["insurance-claims-workspace"] });
      await queryClient.invalidateQueries({ queryKey: ["insurance-summary"] });
    },
  });

  const claims = (claimsQuery.data as any)?.items ?? (claimsQuery.data as any)?.data ?? claimsQuery.data ?? [];
  const policies = (policiesQuery.data as any)?.items ?? (policiesQuery.data as any)?.data ?? policiesQuery.data ?? [];
  const hospitals = (hospitalsQuery.data as any)?.data ?? hospitalsQuery.data ?? [];
  const patients = patientsQuery.data ?? [];

  const filtered = claims.filter((c: any) => {
    const ref = c.claim_reference || c.claimReference || "";
    const prov = c.provider_name || c.providerName || "";
    const desc = c.description || "";
    const matchesSearch =
      ref.toLowerCase().includes(searchTerm.toLowerCase()) ||
      prov.toLowerCase().includes(searchTerm.toLowerCase()) ||
      desc.toLowerCase().includes(searchTerm.toLowerCase());

    const matchesStatus = statusFilter ? c.status === statusFilter : true;
    const matchesType = typeFilter ? (c.claim_type || c.claimType) === typeFilter : true;

    return matchesSearch && matchesStatus && matchesType;
  });

  return (
    <div className="mx-auto max-w-7xl space-y-6">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 border-b border-slate-200/80 pb-6">
        <div>
          <div className="inline-flex items-center gap-1.5 rounded-full bg-emerald-50 px-3 py-1 text-xs font-semibold text-emerald-800 border border-emerald-200">
            <FileText className="h-3.5 w-3.5 text-emerald-600" />
            Claims Adjudication Queue
          </div>
          <h1 className="mt-2 text-2xl sm:text-3xl font-extrabold text-slate-900">
            Insurance Claims Workspace
          </h1>
          <p className="mt-1 text-sm text-slate-600">
            Review submitted reimbursement and cashless claims, evaluate clinical evidence, and advance adjudication decisions.
          </p>
        </div>

        <div className="flex items-center gap-2">
          <Link
            href="/insurance/dashboard"
            className="inline-flex items-center gap-1.5 rounded-xl border border-slate-200 bg-white px-4 py-2.5 text-xs font-semibold text-slate-700 shadow-xs hover:bg-slate-50 transition"
          >
            &larr; Back to Dashboard
          </Link>
          <button
            type="button"
            onClick={() => setShowAddModal(true)}
            className="inline-flex items-center gap-1.5 rounded-xl bg-emerald-600 px-4 py-2.5 text-xs font-semibold text-white shadow-xs hover:bg-emerald-700 transition"
          >
            <Plus className="h-3.5 w-3.5" />
            Draft New Claim
          </button>
        </div>
      </div>

      {/* Filter / Search Bar */}
      <div className="rounded-2xl border border-slate-200/80 bg-white p-4 shadow-xs flex flex-col sm:flex-row gap-3">
        <div className="relative flex-1">
          <Search className="absolute left-3.5 top-1/2 -translate-y-1/2 h-4 w-4 text-slate-400" />
          <input
            type="text"
            placeholder="Search by claim reference (CLM-...), provider name, or description..."
            value={searchTerm}
            onChange={(e) => setSearchTerm(e.target.value)}
            className="w-full rounded-xl border border-slate-200 bg-slate-50/50 pl-10 pr-4 py-2 text-xs text-slate-900 focus:bg-white focus:border-emerald-500 focus:outline-none transition"
          />
        </div>

        <select
          value={statusFilter}
          onChange={(e) => setStatusFilter(e.target.value)}
          className="rounded-xl border border-slate-200 bg-slate-50/50 px-3.5 py-2 text-xs font-medium text-slate-700 focus:bg-white focus:border-emerald-500 focus:outline-none"
        >
          <option value="">All Statuses</option>
          <option value="DRAFT">DRAFT</option>
          <option value="SUBMITTED">SUBMITTED</option>
          <option value="UNDER_REVIEW">UNDER_REVIEW</option>
          <option value="ADDITIONAL_INFORMATION_REQUIRED">ADDITIONAL_INFORMATION_REQUIRED</option>
          <option value="APPROVED">APPROVED</option>
          <option value="REJECTED">REJECTED</option>
          <option value="SETTLED">SETTLED</option>
          <option value="CANCELLED">CANCELLED</option>
        </select>

        <select
          value={typeFilter}
          onChange={(e) => setTypeFilter(e.target.value)}
          className="rounded-xl border border-slate-200 bg-slate-50/50 px-3.5 py-2 text-xs font-medium text-slate-700 focus:bg-white focus:border-emerald-500 focus:outline-none"
        >
          <option value="">All Claim Types</option>
          <option value="CASHLESS">CASHLESS</option>
          <option value="REIMBURSEMENT">REIMBURSEMENT</option>
          <option value="PHARMACY">PHARMACY</option>
        </select>
      </div>

      {/* Claims List Table / Cards */}
      {claimsQuery.isLoading ? (
        <div className="space-y-3">
          {[1, 2, 3].map((i) => (
            <Skeleton key={i} className="h-28 w-full rounded-2xl" />
          ))}
        </div>
      ) : filtered.length === 0 ? (
        <EmptyState
          title="No insurance claims found"
          body="No claims match your current filter parameters."
        />
      ) : (
        <div className="rounded-2xl border border-slate-200/80 bg-white overflow-hidden shadow-xs">
          <div className="divide-y divide-slate-100">
            {filtered.map((claim: any) => (
              <div
                key={claim.id}
                className="p-5 flex flex-col sm:flex-row sm:items-center justify-between gap-4 hover:bg-slate-50/70 transition"
              >
                <div className="space-y-1.5">
                  <div className="flex items-center gap-2">
                    <span className="font-mono text-xs font-bold text-slate-900">
                      {claim.claim_reference || claim.claimReference}
                    </span>
                    <StatusBadge tone={toneFor(claim.status)}>{claim.status}</StatusBadge>
                    <span className="rounded-md bg-slate-100 px-2 py-0.5 text-2xs font-semibold text-slate-600">
                      {claim.claim_type || claim.claimType}
                    </span>
                  </div>

                  <p className="text-xs text-slate-600">
                    Insurer: <strong className="text-slate-800">{claim.provider_name || claim.providerName || "Insurer"}</strong>
                    {claim.hospital_name && <span> | Hospital: <strong>{claim.hospital_name}</strong></span>}
                  </p>

                  <div className="flex flex-wrap items-center gap-4 text-2xs text-slate-400">
                    <span>Date of Service: {claim.service_date || claim.serviceDate}</span>
                    {claim.amount && (
                      <span className="font-semibold text-slate-700">
                        Claimed: ₹{Number(claim.amount).toLocaleString()}
                      </span>
                    )}
                    {claim.submitted_at && (
                      <span>Submitted: {new Date(claim.submitted_at || claim.submittedAt).toLocaleDateString()}</span>
                    )}
                  </div>
                </div>

                <div className="flex items-center gap-2 shrink-0">
                  <Link
                    href={`/insurance/claims/${claim.id}`}
                    className="inline-flex items-center gap-1.5 rounded-xl bg-emerald-50 px-3.5 py-2 text-xs font-semibold text-emerald-700 hover:bg-emerald-100 transition"
                  >
                    Review &amp; Adjudicate
                    <ArrowRight className="h-3.5 w-3.5" />
                  </Link>
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Draft Claim Modal */}
      {showAddModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/40 p-4">
          <div className="w-full max-w-lg rounded-2xl bg-white p-6 shadow-xl space-y-4">
            <h3 className="text-base font-bold text-slate-900">Draft New Insurance Claim</h3>
            <form
              onSubmit={(e) => {
                e.preventDefault();
                const form = new FormData(e.currentTarget);
                createClaimMutation.mutate({
                  policyId: String(form.get("policyId")),
                  patientId: String(form.get("patientId") || "") || undefined,
                  hospitalId: String(form.get("hospitalId") || "") || undefined,
                  claimType: String(form.get("claimType")) as any,
                  serviceDate: String(form.get("serviceDate")),
                  amount: String(form.get("amount") || "") || undefined,
                  description: String(form.get("description") || "") || undefined,
                });
              }}
              className="space-y-3 text-xs"
            >
              {createClaimMutation.isError && (
                <div role="alert" className="rounded-xl border border-rose-200 bg-rose-50 px-3 py-2 text-xs font-semibold text-rose-800">
                  {(createClaimMutation.error as Error)?.message || "Failed to create claim draft."}
                </div>
              )}

              <div>
                <label className="block font-semibold text-slate-700 mb-1">Associated Policy</label>
                <select
                  name="policyId"
                  required
                  className="w-full rounded-xl border border-slate-200 px-3 py-2 text-xs"
                >
                  <option value="">-- Select Active Policy --</option>
                  {policies.map((p: any) => (
                    <option key={p.id} value={p.id}>
                      {p.policy_type || p.policyType} ({p.policy_number_reference || p.policyNumberReference})
                    </option>
                  ))}
                </select>
              </div>

              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block font-semibold text-slate-700 mb-1">Patient (Optional if derived from Policy)</label>
                  <select
                    name="patientId"
                    className="w-full rounded-xl border border-slate-200 px-3 py-2 text-xs"
                  >
                    <option value="">Auto-detect from Policy</option>
                    {patients.map((pt) => (
                      <option key={pt.id} value={pt.id}>
                        {pt.fullName} {pt.maskedEmail ? `(${pt.maskedEmail})` : ""}
                      </option>
                    ))}
                  </select>
                </div>
                <div>
                  <label className="block font-semibold text-slate-700 mb-1">Treating Hospital (Optional)</label>
                  <select
                    name="hospitalId"
                    className="w-full rounded-xl border border-slate-200 px-3 py-2 text-xs"
                  >
                    <option value="">-- None / Outpatient --</option>
                    {hospitals.map((h: any) => (
                      <option key={h.id} value={h.id}>
                        {h.name}
                      </option>
                    ))}
                  </select>
                </div>
              </div>

              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block font-semibold text-slate-700 mb-1">Claim Type</label>
                  <select
                    name="claimType"
                    required
                    className="w-full rounded-xl border border-slate-200 px-3 py-2 text-xs"
                  >
                    <option value="REIMBURSEMENT">REIMBURSEMENT</option>
                    <option value="CASHLESS">CASHLESS</option>
                    <option value="PHARMACY">PHARMACY</option>
                  </select>
                </div>
                <div>
                  <label className="block font-semibold text-slate-700 mb-1">Claim Amount (INR)</label>
                  <input
                    type="number"
                    step="0.01"
                    name="amount"
                    placeholder="e.g. 15000"
                    className="w-full rounded-xl border border-slate-200 px-3 py-2 text-xs"
                  />
                </div>
              </div>

              <div>
                <label className="block font-semibold text-slate-700 mb-1">Service Date</label>
                <input
                  type="date"
                  name="serviceDate"
                  required
                  className="w-full rounded-xl border border-slate-200 px-3 py-2 text-xs"
                />
              </div>

              <div>
                <label className="block font-semibold text-slate-700 mb-1">Clinical Description / Summary</label>
                <textarea
                  name="description"
                  rows={2}
                  placeholder="e.g. Emergency department admission and laboratory diagnostics."
                  className="w-full rounded-xl border border-slate-200 px-3 py-2 text-xs"
                />
              </div>

              <div className="pt-2 flex justify-end gap-2">
                <button
                  type="button"
                  onClick={() => setShowAddModal(false)}
                  className="rounded-xl border border-slate-200 px-4 py-2 text-xs font-semibold text-slate-600 hover:bg-slate-50"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={createClaimMutation.isPending}
                  className="rounded-xl bg-emerald-600 px-4 py-2 text-xs font-semibold text-white hover:bg-emerald-700 disabled:opacity-50"
                >
                  {createClaimMutation.isPending ? "Drafting..." : "Create Claim Draft"}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
