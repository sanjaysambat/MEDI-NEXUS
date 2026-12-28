"use client";

import { useState } from "react";
import Link from "next/link";
import {
  Building2,
  CheckCircle2,
  MapPin,
  Phone,
  RefreshCw,
  Search,
  ShieldAlert,
  Siren,
} from "lucide-react";
import { useHospitals } from "@/hooks/use-queries";
import { useDebounce } from "@/hooks/use-debounce";
import { HospitalCard } from "@/components/medical/hospital-card";
import { CardSkeletonGrid } from "@/components/ui/skeleton";
import { EmptyState } from "@/components/ui/states";

export default function PatientHospitalsPage() {
  const [search, setSearch] = useState("");
  const [city, setCity] = useState("");
  const [type, setType] = useState("");
  const [emergencyOnly, setEmergencyOnly] = useState(false);

  const debouncedSearch = useDebounce(search, 400);
  const debouncedCity = useDebounce(city, 400);

  const {
    data: hospitals,
    isLoading,
    isError,
    refetch,
  } = useHospitals({
    search: debouncedSearch || undefined,
    city: debouncedCity || undefined,
    type: type || undefined,
    emergency: emergencyOnly ? true : undefined,
  });

  const hospitalList = hospitals ?? [];

  return (
    <div className="mx-auto max-w-7xl space-y-6">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 border-b border-slate-200/80 pb-6">
        <div>
          <div className="inline-flex items-center gap-1.5 rounded-full bg-teal-50 px-3 py-1 text-xs font-semibold text-teal-800 border border-teal-200">
            <Building2 className="h-3.5 w-3.5 text-teal-600" />
            Accredited Facilities Directory
          </div>
          <h1 className="mt-2 text-2xl sm:text-3xl font-extrabold text-slate-900">
            Hospitals & Healthcare Facilities
          </h1>
          <p className="mt-1 text-sm text-slate-600">
            Locate verified medical centers, specialty trauma units, and 24/7 emergency facilities.
          </p>
        </div>

        <div className="flex items-center gap-3">
          <button
            type="button"
            onClick={() => void refetch()}
            className="inline-flex items-center gap-2 rounded-xl border border-slate-200 bg-white px-4 py-2.5 text-xs font-semibold text-slate-700 shadow-xs hover:bg-slate-50 transition"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${isLoading ? "animate-spin" : ""}`} />
            Refresh
          </button>
          <Link
            href="/patient/emergency"
            className="inline-flex items-center gap-1.5 rounded-xl bg-rose-600 px-4 py-2.5 text-xs font-semibold text-white shadow-xs hover:bg-rose-700 transition"
          >
            <Siren className="h-3.5 w-3.5" />
            Emergency Triage
          </Link>
        </div>
      </div>

      {/* Filter Bar */}
      <div className="rounded-2xl border border-slate-200/80 bg-white p-5 shadow-xs grid gap-4 md:grid-cols-4 items-end">
        <div className="md:col-span-2">
          <label className="block text-xs font-semibold uppercase tracking-wider text-slate-500 mb-1.5">
            Search Facility / Department
          </label>
          <div className="relative">
            <Search className="absolute left-3.5 top-1/2 -translate-y-1/2 h-4 w-4 text-slate-400" />
            <input
              type="text"
              placeholder="e.g. Apollo, Mayo, Cardiology, ICU..."
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              className="w-full rounded-xl border border-slate-200 bg-slate-50/50 pl-10 pr-4 py-2.5 text-sm text-slate-900 placeholder:text-slate-400 focus:bg-white focus:border-sky-500 focus:outline-none transition"
            />
          </div>
        </div>

        <div>
          <label className="block text-xs font-semibold uppercase tracking-wider text-slate-500 mb-1.5">
            City / Location
          </label>
          <input
            type="text"
            placeholder="e.g. New York, London, Delhi..."
            value={city}
            onChange={(e) => setCity(e.target.value)}
            className="w-full rounded-xl border border-slate-200 bg-slate-50/50 px-3 py-2.5 text-sm text-slate-900 placeholder:text-slate-400 focus:bg-white focus:border-sky-500 focus:outline-none transition"
          />
        </div>

        <div>
          <label className="flex items-center gap-2 cursor-pointer rounded-xl border border-slate-200 bg-slate-50/50 px-4 py-2.5 text-xs font-semibold text-slate-700 hover:bg-slate-100 transition h-[42px]">
            <input
              type="checkbox"
              checked={emergencyOnly}
              onChange={(e) => setEmergencyOnly(e.target.checked)}
              className="h-4 w-4 rounded-md accent-rose-600"
            />
            <span className="flex items-center gap-1.5">
              <Siren className="h-3.5 w-3.5 text-rose-600" />
              24/7 Emergency Only
            </span>
          </label>
        </div>
      </div>

      {/* Facilities Results */}
      {isLoading ? (
        <CardSkeletonGrid count={6} />
      ) : isError ? (
        <EmptyState
          title="Could not load hospitals"
          body="There was an issue loading the medical facilities list. Please try again."
          action={
            <button
              onClick={() => void refetch()}
              className="rounded-xl bg-sky-600 px-4 py-2 text-xs font-semibold text-white hover:bg-sky-700"
            >
              Retry
            </button>
          }
        />
      ) : hospitalList.length === 0 ? (
        <EmptyState
          title="No medical facilities found"
          body={search || city ? "No facilities match your search criteria. Try a different city or hospital name." : "No hospitals are listed in this area."}
        />
      ) : (
        <div className="grid gap-6 sm:grid-cols-2 lg:grid-cols-3">
          {hospitalList.map((h) => (
            <HospitalCard key={h.id} h={h} />
          ))}
        </div>
      )}
    </div>
  );
}
