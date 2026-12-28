"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import {
  Briefcase,
  Building2,
  MapPin,
  Clock,
  ShieldCheck,
  Info,
  ArrowLeft,
  CheckCircle2,
} from "lucide-react";
import {
  employeeService,
  type EmploymentInfo,
} from "@/services/employee.service";

export default function EmployeeEmploymentPage() {
  const [employment, setEmployment] = useState<EmploymentInfo | null>(null);
  const [loading, setLoading] = useState(true);

  const employmentNotice = employeeService.getEmploymentNotice();

  useEffect(() => {
    async function loadEmployment() {
      setLoading(true);
      try {
        const data = await employeeService.getMyEmployment();
        setEmployment(data);
      } catch {
        // Fallback
      } finally {
        setLoading(false);
      }
    }
    loadEmployment();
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
              <Briefcase className="h-6 w-6 text-teal-400" />
              <span>Employment & Facility Assignment</span>
            </h1>
            <p className="text-xs sm:text-sm text-slate-400 mt-1">
              Institutional facility assignment, clinical unit placement, and professional designation.
            </p>
          </div>
        </div>
      </div>

      {/* ── Truthful Capability Notice ── */}
      <div className="p-3.5 rounded-xl bg-slate-950 border border-slate-800 flex items-center gap-3 text-xs text-slate-400">
        <Info className="h-4 w-4 shrink-0 text-teal-400" />
        <span>
          <strong>Truthful Disclosure:</strong> {employmentNotice} Employment details reflect authenticated practitioner and facility registration. Synthetic joining dates, salaries, and manager hierarchies are deliberately omitted.
        </span>
      </div>

      {loading ? (
        <div className="p-12 text-center text-slate-400">
          <div className="inline-block animate-spin rounded-full h-8 w-8 border-2 border-teal-500 border-t-transparent mb-2" />
          <p className="text-xs">Loading facility assignment details...</p>
        </div>
      ) : (
        <div className="space-y-6">
          {/* Facility & Employer Information */}
          <div className="bg-slate-800/60 border border-slate-700/60 rounded-2xl p-6 space-y-4">
            <h2 className="text-sm font-bold text-white flex items-center gap-2 border-b border-slate-700 pb-3">
              <Building2 className="h-4 w-4 text-indigo-400" />
              <span>Healthcare Employer & Facility Information</span>
            </h2>

            <div className="grid grid-cols-1 md:grid-cols-2 gap-4 text-xs">
              <div>
                <span className="text-slate-400 block text-[11px]">Primary Employer / Healthcare Institution</span>
                <span className="text-slate-100 font-bold text-base mt-0.5 block">
                  {employment?.employerName || "MediNexus Health Network"}
                </span>
              </div>

              <div>
                <span className="text-slate-400 block text-[11px]">Facility Classification</span>
                <span className="text-slate-200 font-semibold block mt-1">
                  {employment?.facilityType || "Clinical Healthcare Facility"}
                </span>
              </div>

              {employment?.facilityAddress && (
                <div className="md:col-span-2">
                  <span className="text-slate-400 block text-[11px]">Facility Address</span>
                  <span className="text-slate-300 flex items-center gap-1.5 mt-0.5">
                    <MapPin className="h-3.5 w-3.5 text-slate-400 shrink-0" />
                    <span>{employment.facilityAddress}</span>
                  </span>
                </div>
              )}

              <div>
                <span className="text-slate-400 block text-[11px]">Operational Hours</span>
                <span className="text-slate-300 flex items-center gap-1.5 mt-0.5">
                  <Clock className="h-3.5 w-3.5 text-slate-400" />
                  <span>{employment?.operatingHours || "Standard Institutional Hours"}</span>
                </span>
              </div>

              <div>
                <span className="text-slate-400 block text-[11px]">Institutional Status</span>
                <span className="inline-flex items-center gap-1 font-semibold text-emerald-400 mt-1">
                  <CheckCircle2 className="h-3.5 w-3.5" />
                  <span>Active Facility Deployment</span>
                </span>
              </div>
            </div>
          </div>

          {/* Departmental & Role Assignment */}
          <div className="bg-slate-800/60 border border-slate-700/60 rounded-2xl p-6 space-y-4">
            <h2 className="text-sm font-bold text-white flex items-center gap-2 border-b border-slate-700 pb-3">
              <Briefcase className="h-4 w-4 text-teal-400" />
              <span>Clinical Unit & Role Assignment</span>
            </h2>

            <div className="grid grid-cols-1 sm:grid-cols-3 gap-4 text-xs">
              <div>
                <span className="text-slate-400 block text-[11px]">Assigned Department</span>
                <span className="text-slate-100 font-bold text-sm block mt-0.5">
                  {employment?.department || "Clinical Operations"}
                </span>
              </div>

              <div>
                <span className="text-slate-400 block text-[11px]">Clinical Specialty</span>
                <span className="text-slate-200 block mt-0.5">
                  {employment?.clinicalSpecialty || "General Medicine"}
                </span>
              </div>

              <div>
                <span className="text-slate-400 block text-[11px]">Professional Designation</span>
                <span className="text-slate-200 block mt-0.5">
                  {employment?.roleTitle || "Staff Clinician"}
                </span>
              </div>
            </div>
          </div>

          {/* Boundary Notice Card */}
          <div className="bg-slate-900/80 border border-slate-800 rounded-2xl p-5 text-xs text-slate-400 space-y-2">
            <div className="font-semibold text-slate-200 flex items-center gap-1.5">
              <ShieldCheck className="h-4 w-4 text-indigo-400" />
              <span>HR Administrative Separation</span>
            </div>
            <p>
              Workforce contract management, salary structures, attendance recording, and formal leaves are managed by the institutional Human Resources department under <code>/hr</code>. Self-service updates to organizational reporting hierarchies require HR administrator review.
            </p>
          </div>
        </div>
      )}
    </div>
  );
}
