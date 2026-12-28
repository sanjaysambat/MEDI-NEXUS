"use client";

import Link from "next/link";
import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  CalendarClock,
  Search,
  Plus,
  Building,
  User,
  Clock,
  ArrowRight,
  ShieldCheck,
  CheckCircle2,
  XCircle,
  HelpCircle,
} from "lucide-react";
import { insuranceService, InsurancePreauthorization } from "@/services/insurance.service";
import { hospitalService } from "@/services/hospital.service";
import { StatusBadge, toneFor } from "@/components/ui/badge";
import { Skeleton } from "@/components/ui/skeleton";
import { EmptyState, ErrorState } from "@/components/ui/states";

const PREAUTH_ALLOWED_TRANSITIONS: Record<string, string[]> = {
  SUBMITTED: ["UNDER_REVIEW", "ADDITIONAL_INFORMATION_REQUIRED", "APPROVED", "REJECTED"],
  UNDER_REVIEW: ["ADDITIONAL_INFORMATION_REQUIRED", "APPROVED", "REJECTED"],
  ADDITIONAL_INFORMATION_REQUIRED: ["UNDER_REVIEW", "APPROVED", "REJECTED"],
  APPROVED: [],
  REJECTED: [],
  CANCELLED: [],
};

export default function InsurancePreAuthorizationsPage() {
  const queryClient = useQueryClient();
  const [searchTerm, setSearchTerm] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [showAddModal, setShowAddModal] = useState(false);

  const [feedback, setFeedback] = useState<{ type: "success" | "error"; text: string } | null>(null);

  const preauthsQuery = useQuery({
    queryKey: ["insurance-preauths-workspace"],
    queryFn: insuranceService.preauthorizations,
  });

  const policiesQuery = useQuery({
    queryKey: ["insurance-policies-preauth-form"],
    queryFn: insuranceService.policies,
  });

  const hospitalsQuery = useQuery({
    queryKey: ["hospitals-preauth-form"],
    queryFn: () => hospitalService.list({ limit: 50 }),
  });

  const patientsQuery = useQuery({
    queryKey: ["insurance-patients-preauth-form"],
    queryFn: () => insuranceService.patients(),
    enabled: showAddModal,
  });

  const updateStatusMutation = useMutation({
    mutationFn: ({ id, status, message }: { id: string; status: string; message?: string }) =>
      insuranceService.updatePreauthorizationStatus(id, status, message),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ["insurance-preauths-workspace"] });
      await queryClient.invalidateQueries({ queryKey: ["insurance-summary"] });
    },
  });

  const submitPreauthMutation = useMutation({
    mutationFn: (id: string) => insuranceService.submitPreauthorization(id),
    onSuccess: async () => {
      setFeedback({ type: "success", text: "Prior authorization submitted for payer review." });
      await queryClient.invalidateQueries({ queryKey: ["insurance-preauths-workspace"] });
      await queryClient.invalidateQueries({ queryKey: ["insurance-summary"] });
    },
    onError: (err: any) => {
      setFeedback({ type: "error", text: err?.message || "Failed to submit prior authorization draft." });
    },
  });

  const cancelPreauthMutation = useMutation({
    mutationFn: (id: string) => insuranceService.cancelDraftPreauthorization(id),
    onSuccess: async () => {
      setFeedback({ type: "success", text: "Draft prior authorization cancelled." });
      await queryClient.invalidateQueries({ queryKey: ["insurance-preauths-workspace"] });
      await queryClient.invalidateQueries({ queryKey: ["insurance-summary"] });
    },
    onError: (err: any) => {
      setFeedback({ type: "error", text: err?.message || "Failed to cancel draft prior authorization." });
    },
  });

  const createPreauthMutation = useMutation({
    mutationFn: insuranceService.createPreauthorization,
    onSuccess: async () => {
      setShowAddModal(false);
      setFeedback({ type: "success", text: "Prior authorization draft created." });
      await queryClient.invalidateQueries({ queryKey: ["insurance-preauths-workspace"] });
      await queryClient.invalidateQueries({ queryKey: ["insurance-summary"] });
    },
    onError: (err: any) => {
      setFeedback({ type: "error", text: err?.message || "Failed to create prior authorization draft." });
    },
  });

  const preauths = (preauthsQuery.data as any)?.items ?? (preauthsQuery.data as any)?.data ?? preauthsQuery.data ?? [];
  const policies = (policiesQuery.data as any)?.items ?? (policiesQuery.data as any)?.data ?? policiesQuery.data ?? [];
  const hospitals = (hospitalsQuery.data as any)?.data ?? hospitalsQuery.data ?? [];
  const patients = patientsQuery.data ?? [];

  const filtered = preauths.filter((p: any) => {
    const ref = p.request_reference || p.requestReference || "";
    const prov = p.provider_name || p.providerName || "";
    const desc = p.description || "";
    const matchesSearch =
      ref.toLowerCase().includes(searchTerm.toLowerCase()) ||
      prov.toLowerCase().includes(searchTerm.toLowerCase()) ||
      desc.toLowerCase().includes(searchTerm.toLowerCase());

    const matchesStatus = statusFilter ? p.status === statusFilter : true;
    return matchesSearch && matchesStatus;
  });

  return (
    <div className="mx-auto max-w-7xl space-y-6">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 border-b border-slate-200/80 pb-6">
        <div>
          <div className="inline-flex items-center gap-1.5 rounded-full bg-purple-50 px-3 py-1 text-xs font-semibold text-purple-800 border border-purple-200">
            <CalendarClock className="h-3.5 w-3.5 text-purple-600" />
            Medical Necessity Review
          </div>
          <h1 className="mt-2 text-2xl sm:text-3xl font-extrabold text-slate-900">
            Prior Authorizations Adjudication
          </h1>
          <p className="mt-1 text-sm text-slate-600">
            Review and adjudicate pre-procedure coverage requests for upcoming inpatient admissions and surgeries.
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
            className="inline-flex items-center gap-1.5 rounded-xl bg-purple-600 px-4 py-2.5 text-xs font-semibold text-white shadow-xs hover:bg-purple-700 transition"
          >
            <Plus className="h-3.5 w-3.5" />
            New Pre-Authorization
          </button>
        </div>
      </div>

      {/* Filter / Search Bar */}
      <div className="rounded-2xl border border-slate-200/80 bg-white p-4 shadow-xs flex flex-col sm:flex-row gap-3">
        <div className="relative flex-1">
          <Search className="absolute left-3.5 top-1/2 -translate-y-1/2 h-4 w-4 text-slate-400" />
          <input
            type="text"
            placeholder="Search by request reference (PA-...), provider, or narrative..."
            value={searchTerm}
            onChange={(e) => setSearchTerm(e.target.value)}
            className="w-full rounded-xl border border-slate-200 bg-slate-50/50 pl-10 pr-4 py-2 text-xs text-slate-900 focus:bg-white focus:border-purple-500 focus:outline-none transition"
          />
        </div>

        <select
          value={statusFilter}
          onChange={(e) => setStatusFilter(e.target.value)}
          className="rounded-xl border border-slate-200 bg-slate-50/50 px-3.5 py-2 text-xs font-medium text-slate-700 focus:bg-white focus:border-purple-500 focus:outline-none"
        >
          <option value="">All Statuses</option>
          <option value="DRAFT">DRAFT</option>
          <option value="SUBMITTED">SUBMITTED</option>
          <option value="UNDER_REVIEW">UNDER_REVIEW</option>
          <option value="ADDITIONAL_INFORMATION_REQUIRED">ADDITIONAL_INFORMATION_REQUIRED</option>
          <option value="APPROVED">APPROVED</option>
          <option value="REJECTED">REJECTED</option>
          <option value="CANCELLED">CANCELLED</option>
        </select>
      </div>

      {feedback && (
        <div
          role={feedback.type === "error" ? "alert" : "status"}
          className={`rounded-xl border px-4 py-3 text-xs font-semibold ${
            feedback.type === "error"
              ? "border-rose-200 bg-rose-50 text-rose-800"
              : "border-emerald-200 bg-emerald-50 text-emerald-800"
          }`}
        >
          {feedback.text}
        </div>
      )}

      {/* Preauths List */}
      {preauthsQuery.isLoading ? (
        <div className="space-y-3">
          {[1, 2, 3].map((i) => (
            <Skeleton key={i} className="h-28 w-full rounded-2xl" />
          ))}
        </div>
      ) : filtered.length === 0 ? (
        <EmptyState
          title="No prior authorization requests found"
          body="No prior authorizations match your current search parameters."
        />
      ) : (
        <div className="space-y-4">
          {filtered.map((preauth: any) => {
            const allowedNext = PREAUTH_ALLOWED_TRANSITIONS[preauth.status] ?? [];
            return (
              <div
                key={preauth.id}
                className="rounded-2xl border border-slate-200/80 bg-white p-5 shadow-xs space-y-3"
              >
                <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2 border-b border-slate-100 pb-3">
                  <div className="flex items-center gap-2">
                    <span className="font-mono text-xs font-bold text-slate-900">
                      {preauth.request_reference || preauth.requestReference}
                    </span>
                    <StatusBadge tone={toneFor(preauth.status)}>{preauth.status}</StatusBadge>
                  </div>
                  <span className="text-xs font-bold text-slate-900">
                    {preauth.amount ? `₹${Number(preauth.amount).toLocaleString()}` : "Estimated Amount Pending"}
                  </span>
                </div>

                <div className="grid grid-cols-1 sm:grid-cols-3 gap-2 text-xs text-slate-600">
                  <div>
                    Provider: <strong className="text-slate-800">{preauth.provider_name || preauth.providerName || "Insurer"}</strong>
                  </div>
                  <div>
                    Facility: <strong className="text-slate-800">{preauth.hospital_name || preauth.hospitalName || "Hospital"}</strong>
                  </div>
                  <div>
                    Scheduled Service: <strong className="text-slate-800">{preauth.service_date || preauth.serviceDate}</strong>
                  </div>
                </div>

                {preauth.description && (
                  <p className="text-xs text-slate-600 pt-1 border-t border-slate-100">
                    {preauth.description}
                  </p>
                )}

                {/* DRAFT Submission & Cancellation */}
                {preauth.status === "DRAFT" && (
                  <div className="flex flex-wrap items-center justify-between gap-2 pt-2 border-t border-slate-100">
                    <span className="text-xs text-slate-500">Draft prior authorization ready for submission or cancellation.</span>
                    <div className="flex items-center gap-2">
                      <button
                        type="button"
                        disabled={cancelPreauthMutation.isPending}
                        onClick={() => cancelPreauthMutation.mutate(preauth.id)}
                        className="rounded-lg border border-rose-200 bg-rose-50 px-3 py-1.5 text-2xs font-bold text-rose-700 hover:bg-rose-100 disabled:opacity-50"
                      >
                        Cancel Draft
                      </button>
                      <button
                        type="button"
                        disabled={submitPreauthMutation.isPending}
                        onClick={() => submitPreauthMutation.mutate(preauth.id)}
                        className="rounded-lg bg-emerald-600 px-3 py-1.5 text-2xs font-bold text-white hover:bg-emerald-700 disabled:opacity-50"
                      >
                        {submitPreauthMutation.isPending ? "Submitting..." : "Submit Prior Authorization"}
                      </button>
                    </div>
                  </div>
                )}

                {allowedNext.length > 0 && (
                  <div className="flex flex-wrap items-center gap-2 pt-2 border-t border-slate-100">
                    <span className="text-2xs font-bold uppercase tracking-wider text-slate-400">
                      Adjudicate:
                    </span>
                    {allowedNext.map((st) => (
                      <button
                        key={st}
                        type="button"
                        disabled={updateStatusMutation.isPending}
                        onClick={() =>
                          updateStatusMutation.mutate({
                            id: preauth.id,
                            status: st,
                          })
                        }
                        className={`rounded-lg px-2.5 py-1 text-2xs font-bold transition ${
                          st === "APPROVED"
                            ? "bg-emerald-50 text-emerald-700 hover:bg-emerald-100 border border-emerald-200"
                            : st === "REJECTED"
                            ? "bg-red-50 text-red-700 hover:bg-red-100 border border-red-200"
                            : "bg-slate-100 text-slate-700 hover:bg-slate-200"
                        }`}
                      >
                        {st.replace(/_/g, " ")}
                      </button>
                    ))}
                  </div>
                )}
              </div>
            );
          })}
        </div>
      )}

      {/* New Pre-Auth Modal */}
      {showAddModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/40 p-4">
          <div className="w-full max-w-lg rounded-2xl bg-white p-6 shadow-xl space-y-4">
            <h3 className="text-base font-bold text-slate-900">Create Prior Authorization Request</h3>
            <form
              onSubmit={(e) => {
                e.preventDefault();
                const form = new FormData(e.currentTarget);
                createPreauthMutation.mutate({
                  policyId: String(form.get("policyId")),
                  patientId: String(form.get("patientId") || "") || undefined,
                  hospitalId: String(form.get("hospitalId")),
                  serviceDate: String(form.get("serviceDate")),
                  amount: String(form.get("amount") || "") || undefined,
                  description: String(form.get("description") || "") || undefined,
                });
              }}
              className="space-y-3 text-xs"
            >
              {createPreauthMutation.isError && (
                <div role="alert" className="rounded-xl border border-rose-200 bg-rose-50 px-3 py-2 text-xs font-semibold text-rose-800">
                  {(createPreauthMutation.error as Error)?.message || "Failed to create prior authorization."}
                </div>
              )}

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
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
              </div>

              <div>
                <label className="block font-semibold text-slate-700 mb-1">Treating Hospital</label>
                <select
                  name="hospitalId"
                  required
                  className="w-full rounded-xl border border-slate-200 px-3 py-2 text-xs"
                >
                  <option value="">-- Select Hospital --</option>
                  {hospitals.map((h: any) => (
                    <option key={h.id} value={h.id}>
                      {h.name}
                    </option>
                  ))}
                </select>
              </div>

              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block font-semibold text-slate-700 mb-1">Service / Admission Date</label>
                  <input
                    type="date"
                    name="serviceDate"
                    required
                    className="w-full rounded-xl border border-slate-200 px-3 py-2 text-xs"
                  />
                </div>
                <div>
                  <label className="block font-semibold text-slate-700 mb-1">Estimated Amount (INR)</label>
                  <input
                    type="number"
                    step="0.01"
                    name="amount"
                    placeholder="e.g. 50000"
                    className="w-full rounded-xl border border-slate-200 px-3 py-2 text-xs"
                  />
                </div>
              </div>

              <div>
                <label className="block font-semibold text-slate-700 mb-1">Procedure Details / Clinical Necessity</label>
                <textarea
                  name="description"
                  rows={2}
                  placeholder="e.g. Scheduled elective laparoscopic procedure."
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
                  disabled={createPreauthMutation.isPending}
                  className="rounded-xl bg-purple-600 px-4 py-2 text-xs font-semibold text-white hover:bg-purple-700 disabled:opacity-50"
                >
                  {createPreauthMutation.isPending ? "Submitting..." : "Submit Pre-Authorization"}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
