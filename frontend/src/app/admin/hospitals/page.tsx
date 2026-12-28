"use client";

import { useEffect, useState, useMemo, useCallback } from "react";
import {
  Building2,
  Search,
  Filter,
  CheckCircle2,
  RefreshCw,
  Layers,
  MapPin,
  Siren,
  ShieldCheck,
} from "lucide-react";
import { hospitalService } from "@/services/hospital.service";
import type { Hospital } from "@/types";

export default function AdminHospitalsGovernancePage() {
  const [hospitals, setHospitals] = useState<Hospital[]>([]);
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState("");
  const [typeFilter, setTypeFilter] = useState<string>("ALL");
  const [emergencyFilter, setEmergencyFilter] = useState<string>("ALL");

  const loadData = useCallback(async () => {
    setLoading(true);
    try {
      const res = await hospitalService.list({ limit: 50 });
      setHospitals(Array.isArray(res) ? res : []);
    } catch {
      // error handled
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadData();
  }, [loadData]);

  const filteredHospitals = useMemo(() => {
    return hospitals.filter((h) => {
      const matchSearch = h.name.toLowerCase().includes(search.toLowerCase());
      const matchType = typeFilter === "ALL" || h.type === typeFilter;
      const matchEmergency =
        emergencyFilter === "ALL" ||
        (emergencyFilter === "EMERGENCY_ONLY" && h.emergency);
      return matchSearch && matchType && matchEmergency;
    });
  }, [hospitals, search, typeFilter, emergencyFilter]);

  const stats = useMemo(() => {
    const total = hospitals.length;
    const govt = hospitals.filter((h) => h.type === "GOVERNMENT").length;
    const pvt = hospitals.filter((h) => h.type === "PRIVATE").length;
    const emergency247 = hospitals.filter((h) => h.emergency).length;
    return { total, govt, pvt, emergency247 };
  }, [hospitals]);

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <div className="inline-flex items-center gap-1.5 rounded-full bg-emerald-50 px-3 py-1 text-xs font-semibold text-emerald-800 border border-emerald-200">
            <Building2 className="h-3.5 w-3.5 text-emerald-600" />
            Healthcare Facilities Directory
          </div>
          <h1 className="mt-2 text-2xl font-bold tracking-tight text-slate-900">
            Hospital & Facility Governance
          </h1>
          <p className="mt-1 text-sm text-slate-500">
            National and regional hospital systems, department capacities, and emergency facility registries.
          </p>
        </div>

        <button
          onClick={loadData}
          disabled={loading}
          className="inline-flex items-center gap-1.5 rounded-xl border border-slate-200 bg-white px-3 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-50 transition shadow-xs disabled:opacity-50"
        >
          <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} />
          Refresh Facilities
        </button>
      </div>

      {/* Aggregate Facility Metrics */}
      <div className="grid grid-cols-2 gap-4 sm:grid-cols-4">
        <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-xs">
          <p className="text-[11px] font-semibold uppercase tracking-wider text-slate-500">Total Facilities</p>
          <p className="mt-1.5 text-xl font-bold text-slate-900">{stats.total}</p>
          <p className="text-[11px] text-slate-500">Registered</p>
        </div>

        <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-xs">
          <p className="text-[11px] font-semibold uppercase tracking-wider text-slate-500">Government Units</p>
          <p className="mt-1.5 text-xl font-bold text-slate-900">{stats.govt}</p>
          <p className="text-[11px] text-slate-500">Public healthcare</p>
        </div>

        <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-xs">
          <p className="text-[11px] font-semibold uppercase tracking-wider text-slate-500">Private Centers</p>
          <p className="mt-1.5 text-xl font-bold text-slate-900">{stats.pvt}</p>
          <p className="text-[11px] text-slate-500">Empanelled</p>
        </div>

        <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-xs">
          <p className="text-[11px] font-semibold uppercase tracking-wider text-slate-500">Emergency 24/7 Units</p>
          <p className="mt-1.5 text-xl font-bold text-rose-700">{stats.emergency247}</p>
          <p className="text-[11px] text-slate-500">Critical trauma capable</p>
        </div>
      </div>

      {/* Filter and Table */}
      <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs space-y-4">
        <div className="flex flex-col gap-3 md:flex-row md:items-center">
          <div className="relative flex-1">
            <Search className="absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
            <input
              type="text"
              placeholder="Search by facility name..."
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              className="w-full rounded-xl border border-slate-200 pl-9 pr-4 py-2 text-xs focus:border-sky-500 focus:outline-none"
            />
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <select
              value={typeFilter}
              onChange={(e) => setTypeFilter(e.target.value)}
              className="rounded-xl border border-slate-200 bg-white px-3 py-1.5 text-xs text-slate-700 focus:border-sky-500 focus:outline-none"
            >
              <option value="ALL">All Types</option>
              <option value="GOVERNMENT">Government Facilities</option>
              <option value="PRIVATE">Private Facilities</option>
            </select>

            <select
              value={emergencyFilter}
              onChange={(e) => setEmergencyFilter(e.target.value)}
              className="rounded-xl border border-slate-200 bg-white px-3 py-1.5 text-xs text-slate-700 focus:border-sky-500 focus:outline-none"
            >
              <option value="ALL">All Emergency Capabilities</option>
              <option value="EMERGENCY_ONLY">Emergency 24/7 Units Only</option>
            </select>
          </div>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead>
              <tr className="border-b border-slate-200 bg-slate-50/70 text-slate-600 font-semibold">
                <th className="py-3 px-4">Hospital Facility</th>
                <th className="py-3 px-4">Facility Type</th>
                <th className="py-3 px-4">Emergency Unit</th>
                <th className="py-3 px-4">Clinical Departments</th>
                <th className="py-3 px-4">Insurance Partners</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {filteredHospitals.length === 0 ? (
                <tr>
                  <td colSpan={5} className="py-8 text-center text-slate-400">
                    No matching hospital facilities found.
                  </td>
                </tr>
              ) : (
                filteredHospitals.map((h) => (
                  <tr key={h.id} className="hover:bg-slate-50/60 transition">
                    <td className="py-3 px-4">
                      <p className="font-semibold text-slate-900">{h.name}</p>
                      <p className="text-[11px] text-slate-500 font-mono">ID: {h.id.slice(0, 8)}...</p>
                    </td>
                    <td className="py-3 px-4">
                      <span className={`inline-flex items-center rounded-md px-2 py-0.5 text-[11px] font-semibold ${
                        h.type === "GOVERNMENT" ? "bg-orange-50 text-orange-800 border border-orange-200" : "bg-blue-50 text-blue-800 border border-blue-200"
                      }`}>
                        {h.type}
                      </span>
                    </td>
                    <td className="py-3 px-4">
                      {h.emergency ? (
                        <span className="inline-flex items-center gap-1 font-semibold text-rose-700">
                          <Siren className="h-3.5 w-3.5 text-rose-600" />
                          24/7 Active
                        </span>
                      ) : (
                        <span className="text-slate-400">Standard</span>
                      )}
                    </td>
                    <td className="py-3 px-4 text-slate-700">
                      <div className="flex flex-wrap gap-1">
                        {h.departments?.slice(0, 3).map((dept) => (
                          <span key={dept} className="rounded bg-slate-100 px-1.5 py-0.5 text-[10px]">
                            {dept}
                          </span>
                        )) || "General"}
                      </div>
                    </td>
                    <td className="py-3 px-4 text-slate-600">
                      <div className="flex items-center gap-1">
                        <ShieldCheck className="h-3.5 w-3.5 text-slate-400" />
                        <span>{h.insurance?.length || 0} Empanelled Payers</span>
                      </div>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
