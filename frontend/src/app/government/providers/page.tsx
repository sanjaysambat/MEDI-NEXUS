"use client";

import Link from "next/link";
import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import {
  Building2,
  Search,
  MapPin,
  Siren,
  Phone,
  ShieldCheck,
  AlertCircle,
  ArrowRight,
  Filter,
} from "lucide-react";
import { governmentService } from "@/services/government.service";
import { Skeleton } from "@/components/ui/skeleton";
import { EmptyState, ErrorState } from "@/components/ui/states";

export default function GovernmentProvidersPage() {
  const [search, setSearch] = useState("");
  const [city, setCity] = useState("");
  const [state, setState] = useState("");
  const [emergencyOnly, setEmergencyOnly] = useState(false);
  const [page, setPage] = useState(1);

  const hospitalsQuery = useQuery({
    queryKey: ["government-providers-list", { search, city, state, emergencyOnly, page }],
    queryFn: () =>
      governmentService.hospitals({
        search: search || undefined,
        city: city || undefined,
        state: state || undefined,
        emergency: emergencyOnly || undefined,
        page,
        limit: 15,
      }),
  });

  const hospitals = hospitalsQuery.data?.data ?? [];
  const total = hospitalsQuery.data?.meta.total ?? hospitals.length;

  return (
    <div className="mx-auto max-w-7xl space-y-6">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 border-b border-slate-200/80 pb-6">
        <div>
          <div className="inline-flex items-center gap-1.5 rounded-full bg-sky-50 px-3 py-1 text-xs font-semibold text-sky-800 border border-sky-200">
            <Building2 className="h-3.5 w-3.5 text-sky-600" />
            Public Healthcare Infrastructure
          </div>
          <h1 className="mt-2 text-2xl sm:text-3xl font-extrabold text-slate-900">
            Participating Public Healthcare Providers
          </h1>
          <p className="mt-1 text-sm text-slate-600">
            Directory of accredited public government hospital networks and tertiary medical centers.
          </p>
        </div>

        <Link
          href="/government/dashboard"
          className="inline-flex items-center gap-1.5 rounded-xl border border-slate-200 bg-white px-4 py-2.5 text-xs font-semibold text-slate-700 shadow-xs hover:bg-slate-50 transition"
        >
          &larr; Back to Dashboard
        </Link>
      </div>

      {/* Mandatory Architectural Restraint Notice */}
      <div className="rounded-2xl border border-blue-200 bg-blue-50/70 p-4 text-xs text-blue-950 flex items-start gap-3">
        <AlertCircle className="h-5 w-5 text-blue-600 shrink-0 mt-0.5" />
        <div>
          <span className="font-bold">Provider Linkage Architecture Notice: </span>
          Government scheme provider linkage is not connected to the current backend.
          Listings reflect accredited public government hospitals registered in the platform database. Scheme empanelment status should be confirmed directly with hospital billing departments prior to treatment.
        </div>
      </div>

      {/* Search & Filters */}
      <div className="rounded-2xl border border-slate-200/80 bg-white p-5 shadow-xs grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
        <div>
          <label className="block text-2xs font-bold uppercase tracking-wider text-slate-500 mb-1">
            Search Facility
          </label>
          <div className="relative">
            <Search className="absolute left-3 top-1/2 -translate-y-1/2 h-3.5 w-3.5 text-slate-400" />
            <input
              type="text"
              placeholder="Hospital name or department..."
              value={search}
              onChange={(e) => {
                setSearch(e.target.value);
                setPage(1);
              }}
              className="w-full rounded-xl border border-slate-200 bg-slate-50/50 pl-9 pr-3 py-2 text-xs text-slate-900 focus:bg-white focus:border-indigo-500 focus:outline-none"
            />
          </div>
        </div>

        <div>
          <label className="block text-2xs font-bold uppercase tracking-wider text-slate-500 mb-1">
            City
          </label>
          <input
            type="text"
            placeholder="Filter by city..."
            value={city}
            onChange={(e) => {
              setCity(e.target.value);
              setPage(1);
            }}
            className="w-full rounded-xl border border-slate-200 bg-slate-50/50 px-3 py-2 text-xs text-slate-900 focus:bg-white focus:border-indigo-500 focus:outline-none"
          />
        </div>

        <div>
          <label className="block text-2xs font-bold uppercase tracking-wider text-slate-500 mb-1">
            State / Region
          </label>
          <input
            type="text"
            placeholder="Filter by state..."
            value={state}
            onChange={(e) => {
              setState(e.target.value);
              setPage(1);
            }}
            className="w-full rounded-xl border border-slate-200 bg-slate-50/50 px-3 py-2 text-xs text-slate-900 focus:bg-white focus:border-indigo-500 focus:outline-none"
          />
        </div>

        <div className="flex items-center pt-5">
          <label className="flex items-center gap-2 text-xs font-semibold text-slate-700 cursor-pointer">
            <input
              type="checkbox"
              checked={emergencyOnly}
              onChange={(e) => {
                setEmergencyOnly(e.target.checked);
                setPage(1);
              }}
              className="h-4 w-4 rounded border-slate-300 text-sky-600 focus:ring-sky-500"
            />
            <Siren className="h-4 w-4 text-red-500" />
            Emergency Services Only
          </label>
        </div>
      </div>

      {/* Facilities Grid */}
      {hospitalsQuery.isLoading ? (
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
          {[1, 2, 3, 4, 5, 6].map((i) => (
            <Skeleton key={i} className="h-44 w-full rounded-2xl" />
          ))}
        </div>
      ) : hospitals.length === 0 ? (
        <EmptyState
          title="No public hospitals match"
          body="No verified government facilities matched your search parameters."
        />
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
          {hospitals.map((hospital) => (
            <div
              key={hospital.id}
              className="rounded-2xl border border-slate-200/80 bg-white p-5 shadow-xs flex flex-col justify-between space-y-3"
            >
              <div>
                <div className="flex items-center justify-between">
                  <span className="rounded-full bg-sky-50 px-2 py-0.5 text-2xs font-bold text-sky-700">
                    {hospital.type}
                  </span>
                  {hospital.emergency && (
                    <span className="inline-flex items-center gap-1 rounded-full bg-red-50 px-2 py-0.5 text-2xs font-bold text-red-700">
                      <Siren className="h-3 w-3" />
                      24/7 Emergency
                    </span>
                  )}
                </div>

                <h3 className="mt-2 text-sm font-bold text-slate-900 line-clamp-1">
                  {hospital.name}
                </h3>

                {hospital.departments && hospital.departments.length > 0 && (
                  <div className="mt-2 flex flex-wrap gap-1">
                    {hospital.departments.slice(0, 3).map((dept, idx) => (
                      <span
                        key={idx}
                        className="rounded-md bg-slate-100 px-1.5 py-0.5 text-2xs text-slate-600"
                      >
                        {dept}
                      </span>
                    ))}
                    {hospital.departments.length > 3 && (
                      <span className="text-2xs text-slate-400">
                        +{hospital.departments.length - 3} more
                      </span>
                    )}
                  </div>
                )}
              </div>

              <div className="pt-2 border-t border-slate-100 flex items-center justify-between text-2xs text-slate-500">
                <span className="font-mono">ID: {hospital.id.slice(0, 8)}...</span>
                <Link
                  href={`/hospitals/${hospital.id}`}
                  className="font-semibold text-indigo-600 hover:text-indigo-800"
                >
                  View Profile &rarr;
                </Link>
              </div>
            </div>
          ))}
        </div>
      )}

      {/* Pagination Controls */}
      {total > 15 && (
        <div className="flex items-center justify-between rounded-2xl border border-slate-200/80 bg-white px-4 py-3 text-xs text-slate-600 shadow-xs">
          <span>
            Showing page <strong>{page}</strong> of <strong>{Math.max(1, Math.ceil(total / 15))}</strong> ({total} total hospitals)
          </span>
          <div className="flex items-center gap-2">
            <button
              type="button"
              disabled={page <= 1}
              onClick={() => setPage((p) => Math.max(1, p - 1))}
              className="rounded-lg border border-slate-200 px-3 py-1.5 font-semibold text-slate-700 hover:bg-slate-50 disabled:opacity-40"
            >
              Previous
            </button>
            <button
              type="button"
              disabled={page >= Math.ceil(total / 15)}
              onClick={() => setPage((p) => p + 1)}
              className="rounded-lg border border-slate-200 px-3 py-1.5 font-semibold text-slate-700 hover:bg-slate-50 disabled:opacity-40"
            >
              Next
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
