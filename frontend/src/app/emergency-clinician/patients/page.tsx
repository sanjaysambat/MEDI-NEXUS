"use client";

import { useState, useEffect } from "react";
import { useSearchParams } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import { emergencyService } from "@/services/emergency.service";
import { clinicalAiService, type ClinicalAlertOut } from "@/services/clinical-ai.service";
import {
  Users,
  AlertTriangle,
  HeartPulse,
  Phone,
  ShieldCheck,
  ShieldAlert,
  Clock,
  KeyRound,
  FileText,
  Activity,
  ArrowRight,
  ExternalLink,
} from "lucide-react";
import { Skeleton } from "@/components/ui/skeleton";
import Link from "next/link";

export default function EmergencyPatientsPage() {
  const searchParams = useSearchParams();
  const [selectedGrantId, setSelectedGrantId] = useState<string>("");

  useEffect(() => {
    const qGrant = searchParams.get("grantId");
    if (qGrant) {
      setSelectedGrantId(qGrant);
    }
  }, [searchParams]);

  // Queries
  const { data: grants = [], isLoading: grantsLoading } = useQuery({
    queryKey: ["emergency-clinician-my-grants"],
    queryFn: () => emergencyService.listGrants(),
  });

  const activeGrants = grants.filter((g) => g.active);

  const selectedGrant = grants.find((g) => g.id === selectedGrantId);

  const { data: profileData, isLoading: profileLoading } = useQuery({
    queryKey: ["emergency-patient-profile", selectedGrantId],
    queryFn: () => emergencyService.accessProfile(selectedGrantId),
    enabled: !!selectedGrantId,
  });

  const patientId =
    profileData?.profile?.patient_id ||
    profileData?.profile?.patientId ||
    selectedGrant?.patient_id ||
    selectedGrant?.patientId ||
    "";

  // Clinical AI alerts query for this patient
  const { data: alerts = [], isLoading: alertsLoading } = useQuery({
    queryKey: ["emergency-patient-alerts", patientId],
    queryFn: () => clinicalAiService.getPatientAlerts(patientId),
    enabled: !!patientId,
  });

  const profile = profileData?.profile;

  return (
    <div className="mx-auto max-w-7xl space-y-8">
      {/* Header */}
      <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between rounded-2xl border border-slate-200 bg-white p-6 shadow-xs">
        <div>
          <div className="inline-flex items-center gap-1.5 rounded-full bg-red-50 px-3 py-1 text-xs font-semibold text-red-800 border border-red-200/80 mb-2">
            <Users className="h-3.5 w-3.5 text-red-600" />
            Critical Care Clinical Context
          </div>
          <h1 className="text-2xl font-black text-slate-900 tracking-tight">
            Emergency Patient Profiles
          </h1>
          <p className="text-xs text-slate-500 mt-1">
            Audited minimal emergency clinical data accessed under verified clinician break-glass authorization.
          </p>
        </div>

        <Link
          href="/emergency-clinician/break-glass"
          className="inline-flex items-center gap-1.5 rounded-xl bg-red-600 px-4 py-2 text-xs font-semibold text-white shadow-xs hover:bg-red-700 shrink-0"
        >
          <KeyRound className="h-4 w-4" />
          Authorize New Patient
        </Link>
      </div>

      {/* Grant Selection Bar */}
      <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div>
          <span className="text-xs font-bold text-slate-900 block">
            Select Active Break-Glass Session:
          </span>
          <span className="text-2xs text-slate-500">
            Profile access requires an active, unexpired 15-minute emergency grant.
          </span>
        </div>

        <div className="flex items-center gap-2">
          {grantsLoading ? (
            <Skeleton className="h-9 w-64 rounded-xl" />
          ) : grants.length === 0 ? (
            <span className="text-xs text-slate-500 italic">No grants available</span>
          ) : (
            <select
              value={selectedGrantId}
              onChange={(e) => setSelectedGrantId(e.target.value)}
              className="rounded-xl border border-slate-300 px-3.5 py-2 text-xs font-medium text-slate-900 focus:border-red-500 focus:outline-hidden"
            >
              <option value="">-- Choose Patient Grant ({grants.length} available) --</option>
              {grants.map((g) => {
                const pid = g.patient_id || g.patientId || "";
                return (
                  <option key={g.id} value={g.id}>
                    Patient {pid.slice(0, 8)}... ({g.active ? "ACTIVE" : "EXPIRED/REVOKED"})
                  </option>
                );
              })}
            </select>
          )}
        </div>
      </div>

      {/* Patient Profile View */}
      {!selectedGrantId ? (
        <div className="rounded-2xl border border-dashed border-slate-300 bg-white p-12 text-center space-y-3">
          <Users className="mx-auto h-12 w-12 text-slate-300" />
          <h3 className="text-sm font-bold text-slate-800">No Patient Grant Selected</h3>
          <p className="text-xs text-slate-500 max-w-sm mx-auto">
            Select an active emergency grant above or request break-glass access for an acute emergency patient.
          </p>
        </div>
      ) : profileLoading ? (
        <div className="space-y-4">
          <Skeleton className="h-28 rounded-2xl" />
          <Skeleton className="h-44 rounded-2xl" />
          <Skeleton className="h-44 rounded-2xl" />
        </div>
      ) : !profile ? (
        <div className="rounded-2xl border border-red-200 bg-red-50 p-8 text-center text-xs text-red-800">
          Unable to retrieve emergency clinical profile for the selected grant. The grant may be expired or revoked.
        </div>
      ) : (
        <div className="space-y-6">
          {/* Demographic & Grant Context Banner */}
          <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-xs">
            <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4 pb-4 border-b border-slate-100">
              <div>
                <span className="text-2xs font-bold uppercase tracking-wider text-slate-400">
                  Target Emergency Patient
                </span>
                <h2 className="text-xl font-extrabold text-slate-900">
                  {profile.patient_name || profile.patientName || "Emergency Patient"}
                </h2>
                <span className="font-mono text-2xs text-slate-500">
                  Patient Profile UUID: {patientId}
                </span>
              </div>

              <div className="flex flex-wrap items-center gap-3">
                <div className="rounded-xl border border-red-200 bg-red-50 px-3.5 py-1.5 text-center">
                  <span className="text-3xs font-bold uppercase text-red-700 block">Blood Group</span>
                  <span className="text-base font-black text-red-600">
                    {profile.blood_group || profile.bloodGroup || "Unknown"}
                  </span>
                </div>

                <div className="rounded-xl border border-emerald-200 bg-emerald-50 px-3.5 py-1.5 text-center">
                  <span className="text-3xs font-bold uppercase text-emerald-700 block">Access Scope</span>
                  <span className="text-xs font-bold text-emerald-800">
                    {profileData?.grant?.scope || "MINIMAL"}
                  </span>
                </div>
              </div>
            </div>

            <div className="mt-3 flex flex-wrap items-center justify-between text-2xs text-slate-500">
              <span className="flex items-center gap-1 text-red-600 font-semibold">
                <Clock className="h-3.5 w-3.5" />
                Grant Expiration: {new Date(profileData?.grant?.expires_at || profileData?.grant?.expiresAt || "").toLocaleString()}
              </span>
              <span className="italic">
                Personal emergency notes masked per HIPAA minimal necessity rule.
              </span>
            </div>
          </div>

          {/* Clinical Profile Grid */}
          <div className="grid gap-6 lg:grid-cols-2">
            {/* Critical Allergies */}
            <div className="rounded-2xl border border-red-200 bg-white p-6 shadow-xs space-y-3">
              <h3 className="text-sm font-bold text-red-950 flex items-center gap-2">
                <AlertTriangle className="h-4 w-4 text-red-600" />
                Severe Allergies & Hypersensitivities
              </h3>
              <div className="rounded-xl border border-red-200 bg-red-50/50 p-4 text-xs font-semibold text-red-900 leading-relaxed">
                {profile.allergies || "No drug, food, or latex allergies recorded in patient profile."}
              </div>
            </div>

            {/* Current Active Medications */}
            <div className="rounded-2xl border border-amber-200 bg-white p-6 shadow-xs space-y-3">
              <h3 className="text-sm font-bold text-amber-950 flex items-center gap-2">
                <HeartPulse className="h-4 w-4 text-amber-600" />
                Current Active Medications
              </h3>
              <div className="rounded-xl border border-amber-200 bg-amber-50/50 p-4 text-xs text-amber-900 leading-relaxed">
                {profile.current_medications || profile.currentMedications || "No active prescriptions or medications recorded in profile."}
              </div>
            </div>

            {/* Major Medical Conditions */}
            <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-xs space-y-3">
              <h3 className="text-sm font-bold text-slate-900 flex items-center gap-2">
                <FileText className="h-4 w-4 text-sky-700" />
                Major Chronic Conditions
              </h3>
              <div className="rounded-xl border border-slate-200 bg-slate-50 p-4 text-xs text-slate-700 leading-relaxed">
                {profile.major_conditions || profile.majorConditions || "No major chronic conditions recorded in profile."}
              </div>
            </div>

            {/* Ranked Emergency Contacts */}
            <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-xs space-y-3">
              <h3 className="text-sm font-bold text-slate-900 flex items-center gap-2">
                <Phone className="h-4 w-4 text-emerald-600" />
                Ranked Emergency Contacts
              </h3>

              {profile.contacts && profile.contacts.length > 0 ? (
                <div className="space-y-2">
                  {profile.contacts.map((c) => (
                    <div
                      key={c.id || c.name}
                      className="p-3 rounded-xl border border-slate-200 bg-slate-50 flex items-center justify-between text-xs"
                    >
                      <div>
                        <span className="font-bold text-slate-900">{c.name}</span>
                        {c.relationship && (
                          <span className="text-slate-500 ml-2">({c.relationship})</span>
                        )}
                        <p className="font-semibold text-slate-700 mt-0.5">{c.phone}</p>
                      </div>
                      <span className="rounded-full bg-slate-200 px-2 py-0.5 text-2xs font-semibold text-slate-700">
                        Rank {c.priority}
                      </span>
                    </div>
                  ))}
                </div>
              ) : (
                <div className="p-4 rounded-xl border border-dashed border-slate-200 text-xs text-slate-400 italic text-center">
                  No emergency contacts configured for this patient.
                </div>
              )}
            </div>
          </div>

          {/* Clinical AI Alerts for this Patient */}
          <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-xs space-y-4">
            <div className="flex items-center justify-between">
              <h3 className="text-sm font-bold text-slate-900 flex items-center gap-2">
                <ShieldAlert className="h-4 w-4 text-red-600" />
                Clinical Decision Support & Safety Alerts ({alerts.length})
              </h3>
              <span className="text-2xs font-semibold text-slate-500">
                Automated Clinical AI Rules
              </span>
            </div>

            {alertsLoading ? (
              <Skeleton className="h-16 rounded-xl" />
            ) : alerts.length === 0 ? (
              <p className="text-xs text-slate-500 italic p-3 bg-slate-50 rounded-xl border border-slate-100">
                No active clinical safety alerts or contraindications recorded for this patient profile.
              </p>
            ) : (
              <div className="space-y-2">
                {alerts.map((al) => (
                  <div
                    key={al.id}
                    className="p-3 rounded-xl border border-amber-200 bg-amber-50/50 flex items-start justify-between gap-3 text-xs"
                  >
                    <div>
                      <span className="font-bold text-amber-950 block">{al.title}</span>
                      <p className="text-amber-900 text-2xs mt-0.5">{al.message}</p>
                    </div>
                    <span className="rounded-full bg-amber-200 text-amber-900 px-2 py-0.5 text-3xs font-bold uppercase shrink-0">
                      {al.severity}
                    </span>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
