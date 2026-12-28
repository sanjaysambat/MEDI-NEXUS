"use client";

import { useState } from "react";
import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import {
  ArrowRight,
  ArrowUpRight,
  CheckCircle2,
  FileCheck,
  Filter,
  Info,
  Landmark,
  RefreshCw,
  Search,
  ShieldCheck,
  Sparkles,
} from "lucide-react";
import { governmentService } from "@/services/government.service";
import { Skeleton } from "@/components/ui/skeleton";
import { EmptyState } from "@/components/ui/states";

export default function PatientGovernmentSchemesPage() {
  const [search, setSearch] = useState("");
  const [category, setCategory] = useState("");
  const [region, setRegion] = useState("");
  const [page, setPage] = useState(1);

  const query = useQuery({
    queryKey: ["government-schemes-patient", { search, category, region, page }],
    queryFn: () =>
      governmentService.schemes({
        search: search || undefined,
        category: category || undefined,
        region: region || undefined,
        page,
        limit: 12,
      }),
    staleTime: 60_000,
  });

  const schemes = query.data?.data ?? [];
  const total = query.data?.meta?.total ?? 0;

  return (
    <div className="mx-auto max-w-7xl space-y-6">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 border-b border-slate-200/80 pb-6">
        <div>
          <div className="inline-flex items-center gap-1.5 rounded-full bg-purple-50 px-3 py-1 text-xs font-semibold text-purple-800 border border-purple-200">
            <Landmark className="h-3.5 w-3.5 text-purple-600" />
            Official Healthcare Assistance & Subsidies
          </div>
          <h1 className="mt-2 text-2xl sm:text-3xl font-extrabold text-slate-900">
            Government Healthcare Schemes
          </h1>
          <p className="mt-1 text-sm text-slate-600">
            Discover subsidized medical coverage, welfare schemes, and public health grants available to you.
          </p>
        </div>

        <button
          type="button"
          onClick={() => void query.refetch()}
          className="inline-flex items-center gap-2 rounded-xl border border-slate-200 bg-white px-4 py-2.5 text-xs font-semibold text-slate-700 shadow-xs hover:bg-slate-50 transition"
        >
          <RefreshCw className={`h-3.5 w-3.5 ${query.isFetching ? "animate-spin" : ""}`} />
          Refresh Schemes
        </button>
      </div>

      {/* Information Banner */}
      <div className="rounded-2xl border border-blue-200/60 bg-blue-50/50 p-4 text-xs text-blue-900 leading-relaxed flex items-start gap-3">
        <Info className="h-5 w-5 text-blue-600 shrink-0 mt-0.5" />
        <div>
          <span className="font-bold">Official Governance Notice: </span>
          The schemes listed here are compiled from verified public health authorities. MediNexus AI provides informative guidance and application criteria; all formal approvals, eligibility assessments, and disbursements are executed strictly by the respective government ministries.
        </div>
      </div>

      {/* Search & Filter Bar */}
      <div className="rounded-2xl border border-slate-200/80 bg-white p-5 shadow-xs grid gap-4 md:grid-cols-4">
        <div className="md:col-span-2">
          <label className="block text-xs font-semibold uppercase tracking-wider text-slate-500 mb-1.5">
            Search Schemes
          </label>
          <div className="relative">
            <Search className="absolute left-3.5 top-1/2 -translate-y-1/2 h-4 w-4 text-slate-400" />
            <input
              type="text"
              placeholder="e.g. Ayushman Bharat, Maternal, Senior Citizen, Critical Illness..."
              value={search}
              onChange={(e) => {
                setSearch(e.target.value);
                setPage(1);
              }}
              className="w-full rounded-xl border border-slate-200 bg-slate-50/50 pl-10 pr-4 py-2.5 text-sm text-slate-900 placeholder:text-slate-400 focus:bg-white focus:border-sky-500 focus:outline-none transition"
            />
          </div>
        </div>

        <div>
          <label className="block text-xs font-semibold uppercase tracking-wider text-slate-500 mb-1.5">
            Category
          </label>
          <select
            value={category}
            onChange={(e) => {
              setCategory(e.target.value);
              setPage(1);
            }}
            className="w-full rounded-xl border border-slate-200 bg-slate-50/50 px-3 py-2.5 text-sm text-slate-900 focus:bg-white focus:border-sky-500 focus:outline-none transition"
          >
            <option value="">All Categories</option>
            <option value="UNIVERSAL">Universal Healthcare</option>
            <option value="MATERNITY">Maternal & Child Health</option>
            <option value="SENIOR_CITIZEN">Senior Citizens</option>
            <option value="CRITICAL_ILLNESS">Critical Care & Surgery</option>
            <option value="DISABILITY">Disability Assistance</option>
          </select>
        </div>

        <div>
          <label className="block text-xs font-semibold uppercase tracking-wider text-slate-500 mb-1.5">
            Region / Jurisdiction
          </label>
          <input
            type="text"
            placeholder="e.g. National, State..."
            value={region}
            onChange={(e) => {
              setRegion(e.target.value);
              setPage(1);
            }}
            className="w-full rounded-xl border border-slate-200 bg-slate-50/50 px-3 py-2.5 text-sm text-slate-900 placeholder:text-slate-400 focus:bg-white focus:border-sky-500 focus:outline-none transition"
          />
        </div>
      </div>

      {/* Schemes Results */}
      {query.isLoading ? (
        <div className="grid gap-6 md:grid-cols-2">
          <Skeleton className="h-48 rounded-2xl" />
          <Skeleton className="h-48 rounded-2xl" />
          <Skeleton className="h-48 rounded-2xl" />
          <Skeleton className="h-48 rounded-2xl" />
        </div>
      ) : schemes.length === 0 ? (
        <EmptyState
          title="No government schemes found"
          body={search || category ? "No healthcare schemes match your search filters. Try selecting a broader category." : "No schemes are recorded in the catalog at this time."}
        />
      ) : (
        <div className="grid gap-6 md:grid-cols-2">
          {schemes.map((scheme) => (
            <div
              key={scheme.id}
              className="rounded-2xl border border-slate-200/80 bg-white p-6 shadow-xs hover:border-slate-300 hover:shadow-md transition flex flex-col justify-between"
            >
              <div>
                <div className="flex items-start justify-between gap-3 pb-3 border-b border-slate-100">
                  <div>
                    <span className="text-[11px] font-semibold uppercase tracking-wider text-purple-700">
                      {scheme.stateOrRegion || "National Health Authority"}
                    </span>
                    <h3 className="text-base font-bold text-slate-900 mt-0.5">
                      {scheme.name}
                    </h3>
                  </div>
                  <span className="rounded-full bg-purple-50 px-2.5 py-0.5 text-xs font-semibold text-purple-800 border border-purple-200 shrink-0">
                    {scheme.category?.replace("_", " ") || "Public Scheme"}
                  </span>
                </div>

                <p className="mt-3 text-xs text-slate-600 leading-relaxed line-clamp-3">
                  {scheme.description}
                </p>

                {scheme.benefits && (
                  <div className="mt-4 rounded-xl bg-slate-50 p-3 border border-slate-100 flex items-center justify-between text-xs">
                    <span className="text-slate-500 font-medium">Recorded Benefits:</span>
                    <span className="text-sm font-bold text-slate-900">
                      {scheme.benefits}
                    </span>
                  </div>
                )}

                {scheme.eligibility && (
                  <div className="mt-3 text-xs text-slate-600">
                    <span className="font-semibold text-slate-800">Eligibility: </span>
                    {scheme.eligibility}
                  </div>
                )}
              </div>

              <div className="mt-6 pt-3 border-t border-slate-100 flex items-center justify-between text-xs">
                <div className="flex items-center gap-1.5 text-teal-700">
                  <ShieldCheck className="h-4 w-4" />
                  <span>Official Verified Catalog</span>
                </div>
                <Link
                  href={`/government/schemes/${scheme.id}`}
                  className="inline-flex items-center gap-1 font-semibold text-sky-700 hover:text-sky-800"
                >
                  <span>View Full Details</span>
                  <ArrowRight className="h-3.5 w-3.5" />
                </Link>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
