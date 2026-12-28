"use client";

import Link from "next/link";
import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import {
  Building2,
  Search,
  ExternalLink,
  ShieldCheck,
  Phone,
  Mail,
  ArrowRight,
  Info,
} from "lucide-react";
import { insuranceService, InsuranceProvider } from "@/services/insurance.service";
import { StatusBadge, toneFor } from "@/components/ui/badge";
import { Skeleton } from "@/components/ui/skeleton";
import { EmptyState, ErrorState } from "@/components/ui/states";

export default function InsuranceProvidersDirectoryPage() {
  const [searchTerm, setSearchTerm] = useState("");

  const providersQuery = useQuery({
    queryKey: ["insurance-providers-directory"],
    queryFn: insuranceService.providers,
  });

  const providers = (providersQuery.data as any)?.data ?? providersQuery.data ?? [];
  const filtered = providers.filter(
    (p: InsuranceProvider) =>
      p.name.toLowerCase().includes(searchTerm.toLowerCase()) ||
      (p.code && p.code.toLowerCase().includes(searchTerm.toLowerCase()))
  );

  return (
    <div className="mx-auto max-w-7xl space-y-6">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 border-b border-slate-200/80 pb-6">
        <div>
          <div className="inline-flex items-center gap-1.5 rounded-full bg-blue-50 px-3 py-1 text-xs font-semibold text-blue-800 border border-blue-200">
            <Building2 className="h-3.5 w-3.5 text-blue-600" />
            Accredited Insurers
          </div>
          <h1 className="mt-2 text-2xl sm:text-3xl font-extrabold text-slate-900">
            Insurance Provider Directory
          </h1>
          <p className="mt-1 text-sm text-slate-600">
            Registered health insurance organizations and third-party administrator profiles.
          </p>
        </div>

        <Link
          href="/insurance/dashboard"
          className="inline-flex items-center gap-1.5 rounded-xl border border-slate-200 bg-white px-4 py-2.5 text-xs font-semibold text-slate-700 shadow-xs hover:bg-slate-50 transition"
        >
          &larr; Back to Dashboard
        </Link>
      </div>

      {/* Search */}
      <div className="rounded-2xl border border-slate-200/80 bg-white p-4 shadow-xs">
        <div className="relative">
          <Search className="absolute left-3.5 top-1/2 -translate-y-1/2 h-4 w-4 text-slate-400" />
          <input
            type="text"
            placeholder="Search providers by organization name or regulatory code..."
            value={searchTerm}
            onChange={(e) => setSearchTerm(e.target.value)}
            className="w-full rounded-xl border border-slate-200 bg-slate-50/50 pl-10 pr-4 py-2.5 text-xs text-slate-900 placeholder:text-slate-400 focus:bg-white focus:border-emerald-500 focus:outline-none transition"
          />
        </div>
      </div>

      {/* Directory Grid */}
      {providersQuery.isLoading ? (
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
          {[1, 2, 3, 4, 5, 6].map((i) => (
            <Skeleton key={i} className="h-44 w-full rounded-2xl" />
          ))}
        </div>
      ) : filtered.length === 0 ? (
        <EmptyState
          title="No insurance providers found"
          body="No accredited insurance organizations match your query."
        />
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
          {filtered.map((provider: InsuranceProvider) => (
            <div
              key={provider.id}
              className="rounded-2xl border border-slate-200/80 bg-white p-5 shadow-xs flex flex-col justify-between space-y-3"
            >
              <div>
                <div className="flex items-center justify-between">
                  <span className="font-mono text-2xs font-bold text-slate-500 uppercase tracking-wider">
                    {provider.code || "NO CODE"}
                  </span>
                  <StatusBadge tone={provider.verificationStatus === "VERIFIED" ? "ok" : "neutral"}>
                    {provider.verificationStatus}
                  </StatusBadge>
                </div>

                <h3 className="mt-2 text-sm font-bold text-slate-900 line-clamp-1">
                  {provider.name}
                </h3>

                <div className="mt-2 space-y-1 text-2xs text-slate-500">
                  {provider.phone && (
                    <div className="flex items-center gap-1.5">
                      <Phone className="h-3 w-3 text-slate-400" />
                      <span>{provider.phone}</span>
                    </div>
                  )}
                  {provider.email && (
                    <div className="flex items-center gap-1.5">
                      <Mail className="h-3 w-3 text-slate-400" />
                      <span className="truncate">{provider.email}</span>
                    </div>
                  )}
                  {provider.website && (
                    <div className="flex items-center gap-1.5 pt-0.5">
                      <ExternalLink className="h-3 w-3 text-emerald-600" />
                      <a
                        href={provider.website}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="text-emerald-700 hover:underline truncate"
                      >
                        {provider.website}
                      </a>
                    </div>
                  )}
                </div>
              </div>

              <div className="pt-2 border-t border-slate-100 flex items-center justify-between text-2xs text-slate-500">
                <span className="font-mono">ID: {provider.id.slice(0, 8)}...</span>
                <Link
                  href={`/insurance/providers/${provider.id}`}
                  className="font-semibold text-emerald-600 hover:text-emerald-800"
                >
                  View Details &rarr;
                </Link>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
