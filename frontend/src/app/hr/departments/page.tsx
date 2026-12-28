"use client";

import { useEffect, useState } from "react";
import {
  Building2,
  Users,
  Search,
  CheckCircle2,
  Inbox,
  ArrowRight,
  ShieldCheck,
} from "lucide-react";
import {
  hrService,
} from "@/services/hr.service";
import type { HospitalDepartment } from "@/types";

export default function HrDepartmentsPage() {
  const [departments, setDepartments] = useState<HospitalDepartment[]>([]);
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState("");

  useEffect(() => {
    async function loadDepts() {
      setLoading(true);
      try {
        const data = await hrService.getDepartments();
        setDepartments(data);
      } catch {
        setDepartments([]);
      } finally {
        setLoading(false);
      }
    }
    loadDepts();
  }, []);

  const filtered = departments.filter((d) =>
    search ? d.name.toLowerCase().includes(search.toLowerCase()) : true
  );

  return (
    <div className="space-y-6">
      {/* ── Page Header ── */}
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4 border-b border-slate-800 pb-4">
        <div>
          <div className="flex items-center gap-2">
            <Building2 className="h-6 w-6 text-indigo-400" />
            <h1 className="text-xl sm:text-2xl font-black text-white tracking-tight">
              Hospital Clinical Departments & Staffing Distribution
            </h1>
          </div>
          <p className="text-sm text-slate-400 mt-1">
            Clinical specialty units, department heads, and workforce allocations across accredited health centers.
          </p>
        </div>
      </div>

      {/* ── Search Bar ── */}
      <div className="bg-slate-800/80 rounded-2xl p-4 sm:p-5 border border-slate-700/60 shadow-lg">
        <div className="relative max-w-md">
          <Search className="absolute left-3.5 top-1/2 -translate-y-1/2 h-4 w-4 text-slate-400" />
          <input
            type="text"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search clinical departments..."
            className="w-full bg-slate-900 border border-slate-700 rounded-xl pl-10 pr-3 py-2.5 text-xs text-white placeholder-slate-500 focus:ring-2 focus:ring-indigo-500 min-h-[44px]"
          />
        </div>
      </div>

      {/* ── Departments List ── */}
      {loading ? (
        <div className="p-12 text-center text-slate-400">
          <div className="animate-spin h-8 w-8 border-2 border-indigo-500 border-t-transparent rounded-full mx-auto mb-3" />
          <p className="text-xs">Querying hospital department registries...</p>
        </div>
      ) : filtered.length === 0 ? (
        /* Empty State */
        <div className="bg-slate-800/40 rounded-2xl p-12 border border-dashed border-slate-800 text-center">
          <Inbox className="h-12 w-12 text-slate-600 mx-auto mb-3" />
          <h3 className="text-base font-bold text-slate-300">No department records available</h3>
          <p className="text-xs text-slate-500 max-w-md mx-auto mt-1">
            No clinical departments found matching your search.
          </p>
        </div>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
          {filtered.map((dept) => (
            <div
              key={dept.id}
              className="bg-slate-800/70 border border-slate-700/60 rounded-2xl p-5 hover:border-slate-600 transition-all flex flex-col justify-between space-y-3"
            >
              <div>
                <div className="flex items-center justify-between mb-2">
                  <h3 className="font-bold text-white text-sm">{dept.name}</h3>
                  <span
                    className={`text-[10px] font-bold px-2 py-0.5 rounded border ${
                      dept.isActive
                        ? "bg-emerald-950/60 text-emerald-400 border-emerald-800/60"
                        : "bg-slate-900 text-slate-400 border-slate-800"
                    }`}
                  >
                    {dept.isActive ? "OPERATIONAL" : "INACTIVE"}
                  </span>
                </div>
                {dept.description && (
                  <p className="text-xs text-slate-400 line-clamp-2">{dept.description}</p>
                )}
              </div>

              <div className="pt-3 border-t border-slate-700/40 flex items-center justify-between text-xs text-slate-400">
                <span>Clinical Specialty</span>
                <span className="font-mono text-[11px] text-indigo-300">
                  ID: {dept.id.slice(0, 8)}
                </span>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
