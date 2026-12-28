"use client";

import { useEffect, useState, useMemo, useCallback } from "react";
import {
  Siren,
  Search,
  Filter,
  CheckCircle2,
  AlertTriangle,
  RefreshCw,
  Truck,
  Droplet,
  ShieldAlert,
  Clock,
  Info,
} from "lucide-react";
import { adminService, type EmergencyAnalytics } from "@/services/admin.service";
import { emergencyService, type AmbulanceResource, type BloodBank } from "@/services/emergency.service";

export default function AdminEmergencyGovernancePage() {
  const [analytics, setAnalytics] = useState<EmergencyAnalytics | null>(null);
  const [ambulances, setAmbulances] = useState<AmbulanceResource[]>([]);
  const [bloodBanks, setBloodBanks] = useState<BloodBank[]>([]);
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState("");

  const loadData = useCallback(async () => {
    setLoading(true);
    try {
      const [anRes, ambRes, bldRes] = await Promise.allSettled([
        adminService.getEmergencyAnalytics(),
        emergencyService.ambulances({}),
        emergencyService.bloodBanks({}),
      ]);

      if (anRes.status === "fulfilled") {
        setAnalytics(anRes.value);
      }
      if (ambRes.status === "fulfilled") {
        setAmbulances(ambRes.value.data || []);
      }
      if (bldRes.status === "fulfilled") {
        setBloodBanks(bldRes.value.data || []);
      }
    } catch {
      // error handled
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadData();
  }, [loadData]);

  const filteredAmbulances = useMemo(() => {
    return ambulances.filter((a) => {
      const matchSearch =
        a.providerName.toLowerCase().includes(search.toLowerCase()) ||
        a.serviceType.toLowerCase().includes(search.toLowerCase()) ||
        (a.city && a.city.toLowerCase().includes(search.toLowerCase()));
      return matchSearch;
    });
  }, [ambulances, search]);

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <div className="inline-flex items-center gap-1.5 rounded-full bg-red-50 px-3 py-1 text-xs font-semibold text-red-800 border border-red-200">
            <Siren className="h-3.5 w-3.5 text-red-600" />
            Critical Care Operations
          </div>
          <h1 className="mt-2 text-2xl font-bold tracking-tight text-slate-900">
            Emergency & Critical Care Governance
          </h1>
          <p className="mt-1 text-sm text-slate-500">
            Emergency resource registry, break-glass clinical access audits, and regional blood bank coordination.
          </p>
        </div>

        <button
          onClick={loadData}
          disabled={loading}
          className="inline-flex items-center gap-1.5 rounded-xl border border-slate-200 bg-white px-3 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-50 transition shadow-xs disabled:opacity-50"
        >
          <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} />
          Refresh Emergency
        </button>
      </div>

      {/* Aggregate Emergency Metrics */}
      <div className="grid grid-cols-2 gap-4 sm:grid-cols-4">
        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
          <p className="text-xs font-semibold uppercase tracking-wider text-slate-500">Break-Glass Grants</p>
          <p className="mt-2 text-2xl font-bold text-red-700">
            {analytics?.active_access_grants ?? 0}
          </p>
          <p className="mt-1 text-xs text-slate-500">
            {analytics?.expired_access_grants ?? 0} historical expired grants
          </p>
        </div>

        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
          <p className="text-xs font-semibold uppercase tracking-wider text-slate-500">Registered Ambulances</p>
          <p className="mt-2 text-2xl font-bold text-slate-900">
            {analytics?.total_ambulances ?? ambulances.length}
          </p>
          <p className="mt-1 text-xs text-slate-500">
            {analytics?.available_ambulances ?? ambulances.filter((a) => a.availabilityStatus === "AVAILABLE").length} available for dispatch
          </p>
        </div>

        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
          <p className="text-xs font-semibold uppercase tracking-wider text-slate-500">Regional Blood Banks</p>
          <p className="mt-2 text-2xl font-bold text-rose-700">
            {analytics?.total_blood_banks ?? bloodBanks.length}
          </p>
          <p className="mt-1 text-xs text-slate-500">
            {analytics?.blood_units_available ?? 0} units registered in stock
          </p>
        </div>

        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
          <p className="text-xs font-semibold uppercase tracking-wider text-slate-500">Emergency Profiles</p>
          <p className="mt-2 text-2xl font-bold text-indigo-700">
            {analytics?.emergency_info_records ?? 0}
          </p>
          <p className="mt-1 text-xs text-slate-500">Critical medical flags indexed</p>
        </div>
      </div>

      {/* Ambulance Fleet Registry Table */}
      <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs space-y-4">
        <div>
          <h2 className="text-base font-bold text-slate-900">Regional Ambulance Fleet Registry</h2>
          <p className="text-xs text-slate-500">
            Persisted directory of basic and advanced life support (BLS/ALS) mobile units.
          </p>
        </div>

        <div className="relative">
          <Search className="absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
          <input
            type="text"
            placeholder="Search ambulances by provider name, type, or city..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            className="w-full rounded-xl border border-slate-200 pl-9 pr-4 py-2 text-xs focus:border-sky-500 focus:outline-none"
          />
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead>
              <tr className="border-b border-slate-200 bg-slate-50/70 text-slate-600 font-semibold">
                <th className="py-3 px-4">Provider / Unit</th>
                <th className="py-3 px-4">Service Type</th>
                <th className="py-3 px-4">Operating City</th>
                <th className="py-3 px-4">Availability</th>
                <th className="py-3 px-4">Dispatch Contact</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {filteredAmbulances.length === 0 ? (
                <tr>
                  <td colSpan={5} className="py-8 text-center text-slate-400">
                    No matching ambulance units in regional registry.
                  </td>
                </tr>
              ) : (
                filteredAmbulances.map((a) => (
                  <tr key={a.id} className="hover:bg-slate-50/60 transition">
                    <td className="py-3 px-4">
                      <div className="flex items-center gap-2">
                        <Truck className="h-4 w-4 text-slate-400" />
                        <span className="font-semibold text-slate-900">{a.providerName}</span>
                      </div>
                    </td>
                    <td className="py-3 px-4">
                      <span className="inline-flex items-center rounded-md bg-red-50 px-2 py-0.5 text-[11px] font-semibold text-red-800 border border-red-200">
                        {a.serviceType}
                      </span>
                    </td>
                    <td className="py-3 px-4 text-slate-700">{a.city || "Regional"}</td>
                    <td className="py-3 px-4">
                      {a.availabilityStatus === "AVAILABLE" ? (
                        <span className="inline-flex items-center gap-1 font-semibold text-emerald-700">
                          <CheckCircle2 className="h-3.5 w-3.5 text-emerald-600" />
                          Ready for Dispatch
                        </span>
                      ) : (
                        <span className="inline-flex items-center gap-1 font-medium text-amber-700">
                          <Clock className="h-3.5 w-3.5 text-amber-600" />
                          {a.availabilityStatus}
                        </span>
                      )}
                    </td>
                    <td className="py-3 px-4 text-slate-600 font-mono">{a.contactPhone || "Not recorded"}</td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>

      {/* Truthful CAD / Telemetry Notice */}
      <div className="rounded-xl border border-slate-200 bg-slate-50 p-4 text-xs text-slate-600 flex items-start gap-2">
        <Info className="h-4 w-4 text-slate-500 shrink-0 mt-0.5" />
        <div>
          <p className="font-semibold text-slate-800">Dispatch Telemetry Disclosure:</p>
          <p className="mt-0.5 leading-relaxed text-slate-500">
            {analytics?.disclaimer || "Emergency statistics reflect recorded registry counts; real-time CAD and GPS telemetry are deferred. Break-glass clinical sessions are audited with non-repudiation timestamps."}
          </p>
        </div>
      </div>
    </div>
  );
}
