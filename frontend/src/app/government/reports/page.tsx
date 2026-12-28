"use client";

import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import {
  BarChart3,
  PieChart,
  ShieldCheck,
  Building2,
  AlertTriangle,
  Info,
  Layers,
  CheckCircle2,
  Clock,
  ArrowRight,
} from "lucide-react";
import { governmentService } from "@/services/government.service";
import { Skeleton } from "@/components/ui/skeleton";

export default function GovernmentReportsPage() {
  const schemesQuery = useQuery({
    queryKey: ["government-schemes", "reports"],
    queryFn: () => governmentService.schemes({ limit: 100, includeInactive: true }),
  });

  const hospitalsQuery = useQuery({
    queryKey: ["government-hospitals", "reports"],
    queryFn: () => governmentService.hospitals({ limit: 100 }),
  });

  const schemes = schemesQuery.data?.data ?? [];
  const hospitals = hospitalsQuery.data?.data ?? [];

  // Categorize schemes
  const categoryCounts: Record<string, number> = {};
  const verificationCounts: Record<string, number> = {
    VERIFIED: 0,
    NEEDS_REVIEW: 0,
    OUTDATED: 0,
    UNVERIFIED: 0,
  };
  const regionCounts: Record<string, number> = {};

  schemes.forEach((s) => {
    const cat = s.category || "UNSPECIFIED";
    categoryCounts[cat] = (categoryCounts[cat] || 0) + 1;

    const ver = s.verificationStatus || "UNVERIFIED";
    verificationCounts[ver] = (verificationCounts[ver] || 0) + 1;

    const reg = s.stateOrRegion || "National";
    regionCounts[reg] = (regionCounts[reg] || 0) + 1;
  });

  return (
    <div className="mx-auto max-w-7xl space-y-6">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 border-b border-slate-200/80 pb-6">
        <div>
          <div className="inline-flex items-center gap-1.5 rounded-full bg-slate-100 px-3 py-1 text-xs font-semibold text-slate-800 border border-slate-300">
            <BarChart3 className="h-3.5 w-3.5 text-slate-600" />
            Governance Analytics
          </div>
          <h1 className="mt-2 text-2xl sm:text-3xl font-extrabold text-slate-900">
            Government Healthcare Reports &amp; Analytics
          </h1>
          <p className="mt-1 text-sm text-slate-600">
            Empirical breakdown of configured public health welfare schemes and provider coverage.
          </p>
        </div>

        <Link
          href="/government/dashboard"
          className="inline-flex items-center gap-1.5 rounded-xl border border-slate-200 bg-white px-4 py-2.5 text-xs font-semibold text-slate-700 shadow-xs hover:bg-slate-50 transition"
        >
          &larr; Back to Dashboard
        </Link>
      </div>

      {/* Mandatory Truthful Analytics Disclosure */}
      <div className="rounded-2xl border border-slate-200 bg-white p-4 text-xs text-slate-700 flex items-start gap-3 shadow-xs">
        <Info className="h-5 w-5 text-indigo-600 shrink-0 mt-0.5" />
        <div>
          <span className="font-bold text-slate-900">Empirical Integrity Rule: </span>
          All metrics presented below are computed strictly from verified database records in the PostgreSQL <code className="font-mono text-2xs">government_schemes</code> and <code className="font-mono text-2xs">hospitals</code> tables.
          MediNexus AI does not synthesize simulated disbursement trends, fake claim amounts, or speculative enrollment graphs.
        </div>
      </div>

      {/* Analytics Breakdown Grid */}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
        {/* Verification Status Breakdown */}
        <div className="rounded-2xl border border-slate-200/80 bg-white p-6 shadow-xs space-y-4">
          <div className="flex items-center justify-between">
            <h3 className="text-sm font-bold text-slate-900 flex items-center gap-2">
              <ShieldCheck className="h-4 w-4 text-emerald-600" />
              Source Verification Distribution
            </h3>
            <span className="text-2xs text-slate-400">Total Schemes: {schemes.length}</span>
          </div>

          <div className="space-y-3 pt-2">
            {Object.entries(verificationCounts).map(([status, count]) => {
              const pct = schemes.length > 0 ? Math.round((count / schemes.length) * 100) : 0;
              return (
                <div key={status} className="space-y-1">
                  <div className="flex justify-between text-xs font-semibold">
                    <span className="text-slate-700">{status.replace(/_/g, " ")}</span>
                    <span className="text-slate-900">
                      {count} ({pct}%)
                    </span>
                  </div>
                  <div className="h-2 w-full rounded-full bg-slate-100 overflow-hidden">
                    <div
                      className={`h-full rounded-full transition-all duration-500 ${
                        status === "VERIFIED"
                          ? "bg-emerald-500"
                          : status === "NEEDS_REVIEW"
                          ? "bg-amber-500"
                          : status === "OUTDATED"
                          ? "bg-red-400"
                          : "bg-slate-300"
                      }`}
                      style={{ width: `${pct}%` }}
                    />
                  </div>
                </div>
              );
            })}
          </div>
        </div>

        {/* Scheme Category Breakdown */}
        <div className="rounded-2xl border border-slate-200/80 bg-white p-6 shadow-xs space-y-4">
          <div className="flex items-center justify-between">
            <h3 className="text-sm font-bold text-slate-900 flex items-center gap-2">
              <Layers className="h-4 w-4 text-indigo-600" />
              Scheme Categories Breakdown
            </h3>
            <span className="text-2xs text-slate-400">Categories: {Object.keys(categoryCounts).length}</span>
          </div>

          <div className="space-y-3 pt-2">
            {Object.keys(categoryCounts).length === 0 ? (
              <p className="text-xs text-slate-400 italic">No categories recorded.</p>
            ) : (
              Object.entries(categoryCounts).map(([category, count]) => {
                const pct = schemes.length > 0 ? Math.round((count / schemes.length) * 100) : 0;
                return (
                  <div key={category} className="space-y-1">
                    <div className="flex justify-between text-xs font-semibold">
                      <span className="text-slate-700">{category.replace(/_/g, " ")}</span>
                      <span className="text-slate-900">
                        {count} ({pct}%)
                      </span>
                    </div>
                    <div className="h-2 w-full rounded-full bg-slate-100 overflow-hidden">
                      <div
                        className="h-full rounded-full bg-indigo-500 transition-all duration-500"
                        style={{ width: `${pct}%` }}
                      />
                    </div>
                  </div>
                );
              })
            )}
          </div>
        </div>
      </div>

      {/* Regional Distribution */}
      <div className="rounded-2xl border border-slate-200/80 bg-white p-6 shadow-xs space-y-4">
        <h3 className="text-sm font-bold text-slate-900">
          Geographic / Jurisdictional Distribution
        </h3>
        <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-4 gap-3">
          {Object.entries(regionCounts).map(([region, count]) => (
            <div
              key={region}
              className="p-3.5 rounded-xl border border-slate-100 bg-slate-50/70 text-xs"
            >
              <span className="text-2xs font-semibold text-slate-400 uppercase tracking-wider block">
                Region
              </span>
              <span className="text-xs font-bold text-slate-900 mt-0.5 block">{region}</span>
              <span className="text-2xs text-indigo-600 font-semibold mt-1 block">
                {count} {count === 1 ? "Scheme" : "Schemes"}
              </span>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
