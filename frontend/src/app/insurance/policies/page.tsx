"use client";

import Link from "next/link";
import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  ShieldCheck,
  Search,
  Plus,
  Calendar,
  Building2,
  CheckCircle2,
  Lock,
  ArrowRight,
} from "lucide-react";
import { insuranceService, InsurancePolicy } from "@/services/insurance.service";
import { StatusBadge, toneFor } from "@/components/ui/badge";
import { Skeleton } from "@/components/ui/skeleton";
import { EmptyState, ErrorState } from "@/components/ui/states";

export default function InsurancePoliciesPage() {
  const queryClient = useQueryClient();
  const [searchTerm, setSearchTerm] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [showAddModal, setShowAddModal] = useState(false);

  const policiesQuery = useQuery({
    queryKey: ["insurance-policies-workspace"],
    queryFn: insuranceService.policies,
  });

  const providersQuery = useQuery({
    queryKey: ["insurance-providers-policy-form"],
    queryFn: insuranceService.providers,
  });

  const [patientSearch, setPatientSearch] = useState("");
  const patientsQuery = useQuery({
    queryKey: ["insurance-patients-policy-form", patientSearch],
    queryFn: () => insuranceService.patients(patientSearch),
    enabled: showAddModal,
  });

  const addPolicyMutation = useMutation({
    mutationFn: insuranceService.createPolicy,
    onSuccess: async () => {
      setShowAddModal(false);
      await queryClient.invalidateQueries({ queryKey: ["insurance-policies-workspace"] });
      await queryClient.invalidateQueries({ queryKey: ["insurance-summary"] });
    },
  });

  const policies = (policiesQuery.data as any)?.items ?? (policiesQuery.data as any)?.data ?? policiesQuery.data ?? [];
  const providers = (providersQuery.data as any)?.data ?? providersQuery.data ?? [];
  const patients = patientsQuery.data ?? [];

  const filtered = policies.filter((p: any) => {
    const polType = p.policy_type || p.policyType || "";
    const provName = p.provider_name || p.providerName || "";
    const ref = p.policy_number_reference || p.policyNumberReference || "";
    const matchesSearch =
      polType.toLowerCase().includes(searchTerm.toLowerCase()) ||
      provName.toLowerCase().includes(searchTerm.toLowerCase()) ||
      ref.toLowerCase().includes(searchTerm.toLowerCase());

    const matchesStatus = statusFilter ? p.status === statusFilter : true;
    return matchesSearch && matchesStatus;
  });

  return (
    <div className="mx-auto max-w-7xl space-y-6">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 border-b border-slate-200/80 pb-6">
        <div>
          <div className="inline-flex items-center gap-1.5 rounded-full bg-blue-50 px-3 py-1 text-xs font-semibold text-blue-800 border border-blue-200">
            <ShieldCheck className="h-3.5 w-3.5 text-blue-600" />
            Coverage Contracts
          </div>
          <h1 className="mt-2 text-2xl sm:text-3xl font-extrabold text-slate-900">
            Insurance Policies Management
          </h1>
          <p className="mt-1 text-sm text-slate-600">
            Manage recorded insurance policies, coverage terms, validity schedules, and masked contract references.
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
            Record New Policy
          </button>
        </div>
      </div>

      {/* Masked Sensitive Identifier Notice */}
      <div className="flex items-center gap-2.5 p-3.5 rounded-xl bg-slate-50 border border-slate-200/80 text-2xs text-slate-600">
        <Lock className="h-4 w-4 text-slate-400 shrink-0" />
        <div>
          <strong>Privacy Safeguard:</strong> Policy contract numbers are masked on the platform (<span className="font-mono">POL-••••••••</span>) to protect policyholder confidential data against unauthorized disclosure.
        </div>
      </div>

      {/* Filter / Search Bar */}
      <div className="rounded-2xl border border-slate-200/80 bg-white p-4 shadow-xs flex flex-col sm:flex-row gap-3">
        <div className="relative flex-1">
          <Search className="absolute left-3.5 top-1/2 -translate-y-1/2 h-4 w-4 text-slate-400" />
          <input
            type="text"
            placeholder="Search by policy type, provider name, or reference code..."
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
          <option value="ACTIVE">ACTIVE</option>
          <option value="EXPIRED">EXPIRED</option>
          <option value="INACTIVE">INACTIVE</option>
          <option value="PENDING_VERIFICATION">PENDING_VERIFICATION</option>
        </select>
      </div>

      {/* Policies List */}
      {policiesQuery.isLoading ? (
        <div className="space-y-3">
          {[1, 2, 3].map((i) => (
            <Skeleton key={i} className="h-28 w-full rounded-2xl" />
          ))}
        </div>
      ) : filtered.length === 0 ? (
        <EmptyState
          title="No insurance policies found"
          body="No policies match your search criteria. Record a new policy to get started."
        />
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          {filtered.map((policy: any) => (
            <div
              key={policy.id}
              className="rounded-2xl border border-slate-200/80 bg-white p-5 shadow-xs space-y-3"
            >
              <div className="flex items-center justify-between">
                <span className="font-mono text-2xs font-bold text-slate-400">
                  {policy.policy_number_reference || policy.policyNumberReference}
                </span>
                <StatusBadge tone={toneFor(policy.status)}>{policy.status}</StatusBadge>
              </div>

              <div>
                <h3 className="text-sm font-bold text-slate-900">
                  {policy.policy_type || policy.policyType}
                </h3>
                <p className="text-xs text-slate-500 mt-0.5">
                  Provider: <strong className="text-slate-700">{policy.provider_name || policy.providerName || "Insurer"}</strong>
                </p>
              </div>

              <div className="flex items-center gap-4 text-2xs text-slate-500 pt-1">
                <span className="flex items-center gap-1">
                  <Calendar className="h-3 w-3 text-slate-400" />
                  Effective: {policy.start_date || policy.startDate}
                </span>
                {(policy.end_date || policy.endDate) && (
                  <span>Expires: {policy.end_date || policy.endDate}</span>
                )}
              </div>

              {(policy.coverage_summary || policy.coverageSummary) && (
                <p className="text-2xs text-slate-600 line-clamp-2 pt-1 border-t border-slate-100">
                  {policy.coverage_summary || policy.coverageSummary}
                </p>
              )}

              <div className="pt-2 border-t border-slate-100 flex items-center justify-between text-2xs text-slate-400">
                <span>Eligibility: <strong className="text-emerald-700">{policy.eligibility_status || policy.eligibilityStatus || "VERIFIED"}</strong></span>
                <span className="font-mono">UUID: {policy.id.slice(0, 8)}...</span>
              </div>
            </div>
          ))}
        </div>
      )}

      {/* Record Policy Modal */}
      {showAddModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/40 p-4">
          <div className="w-full max-w-lg rounded-2xl bg-white p-6 shadow-xl space-y-4">
            <h3 className="text-base font-bold text-slate-900">Record New Insurance Policy</h3>
            <form
              onSubmit={(e) => {
                e.preventDefault();
                const form = new FormData(e.currentTarget);
                addPolicyMutation.mutate({
                  providerId: String(form.get("providerId")),
                  patientId: String(form.get("patientId") || "") || undefined,
                  policyNumber: String(form.get("policyNumber")),
                  policyType: String(form.get("policyType")),
                  startDate: String(form.get("startDate")),
                  endDate: String(form.get("endDate") || "") || undefined,
                  coverageSummary: String(form.get("coverageSummary") || "") || undefined,
                });
              }}
              className="space-y-3 text-xs"
            >
              {addPolicyMutation.isError && (
                <div role="alert" className="rounded-xl border border-rose-200 bg-rose-50 px-3 py-2 text-xs font-semibold text-rose-800">
                  {(addPolicyMutation.error as Error)?.message || "Failed to record insurance policy."}
                </div>
              )}

              <div>
                <label className="block font-semibold text-slate-700 mb-1">
                  Policyholder Patient (Required for Insurer / Admin)
                </label>
                <div className="space-y-1.5">
                  <input
                    type="text"
                    placeholder="Filter patients by name or email..."
                    value={patientSearch}
                    onChange={(e) => setPatientSearch(e.target.value)}
                    className="w-full rounded-xl border border-slate-200 px-3 py-1.5 text-xs"
                  />
                  <select
                    name="patientId"
                    required
                    className="w-full rounded-xl border border-slate-200 px-3 py-2 text-xs"
                  >
                    <option value="">-- Select Patient Profile --</option>
                    {patients.map((pt) => (
                      <option key={pt.id} value={pt.id}>
                        {pt.fullName} {pt.maskedEmail ? `(${pt.maskedEmail})` : ""} {pt.city ? `• ${pt.city}` : ""}
                      </option>
                    ))}
                  </select>
                </div>
              </div>

              <div>
                <label className="block font-semibold text-slate-700 mb-1">Insurance Provider</label>
                <select
                  name="providerId"
                  required
                  className="w-full rounded-xl border border-slate-200 px-3 py-2 text-xs"
                >
                  <option value="">-- Select Provider --</option>
                  {providers.map((p: any) => (
                    <option key={p.id} value={p.id}>
                      {p.name} ({p.code || "No Code"})
                    </option>
                  ))}
                </select>
              </div>

              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block font-semibold text-slate-700 mb-1">Policy Number</label>
                  <input
                    type="text"
                    name="policyNumber"
                    required
                    placeholder="e.g. HDFC-MED-99482"
                    className="w-full rounded-xl border border-slate-200 px-3 py-2 text-xs"
                  />
                </div>
                <div>
                  <label className="block font-semibold text-slate-700 mb-1">Policy Type</label>
                  <input
                    type="text"
                    name="policyType"
                    required
                    placeholder="e.g. Comprehensive Health"
                    className="w-full rounded-xl border border-slate-200 px-3 py-2 text-xs"
                  />
                </div>
              </div>

              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block font-semibold text-slate-700 mb-1">Start Date</label>
                  <input
                    type="date"
                    name="startDate"
                    required
                    className="w-full rounded-xl border border-slate-200 px-3 py-2 text-xs"
                  />
                </div>
                <div>
                  <label className="block font-semibold text-slate-700 mb-1">End Date</label>
                  <input
                    type="date"
                    name="endDate"
                    className="w-full rounded-xl border border-slate-200 px-3 py-2 text-xs"
                  />
                </div>
              </div>

              <div>
                <label className="block font-semibold text-slate-700 mb-1">Coverage Summary</label>
                <textarea
                  name="coverageSummary"
                  rows={2}
                  placeholder="e.g. Inpatient cashless hospitalization up to 5,00,000 INR."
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
                  disabled={addPolicyMutation.isPending}
                  className="rounded-xl bg-emerald-600 px-4 py-2 text-xs font-semibold text-white hover:bg-emerald-700 disabled:opacity-50"
                >
                  {addPolicyMutation.isPending ? "Recording..." : "Save Policy"}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
