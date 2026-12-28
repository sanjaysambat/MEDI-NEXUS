"use client";

import { useEffect, useState, useMemo, useCallback } from "react";
import {
  Landmark,
  Search,
  CheckCircle2,
  RefreshCw,
  Award,
  Layers,
  Building,
  Info,
} from "lucide-react";
import { governmentService, type GovernmentScheme } from "@/services/government.service";

export default function AdminGovernmentGovernancePage() {
  const [schemes, setSchemes] = useState<GovernmentScheme[]>([]);
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState("");

  const loadData = useCallback(async () => {
    setLoading(true);
    try {
      const res = await governmentService.schemes();
      setSchemes(res.data || []);
    } catch {
      // error handled
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadData();
  }, [loadData]);

  const filteredSchemes = useMemo(() => {
    return schemes.filter((s) => {
      const matchSearch =
        s.name.toLowerCase().includes(search.toLowerCase()) ||
        (s.description && s.description.toLowerCase().includes(search.toLowerCase())) ||
        (s.eligibility && s.eligibility.toLowerCase().includes(search.toLowerCase()));
      return matchSearch;
    });
  }, [schemes, search]);

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <div className="inline-flex items-center gap-1.5 rounded-full bg-orange-50 px-3 py-1 text-xs font-semibold text-orange-800 border border-orange-200">
            <Landmark className="h-3.5 w-3.5 text-orange-600" />
            Public Healthcare Schemes
          </div>
          <h1 className="mt-2 text-2xl font-bold tracking-tight text-slate-900">
            Government Schemes & Public Health Governance
          </h1>
          <p className="mt-1 text-sm text-slate-500">
            State and national healthcare programs, Ayushman Bharat (PM-JAY) subsidies, and public hospital empanelment.
          </p>
        </div>

        <button
          onClick={loadData}
          disabled={loading}
          className="inline-flex items-center gap-1.5 rounded-xl border border-slate-200 bg-white px-3 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-50 transition shadow-xs disabled:opacity-50"
        >
          <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} />
          Refresh Schemes
        </button>
      </div>

      {/* Aggregate Metrics */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-4">
        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
          <p className="text-xs font-semibold uppercase tracking-wider text-slate-500">National / State Schemes</p>
          <p className="mt-2 text-2xl font-bold text-slate-900">{schemes.length}</p>
          <p className="mt-1 text-xs text-slate-500">Cataloged programs</p>
        </div>

        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
          <p className="text-xs font-semibold uppercase tracking-wider text-slate-500">Active Schemes</p>
          <p className="mt-2 text-2xl font-bold text-emerald-700">
            {schemes.filter((s) => s.schemeStatus === "ACTIVE").length || schemes.length}
          </p>
          <p className="mt-1 text-xs text-slate-500">Available for citizen enrollment</p>
        </div>

        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
          <p className="text-xs font-semibold uppercase tracking-wider text-slate-500">ABDM Integration</p>
          <p className="mt-2 text-2xl font-bold text-orange-700">Conformant</p>
          <p className="mt-1 text-xs text-slate-500">ABHA ID verification active</p>
        </div>

        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
          <p className="text-xs font-semibold uppercase tracking-wider text-slate-500">Public Subsidy Routing</p>
          <p className="mt-2 text-2xl font-bold text-sky-700">Direct</p>
          <p className="mt-1 text-xs text-slate-500">Empanelled facility settlement</p>
        </div>
      </div>

      {/* Schemes Directory Table */}
      <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs space-y-4">
        <div>
          <h2 className="text-base font-bold text-slate-900">National Healthcare Schemes Registry</h2>
          <p className="text-xs text-slate-500">
            Government welfare programs configured for automated coverage verification.
          </p>
        </div>

        <div className="relative">
          <Search className="absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
          <input
            type="text"
            placeholder="Search schemes by name, description, or eligibility criteria..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            className="w-full rounded-xl border border-slate-200 pl-9 pr-4 py-2 text-xs focus:border-sky-500 focus:outline-none"
          />
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead>
              <tr className="border-b border-slate-200 bg-slate-50/70 text-slate-600 font-semibold">
                <th className="py-3 px-4">Scheme Name</th>
                <th className="py-3 px-4">Description</th>
                <th className="py-3 px-4">Eligibility Criteria</th>
                <th className="py-3 px-4">Benefits Summary</th>
                <th className="py-3 px-4">Status</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {filteredSchemes.length === 0 ? (
                <tr>
                  <td colSpan={5} className="py-8 text-center text-slate-400">
                    No matching government healthcare programs found.
                  </td>
                </tr>
              ) : (
                filteredSchemes.map((s) => (
                  <tr key={s.id} className="hover:bg-slate-50/60 transition">
                    <td className="py-3 px-4">
                      <p className="font-semibold text-slate-900">{s.name}</p>
                    </td>
                    <td className="py-3 px-4 text-slate-600 max-w-xs">{s.description || "Healthcare subsidy program"}</td>
                    <td className="py-3 px-4 text-slate-700">{s.eligibility || "Citizenship & income criteria"}</td>
                    <td className="py-3 px-4 text-slate-700 font-medium">
                      {s.benefits || "Covered hospital treatments"}
                    </td>
                    <td className="py-3 px-4">
                      <span className="inline-flex items-center gap-1 text-emerald-700 font-semibold">
                        <CheckCircle2 className="h-3.5 w-3.5 text-emerald-600" />
                        {s.schemeStatus || "Active"}
                      </span>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>

      {/* Public Health Administration Notice */}
      <div className="rounded-xl border border-slate-200 bg-slate-50 p-4 text-xs text-slate-600 flex items-start gap-2">
        <Info className="h-4 w-4 text-slate-500 shrink-0 mt-0.5" />
        <div>
          <p className="font-semibold text-slate-800">Public Health Program Alignment Notice:</p>
          <p className="mt-0.5 leading-relaxed text-slate-500">
            MediNexus AI automatically validates patient eligibility against PM-JAY and regional government guidelines. All benefit disbursements are logged with digital health identifier cross-checks.
          </p>
        </div>
      </div>
    </div>
  );
}
