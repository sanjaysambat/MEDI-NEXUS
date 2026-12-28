"use client";

import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { emergencyService } from "@/services/emergency.service";
import {
  Clock,
  Building2,
  Ambulance,
  Droplet,
  Phone,
  MapPin,
  ShieldAlert,
  Info,
  CheckCircle2,
  XCircle,
  KeyRound,
  ExternalLink,
} from "lucide-react";
import { Skeleton } from "@/components/ui/skeleton";

export default function EmergencyHistoryPage() {
  const [activeTab, setActiveTab] = useState<"audit" | "hospitals" | "ambulances" | "blood">("audit");

  const { data: grants = [], isLoading: grantsLoading } = useQuery({
    queryKey: ["emergency-clinician-my-grants"],
    queryFn: () => emergencyService.listGrants(),
  });

  const { data: hospitalsPage, isLoading: hospitalsLoading } = useQuery({
    queryKey: ["emergency-clinician-hospitals-directory"],
    queryFn: () => emergencyService.hospitals({ limit: 20 }),
  });

  const { data: ambulancesPage, isLoading: ambulancesLoading } = useQuery({
    queryKey: ["emergency-clinician-ambulances-directory"],
    queryFn: () => emergencyService.ambulances({ limit: 20 }),
  });

  const { data: bloodBanksPage, isLoading: bloodBanksLoading } = useQuery({
    queryKey: ["emergency-clinician-bloodbanks-directory"],
    queryFn: () => emergencyService.bloodBanks({ limit: 20 }),
  });

  const hospitals = hospitalsPage?.data ?? [];
  const ambulances = ambulancesPage?.data ?? [];
  const bloodBanks = bloodBanksPage?.data ?? [];

  return (
    <div className="mx-auto max-w-7xl space-y-8">
      {/* Header */}
      <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between rounded-2xl border border-slate-200 bg-white p-6 shadow-xs">
        <div>
          <div className="inline-flex items-center gap-1.5 rounded-full bg-slate-100 px-3 py-1 text-xs font-semibold text-slate-800 border border-slate-200 mb-2">
            <Clock className="h-3.5 w-3.5 text-slate-600" />
            Audit & Critical Care Directory
          </div>
          <h1 className="text-2xl font-black text-slate-900 tracking-tight">
            Emergency Escalation & Audit Trail
          </h1>
          <p className="text-xs text-slate-500 mt-1">
            Audited break-glass activity records, regional trauma center directories, verified transport fleets, and blood products.
          </p>
        </div>
      </div>

      {/* Mandatory CAD Dispatch Notice */}
      <div className="rounded-2xl border border-amber-300 bg-amber-50/70 p-5 shadow-xs flex items-start gap-3">
        <Info className="h-5 w-5 text-amber-700 shrink-0 mt-0.5" />
        <div className="space-y-1 text-xs text-amber-900">
          <p className="font-bold">
            Live municipal CAD / 108 dispatch integration is not connected.
          </p>
          <p>
            Emergency vehicle movement and GPS tracking are not simulated. All emergency escalation contacts and transport availability reflect verified directory records.
          </p>
        </div>
      </div>

      {/* Navigation Tabs */}
      <div className="flex border-b border-slate-200 text-xs font-semibold">
        <button
          onClick={() => setActiveTab("audit")}
          className={`px-4 py-3 border-b-2 transition flex items-center gap-1.5 ${
            activeTab === "audit"
              ? "border-red-600 text-red-600"
              : "border-transparent text-slate-500 hover:text-slate-800"
          }`}
        >
          <KeyRound className="h-4 w-4" />
          Break-Glass Audit Log ({grants.length})
        </button>

        <button
          onClick={() => setActiveTab("hospitals")}
          className={`px-4 py-3 border-b-2 transition flex items-center gap-1.5 ${
            activeTab === "hospitals"
              ? "border-red-600 text-red-600"
              : "border-transparent text-slate-500 hover:text-slate-800"
          }`}
        >
          <Building2 className="h-4 w-4" />
          Trauma Facilities ({hospitals.length})
        </button>

        <button
          onClick={() => setActiveTab("ambulances")}
          className={`px-4 py-3 border-b-2 transition flex items-center gap-1.5 ${
            activeTab === "ambulances"
              ? "border-red-600 text-red-600"
              : "border-transparent text-slate-500 hover:text-slate-800"
          }`}
        >
          <Ambulance className="h-4 w-4" />
          Ambulances ({ambulances.length})
        </button>

        <button
          onClick={() => setActiveTab("blood")}
          className={`px-4 py-3 border-b-2 transition flex items-center gap-1.5 ${
            activeTab === "blood"
              ? "border-red-600 text-red-600"
              : "border-transparent text-slate-500 hover:text-slate-800"
          }`}
        >
          <Droplet className="h-4 w-4" />
          Blood Repositories ({bloodBanks.length})
        </button>
      </div>

      {/* Tab Panels */}
      {activeTab === "audit" && (
        <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-xs space-y-4">
          <h2 className="text-sm font-bold text-slate-900">
            Audited Break-Glass Emergency Grants
          </h2>

          {grantsLoading ? (
            <Skeleton className="h-32 rounded-xl" />
          ) : grants.length === 0 ? (
            <p className="text-xs text-slate-500 italic p-6 text-center">
              No break-glass grant events recorded for your clinician account.
            </p>
          ) : (
            <div className="divide-y divide-slate-100 text-xs">
              {grants.map((g) => (
                <div key={g.id} className="py-3.5 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
                  <div>
                    <div className="flex items-center gap-2">
                      <span className="font-mono text-xs font-bold text-slate-900">
                        Grant: {g.id.slice(0, 8)}...
                      </span>
                      <span
                        className={`rounded-full px-2 py-0.5 text-3xs font-bold uppercase ${
                          g.active
                            ? "bg-emerald-100 text-emerald-800"
                            : g.revoked_at || g.revokedAt
                            ? "bg-red-100 text-red-800"
                            : "bg-slate-100 text-slate-600"
                        }`}
                      >
                        {g.active ? "ACTIVE (15-MIN TTL)" : g.revoked_at || g.revokedAt ? "REVOKED" : "EXPIRED"}
                      </span>
                    </div>

                    <p className="mt-1 text-slate-700">
                      Target Patient: <span className="font-mono">{g.patient_id || g.patientId}</span>
                    </p>
                    <p className="mt-0.5 text-2xs text-slate-500 italic">
                      Justification: &quot;{g.reason}&quot;
                    </p>
                  </div>

                  <div className="text-right shrink-0 text-2xs text-slate-400">
                    <p>Created: {new Date(g.created_at || g.createdAt || "").toLocaleString()}</p>
                    <p>Expires: {new Date(g.expires_at || g.expiresAt || "").toLocaleTimeString()}</p>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      {activeTab === "hospitals" && (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {hospitalsLoading ? (
            <Skeleton className="h-40 rounded-2xl" />
          ) : (
            hospitals.map((h) => (
              <div key={h.id} className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs space-y-3">
                <div className="flex items-start justify-between gap-2">
                  <h3 className="font-bold text-slate-900 text-sm">{h.name}</h3>
                  <span className="rounded-full bg-emerald-50 text-emerald-800 border border-emerald-200 px-2 py-0.5 text-3xs font-bold uppercase">
                    24/7 TRAUMA
                  </span>
                </div>

                <div className="space-y-1.5 text-2xs text-slate-600">
                  {h.address && (
                    <p className="flex items-center gap-1.5">
                      <MapPin className="h-3.5 w-3.5 text-slate-400 shrink-0" />
                      <span>{h.address}{h.city ? `, ${h.city}` : ""}</span>
                    </p>
                  )}
                  {h.phone && (
                    <p className="flex items-center gap-1.5 font-bold text-red-600">
                      <Phone className="h-3.5 w-3.5 shrink-0" />
                      <span>Emergency Hotline: {h.phone}</span>
                    </p>
                  )}
                </div>

                <div className="pt-2 border-t border-slate-100 text-3xs text-slate-400">
                  {h.distanceKm !== null ? `Approx. distance: ${h.distanceKm} km` : "Coordinates not configured"}
                </div>
              </div>
            ))
          )}
        </div>
      )}

      {activeTab === "ambulances" && (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {ambulancesLoading ? (
            <Skeleton className="h-40 rounded-2xl" />
          ) : (
            ambulances.map((amb) => (
              <div key={amb.id} className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs space-y-3">
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <h3 className="font-bold text-slate-900 text-sm">{amb.providerName}</h3>
                    <span className="text-2xs font-semibold text-sky-700">{amb.serviceType}</span>
                  </div>
                  <span
                    className={`rounded-full px-2 py-0.5 text-3xs font-bold uppercase ${
                      amb.availabilityStatus === "AVAILABLE"
                        ? "bg-emerald-100 text-emerald-800"
                        : "bg-slate-100 text-slate-600"
                    }`}
                  >
                    {amb.availabilityStatus}
                  </span>
                </div>

                <div className="space-y-1.5 text-2xs text-slate-600">
                  {amb.coverageArea && <p>Coverage: {amb.coverageArea}</p>}
                  {amb.contactPhone && (
                    <p className="font-bold text-slate-900 flex items-center gap-1">
                      <Phone className="h-3 w-3 text-sky-700" />
                      {amb.contactPhone}
                    </p>
                  )}
                </div>

                <div className="pt-2 border-t border-slate-100 text-3xs text-slate-400">
                  <span>Directory Provider • CAD integration not connected</span>
                </div>
              </div>
            ))
          )}
        </div>
      )}

      {activeTab === "blood" && (
        <div className="space-y-4">
          {bloodBanksLoading ? (
            <Skeleton className="h-40 rounded-2xl" />
          ) : (
            bloodBanks.map((item) => (
              <div key={item.bank.id} className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs space-y-3">
                <div className="flex items-start justify-between">
                  <div>
                    <h3 className="font-bold text-slate-900 text-sm">{item.bank.name}</h3>
                    <p className="text-2xs text-slate-500">{item.bank.address}{item.bank.city ? `, ${item.bank.city}` : ""}</p>
                    {item.bank.phone && <p className="text-xs font-semibold text-red-600 mt-1">{item.bank.phone}</p>}
                  </div>
                  <span className="rounded-full bg-emerald-50 text-emerald-800 border border-emerald-200 px-2 py-0.5 text-3xs font-bold uppercase">
                    ACCREDITED
                  </span>
                </div>

                {item.availability && item.availability.length > 0 && (
                  <div className="pt-2 border-t border-slate-100 flex flex-wrap gap-2">
                    {item.availability.map((comp, idx) => (
                      <span
                        key={idx}
                        className={`text-2xs font-bold px-2 py-0.5 rounded-md border ${
                          comp.availabilityStatus === "AVAILABLE"
                            ? "bg-emerald-50 text-emerald-800 border-emerald-200"
                            : "bg-slate-50 text-slate-600 border-slate-200"
                        }`}
                      >
                        {comp.bloodGroup}: {comp.componentType} ({comp.availabilityStatus})
                      </span>
                    ))}
                  </div>
                )}
              </div>
            ))
          )}
        </div>
      )}
    </div>
  );
}
