"use client";

import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Check,
  CheckCircle2,
  Clock,
  Copy,
  KeyRound,
  Plus,
  RefreshCw,
  ShieldAlert,
  ShieldCheck,
  ShieldOff,
  Stethoscope,
  UserCheck,
  XCircle,
} from "lucide-react";
import {
  consentService,
  type ConsentRecord,
  type ConsentScope,
} from "@/services/consent.service";
import { doctorService } from "@/services/doctor.service";
import { Modal } from "@/components/ui/modal";
import { Skeleton } from "@/components/ui/skeleton";
import { EmptyState } from "@/components/ui/states";

const SCOPE_OPTIONS: { value: ConsentScope; label: string; description: string }[] = [
  { value: "LAB_REPORT", label: "Lab Reports Only", description: "Diagnostic test orders and verified laboratory reports" },
  { value: "PRESCRIPTION", label: "Prescriptions Only", description: "Digital prescriptions and medication history" },
  { value: "MEDICAL_RECORD", label: "Clinical Records", description: "Consultation notes and discharge summaries" },
  { value: "DIAGNOSIS", label: "Diagnosis Summary", description: "Recorded clinical diagnoses only" },
  { value: "ALL", label: "Full EHR Access", description: "Lab reports, prescriptions, and clinical records" },
];

const EXPIRY_OPTIONS = [
  { days: 7, label: "7 Days (Short consultation)" },
  { days: 14, label: "14 Days (Two weeks)" },
  { days: 30, label: "30 Days (Standard referral)" },
  { days: 90, label: "90 Days (Ongoing specialist care)" },
];

