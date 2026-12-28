"use client";

import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { hospitalService } from "@/services/hospital.service";
import {
  Users,
  Search,
  Stethoscope,
  ShieldCheck,
  Award,
  Video,
  Clock,
  CheckCircle2,
  DollarSign,
  Filter,
} from "lucide-react";
import { Skeleton } from "@/components/ui/skeleton";

export default function HospitalDoctorsPage() {
  const [searchTerm, setSearchTerm] = useState("");
  const [specialtyFilter, setSpecialtyFilter] = useState<string>("all");

  const { data: doctors = [], isLoading } = useQuery({
    queryKey: ["my-hospital-doctors"],
    queryFn: () => hospitalService.getMyDoctors(),
  });

  // Unique specialties
  const specialties = Array.from(
    new Set(doctors.map((d) => d.specialty).filter(Boolean))
  ) as string[];

  // Filtered doctors
  const filteredDoctors = doctors.filter((doc) => {
    const matchesSearch =
      doc.name.toLowerCase().includes(searchTerm.toLowerCase()) ||
      doc.specialty.toLowerCase().includes(searchTerm.toLowerCase()) ||
      (doc.qualification && doc.qualification.toLowerCase().includes(searchTerm.toLowerCase()));
    const matchesSpecialty =
      specialtyFilter === "all" || doc.specialty === specialtyFilter;
    return matchesSearch && matchesSpecialty;
  });

  return (
    <div className="mx-auto max-w-7xl space-y-8">
      {/* Header */}
      <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between rounded-2xl border border-slate-200 bg-white p-6 shadow-xs">
        <div>
          <div className="inline-flex items-center gap-1.5 rounded-full bg-teal-50 px-3 py-1 text-xs font-semibold text-teal-800 border border-teal-200/80 mb-2">
            <Stethoscope className="h-3.5 w-3.5 text-teal-700" />
            Medical Staff Roster
          </div>
          <h1 className="text-2xl font-black text-slate-900 tracking-tight">Clinician & Staff Directory</h1>
          <p className="text-xs text-slate-500 mt-1">
            Credentialed medical practitioners, clinical affiliations, licensing verifications, and practice schedules.
          </p>
        </div>

        <div className="flex items-center gap-2">
          <span className="rounded-xl border border-slate-200 bg-slate-50 px-3.5 py-2 text-xs font-semibold text-slate-700">
            Total Clinicians: <strong>{doctors.length}</strong>
          </span>
        </div>
      </div>

      {/* Search & Filter Bar */}
      <div className="flex flex-col sm:flex-row items-center gap-4 justify-between bg-white p-4 rounded-xl border border-slate-200">
        <div className="relative w-full sm:w-80">
          <Search className="absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
          <input
            type="text"
            placeholder="Search clinician by name or specialty..."
            value={searchTerm}
            onChange={(e) => setSearchTerm(e.target.value)}
            className="w-full rounded-lg border border-slate-300 pl-9 pr-3 py-2 text-xs text-slate-900 focus:border-teal-500 focus:outline-hidden"
          />
        </div>

        <div className="flex items-center gap-2 w-full sm:w-auto">
          <Filter className="h-4 w-4 text-slate-400" />
          <span className="text-xs font-medium text-slate-500">Specialty:</span>
          <select
            value={specialtyFilter}
            onChange={(e) => setSpecialtyFilter(e.target.value)}
            className="rounded-lg border border-slate-300 px-3 py-1.5 text-xs text-slate-800 focus:border-teal-500 focus:outline-hidden"
          >
            <option value="all">All Specialties ({doctors.length})</option>
            {specialties.map((spec) => (
              <option key={spec} value={spec}>
                {spec}
              </option>
            ))}
          </select>
        </div>
      </div>

      {/* Clinician Directory Grid */}
      {isLoading ? (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4">
          <Skeleton className="h-56 rounded-2xl" />
          <Skeleton className="h-56 rounded-2xl" />
          <Skeleton className="h-56 rounded-2xl" />
          <Skeleton className="h-56 rounded-2xl" />
        </div>
      ) : filteredDoctors.length === 0 ? (
        <div className="rounded-2xl border border-dashed border-slate-300 bg-white p-12 text-center">
          <Users className="mx-auto h-12 w-12 text-slate-300" />
          <h3 className="mt-3 text-sm font-bold text-slate-800">No medical staff found</h3>
          <p className="mt-1 text-xs text-slate-500 max-w-sm mx-auto">
            {doctors.length === 0
              ? "No clinicians are currently affiliated with this hospital facility. Doctors register affiliations through their practitioner profile."
              : "No clinicians match your active filter."}
          </p>
        </div>
      ) : (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4">
          {filteredDoctors.map((doc) => {
            const isVerified =
              doc.verification === "VERIFIED" || doc.verification === "APPROVED";
            return (
              <div
                key={doc.id}
                className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs flex flex-col justify-between hover:border-slate-300 transition"
              >
                <div>
                  <div className="flex items-start justify-between gap-2">
                    <div>
                      <h3 className="font-bold text-slate-900 text-sm leading-tight">
                        {doc.name}
                      </h3>
                      <p className="text-xs font-semibold text-teal-700 mt-0.5">
                        {doc.specialty}
                      </p>
                    </div>

                    <span
                      className={`inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-2xs font-bold uppercase ${
                        isVerified
                          ? "bg-emerald-50 text-emerald-800 border border-emerald-200"
                          : "bg-amber-50 text-amber-800 border border-amber-200"
                      }`}
                    >
                      <ShieldCheck className="h-3 w-3" />
                      {doc.verification || "ACTIVE"}
                    </span>
                  </div>

                  <div className="mt-4 space-y-2 text-2xs text-slate-600">
                    {doc.qualification && (
                      <div className="flex items-center gap-1.5">
                        <Award className="h-3.5 w-3.5 text-slate-400 shrink-0" />
                        <span className="truncate">{doc.qualification}</span>
                      </div>
                    )}

                    {doc.experienceYears !== undefined && doc.experienceYears !== null && (
                      <div className="flex items-center gap-1.5">
                        <Clock className="h-3.5 w-3.5 text-slate-400 shrink-0" />
                        <span>{doc.experienceYears} Years Clinical Experience</span>
                      </div>
                    )}

                    {doc.consultationModes && (
                      <div className="flex items-center gap-1.5">
                        <Video className="h-3.5 w-3.5 text-slate-400 shrink-0" />
                        <span className="capitalize">{doc.consultationModes} Consultation</span>
                      </div>
                    )}

                    {doc.consultationFee !== undefined && doc.consultationFee !== null && (
                      <div className="flex items-center gap-1.5 font-medium text-slate-800">
                        <DollarSign className="h-3.5 w-3.5 text-emerald-600 shrink-0" />
                        <span>Consultation: ₹{doc.consultationFee}</span>
                      </div>
                    )}
                  </div>
                </div>

                <div className="mt-4 pt-3 border-t border-slate-100 flex items-center justify-between text-2xs text-slate-500">
                  <span className="inline-flex items-center gap-1 text-emerald-700 font-semibold">
                    <CheckCircle2 className="h-3 w-3" />
                    Affiliated
                  </span>
                  <span className="font-mono text-slate-400">
                    ID: {doc.id.slice(0, 8)}
                  </span>
                </div>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
