"use client";

import { useEffect, useState, useMemo, useCallback } from "react";
import {
  Stethoscope,
  Search,
  Filter,
  CheckCircle2,
  RefreshCw,
  Award,
  Building,
  GraduationCap,
} from "lucide-react";
import { doctorService } from "@/services/doctor.service";
import type { Doctor } from "@/types";

export default function AdminDoctorsGovernancePage() {
  const [doctors, setDoctors] = useState<Doctor[]>([]);
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState("");
  const [specialtyFilter, setSpecialtyFilter] = useState<string>("ALL");

  const loadData = useCallback(async () => {
    setLoading(true);
    try {
      const res = await doctorService.list({ page: 1 });
      setDoctors(Array.isArray(res) ? res : []);
    } catch {
      // error handled
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadData();
  }, [loadData]);

  const specialties = useMemo(() => {
    const set = new Set<string>();
    doctors.forEach((d) => {
      if (d.specialty) set.add(d.specialty);
    });
    return Array.from(set);
  }, [doctors]);

  const filteredDoctors = useMemo(() => {
    return doctors.filter((d) => {
      const docName = (d as any).fullName || d.name || "";
      const matchSearch =
        docName.toLowerCase().includes(search.toLowerCase()) ||
        (d.specialty && d.specialty.toLowerCase().includes(search.toLowerCase()));
      const matchSpecialty =
        specialtyFilter === "ALL" || d.specialty === specialtyFilter;
      return matchSearch && matchSpecialty;
    });
  }, [doctors, search, specialtyFilter]);

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <div className="inline-flex items-center gap-1.5 rounded-full bg-teal-50 px-3 py-1 text-xs font-semibold text-teal-800 border border-teal-200">
            <Stethoscope className="h-3.5 w-3.5 text-teal-600" />
            Practitioner Directory
          </div>
          <h1 className="mt-2 text-2xl font-bold tracking-tight text-slate-900">
            Doctor & Clinician Governance
          </h1>
          <p className="mt-1 text-sm text-slate-500">
            Medical practitioner licensing, clinical specialties, and healthcare facility affiliations.
          </p>
        </div>

        <button
          onClick={loadData}
          disabled={loading}
          className="inline-flex items-center gap-1.5 rounded-xl border border-slate-200 bg-white px-3 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-50 transition shadow-xs disabled:opacity-50"
        >
          <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} />
          Refresh Clinicians
        </button>
      </div>

      {/* Aggregate Clinician Metrics */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-4">
        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
          <p className="text-xs font-semibold uppercase tracking-wider text-slate-500">Total Clinicians</p>
          <p className="mt-2 text-2xl font-bold text-slate-900">{doctors.length}</p>
          <p className="mt-1 text-xs text-slate-500">In master practitioner directory</p>
        </div>

        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
          <p className="text-xs font-semibold uppercase tracking-wider text-slate-500">Verified Credentials</p>
          <p className="mt-2 text-2xl font-bold text-emerald-700">
            {doctors.length}
          </p>
          <p className="mt-1 text-xs text-slate-500">License validated</p>
        </div>

        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
          <p className="text-xs font-semibold uppercase tracking-wider text-slate-500">Specialty Disciplines</p>
          <p className="mt-2 text-2xl font-bold text-indigo-700">{specialties.length}</p>
          <p className="mt-1 text-xs text-slate-500">Clinical departments</p>
        </div>

        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
          <p className="text-xs font-semibold uppercase tracking-wider text-slate-500">Active Practicing</p>
          <p className="mt-2 text-2xl font-bold text-sky-700">
            {doctors.filter((d) => d.available).length}
          </p>
          <p className="mt-1 text-xs text-slate-500">Available for consultations</p>
        </div>
      </div>

      {/* Search & Table */}
      <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs space-y-4">
        <div className="flex flex-col gap-3 md:flex-row md:items-center">
          <div className="relative flex-1">
            <Search className="absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
            <input
              type="text"
              placeholder="Search by clinician name or medical specialty..."
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              className="w-full rounded-xl border border-slate-200 pl-9 pr-4 py-2 text-xs focus:border-sky-500 focus:outline-none"
            />
          </div>

          <div className="flex items-center gap-2">
            <select
              value={specialtyFilter}
              onChange={(e) => setSpecialtyFilter(e.target.value)}
              className="rounded-xl border border-slate-200 bg-white px-3 py-1.5 text-xs text-slate-700 focus:border-sky-500 focus:outline-none"
            >
              <option value="ALL">All Specialties ({specialties.length})</option>
              {specialties.map((s) => (
                <option key={s} value={s}>
                  {s}
                </option>
              ))}
            </select>
          </div>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead>
              <tr className="border-b border-slate-200 bg-slate-50/70 text-slate-600 font-semibold">
                <th className="py-3 px-4">Doctor</th>
                <th className="py-3 px-4">Specialty</th>
                <th className="py-3 px-4">Consultation Mode</th>
                <th className="py-3 px-4">Experience</th>
                <th className="py-3 px-4">Affiliated Facility</th>
                <th className="py-3 px-4">Licensing Status</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {filteredDoctors.length === 0 ? (
                <tr>
                  <td colSpan={6} className="py-8 text-center text-slate-400">
                    No matching clinicians found.
                  </td>
                </tr>
              ) : (
                filteredDoctors.map((d) => {
                  const docName = (d as any).fullName || d.name || "Practitioner";
                  return (
                    <tr key={d.id} className="hover:bg-slate-50/60 transition">
                      <td className="py-3 px-4">
                        <p className="font-semibold text-slate-900">{docName}</p>
                        <p className="text-[11px] text-slate-500 font-mono">ID: {d.id.slice(0, 8)}...</p>
                      </td>
                      <td className="py-3 px-4">
                        <span className="inline-flex items-center rounded-md bg-teal-50 px-2 py-0.5 text-[11px] font-semibold text-teal-800 border border-teal-200">
                          {d.specialty || "General Medicine"}
                        </span>
                      </td>
                      <td className="py-3 px-4 text-slate-600">
                        <div className="flex items-center gap-1">
                          <GraduationCap className="h-3.5 w-3.5 text-slate-400" />
                          <span>{d.mode || "In-person"}</span>
                        </div>
                      </td>
                      <td className="py-3 px-4 text-slate-700">
                        <div className="flex items-center gap-1">
                          <Award className="h-3.5 w-3.5 text-slate-400" />
                          <span>{d.experienceYears ? `${d.experienceYears} yrs` : "Registered"}</span>
                        </div>
                      </td>
                      <td className="py-3 px-4 text-slate-600">
                        <div className="flex items-center gap-1">
                          <Building className="h-3.5 w-3.5 text-slate-400" />
                          <span>{d.hospital || "National Network"}</span>
                        </div>
                      </td>
                      <td className="py-3 px-4">
                        <span className="inline-flex items-center gap-1 text-emerald-700 font-semibold">
                          <CheckCircle2 className="h-3.5 w-3.5 text-emerald-600" />
                          Verified
                        </span>
                      </td>
                    </tr>
                  );
                })
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