export default function PatientConsentsPage() {
  const queryClient = useQueryClient();
  const [grantModalOpen, setGrantModalOpen] = useState(false);
  const [selectedDoctorId, setSelectedDoctorId] = useState("");
  const [selectedScope, setSelectedScope] = useState<ConsentScope>("LAB_REPORT");
  const [durationDays, setDurationDays] = useState<number>(30);
  const [purpose, setPurpose] = useState("Second opinion / specialist consultation");
  const [formError, setFormError] = useState<string | null>(null);
  const [copiedId, setCopiedId] = useState<string | null>(null);

  const consentsQuery = useQuery({
    queryKey: ["patient-consents"],
    queryFn: () => consentService.list(),
    staleTime: 30_000,
  });

  const doctorsQuery = useQuery({
    queryKey: ["verified-doctors-for-consent"],
    queryFn: () => doctorService.list({ page: 1 }),
    staleTime: 120_000,
  });

  const grantMutation = useMutation({
    mutationFn: () =>
      consentService.grant({
        recipientDoctorId: selectedDoctorId,
        consentType: selectedScope,
        purpose: purpose.trim() || "External clinical consultation",
        durationDays,
      }),
    onSuccess: () => {
      setFormError(null);
      setGrantModalOpen(false);
      void queryClient.invalidateQueries({ queryKey: ["patient-consents"] });
    },
    onError: (err: any) => {
      setFormError(err?.message || "Unable to grant access consent. Please verify doctor selection.");
    },
  });

  const revokeMutation = useMutation({
    mutationFn: (consentId: string) => consentService.revoke(consentId),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["patient-consents"] });
    },
  });

  const consents = consentsQuery.data ?? [];
  const doctors = doctorsQuery.data ?? [];
  const activeConsents = consents.filter((c) => c.isActive);
  const historicalConsents = consents.filter((c) => !c.isActive);

  const copyToken = async (c: ConsentRecord) => {
    if (!c.verificationToken) return;
    try {
      await navigator.clipboard.writeText(c.verificationToken);
      setCopiedId(c.id);
      setTimeout(() => setCopiedId(null), 2000);
    } catch {
      // Clipboard fallback ignored
    }
  };

  const renderStatusBadge = (c: ConsentRecord) => {
    if (c.revokedAt || !c.granted) {
      return (
        <span className="inline-flex items-center gap-1 rounded-full bg-rose-50 px-2.5 py-0.5 text-xs font-semibold text-rose-700 border border-rose-200">
          <XCircle className="h-3 w-3" />
          Revoked
        </span>
      );
    }
    if (!c.isActive) {
      return (
        <span className="inline-flex items-center gap-1 rounded-full bg-amber-50 px-2.5 py-0.5 text-xs font-semibold text-amber-700 border border-amber-200">
          <Clock className="h-3 w-3" />
          Expired
        </span>
      );
    }
    return (
      <span className="inline-flex items-center gap-1 rounded-full bg-emerald-50 px-2.5 py-0.5 text-xs font-semibold text-emerald-700 border border-emerald-200">
        <CheckCircle2 className="h-3 w-3" />
        Active
      </span>
    );
  };

  return (
    <div className="mx-auto max-w-7xl space-y-6">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 border-b border-slate-200/80 pb-6">
        <div>
          <div className="inline-flex items-center gap-1.5 rounded-full bg-emerald-50 px-3 py-1 text-xs font-semibold text-emerald-800 border border-emerald-200">
            <ShieldCheck className="h-3.5 w-3.5 text-emerald-600" />
            Patient-Controlled Interoperability & Consent
          </div>
          <h1 className="mt-2 text-2xl sm:text-3xl font-extrabold text-slate-900">
            Access & Consent Management
          </h1>
          <p className="mt-1 text-sm text-slate-600">
            Grant time-bound, scope-limited access to external doctors and revoke permissions at any time.
          </p>
        </div>

        <div className="flex items-center gap-3">
          <button
            type="button"
            onClick={() => void consentsQuery.refetch()}
            className="inline-flex items-center gap-2 rounded-xl border border-slate-200 bg-white px-4 py-2.5 text-xs font-semibold text-slate-700 shadow-xs hover:bg-slate-50 transition"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${consentsQuery.isFetching ? "animate-spin" : ""}`} />
            Refresh
          </button>
          <button
            type="button"
            onClick={() => {
              setFormError(null);
              if (!selectedDoctorId && doctors.length > 0) {
                setSelectedDoctorId(doctors[0].id);
              }
              setGrantModalOpen(true);
            }}
            className="inline-flex items-center gap-2 rounded-xl bg-teal-600 px-4 py-2.5 text-xs font-semibold text-white shadow-xs hover:bg-teal-700 transition"
          >
            <Plus className="h-4 w-4" />
            Grant Doctor Access
          </button>
        </div>
      </div>

      {/* Summary Banner */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
        <div className="rounded-2xl border border-slate-200/80 bg-white p-4 shadow-xs">
          <p className="text-xs font-medium text-slate-500">Active External Consents</p>
          <p className="mt-1 text-2xl font-bold text-emerald-700">{activeConsents.length}</p>
          <p className="mt-1 text-xs text-slate-500">Currently authorized external clinicians</p>
        </div>
        <div className="rounded-2xl border border-slate-200/80 bg-white p-4 shadow-xs">
          <p className="text-xs font-medium text-slate-500">Revoked / Expired</p>
          <p className="mt-1 text-2xl font-bold text-slate-800">{historicalConsents.length}</p>
          <p className="mt-1 text-xs text-slate-500">Preserved in compliance audit history</p>
        </div>
        <div className="rounded-2xl border border-emerald-200 bg-emerald-50/60 p-4 shadow-xs">
          <p className="text-xs font-semibold text-emerald-900">Zero-Trust Privacy Guarantee</p>
          <p className="mt-1 text-xs text-emerald-800">
            Tokens never embed medical data. Revoking consent terminates external access immediately.
          </p>
        </div>
      </div>

      {/* Consents List */}
      <div className="rounded-2xl border border-slate-200/80 bg-white p-6 shadow-xs">
        <div className="mb-4 flex items-center justify-between">
          <h2 className="text-base font-bold text-slate-900">Granted Access Consents</h2>
          <span className="text-xs text-slate-500">{consents.length} total records</span>
        </div>

        {consentsQuery.isLoading ? (
          <div className="space-y-3">
            <Skeleton className="h-24 w-full rounded-xl" />
            <Skeleton className="h-24 w-full rounded-xl" />
          </div>
        ) : consents.length === 0 ? (
          <EmptyState
            title="No external access consents granted"
            body="Your medical records are only visible to you and doctors with an active clinical appointment. Grant limited consent when consulting an external specialist."
          />
        ) : (
          <div className="space-y-3">
            {consents.map((consent) => (
              <div
                key={consent.id}
                className="flex flex-col lg:flex-row lg:items-center justify-between gap-4 rounded-xl border border-slate-200/80 bg-slate-50/50 p-4"
              >
                <div className="space-y-1.5">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="inline-flex items-center gap-1.5 font-bold text-slate-900 text-sm">
                      <Stethoscope className="h-4 w-4 text-teal-600" />
                      {consent.recipientName || `Doctor ${consent.recipientId?.slice(0, 8) ?? ""}`}
                    </span>
                    {consent.recipientSpecialty && (
                      <span className="text-xs text-slate-500">· {consent.recipientSpecialty}</span>
                    )}
                    {renderStatusBadge(consent)}
                    <span className="rounded-md bg-indigo-50 px-2 py-0.5 text-xs font-semibold text-indigo-700 border border-indigo-200">
                      Scope: {consent.consentType}
                    </span>
                  </div>

                  <p className="text-xs text-slate-600">
                    Purpose: <span className="font-medium text-slate-800">{consent.purpose || "External clinical consultation"}</span>
                  </p>

                  <div className="flex flex-wrap items-center gap-4 text-xs text-slate-500">
                    <span>
                      Granted: {consent.grantedAt ? new Date(consent.grantedAt).toLocaleDateString() : "—"}
                    </span>
                    <span>
                      Expires: {consent.expiresAt ? new Date(consent.expiresAt).toLocaleDateString() : "—"}
                    </span>
                    {consent.revokedAt && (
                      <span className="text-rose-600 font-medium">
                        Revoked: {new Date(consent.revokedAt).toLocaleString()}
                      </span>
                    )}
                  </div>
                </div>

                <div className="flex flex-wrap items-center gap-2">
                  {consent.isActive && consent.verificationToken && (
                    <button
                      type="button"
                      onClick={() => void copyToken(consent)}
                      className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-100 transition"
                    >
                      {copiedId === consent.id ? (
                        <>
                          <Check className="h-3.5 w-3.5 text-emerald-600" />
                          Token Copied
                        </>
                      ) : (
                        <>
                          <Copy className="h-3.5 w-3.5 text-slate-500" />
                          Copy Verification Token
                        </>
                      )}
                    </button>
                  )}

                  {consent.isActive && (
                    <button
                      type="button"
                      disabled={revokeMutation.isPending}
                      onClick={() => revokeMutation.mutate(consent.id)}
                      className="inline-flex items-center gap-1.5 rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-xs font-semibold text-rose-700 hover:bg-rose-100 transition disabled:opacity-50"
                    >
                      <ShieldOff className="h-3.5 w-3.5" />
                      Revoke Access
                    </button>
                  )}
                </div>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* Grant Consent Modal */}
      <Modal
        open={grantModalOpen}
        onClose={() => setGrantModalOpen(false)}
        title="Grant External Clinical Consent"
      >
        <form
          className="space-y-4"
          onSubmit={(e) => {
            e.preventDefault();
            if (!selectedDoctorId) {
              setFormError("Please select a recipient doctor.");
              return;
            }
            grantMutation.mutate();
          }}
        >
          {formError && (
            <div className="rounded-lg border border-rose-200 bg-rose-50 p-3 text-xs font-medium text-rose-800">
              {formError}
            </div>
          )}

          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">
              Authorized Recipient Doctor
            </label>
            {doctors.length > 0 ? (
              <select
                value={selectedDoctorId}
                onChange={(e) => setSelectedDoctorId(e.target.value)}
                className="w-full rounded-xl border border-slate-200 bg-white px-3 py-2.5 text-sm text-slate-900 focus:border-teal-500 focus:outline-none"
                required
              >
                <option value="">Select a verified doctor...</option>
                {doctors.map((d) => (
                  <option key={d.id} value={d.id}>
                    {d.name} — {d.specialty} {d.hospital ? `(${d.hospital})` : ""}
                  </option>
                ))}
              </select>
            ) : (
              <input
                type="text"
                value={selectedDoctorId}
                onChange={(e) => setSelectedDoctorId(e.target.value)}
                placeholder="Enter Doctor Profile UUID"
                className="w-full rounded-xl border border-slate-200 bg-white px-3 py-2.5 text-sm text-slate-900 focus:border-teal-500 focus:outline-none"
                required
              />
            )}
          </div>

          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">
              Permitted Data Scope
            </label>
            <div className="space-y-2">
              {SCOPE_OPTIONS.map((opt) => (
                <label
                  key={opt.value}
                  className={`flex items-start gap-3 rounded-xl border p-3 cursor-pointer transition ${
                    selectedScope === opt.value
                      ? "border-teal-500 bg-teal-50/50"
                      : "border-slate-200 bg-white hover:bg-slate-50"
                  }`}
                >
                  <input
                    type="radio"
                    name="consentScope"
                    value={opt.value}
                    checked={selectedScope === opt.value}
                    onChange={() => setSelectedScope(opt.value)}
                    className="mt-0.5 text-teal-600 focus:ring-teal-500"
                  />
                  <div>
                    <p className="text-xs font-bold text-slate-900">{opt.label}</p>
                    <p className="text-xs text-slate-500">{opt.description}</p>
                  </div>
                </label>
              ))}
            </div>
          </div>

          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">
              Access Validity Duration
            </label>
            <select
              value={durationDays}
              onChange={(e) => setDurationDays(Number(e.target.value))}
              className="w-full rounded-xl border border-slate-200 bg-white px-3 py-2.5 text-sm text-slate-900 focus:border-teal-500 focus:outline-none"
            >
              {EXPIRY_OPTIONS.map((opt) => (
                <option key={opt.days} value={opt.days}>
                  {opt.label}
                </option>
              ))}
            </select>
          </div>

          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">
              Purpose of Sharing
            </label>
            <input
              type="text"
              maxLength={100}
              value={purpose}
              onChange={(e) => setPurpose(e.target.value)}
              placeholder="e.g. Second opinion cardiology review"
              className="w-full rounded-xl border border-slate-200 bg-white px-3 py-2.5 text-sm text-slate-900 focus:border-teal-500 focus:outline-none"
            />
          </div>

          <div className="flex items-center justify-end gap-3 border-t border-slate-100 pt-4">
            <button
              type="button"
              onClick={() => setGrantModalOpen(false)}
              className="rounded-xl border border-slate-200 bg-white px-4 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-50"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={grantMutation.isPending}
              className="inline-flex items-center gap-1.5 rounded-xl bg-teal-600 px-4 py-2 text-xs font-semibold text-white hover:bg-teal-700 disabled:opacity-50"
            >
              <UserCheck className="h-3.5 w-3.5" />
              {grantMutation.isPending ? "Granting..." : "Confirm & Grant Consent"}
            </button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
