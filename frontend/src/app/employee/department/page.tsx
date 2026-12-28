"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import {
  Building2,
  Stethoscope,
  Phone,
  Mail,
  ShieldCheck,
  CheckCircle2,
  ArrowLeft,
  Info,
  Lock,
} from "lucide-react";
import {
  employeeService,
  type DepartmentInfo,
} from "@/services/employee.service";

export default function EmployeeDepartmentPage() {
  const [department, setDepartment] = useState<DepartmentInfo | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    async function loadDepartment() {
      setLoading(true);
      try {
        const d = await employeeService.getMyDepartment();
        setDepartment(d);
      } catch {
        // Fallback
      } finally {
        setLoading(false);
      }
    }
    loadDepartment();
  }, []);

  return (
    <div className="space-y-6">
      {/* ── Breadcrumb & Header ── */}
      <div className="space-y-2 border-b border-slate-800 pb-4">
        <Link
          href="/employee/dashboard"
          className="text-xs text-indigo-400 hover:text-indigo-300 flex items-center gap-1 font-medium"
        >
          <ArrowLeft className="h-3 w-3" />
          <span>Back to Workforce Dashboard</span>
        </Link>
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2">
          <div>
            <h1 className="text-xl sm:text-2xl font-black text-white tracking-tight flex items-center gap-2">
              <Building2 className="h-6 w-6 text-purple-400" />
              <span>My Department & Clinical Services</span>
            </h1>
            <p className="text-xs sm:text-sm text-slate-400 mt-1">
              Assigned hospital department, clinical specialties, and unit service directory.
            </p>
          </div>
        </div>
      </div>

      {/* ── Employee Privacy Boundary Notice ── */}
      <div className="p-3.5 rounded-xl bg-slate-950 border border-slate-800 flex items-center gap-3 text-xs text-slate-400">
        <Lock className="h-4 w-4 shrink-0 text-purple-400" />
        <span>
          <strong>Privacy Boundary:</strong> To prevent horizontal privilege escalation and protect colleague confidentiality, this self-service view displays only unit-level capabilities and services. Other employees&apos; private contact numbers, salaries, and personnel files are strictly secluded.
        </span>
      </div>

      {loading ? (
        <div className="p-12 text-center text-slate-400">
          <div className="inline-block animate-spin rounded-full h-8 w-8 border-2 border-purple-500 border-t-transparent mb-2" />
          <p className="text-xs">Loading department context...</p>
        </div>
      ) : (
        <div className="space-y-6">
          {/* Department Overview Card */}
          <div className="bg-slate-800/60 border border-slate-700/60 rounded-2xl p-6 space-y-4">
            <h2 className="text-sm font-bold text-white flex items-center gap-2 border-b border-slate-700 pb-3">
              <Stethoscope className="h-4 w-4 text-purple-400" />
              <span>Departmental Placement</span>
            </h2>

            <div className="grid grid-cols-1 sm:grid-cols-3 gap-4 text-xs">
              <div>
                <span className="text-slate-400 block text-[11px]">Department Name</span>
                <span className="text-slate-100 font-bold text-base mt-0.5 block">
                  {department?.departmentName || "Clinical Operations"}
                </span>
              </div>

              <div>
                <span className="text-slate-400 block text-[11px]">Facility Location</span>
                <span className="text-slate-100 font-semibold block mt-1">
                  {department?.hospitalName || "MediNexus Health Network"}
                </span>
              </div>

              <div>
                <span className="text-slate-400 block text-[11px]">Primary Clinical Specialty</span>
                <span className="text-slate-200 block mt-1">
                  {department?.clinicalSpecialty || "General Medicine"}
                </span>
              </div>
            </div>
          </div>

          {/* Active Clinical Services */}
          <div className="bg-slate-800/60 border border-slate-700/60 rounded-2xl p-6 space-y-4">
            <h2 className="text-sm font-bold text-white flex items-center gap-2 border-b border-slate-700 pb-3">
              <CheckCircle2 className="h-4 w-4 text-emerald-400" />
              <span>Active Departmental Services & Capabilities</span>
            </h2>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-xs">
              {(department?.activeServices || []).map((svc, idx) => (
                <div
                  key={idx}
                  className="p-3.5 bg-slate-900/60 border border-slate-800 rounded-xl flex items-center justify-between"
                >
                  <span className="font-medium text-slate-200">{svc}</span>
                  <span className="text-[10px] font-bold px-2 py-0.5 rounded bg-emerald-950 text-emerald-300 border border-emerald-800">
                    OPERATIONAL
                  </span>
                </div>
              ))}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
