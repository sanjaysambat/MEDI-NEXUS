"use client";

import { useState } from "react";
import Link from "next/link";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import {
  Calendar,
  Clock,
  FileText,
  Plus,
  RefreshCw,
  ShieldCheck,
  X,
  CheckCircle2,
  AlertTriangle,
} from "lucide-react";
import { insuranceService } from "@/services/insurance.service";
import { hospitalService } from "@/services/hospital.service";
import { Skeleton } from "@/components/ui/skeleton";
import { EmptyState } from "@/components/ui/states";
import { Modal } from "@/components/ui/modal";

export default function PatientInsurancePage() {
  const queryClient = useQueryClient();
  const [activeTab, setActiveTab] = useState<"POLICIES" | "CLAIMS" | "PREAUTHS">("POLICIES");
  const [feedback, setFeedback] = useState<{ type: "success" | "error"; text: string } | null>(null);

  const [isPolicyOpen, setIsPolicyOpen] = useState(false);
  const [isClaimOpen, setIsClaimOpen] = useState(false);
  const [isPreauthOpen, setIsPreauthOpen] = useState(false);

  const [policyForm, setPolicyForm] = useState({
    providerId: "",
    policyNumber: "",
    policyType: "Comprehensive",
    startDate: "2026-01-01",
    endDate: "",
    coverageSummary: "",
  });

  const [claimForm, setClaimForm] = useState({
    policyId: "",
    hospitalId: "",
    claimType: "REIMBURSEMENT" as "CASHLESS" | "REIMBURSEMENT" | "PHARMACY",
    serviceDate: new Date().toISOString().slice(0, 10),
    amount: "",
    description: "",
  });

  const [preauthForm, setPreauthForm] = useState({
    policyId: "",
    hospitalId: "",
    serviceDate: new Date(Date.now() + 86_400_000).toISOString().slice(0, 10),
    amount: "",
    description: "",
  });

  const summary = useQuery({
    queryKey: ["insurance-summary-patient"],
    queryFn: insuranceService.summary,
    staleTime: 60_000,
  });

  const providersQuery = useQuery({
    queryKey: ["insurance-providers-patient"],
    queryFn: insuranceService.providers,
    staleTime: 60_000,
  });

  const hospitalsQuery = useQuery({
    queryKey: ["insurance-hospitals-patient"],
    queryFn: () => hospitalService.list({ limit: 50 }),
    staleTime: 60_000,
  });

  const policiesQuery = useQuery({
    queryKey: ["insurance-policies-patient"],
    queryFn: insuranceService.policies,
    staleTime: 60_000,
  });

  const claimsQuery = useQuery({
    queryKey: ["insurance-claims-patient"],
    queryFn: insuranceService.claims,
    staleTime: 60_000,
  });

  const preauthsQuery = useQuery({
    queryKey: ["insurance-preauths-patient"],
    queryFn: insuranceService.preauthorizations,
    staleTime: 60_000,
  });

  const invalidateAll = async () => {
    await Promise.all([
      queryClient.invalidateQueries({ queryKey: ["insurance-summary-patient"] }),
      queryClient.invalidateQueries({ queryKey: ["insurance-policies-patient"] }),
      queryClient.invalidateQueries({ queryKey: ["insurance-claims-patient"] }),
      queryClient.invalidateQueries({ queryKey: ["insurance-preauths-patient"] }),
    ]);
  };

  const createPolicyMutation = useMutation({
    mutationFn: () =>
      insuranceService.createPolicy({
        providerId: policyForm.providerId,
        policyNumber: policyForm.policyNumber,
        policyType: policyForm.policyType,
        startDate: policyForm.startDate,
        endDate: policyForm.endDate || undefined,
        coverageSummary: policyForm.coverageSummary || undefined,
      }),
    onSuccess: async () => {
      setFeedback({ type: "success", text: "Insurance policy registered successfully." });
      setIsPolicyOpen(false);
      await invalidateAll();
    },
    onError: (err: any) => {
      setFeedback({ type: "error", text: err?.message || "Failed to register insurance policy." });
    },
  });

  const createClaimMutation = useMutation({
    mutationFn: () =>
      insuranceService.createClaim({
        policyId: claimForm.policyId,
        hospitalId: claimForm.hospitalId || undefined,
        claimType: claimForm.claimType,
        serviceDate: claimForm.serviceDate,
        amount: claimForm.amount || undefined,
        description: claimForm.description || undefined,
      }),
    onSuccess: async () => {
      setFeedback({ type: "success", text: "Draft claim created. Submit when ready for payer review." });
      setIsClaimOpen(false);
      setActiveTab("CLAIMS");
      await invalidateAll();
    },
    onError: (err: any) => {
      setFeedback({ type: "error", text: err?.message || "Failed to create draft claim." });
    },
  });

  const submitClaimMutation = useMutation({
    mutationFn: (claimId: string) => insuranceService.submitClaim(claimId),
    onSuccess: async () => {
      setFeedback({ type: "success", text: "Insurance claim submitted for adjudication." });
      await invalidateAll();
    },
    onError: (err: any) => {
      setFeedback({ type: "error", text: err?.message || "Failed to submit draft claim." });
    },
  });

  const cancelClaimMutation = useMutation({
    mutationFn: (claimId: string) => insuranceService.cancelDraftClaim(claimId),
    onSuccess: async () => {
      setFeedback({ type: "success", text: "Draft claim cancelled." });
      await invalidateAll();
    },
    onError: (err: any) => {
      setFeedback({ type: "error", text: err?.message || "Failed to cancel draft claim." });
    },
  });

  const createPreauthMutation = useMutation({
    mutationFn: () =>
      insuranceService.createPreauthorization({
        policyId: preauthForm.policyId,
        hospitalId: preauthForm.hospitalId,
        serviceDate: preauthForm.serviceDate,
        amount: preauthForm.amount || undefined,
        description: preauthForm.description || undefined,
      }),
    onSuccess: async () => {
      setFeedback({ type: "success", text: "Pre-authorization draft created." });
      setIsPreauthOpen(false);
      setActiveTab("PREAUTHS");
      await invalidateAll();
    },
    onError: (err: any) => {
      setFeedback({ type: "error", text: err?.message || "Failed to create pre-authorization draft." });
    },
  });

  const submitPreauthMutation = useMutation({
    mutationFn: (id: string) => insuranceService.submitPreauthorization(id),
    onSuccess: async () => {
      setFeedback({ type: "success", text: "Pre-authorization submitted for medical necessity review." });
      await invalidateAll();
    },
    onError: (err: any) => {
      setFeedback({ type: "error", text: err?.message || "Failed to submit pre-authorization." });
    },
  });

  const cancelPreauthMutation = useMutation({
    mutationFn: (id: string) => insuranceService.cancelDraftPreauthorization(id),
    onSuccess: async () => {
      setFeedback({ type: "success", text: "Pre-authorization draft cancelled." });
      await invalidateAll();
    },
    onError: (err: any) => {
      setFeedback({ type: "error", text: err?.message || "Failed to cancel pre-authorization." });
    },
  });

  const policies = policiesQuery.data ?? [];
  const claims = claimsQuery.data ?? [];
  const preauths = preauthsQuery.data ?? [];
  const providers = providersQuery.data ?? [];
  const hospitals = hospitalsQuery.data ?? [];

  return (
    <div className="mx-auto max-w-7xl space-y-6">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 border-b border-slate-200/80 pb-6">
        <div>
          <div className="inline-flex items-center gap-1.5 rounded-full bg-blue-50 px-3 py-1 text-xs font-semibold text-blue-800 border border-blue-200">
            <ShieldCheck className="h-3.5 w-3.5 text-blue-600" />
            Health Coverage &amp; Claims Management
          </div>
          <h1 className="mt-2 text-2xl sm:text-3xl font-extrabold text-slate-900">
            My Insurance
          </h1>
          <p className="mt-1 text-sm text-slate-600">
            Manage health policies, file &amp; submit claims, and request prior authorizations directly in PostgreSQL API v2.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={() => {
              void summary.refetch();
              void policiesQuery.refetch();
              void claimsQuery.refetch();
              void preauthsQuery.refetch();
            }}
            className="inline-flex items-center gap-2 rounded-xl border border-slate-200 bg-white px-4 py-2.5 text-xs font-semibold text-slate-700 shadow-xs hover:bg-slate-50 transition"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${policiesQuery.isFetching ? "animate-spin" : ""}`} />
            Refresh
          </button>
          <button
            type="button"
            onClick={() => {
              setFeedback(null);
              setIsPolicyOpen(true);
            }}
            className="inline-flex items-center gap-1.5 rounded-xl border border-purple-200 bg-purple-50 px-3.5 py-2.5 text-xs font-semibold text-purple-800 hover:bg-purple-100 transition"
          >
            <Plus className="h-3.5 w-3.5" /> Add Policy
          </button>
          <button
            type="button"
            disabled={policies.length === 0}
            onClick={() => {
              setFeedback(null);
              setClaimForm((f) => ({ ...f, policyId: f.policyId || policies[0]?.id || "" }));
              setIsClaimOpen(true);
            }}
            className="inline-flex items-center gap-1.5 rounded-xl bg-sky-600 px-3.5 py-2.5 text-xs font-semibold text-white hover:bg-sky-700 disabled:opacity-50 transition"
          >
            <Plus className="h-3.5 w-3.5" /> New Claim
          </button>
          <button
            type="button"
            disabled={policies.length === 0}
            onClick={() => {
              setFeedback(null);
              setPreauthForm((f) => ({
                ...f,
                policyId: f.policyId || policies[0]?.id || "",
                hospitalId: f.hospitalId || hospitals[0]?.id || "",
              }));
              setIsPreauthOpen(true);
            }}
            className="inline-flex items-center gap-1.5 rounded-xl bg-purple-600 px-3.5 py-2.5 text-xs font-semibold text-white hover:bg-purple-700 disabled:opacity-50 transition"
          >
            <Plus className="h-3.5 w-3.5" /> Request Pre-Auth
          </button>
        </div>
      </div>

      {feedback && (
        <div
          role={feedback.type === "error" ? "alert" : "status"}
          className={`flex items-center justify-between rounded-xl border px-4 py-3 text-xs font-semibold ${
            feedback.type === "error"
              ? "border-rose-200 bg-rose-50 text-rose-800"
              : "border-emerald-200 bg-emerald-50 text-emerald-800"
          }`}
        >
          <span className="inline-flex items-center gap-2">
            {feedback.type === "error" ? (
              <AlertTriangle className="h-4 w-4 shrink-0 text-rose-600" />
            ) : (
              <CheckCircle2 className="h-4 w-4 shrink-0 text-emerald-600" />
            )}
            {feedback.text}
          </span>
          <button type="button" aria-label="Dismiss notification" onClick={() => setFeedback(null)}>
            <X className="h-4 w-4" />
          </button>
        </div>
      )}

      {/* KPI Stats */}
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <div className="rounded-2xl border border-slate-200/80 bg-white p-5 shadow-xs">
          <div className="flex items-center justify-between">
            <span className="text-xs font-semibold uppercase tracking-wider text-slate-500">Active Policies</span>
            <div className="grid h-8 w-8 place-items-center rounded-xl bg-blue-50 text-blue-600 border border-blue-100">
              <ShieldCheck className="h-4 w-4" />
            </div>
          </div>
          <p className="mt-3 text-2xl font-black text-slate-900">
            {summary.isLoading ? "..." : summary.data?.activePolicies ?? policies.length}
          </p>
          <p className="mt-1 text-xs text-slate-500">Verified health coverage plans</p>
        </div>

        <div className="rounded-2xl border border-slate-200/80 bg-white p-5 shadow-xs">
          <div className="flex items-center justify-between">
            <span className="text-xs font-semibold uppercase tracking-wider text-slate-500">Claims in Progress</span>
            <div className="grid h-8 w-8 place-items-center rounded-xl bg-amber-50 text-amber-600 border border-amber-100">
              <Clock className="h-4 w-4" />
            </div>
          </div>
          <p className="mt-3 text-2xl font-black text-slate-900">
            {summary.isLoading ? "..." : summary.data?.pendingClaims ?? claims.length}
          </p>
          <p className="mt-1 text-xs text-slate-500">Under carrier adjudication</p>
        </div>

        <div className="rounded-2xl border border-slate-200/80 bg-white p-5 shadow-xs">
          <div className="flex items-center justify-between">
            <span className="text-xs font-semibold uppercase tracking-wider text-slate-500">Pre-authorizations</span>
            <div className="grid h-8 w-8 place-items-center rounded-xl bg-purple-50 text-purple-600 border border-purple-100">
              <FileText className="h-4 w-4" />
            </div>
          </div>
          <p className="mt-3 text-2xl font-black text-slate-900">
            {summary.isLoading ? "..." : summary.data?.pendingPreauthorizations ?? preauths.length}
          </p>
          <p className="mt-1 text-xs text-slate-500">Procedure authorizations</p>
        </div>

        <div className="rounded-2xl border border-slate-200/80 bg-white p-5 shadow-xs">
          <div className="flex items-center justify-between">
            <span className="text-xs font-semibold uppercase tracking-wider text-slate-500">Expiring Soon</span>
            <div className="grid h-8 w-8 place-items-center rounded-xl bg-rose-50 text-rose-600 border border-rose-100">
              <Calendar className="h-4 w-4" />
            </div>
          </div>
          <p className="mt-3 text-2xl font-black text-slate-900">
            {summary.isLoading ? "..." : summary.data?.expiringPolicies ?? 0}
          </p>
          <p className="mt-1 text-xs text-slate-500">Expires within 30 days</p>
        </div>
      </div>

      {/* Tabs */}
      <div className="rounded-2xl border border-slate-200/80 bg-white p-2 shadow-xs flex items-center gap-2">
        {[
          { id: "POLICIES", label: `My Policies (${policies.length})` },
          { id: "CLAIMS", label: `Claims (${claims.length})` },
          { id: "PREAUTHS", label: `Pre-authorizations (${preauths.length})` },
        ].map((tab) => (
          <button
            key={tab.id}
            onClick={() => setActiveTab(tab.id as any)}
            className={`rounded-xl px-4 py-2 text-xs font-semibold transition ${
              activeTab === tab.id
                ? "bg-sky-50 text-sky-800 ring-1 ring-sky-200/80 shadow-xs"
                : "text-slate-600 hover:bg-slate-100 hover:text-slate-900"
            }`}
          >
            {tab.label}
          </button>
        ))}
      </div>

      {/* Tab Contents */}
      {policiesQuery.isLoading || claimsQuery.isLoading ? (
        <div className="grid gap-4 md:grid-cols-2">
          <Skeleton className="h-44 rounded-2xl" />
          <Skeleton className="h-44 rounded-2xl" />
        </div>
      ) : activeTab === "POLICIES" ? (
        policies.length === 0 ? (
          <EmptyState
            title="No insurance policies on file"
            body="You have not linked any insurance policy to your MediNexus account yet."
            action={
              <button
                type="button"
                onClick={() => setIsPolicyOpen(true)}
                className="inline-flex items-center gap-2 rounded-xl bg-sky-600 px-4 py-2 text-xs font-semibold text-white hover:bg-sky-700"
              >
                <Plus className="h-4 w-4" /> Register Insurance Policy
              </button>
            }
          />
        ) : (
          <div className="grid gap-6 md:grid-cols-2">
            {policies.map((p) => (
              <div
                key={p.id}
                className="rounded-2xl border border-slate-200/80 bg-white p-6 shadow-xs hover:border-slate-300 hover:shadow-md transition flex flex-col justify-between"
              >
                <div>
                  <div className="flex items-start justify-between gap-3 pb-4 border-b border-slate-100">
                    <div>
                      <span className="text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                        {p.providerName || "Insurance Provider"}
                      </span>
                      <h3 className="text-base font-bold text-slate-900 mt-0.5">
                        Ref #{p.policyNumberReference}
                      </h3>
                    </div>
                    <span className="rounded-full bg-emerald-50 px-2.5 py-0.5 text-xs font-semibold text-emerald-700 border border-emerald-200">
                      {p.status.toUpperCase()}
                    </span>
                  </div>

                  <div className="mt-4 rounded-xl bg-slate-50 p-3.5 border border-slate-100 text-xs">
                    <span className="text-slate-500 block">Coverage &amp; Benefits</span>
                    <span className="text-sm font-bold text-slate-900 mt-1 block">
                      {p.coverageSummary || p.policyType || "Comprehensive Health Coverage"}
                    </span>
                  </div>

                  <div className="mt-4 flex items-center justify-between text-xs text-slate-500">
                    <span>Valid from: {p.startDate}</span>
                    <span>Expires: {p.endDate || "Auto-Renewing"}</span>
                  </div>
                </div>

                <div className="mt-5 pt-3 border-t border-slate-100 flex items-center justify-between text-xs">
                  <span className="text-slate-400">Eligibility: {p.eligibilityStatus}</span>
                  <button
                    type="button"
                    onClick={() => {
                      setClaimForm((f) => ({ ...f, policyId: p.id }));
                      setIsClaimOpen(true);
                    }}
                    className="font-semibold text-sky-700 hover:underline"
                  >
                    File Claim Under Policy &rarr;
                  </button>
                </div>
              </div>
            ))}
          </div>
        )
      ) : activeTab === "CLAIMS" ? (
        claims.length === 0 ? (
          <EmptyState
            title="No claims filed"
            body="You have no reimbursement claims filed with your insurance provider."
            action={
              <button
                type="button"
                disabled={policies.length === 0}
                onClick={() => {
                  setClaimForm((f) => ({ ...f, policyId: policies[0]?.id || "" }));
                  setIsClaimOpen(true);
                }}
                className="inline-flex items-center gap-2 rounded-xl bg-sky-600 px-4 py-2 text-xs font-semibold text-white hover:bg-sky-700 disabled:opacity-50"
              >
                <Plus className="h-4 w-4" /> File New Claim
              </button>
            }
          />
        ) : (
          <div className="space-y-4">
            {claims.map((claim) => (
              <div
                key={claim.id}
                className="rounded-2xl border border-slate-200/80 bg-white p-5 shadow-xs hover:border-slate-300 transition flex flex-col sm:flex-row sm:items-center justify-between gap-4"
              >
                <div className="space-y-1">
                  <div className="flex items-center gap-2">
                    <h3 className="text-sm font-bold text-slate-900">
                      Claim #{claim.claimReference || claim.id.slice(0, 8).toUpperCase()}
                    </h3>
                    <span className="rounded-full bg-amber-50 px-2 py-0.5 text-[11px] font-semibold text-amber-800 border border-amber-200">
                      {claim.status.replace(/_/g, " ")}
                    </span>
                  </div>
                  <p className="text-xs text-slate-500">
                    Carrier: {claim.providerName || "Health Insurance"} &middot; Service Date: {claim.serviceDate}
                  </p>
                </div>

                <div className="flex flex-wrap items-center gap-3">
                  <div className="text-right mr-2">
                    <span className="text-xs text-slate-500 block">Claim Amount</span>
                    <span className="text-sm font-bold text-slate-900">
                      {claim.amount ? `₹${Number(claim.amount).toLocaleString()}` : "Pending Evaluation"}
                    </span>
                  </div>
                  {claim.status === "DRAFT" && (
                    <>
                      <button
                        type="button"
                        disabled={submitClaimMutation.isPending}
                        onClick={() => submitClaimMutation.mutate(claim.id)}
                        className="rounded-xl bg-emerald-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-emerald-700 disabled:opacity-50"
                      >
                        Submit Draft
                      </button>
                      <button
                        type="button"
                        disabled={cancelClaimMutation.isPending}
                        onClick={() => cancelClaimMutation.mutate(claim.id)}
                        className="rounded-xl border border-rose-200 bg-rose-50 px-3 py-1.5 text-xs font-semibold text-rose-700 hover:bg-rose-100 disabled:opacity-50"
                      >
                        Cancel Draft
                      </button>
                    </>
                  )}
                  <Link
                    href={`/insurance/claims/${claim.id}`}
                    className="rounded-xl bg-slate-100 px-3 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-200 transition"
                  >
                    View Details
                  </Link>
                </div>
              </div>
            ))}
          </div>
        )
      ) : preauths.length === 0 ? (
        <EmptyState
          title="No pre-authorizations"
          body="No medical procedures currently require prior approval on your account."
          action={
            <button
              type="button"
              disabled={policies.length === 0}
              onClick={() => {
                setPreauthForm((f) => ({
                  ...f,
                  policyId: policies[0]?.id || "",
                  hospitalId: hospitals[0]?.id || "",
                }));
                setIsPreauthOpen(true);
              }}
              className="inline-flex items-center gap-2 rounded-xl bg-purple-600 px-4 py-2 text-xs font-semibold text-white hover:bg-purple-700 disabled:opacity-50"
            >
              <Plus className="h-4 w-4" /> Request Prior Authorization
            </button>
          }
        />
      ) : (
        <div className="space-y-4">
          {preauths.map((auth) => (
            <div
              key={auth.id}
              className="rounded-2xl border border-slate-200/80 bg-white p-5 shadow-xs flex flex-col sm:flex-row sm:items-center justify-between gap-4"
            >
              <div>
                <h3 className="text-sm font-bold text-slate-900">
                  {auth.description || `Pre-Auth Ref #${auth.requestReference}`}
                </h3>
                <p className="text-xs text-slate-500">
                  Hospital: {auth.hospitalName || "Network Hospital"} &middot; Est:{" "}
                  {auth.amount ? `₹${Number(auth.amount).toLocaleString()}` : "Under Review"}
                </p>
              </div>
              <div className="flex flex-wrap items-center gap-2">
                {auth.status === "DRAFT" && (
                  <>
                    <button
                      type="button"
                      disabled={submitPreauthMutation.isPending}
                      onClick={() => submitPreauthMutation.mutate(auth.id)}
                      className="rounded-xl bg-emerald-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-emerald-700 disabled:opacity-50"
                    >
                      Submit Draft
                    </button>
                    <button
                      type="button"
                      disabled={cancelPreauthMutation.isPending}
                      onClick={() => cancelPreauthMutation.mutate(auth.id)}
                      className="rounded-xl border border-rose-200 bg-rose-50 px-3 py-1.5 text-xs font-semibold text-rose-700 hover:bg-rose-100 disabled:opacity-50"
                    >
                      Cancel Draft
                    </button>
                  </>
                )}
                <span className="rounded-full bg-purple-50 px-3 py-1 text-xs font-semibold text-purple-700 border border-purple-200">
                  {auth.status.replace(/_/g, " ")}
                </span>
              </div>
            </div>
          ))}
        </div>
      )}

      {/* Register Policy Modal */}
      {isPolicyOpen && (
        <Modal open={isPolicyOpen} onClose={() => setIsPolicyOpen(false)} title="Register Insurance Policy">
          <form
            onSubmit={(e) => {
              e.preventDefault();
              createPolicyMutation.mutate();
            }}
            className="space-y-3 text-xs"
          >
            <div>
              <label htmlFor="pol-provider" className="block font-semibold text-slate-700 mb-1">
                Insurance Provider *
              </label>
              <select
                id="pol-provider"
                required
                value={policyForm.providerId}
                onChange={(e) => setPolicyForm({ ...policyForm, providerId: e.target.value })}
                className="w-full rounded-xl border border-slate-200 px-3 py-2"
              >
                <option value="">-- Select Verified Provider --</option>
                {providers.map((prov) => (
                  <option key={prov.id} value={prov.id}>
                    {prov.name}
                  </option>
                ))}
              </select>
            </div>
            <div className="grid grid-cols-2 gap-3">
              <div>
                <label htmlFor="pol-number" className="block font-semibold text-slate-700 mb-1">
                  Policy Number *
                </label>
                <input
                  id="pol-number"
                  type="text"
                  required
                  minLength={4}
                  value={policyForm.policyNumber}
                  onChange={(e) => setPolicyForm({ ...policyForm, policyNumber: e.target.value })}
                  className="w-full rounded-xl border border-slate-200 px-3 py-2"
                />
              </div>
              <div>
                <label htmlFor="pol-type" className="block font-semibold text-slate-700 mb-1">
                  Plan Type *
                </label>
                <input
                  id="pol-type"
                  type="text"
                  required
                  value={policyForm.policyType}
                  onChange={(e) => setPolicyForm({ ...policyForm, policyType: e.target.value })}
                  className="w-full rounded-xl border border-slate-200 px-3 py-2"
                />
              </div>
            </div>
            <div className="grid grid-cols-2 gap-3">
              <div>
                <label htmlFor="pol-start" className="block font-semibold text-slate-700 mb-1">
                  Start Date *
                </label>
                <input
                  id="pol-start"
                  type="date"
                  required
                  value={policyForm.startDate}
                  onChange={(e) => setPolicyForm({ ...policyForm, startDate: e.target.value })}
                  className="w-full rounded-xl border border-slate-200 px-3 py-2"
                />
              </div>
              <div>
                <label htmlFor="pol-end" className="block font-semibold text-slate-700 mb-1">
                  End Date
                </label>
                <input
                  id="pol-end"
                  type="date"
                  value={policyForm.endDate}
                  onChange={(e) => setPolicyForm({ ...policyForm, endDate: e.target.value })}
                  className="w-full rounded-xl border border-slate-200 px-3 py-2"
                />
              </div>
            </div>
            <div>
              <label htmlFor="pol-summary" className="block font-semibold text-slate-700 mb-1">
                Coverage Summary
              </label>
              <textarea
                id="pol-summary"
                rows={2}
                value={policyForm.coverageSummary}
                onChange={(e) => setPolicyForm({ ...policyForm, coverageSummary: e.target.value })}
                className="w-full rounded-xl border border-slate-200 px-3 py-2"
              />
            </div>
            <div className="flex justify-end gap-2 pt-2">
              <button
                type="button"
                onClick={() => setIsPolicyOpen(false)}
                className="rounded-xl border border-slate-200 px-4 py-2 font-semibold text-slate-700"
              >
                Cancel
              </button>
              <button
                type="submit"
                disabled={createPolicyMutation.isPending}
                className="rounded-xl bg-sky-600 px-4 py-2 font-semibold text-white hover:bg-sky-700 disabled:opacity-50"
              >
                {createPolicyMutation.isPending ? "Registering..." : "Save Policy"}
              </button>
            </div>
          </form>
        </Modal>
      )}

      {/* Create Draft Claim Modal */}
      {isClaimOpen && (
        <Modal open={isClaimOpen} onClose={() => setIsClaimOpen(false)} title="Draft Reimbursement / Cashless Claim">
          <form
            onSubmit={(e) => {
              e.preventDefault();
              createClaimMutation.mutate();
            }}
            className="space-y-3 text-xs"
          >
            <div>
              <label htmlFor="clm-policy" className="block font-semibold text-slate-700 mb-1">
                Covered Policy *
              </label>
              <select
                id="clm-policy"
                required
                value={claimForm.policyId}
                onChange={(e) => setClaimForm({ ...claimForm, policyId: e.target.value })}
                className="w-full rounded-xl border border-slate-200 px-3 py-2"
              >
                <option value="">-- Select Policy --</option>
                {policies.map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.providerName} (#{p.policyNumberReference})
                  </option>
                ))}
              </select>
            </div>
            <div className="grid grid-cols-2 gap-3">
              <div>
                <label htmlFor="clm-type" className="block font-semibold text-slate-700 mb-1">
                  Claim Type
                </label>
                <select
                  id="clm-type"
                  value={claimForm.claimType}
                  onChange={(e) => setClaimForm({ ...claimForm, claimType: e.target.value as any })}
                  className="w-full rounded-xl border border-slate-200 px-3 py-2"
                >
                  <option value="REIMBURSEMENT">REIMBURSEMENT</option>
                  <option value="CASHLESS">CASHLESS</option>
                  <option value="PHARMACY">PHARMACY</option>
                </select>
              </div>
              <div>
                <label htmlFor="clm-date" className="block font-semibold text-slate-700 mb-1">
                  Service Date *
                </label>
                <input
                  id="clm-date"
                  type="date"
                  required
                  value={claimForm.serviceDate}
                  onChange={(e) => setClaimForm({ ...claimForm, serviceDate: e.target.value })}
                  className="w-full rounded-xl border border-slate-200 px-3 py-2"
                />
              </div>
            </div>
            <div className="grid grid-cols-2 gap-3">
              <div>
                <label htmlFor="clm-hosp" className="block font-semibold text-slate-700 mb-1">
                  Hospital (Optional)
                </label>
                <select
                  id="clm-hosp"
                  value={claimForm.hospitalId}
                  onChange={(e) => setClaimForm({ ...claimForm, hospitalId: e.target.value })}
                  className="w-full rounded-xl border border-slate-200 px-3 py-2"
                >
                  <option value="">-- Optional --</option>
                  {hospitals.map((h) => (
                    <option key={h.id} value={h.id}>
                      {h.name}
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <label htmlFor="clm-amt" className="block font-semibold text-slate-700 mb-1">
                  Claimed Amount (₹)
                </label>
                <input
                  id="clm-amt"
                  type="number"
                  min={0}
                  step="0.01"
                  value={claimForm.amount}
                  onChange={(e) => setClaimForm({ ...claimForm, amount: e.target.value })}
                  className="w-full rounded-xl border border-slate-200 px-3 py-2"
                />
              </div>
            </div>
            <div>
              <label htmlFor="clm-desc" className="block font-semibold text-slate-700 mb-1">
                Treatment / Expense Narrative
              </label>
              <textarea
                id="clm-desc"
                rows={2}
                value={claimForm.description}
                onChange={(e) => setClaimForm({ ...claimForm, description: e.target.value })}
                className="w-full rounded-xl border border-slate-200 px-3 py-2"
              />
            </div>
            <div className="flex justify-end gap-2 pt-2">
              <button
                type="button"
                onClick={() => setIsClaimOpen(false)}
                className="rounded-xl border border-slate-200 px-4 py-2 font-semibold text-slate-700"
              >
                Cancel
              </button>
              <button
                type="submit"
                disabled={createClaimMutation.isPending}
                className="rounded-xl bg-sky-600 px-4 py-2 font-semibold text-white hover:bg-sky-700 disabled:opacity-50"
              >
                {createClaimMutation.isPending ? "Saving..." : "Create Draft Claim"}
              </button>
            </div>
          </form>
        </Modal>
      )}

      {/* Request Pre-Authorization Modal */}
      {isPreauthOpen && (
        <Modal open={isPreauthOpen} onClose={() => setIsPreauthOpen(false)} title="Draft Prior Authorization Request">
          <form
            onSubmit={(e) => {
              e.preventDefault();
              createPreauthMutation.mutate();
            }}
            className="space-y-3 text-xs"
          >
            <div>
              <label htmlFor="pa-policy" className="block font-semibold text-slate-700 mb-1">
                Policy *
              </label>
              <select
                id="pa-policy"
                required
                value={preauthForm.policyId}
                onChange={(e) => setPreauthForm({ ...preauthForm, policyId: e.target.value })}
                className="w-full rounded-xl border border-slate-200 px-3 py-2"
              >
                <option value="">-- Select Policy --</option>
                {policies.map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.providerName} (#{p.policyNumberReference})
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label htmlFor="pa-hosp" className="block font-semibold text-slate-700 mb-1">
                Treating Hospital *
              </label>
              <select
                id="pa-hosp"
                required
                value={preauthForm.hospitalId}
                onChange={(e) => setPreauthForm({ ...preauthForm, hospitalId: e.target.value })}
                className="w-full rounded-xl border border-slate-200 px-3 py-2"
              >
                <option value="">-- Select Hospital --</option>
                {hospitals.map((h) => (
                  <option key={h.id} value={h.id}>
                    {h.name}
                  </option>
                ))}
              </select>
            </div>
            <div className="grid grid-cols-2 gap-3">
              <div>
                <label htmlFor="pa-date" className="block font-semibold text-slate-700 mb-1">
                  Planned Service Date *
                </label>
                <input
                  id="pa-date"
                  type="date"
                  required
                  value={preauthForm.serviceDate}
                  onChange={(e) => setPreauthForm({ ...preauthForm, serviceDate: e.target.value })}
                  className="w-full rounded-xl border border-slate-200 px-3 py-2"
                />
              </div>
              <div>
                <label htmlFor="pa-amt" className="block font-semibold text-slate-700 mb-1">
                  Estimated Cost (₹)
                </label>
                <input
                  id="pa-amt"
                  type="number"
                  min={0}
                  step="0.01"
                  value={preauthForm.amount}
                  onChange={(e) => setPreauthForm({ ...preauthForm, amount: e.target.value })}
                  className="w-full rounded-xl border border-slate-200 px-3 py-2"
                />
              </div>
            </div>
            <div>
              <label htmlFor="pa-desc" className="block font-semibold text-slate-700 mb-1">
                Procedure / Clinical Indication
              </label>
              <textarea
                id="pa-desc"
                rows={2}
                value={preauthForm.description}
                onChange={(e) => setPreauthForm({ ...preauthForm, description: e.target.value })}
                className="w-full rounded-xl border border-slate-200 px-3 py-2"
              />
            </div>
            <div className="flex justify-end gap-2 pt-2">
              <button
                type="button"
                onClick={() => setIsPreauthOpen(false)}
                className="rounded-xl border border-slate-200 px-4 py-2 font-semibold text-slate-700"
              >
                Cancel
              </button>
              <button
                type="submit"
                disabled={createPreauthMutation.isPending}
                className="rounded-xl bg-purple-600 px-4 py-2 font-semibold text-white hover:bg-purple-700 disabled:opacity-50"
              >
                {createPreauthMutation.isPending ? "Saving..." : "Create Draft Pre-Auth"}
              </button>
            </div>
          </form>
        </Modal>
      )}
    </div>
  );
}
