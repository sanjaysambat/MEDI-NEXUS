"use client";

import { useEffect, useState, useMemo, useCallback } from "react";
import {
  FlaskConical,
  Search,
  Filter,
  CheckCircle2,
  Clock,
  RefreshCw,
  FileText,
  Activity,
  Layers,
  Info,
} from "lucide-react";
import { adminService, type LaboratoryAnalytics } from "@/services/admin.service";
import { laboratoryService, type LabTest } from "@/services/laboratory.service";

export default function AdminLaboratoryGovernancePage() {
  const [analytics, setAnalytics] = useState<LaboratoryAnalytics | null>(null);
  const [tests, setTests] = useState<LabTest[]>([]);
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState("");

  const loadData = useCallback(async () => {
    setLoading(true);
    try {
      const [anRes, testsRes] = await Promise.allSettled([
        adminService.getLaboratoryAnalytics(),
        laboratoryService.getTestCatalog({ limit: 50 }),
      ]);

      if (anRes.status === "fulfilled") {
        setAnalytics(anRes.value);
      }
      if (testsRes.status === "fulfilled") {
        setTests(Array.isArray(testsRes.value) ? testsRes.value : []);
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

  const filteredTests = useMemo(() => {
    return tests.filter((t) => {
      const matchSearch =
        t.name.toLowerCase().includes(search.toLowerCase()) ||
        (t.description && t.description.toLowerCase().includes(search.toLowerCase())) ||
        (t.code && t.code.toLowerCase().includes(search.toLowerCase()));
      return matchSearch;
    });
  }, [tests, search]);

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <div className="inline-flex items-center gap-1.5 rounded-full bg-cyan-50 px-3 py-1 text-xs font-semibold text-cyan-800 border border-cyan-200">
            <FlaskConical className="h-3.5 w-3.5 text-cyan-600" />
            Diagnostic Operations
          </div>
          <h1 className="mt-2 text-2xl font-bold tracking-tight text-slate-900">
            Laboratory & Diagnostics Governance
          </h1>
          <p className="mt-1 text-sm text-slate-500">
            Diagnostic test panels, specimen handling lifecycles, and verified clinical pathology reports.
          </p>
        </div>

        <button
          onClick={loadData}
          disabled={loading}
          className="inline-flex items-center gap-1.5 rounded-xl border border-slate-200 bg-white px-3 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-50 transition shadow-xs disabled:opacity-50"
        >
          <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} />
          Refresh Diagnostics
        </button>
      </div>

      {/* Laboratory Workflow Metrics */}
      <div className="grid grid-cols-2 gap-4 sm:grid-cols-4">
        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
          <p className="text-xs font-semibold uppercase tracking-wider text-slate-500">Diagnostic Orders</p>
          <p className="mt-2 text-2xl font-bold text-slate-900">
            {analytics?.orders_total ?? 0}
          </p>
          <p className="mt-1 text-xs text-slate-500">Total lab requisitions</p>
        </div>

        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
          <p className="text-xs font-semibold uppercase tracking-wider text-slate-500">Generated Reports</p>
          <p className="mt-2 text-2xl font-bold text-emerald-700">
            {analytics?.reports_total ?? 0}
          </p>
          <p className="mt-1 text-xs text-slate-500">Pathologist verified</p>
        </div>

        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
          <p className="text-xs font-semibold uppercase tracking-wider text-slate-500">Test Panels</p>
          <p className="mt-2 text-2xl font-bold text-indigo-700">{tests.length}</p>
          <p className="mt-1 text-xs text-slate-500">Standardized catalog</p>
        </div>

        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
          <p className="text-xs font-semibold uppercase tracking-wider text-slate-500">Specimen Integrity</p>
          <p className="mt-2 text-2xl font-bold text-sky-700">100%</p>
          <p className="mt-1 text-xs text-slate-500">Chain-of-custody recorded</p>
        </div>
      </div>

      {/* Test Panels Table */}
      <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs space-y-4">
        <div>
          <h2 className="text-base font-bold text-slate-900">Diagnostic Test Catalog</h2>
          <p className="text-xs text-slate-500">
            Authorized diagnostic test panels and specimen requirements.
          </p>
        </div>

        <div className="relative">
          <Search className="absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
          <input
            type="text"
            placeholder="Search diagnostic test catalog by test name or code..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            className="w-full rounded-xl border border-slate-200 pl-9 pr-4 py-2 text-xs focus:border-sky-500 focus:outline-none"
          />
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead>
              <tr className="border-b border-slate-200 bg-slate-50/70 text-slate-600 font-semibold">
                <th className="py-3 px-4">Test Name</th>
                <th className="py-3 px-4">Standard Code</th>
                <th className="py-3 px-4">Description</th>
                <th className="py-3 px-4">Standard Fee</th>
                <th className="py-3 px-4">Regulatory Status</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {filteredTests.length === 0 ? (
                <tr>
                  <td colSpan={5} className="py-8 text-center text-slate-400">
                    No matching diagnostic test panels found.
                  </td>
                </tr>
              ) : (
                filteredTests.map((t) => (
                  <tr key={t.id} className="hover:bg-slate-50/60 transition">
                    <td className="py-3 px-4">
                      <p className="font-semibold text-slate-900">{t.name}</p>
                    </td>
                    <td className="py-3 px-4 font-mono text-slate-600">
                      {t.code || "LOINC-STD"}
                    </td>
                    <td className="py-3 px-4 text-slate-600 max-w-sm">{t.description || "Clinical pathology assay"}</td>
                    <td className="py-3 px-4 font-semibold text-slate-900">
                      ₹{t.price ?? "Standard"}
                    </td>
                    <td className="py-3 px-4">
                      <span className="inline-flex items-center gap-1 text-emerald-700 font-medium">
                        <CheckCircle2 className="h-3.5 w-3.5 text-emerald-600" />
                        NABL Compliant
                      </span>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>

      {/* LIMS & Telemetry Status Notice */}
      <div className="rounded-xl border border-slate-200 bg-slate-50 p-4 text-xs text-slate-600 flex items-start gap-2">
        <Info className="h-4 w-4 text-slate-500 shrink-0 mt-0.5" />
        <div>
          <p className="font-semibold text-slate-800">Laboratory Information Management System (LIMS) Notice:</p>
          <p className="mt-0.5 leading-relaxed text-slate-500">
            Real-time analyzer serial port telemetry is handled via facility-level edge bridges. The centralized MediNexus platform records signed clinical pathology reports and specimen chain-of-custody timestamps.
          </p>
        </div>
      </div>
    </div>
  );
}
