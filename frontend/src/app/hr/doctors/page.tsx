"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import {
  UserCheck,
  Search,
  Building2,
  Award,
  ArrowRight,
  Inbox,
  ShieldCheck,
} from "lucide-react";
import {
  hrService,
  type StaffMember,
} from "@/services/hr.service";

export default function HrDoctorsPage() {
  const [doctors, setDoctors] = useState<StaffMember[]>([]);
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState("");
  const [specialtyFilter, setSpecialtyFilter] = useState("");

  const loadDoctors = async () => {
    setLoading(true);
    try {
      const data = await hrService.listStaff({
        search: search || undefined,
        specialty: specialtyFilter || undefined,
      });
      setDoctors(data);
    } catch {
      setDoctors([]);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadDoctors();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [specialtyFilter]);

  const handleSearch = (e: React.FormEvent) => {
    e.preventDefault();
    loadDoctors();
  };

  return (
    <div className="space-y-6">
      {/* ── Page Header ── */}
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4 border-b border-slate-800 pb-4">
        <div>
          <div className="flex items-center gap-2">
            <UserCheck className="h-6 w-6 text-emerald-400" />
            <h1 className="text-xl sm:text-2xl font-black text-white tracking-tight">
              Medical Practitioners & Specialists Directory
            </h1>
          </div>
          <p className="text-sm text-slate-400 mt-1">
            Reused API v2 practitioner registry with medical council registration numbers, clinical qualifications, and verified hospital affiliations.
          </p>
        </div>
      </div>

      {/* ── Search & Filter ── */}
      <div className="bg-slate-800/80 rounded-2xl p-4 sm:p-5 border border-slate-700/60 shadow-lg space-y-3">
        <form onSubmit={handleSearch} className="grid grid-cols-1 sm:grid-cols-2 gap-3">
          <div className="relative">
            <Search className="absolute left-3.5 top-1/2 -translate-y-1/2 h-4 w-4 text-slate-400" />
            <input
              type="text"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search doctor by name..."
              className="w-full bg-slate-900 border border-slate-700 rounded-xl pl-10 pr-3 py-2.5 text-xs text-white placeholder-slate-500 focus:ring-2 focus:ring-emerald-500 min-h-[44px]"
            />
          </div>

          <div>
            <select
              value={specialtyFilter}
              onChange={(e) => setSpecialtyFilter(e.target.value)}
              className="w-full bg-slate-900 border border-slate-700 rounded-xl px-3 py-2.5 text-xs text-white focus:ring-2 focus:ring-emerald-500 min-h-[44px]"
            >
              <option value="">All Clinical Specialties</option>
              <option value="General Medicine">General Medicine</option>
              <option value="Cardiology">Cardiology</option>
              <option value="Emergency Medicine">Emergency Medicine</option>
              <option value="Pediatrics">Pediatrics</option>
              <option value="Orthopedics">Orthopedics</option>
              <option value="Neurology">Neurology</option>
            </select>
          </div>
        </form>
      </div>

      {/* ── Doctors Grid ── */}
      {loading ? (
        <div className="p-12 text-center text-slate-400">
          <div className="animate-spin h-8 w-8 border-2 border-emerald-500 border-t-transparent rounded-full mx-auto mb-3" />
          <p className="text-xs">Querying doctor registry...</p>
        </div>
      ) : doctors.length === 0 ? (
        /* Empty State */
        <div className="bg-slate-800/40 rounded-2xl p-12 border border-dashed border-slate-800 text-center">
          <Inbox className="h-12 w-12 text-slate-600 mx-auto mb-3" />
          <h3 className="text-base font-bold text-slate-300">No doctor records available</h3>
          <p className="text-xs text-slate-500 max-w-md mx-auto mt-1">
            No registered medical practitioners match your filter parameters.
          </p>
        </div>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
          {doctors.map((doc) => (
            <div
              key={doc.id}
              className="bg-slate-800/70 border border-slate-700/60 rounded-2xl p-5 hover:border-slate-600 transition-all flex flex-col justify-between space-y-4"
            >
              <div>
                <div className="flex items-start justify-between gap-2 mb-2">
                  <div>
                    <h3 className="font-bold text-white text-sm">{doc.fullName}</h3>
                    <span className="text-xs text-emerald-400 font-medium">{doc.specialty}</span>
                  </div>
                  <span className="text-[10px] font-bold bg-emerald-950 text-emerald-400 border border-emerald-800 px-2 py-0.5 rounded">
                    {doc.verificationStatus}
                  </span>
                </div>

                <div className="space-y-1 mt-3 text-xs text-slate-400">
                  <p>
                    Hospital: <strong className="text-slate-200">{doc.hospitalName}</strong>
                  </p>
                  <p>
                    Degree: <strong className="text-indigo-300 font-mono">{doc.qualification}</strong>
                  </p>
                  {doc.registrationNumber && (
                    <p className="font-mono text-[11px] text-slate-500">
                      Reg: {doc.registrationNumber}
                    </p>
                  )}
                </div>
              </div>

              <div className="pt-3 border-t border-slate-700/40 flex items-center justify-between">
                <span className="text-[11px] text-slate-400">
                  {doc.experienceYears} Years Experience
                </span>
                <Link
                  href={`/hr/staff/${doc.id}`}
                  className="inline-flex items-center gap-1.5 bg-slate-800 hover:bg-slate-700 text-slate-200 text-xs font-semibold px-3 py-1.5 rounded-xl transition-colors border border-slate-700 min-h-[38px]"
                >
                  <span>Profile</span>
                  <ArrowRight className="h-3 w-3" />
                </Link>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
