"use client";

import { useState } from "react";
import Link from "next/link";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { emergencyService } from "@/services/emergency.service";
import { hospitalService } from "@/services/hospital.service";
import { paramedicService, type PersistedHospitalHandover } from "@/services/paramedic.service";
import {
  AlertTriangle,
  ShieldAlert,
  Ambulance,
  Building2,
  KeyRound,
  Droplet,
  Info,
  Phone,
  ArrowRight,
  ExternalLink,
  ShieldCheck,
  CheckCircle2,
  XCircle,
  FileText,
  Clock,
} from "lucide-react";
import { Skeleton } from "@/components/ui/skeleton";

export default function HospitalEmergencyPage() {
  const qc = useQueryClient();
  const [ackClinicianName, setAckClinicianName] = useState("");
  const [ackNotes, setAckNotes] = useState<Record<string, string>>({});
  const [rejectReason, setRejectReason] = useState<Record<string, string>>({});
  const [handoverFeedback, setHandoverFeedback] = useState<string | null>(null);
  const [handoverError, setHandoverError] = useState<string | null>(null);

  const { data: hospital, isLoading: hospitalLoading } = useQuery({
    queryKey: ["my-hospital-profile"],
    queryFn: () => hospitalService.getMyHospital(),
  });

  const { data: summary, isLoading: summaryLoading } = useQuery({
    queryKey: ["emergency-summary"],
    queryFn: () => emergencyService.summary(),
  });

  const { data: incomingHandovers = [], isLoading: handoversLoading } = useQuery({
    queryKey: ["hospital-incoming-handovers"],
    queryFn: () => paramedicService.listIncomingHospitalHandovers(),
  });

  const acknowledgeMutation = useMutation({
    mutationFn: ({ handoverId, notes }: { handoverId: string; notes?: string }) =>
      paramedicService.acknowledgeHandover(handoverId, {
        receivingClinicianName: ackClinicianName.trim() || undefined,
        acknowledgementNotes: notes?.trim() || undefined,
      }),
    onSuccess: (updated: PersistedHospitalHandover) => {
      setHandoverError(null);
      setHandoverFeedback(`Handover ${updated.handoverReference} acknowledged cleanly.`);
      void qc.invalidateQueries({ queryKey: ["hospital-incoming-handovers"] });
    },
    onError: (err: any) => {
      setHandoverFeedback(null);
      setHandoverError(err?.message || "Failed to acknowledge emergency handover.");
    },
  });

  const rejectMutation = useMutation({
    mutationFn: ({ handoverId, reason }: { handoverId: string; reason: string }) =>
      paramedicService.rejectHandover(handoverId, { rejectionReason: reason }),
    onSuccess: (updated: PersistedHospitalHandover) => {
      setHandoverError(null);
      setHandoverFeedback(`Handover ${updated.handoverReference} returned with clarification reason.`);
      void qc.invalidateQueries({ queryKey: ["hospital-incoming-handovers"] });
    },
    onError: (err: any) => {
      setHandoverFeedback(null);
      setHandoverError(err?.message || "Failed to reject emergency handover.");
    },
  });

  const isLoading = hospitalLoading || summaryLoading;

  return (
    <div className="mx-auto max-w-7xl space-y-8">
      {/* Header */}
      <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between rounded-2xl border border-slate-200 bg-white p-6 shadow-xs">
        <div>
          <div className="inline-flex items-center gap-1.5 rounded-full bg-red-50 px-3 py-1 text-xs font-semibold text-red-800 border border-red-200/80 mb-2">
            <AlertTriangle className="h-3.5 w-3.5 text-red-600" />
            Critical Care Operations
          </div>
          <h1 className="text-2xl font-black text-slate-900 tracking-tight">
            Hospital Emergency & Critical Care Operations
          </h1>
          <p className="text-xs text-slate-500 mt-1">
            Acute trauma readiness, break-glass clinician access grants, regional ambulance services, and emergency registries.
          </p>
        </div>

        <div className="flex items-center gap-2">
          <span
            className={`inline-flex items-center gap-1.5 rounded-xl px-3.5 py-2 text-xs font-semibold ${
              hospital?.emergency
                ? "bg-red-50 text-red-800 border border-red-200"
                : "bg-slate-100 text-slate-700 border border-slate-200"
            }`}
          >
            <AlertTriangle className="h-4 w-4" />
            {hospital?.emergency ? "24/7 TRAUMA CENTER ACTIVE" : "EMERGENCY STANDBY"}
          </span>
        </div>
      </div>

      {/* Mandatory Dispatch Notice */}
      <div className="rounded-2xl border border-amber-300 bg-amber-50/70 p-5 shadow-xs flex items-start gap-3">
        <Info className="h-5 w-5 text-amber-700 shrink-0 mt-0.5" />
        <div className="space-y-1 text-xs text-amber-900">
          <p className="font-bold">
            Live emergency dispatch/location integration is not connected.
          </p>
          <p>
            MediNexus AI does not integrate directly with municipal CAD systems or national 108 emergency services. GPS vehicle telemetry is not simulated; all ambulance and emergency provider statuses reflect verified directory records.
          </p>
        </div>
      </div>

      {/* Primary Operational Metric Cards */}
      {isLoading ? (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <Skeleton className="h-32 rounded-2xl" />
          <Skeleton className="h-32 rounded-2xl" />
          <Skeleton className="h-32 rounded-2xl" />
          <Skeleton className="h-32 rounded-2xl" />
        </div>
      ) : (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs">
            <div className="flex items-center justify-between text-slate-500">
              <span className="text-xs font-semibold uppercase tracking-wider">Break-Glass Grants</span>
              <div className="grid h-8 w-8 place-items-center rounded-xl bg-red-50 text-red-700 border border-red-100">
                <KeyRound className="h-4 w-4" />
              </div>
            </div>
            <p className="mt-3 text-3xl font-black text-slate-900">
              {summary?.active_emergency_grants_count ?? 0}
            </p>
            <p className="mt-1 text-xs text-slate-500">Active break-glass clinician sessions</p>
          </div>

          <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs">
            <div className="flex items-center justify-between text-slate-500">
              <span className="text-xs font-semibold uppercase tracking-wider">Verified Ambulances</span>
              <div className="grid h-8 w-8 place-items-center rounded-xl bg-sky-50 text-sky-700 border border-sky-100">
                <Ambulance className="h-4 w-4" />
              </div>
            </div>
            <p className="mt-3 text-3xl font-black text-slate-900">
              {summary?.verified_ambulance_services_count ?? 0}
            </p>
            <p className="mt-1 text-xs text-slate-500">Regional transport services in directory</p>
          </div>

          <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs">
            <div className="flex items-center justify-between text-slate-500">
              <span className="text-xs font-semibold uppercase tracking-wider">Regional Hospitals</span>
              <div className="grid h-8 w-8 place-items-center rounded-xl bg-emerald-50 text-emerald-700 border border-emerald-100">
                <Building2 className="h-4 w-4" />
              </div>
            </div>
            <p className="mt-3 text-3xl font-black text-slate-900">
              {summary?.emergency_hospitals_count ?? 0}
            </p>
            <p className="mt-1 text-xs text-slate-500">Active trauma healthcare facilities</p>
          </div>

          <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs">
            <div className="flex items-center justify-between text-slate-500">
              <span className="text-xs font-semibold uppercase tracking-wider">Blood Banks</span>
              <div className="grid h-8 w-8 place-items-center rounded-xl bg-amber-50 text-amber-700 border border-amber-100">
                <Droplet className="h-4 w-4" />
              </div>
            </div>
            <p className="mt-3 text-3xl font-black text-slate-900">
              {summary?.verified_blood_banks_count ?? 0}
            </p>
            <p className="mt-1 text-xs text-slate-500">Accredited blood banks in network</p>
          </div>
        </div>
      )}

      {/* Facility Trauma Profile Details */}
      <div className="grid gap-6 lg:grid-cols-2">
        <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-xs space-y-4">
          <div className="flex items-center justify-between">
            <h3 className="text-sm font-bold text-slate-900 flex items-center gap-2">
              <Building2 className="h-4 w-4 text-sky-700" />
              Facility Emergency Readiness Configuration
            </h3>
            <span
              className={`rounded-full px-2 py-0.5 text-2xs font-bold uppercase ${
                hospital?.emergency ? "bg-red-100 text-red-800" : "bg-slate-100 text-slate-600"
              }`}
            >
              {hospital?.emergency ? "CONFIGURED" : "NOT CONFIGURED"}
            </span>
          </div>

          <div className="space-y-3 text-xs text-slate-600">
            <div className="flex justify-between py-2 border-b border-slate-100">
              <span className="text-slate-500">Facility Name:</span>
              <span className="font-semibold text-slate-900">{hospital?.name || "Healthcare Facility"}</span>
            </div>
            <div className="flex justify-between py-2 border-b border-slate-100">
              <span className="text-slate-500">Trauma Service Availability:</span>
              <span className="font-semibold text-slate-900">
                {hospital?.emergency ? "24/7 Acute Intake Available" : "Standard Operating Hours Only"}
              </span>
            </div>
            <div className="flex justify-between py-2 border-b border-slate-100">
              <span className="text-slate-500">Ambulance Fleet Status:</span>
              <span className="font-semibold text-slate-900">
                {hospital?.ambulanceAvailable ? "Dedicated Fleet Operational" : "External Dispatch Only"}
              </span>
            </div>
            <div className="flex justify-between py-2">
              <span className="text-slate-500">Facility Emergency Contact:</span>
              <span className="font-semibold text-slate-900">
                {hospital?.phone || "No emergency phone registered"}
              </span>
            </div>
          </div>

          <div className="pt-3 border-t border-slate-100">
            <Link
              href="/hospital/profile"
              className="inline-flex items-center gap-1.5 text-xs font-semibold text-sky-700 hover:text-sky-900"
            >
              <span>Update Emergency Configuration in Profile</span>
              <ArrowRight className="h-3 w-3" />
            </Link>
          </div>
        </div>

        {/* Break-Glass Clinician Access Protocols */}
        <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-xs space-y-4">
          <div className="flex items-center justify-between">
            <h3 className="text-sm font-bold text-slate-900 flex items-center gap-2">
              <ShieldAlert className="h-4 w-4 text-red-600" />
              Audited Break-Glass Clinician Protocols
            </h3>
            <span className="rounded-full bg-emerald-50 text-emerald-800 border border-emerald-200 px-2 py-0.5 text-2xs font-semibold">
              15-MIN TTL
            </span>
          </div>

          <p className="text-xs text-slate-600 leading-relaxed">
            In severe clinical emergencies where patients cannot grant consent, credentialed hospital clinicians can invoke audited break-glass access under strict institutional protocols.
          </p>

          <ul className="space-y-2 text-2xs text-slate-600">
            <li className="flex items-start gap-2 bg-slate-50 p-2.5 rounded-lg border border-slate-100">
              <ShieldCheck className="h-4 w-4 text-emerald-600 shrink-0 mt-0.5" />
              <span>Full Audit Trail: Every break-glass activation records user ID, timestamp, and clinical rationale.</span>
            </li>
            <li className="flex items-start gap-2 bg-slate-50 p-2.5 rounded-lg border border-slate-100">
              <KeyRound className="h-4 w-4 text-sky-600 shrink-0 mt-0.5" />
              <span>Restricted Profile Scope: Access is strictly scoped to allergies, medications, conditions, and contacts.</span>
            </li>
            <li className="flex items-start gap-2 bg-slate-50 p-2.5 rounded-lg border border-slate-100">
              <AlertTriangle className="h-4 w-4 text-amber-600 shrink-0 mt-0.5" />
              <span>Automatic Expiry: Access tokens expire after 15 minutes; revoking or logging completes immediately.</span>
            </li>
          </ul>

          <div className="pt-3 border-t border-slate-100 flex items-center justify-between">
            <Link
              href="/hospital/ambulances"
              className="inline-flex items-center gap-1.5 text-xs font-semibold text-sky-700 hover:text-sky-900"
            >
              <span>View Ambulance Fleet Directory</span>
              <ArrowRight className="h-3 w-3" />
            </Link>
            <Link
              href="/hospital/blood-bank"
              className="inline-flex items-center gap-1.5 text-xs font-semibold text-red-600 hover:text-red-700"
            >
              <span>Blood Bank Inventory</span>
              <ArrowRight className="h-3 w-3" />
            </Link>
          </div>
        </div>
      </div>

      {/* Incoming Pre-Hospital SBAR Handovers (Hospital-Scoped ED Queue) */}
      <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-xs space-y-4">
        <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2">
          <div>
            <h3 className="text-sm font-bold text-slate-900 flex items-center gap-2">
              <FileText className="h-4 w-4 text-red-600" />
              Incoming Pre-Hospital SBAR Handover Queue
            </h3>
            <p className="text-xs text-slate-500 mt-0.5">
              Hospital-isolated emergency department queue receiving validated paramedic SBAR handovers (draft records excluded).
            </p>
          </div>
          <input
            type="text"
            value={ackClinicianName}
            onChange={(e) => setAckClinicianName(e.target.value)}
            placeholder="Receiving Clinician Name (Optional)"
            className="rounded-xl border border-slate-200 px-3 py-1.5 text-xs text-slate-800"
          />
        </div>

        {handoverFeedback && (
          <div className="rounded-xl border border-emerald-200 bg-emerald-50 p-3 text-xs font-semibold text-emerald-800 flex items-center gap-2">
            <CheckCircle2 className="h-4 w-4 shrink-0" />
            <span>{handoverFeedback}</span>
          </div>
        )}
        {handoverError && (
          <div className="rounded-xl border border-rose-200 bg-rose-50 p-3 text-xs font-semibold text-rose-800 flex items-center gap-2">
            <AlertTriangle className="h-4 w-4 shrink-0" />
            <span>{handoverError}</span>
          </div>
        )}

        {handoversLoading ? (
          <Skeleton className="h-28 rounded-xl" />
        ) : incomingHandovers.length === 0 ? (
          <div className="rounded-xl border border-dashed border-slate-200 bg-slate-50 p-6 text-center text-xs text-slate-500">
            No submitted pre-hospital SBAR handovers queued for this hospital right now.
          </div>
        ) : (
          <div className="space-y-4">
            {incomingHandovers.map((h) => (
              <div key={h.id} className="rounded-xl border border-slate-200 p-4 space-y-3 bg-slate-50/50">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="font-mono text-xs font-bold bg-slate-900 text-white px-2.5 py-0.5 rounded">
                      {h.handoverReference}
                    </span>
                    <span className="rounded bg-red-600 text-white px-2 py-0.5 text-[10px] font-bold">
                      ESI-{h.esiLevelAtHandover}
                    </span>
                    <span
                      className={`rounded-full px-2.5 py-0.5 text-[10px] font-bold border ${
                        h.status === "ACKNOWLEDGED"
                          ? "bg-emerald-50 text-emerald-800 border-emerald-200"
                          : h.status === "REJECTED"
                          ? "bg-rose-50 text-rose-800 border-rose-200"
                          : "bg-sky-50 text-sky-800 border-sky-200"
                      }`}
                    >
                      {h.status}
                    </span>
                    <span className="text-xs font-semibold text-slate-700">
                      Patient: {h.patientName || h.unidentifiedPatientLabel || "Unidentified Field Victim"}
                    </span>
                  </div>
                  <span className="text-[11px] text-slate-500 flex items-center gap-1">
                    <Clock className="h-3 w-3" />
                    Submitted: {h.submittedAt ? new Date(h.submittedAt).toLocaleString() : "N/A"}
                  </span>
                </div>

                <div className="grid gap-2 sm:grid-cols-2 text-xs text-slate-700 bg-white rounded-lg p-3 border border-slate-100">
                  <div><strong className="text-slate-900">S:</strong> {h.situation}</div>
                  <div><strong className="text-slate-900">B:</strong> {h.background}</div>
                  <div><strong className="text-slate-900">A:</strong> {h.assessment}</div>
                  <div><strong className="text-slate-900">R:</strong> {h.recommendation}</div>
                </div>

                {h.status === "SUBMITTED" && (
                  <div className="grid gap-2 sm:grid-cols-2 pt-1">
                    <div className="flex items-center gap-2">
                      <input
                        type="text"
                        value={ackNotes[h.id] || ""}
                        onChange={(e) => setAckNotes((prev) => ({ ...prev, [h.id]: e.target.value }))}
                        placeholder="ED acceptance / trauma bay notes..."
                        className="flex-1 rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs"
                      />
                      <button
                        type="button"
                        disabled={acknowledgeMutation.isPending}
                        onClick={() => acknowledgeMutation.mutate({ handoverId: h.id, notes: ackNotes[h.id] })}
                        className="inline-flex items-center gap-1 rounded-lg bg-emerald-600 hover:bg-emerald-700 px-3 py-1.5 text-xs font-semibold text-white"
                      >
                        <CheckCircle2 className="h-3.5 w-3.5" />
                        Acknowledge
                      </button>
                    </div>
                    <div className="flex items-center gap-2">
                      <input
                        type="text"
                        value={rejectReason[h.id] || ""}
                        onChange={(e) => setRejectReason((prev) => ({ ...prev, [h.id]: e.target.value }))}
                        placeholder="Clarification / rejection reason (min 5 chars)..."
                        className="flex-1 rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs"
                      />
                      <button
                        type="button"
                        disabled={rejectMutation.isPending}
                        onClick={() => {
                          const reason = (rejectReason[h.id] || "").trim();
                          if (reason.length < 5) {
                            setHandoverError("Rejection reason must be at least 5 characters.");
                            return;
                          }
                          rejectMutation.mutate({ handoverId: h.id, reason });
                        }}
                        className="inline-flex items-center gap-1 rounded-lg bg-rose-600 hover:bg-rose-700 px-3 py-1.5 text-xs font-semibold text-white"
                      >
                        <XCircle className="h-3.5 w-3.5" />
                        Reject / Clarify
                      </button>
                    </div>
                  </div>
                )}

                {h.status === "ACKNOWLEDGED" && (
                  <p className="text-[11px] font-medium text-emerald-700">
                    Acknowledged by {h.acknowledgedByName || h.receivingClinicianName || "ED Clinician"}{" "}
                    {h.acknowledgedAt ? `on ${new Date(h.acknowledgedAt).toLocaleString()}` : ""}
                    {h.acknowledgementNotes ? ` — ${h.acknowledgementNotes}` : ""}
                  </p>
                )}

                {h.status === "REJECTED" && h.rejectionReason && (
                  <p className="text-[11px] font-medium text-rose-700">
                    Returned for clarification by {h.rejectedByName || "ED Staff"}: {h.rejectionReason}
                  </p>
                )}
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
