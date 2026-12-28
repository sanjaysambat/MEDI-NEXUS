"use client";

import { useState } from "react";
import Link from "next/link";
import {
  Calendar,
  CheckCircle2,
  Clock,
  Filter,
  MapPin,
  RefreshCw,
  Search,
  ShieldCheck,
  Sparkles,
  Stethoscope,
  Video,
} from "lucide-react";
import { useDoctors } from "@/hooks/use-queries";
import { useDebounce } from "@/hooks/use-debounce";
import { DoctorCard } from "@/components/cards/DoctorCard";
import { CardSkeletonGrid } from "@/components/ui/skeleton";
import { EmptyState } from "@/components/ui/states";

const SPECIALTIES = [
  "All Specialties",
  "Cardiology",
  "Neurology",
  "Pediatrics",
  "Orthopedics",
  "General Practice",
  "Dermatology",
  "Oncology",
  "Psychiatry",
  "Gastroenterology",
];

export default function PatientDoctorsPage() {
  const [search, setSearch] = useState("");
  const [specialty, setSpecialty] = useState("");
  const [mode, setMode] = useState("");

  const debouncedSearch = useDebounce(search, 400);

  const {
    data: doctors,
    isLoading,
    isError,
    refetch,
  } = useDoctors({
    search: debouncedSearch,
    specialty: specialty === "All Specialties" ? undefined : specialty || undefined,
    consultationMode: mode || undefined,
  });

  const doctorsList = doctors ?? [];

  return (
    <div className="mx-auto max-w-7xl space-y-6">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 border-b border-slate-200/80 pb-6">
        <div>
          <div className="inline-flex items-center gap-1.5 rounded-full bg-sky-50 px-3 py-1 text-xs font-semibold text-sky-800 border border-sky-200">
            <Stethoscope className="h-3.5 w-3.5 text-sky-600" />
            Specialist Discovery & Direct Booking
          </div>
          <h1 className="mt-2 text-2xl sm:text-3xl font-extrabold text-slate-900">
            Find a Doctor
          </h1>
          <p className="mt-1 text-sm text-slate-600">
            Consult with top medical specialists. Schedule in-person clinic visits or video teleconsultations.
          </p>
        </div>

        <button
          type="button"
          onClick={() => void refetch()}
          className="inline-flex items-center gap-2 rounded-xl border border-slate-200 bg-white px-4 py-2.5 text-xs font-semibold text-slate-700 shadow-xs hover:bg-slate-50 transition"
        >
          <RefreshCw className={`h-3.5 w-3.5 ${isLoading ? "animate-spin" : ""}`} />
          Refresh Directory
        </button>
      </div>

      {/* Search & Filters */}
      <div className="rounded-2xl border border-slate-200/80 bg-white p-5 shadow-xs grid gap-4 md:grid-cols-4">
        <div className="md:col-span-2 relative">
          <label className="block text-xs font-semibold uppercase tracking-wider text-slate-500 mb-1.5">
            Search Clinicians
          </label>
          <div className="relative">
            <Search className="absolute left-3.5 top-1/2 -translate-y-1/2 h-4 w-4 text-slate-400" />
            <input
              type="text"
              placeholder="Search by doctor name, specialty, or condition..."
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              className="w-full rounded-xl border border-slate-200 bg-slate-50/50 pl-10 pr-4 py-2.5 text-sm text-slate-900 placeholder:text-slate-400 focus:bg-white focus:border-sky-500 focus:outline-none transition"
            />
          </div>
        </div>

        <div>
          <label className="block text-xs font-semibold uppercase tracking-wider text-slate-500 mb-1.5">
            Specialty
          </label>
          <select
            value={specialty}
            onChange={(e) => setSpecialty(e.target.value)}
            className="w-full rounded-xl border border-slate-200 bg-slate-50/50 px-3 py-2.5 text-sm text-slate-900 focus:bg-white focus:border-sky-500 focus:outline-none transition"
          >
            {SPECIALTIES.map((spec) => (
              <option key={spec} value={spec}>
                {spec}
              </option>
            ))}
          </select>
        </div>

        <div>
          <label className="block text-xs font-semibold uppercase tracking-wider text-slate-500 mb-1.5">
            Consultation Mode
          </label>
          <select
            value={mode}
            onChange={(e) => setMode(e.target.value)}
            className="w-full rounded-xl border border-slate-200 bg-slate-50/50 px-3 py-2.5 text-sm text-slate-900 focus:bg-white focus:border-sky-500 focus:outline-none transition"
          >
            <option value="">All Modes</option>
            <option value="IN_PERSON">In-Person Clinic</option>
            <option value="TELEMEDICINE">Video Teleconsult</option>
          </select>
        </div>
      </div>

      {/* Doctors Results */}
      {isLoading ? (
        <CardSkeletonGrid count={6} />
      ) : isError ? (
        <EmptyState
          title="Unable to load doctors"
          body="There was an issue connecting to the clinician directory. Please try again."
          action={
            <button
              onClick={() => void refetch()}
              className="rounded-xl bg-sky-600 px-4 py-2 text-xs font-semibold text-white hover:bg-sky-700"
            >
              Retry
            </button>
          }
        />
      ) : doctorsList.length === 0 ? (
        <EmptyState
          title="No doctors found"
          body={search || specialty ? "No clinicians match your filter criteria. Try adjusting your search query." : "No doctors are listed in the directory currently."}
        />
      ) : (
        <div className="grid gap-6 sm:grid-cols-2 lg:grid-cols-3">
          {doctorsList.map((doc) => (
            <DoctorCard key={doc.id} d={doc} />
          ))}
        </div>
      )}
    </div>
  );
}
