"use client";

import Link from "next/link";
import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import {
  FileText,
  AlertCircle,
  ExternalLink,
  ShieldCheck,
  Search,
  ArrowRight,
  Info,
  Building,
  CheckCircle,
} from "lucide-react";
import { governmentService } from "@/services/government.service";
import { Verification } from "@/components/government/info";
import { Skeleton } from "@/components/ui/skeleton";
import { EmptyState, ErrorState } from "@/components/ui/states";

export default function GovernmentApplicationsPage() {
  const [search, setSearch] = useState("");

  const schemesQuery = useQuery({
    queryKey: ["government-schemes", "applications"],
    queryFn: () => governmentService.schemes({ limit: 100 }),
  });

  const schemes = schemesQuery.data?.data ?? [];
  const filteredSchemes = schemes.filter(
    (s) =>
      s.name.toLowerCase().includes(search.toLowerCase()) ||
      (s.category && s.category.toLowerCase().includes(search.toLowerCase())) ||
      (s.stateOrRegion && s.stateOrRegion.toLowerCase().includes(search.toLowerCase()))
  );

  return (
    <div className="mx-auto max-w-7xl space-y-6">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 border-b border-slate-200/80 pb-6">
        <div>
          <div className="inline-flex items-center gap-1.5 rounded-full bg-amber-50 px-3 py-1 text-xs font-semibold text-amber-800 border border-amber-200">
            <FileText className="h-3.5 w-3.5 text-amber-600" />
            Welfare Scheme Application Guidance
          </div>
          <h1 className="mt-2 text-2xl sm:text-3xl font-extrabold text-slate-900">
            Scheme Applications Workspace
          </h1>
          <p className="mt-1 text-sm text-slate-600">
            Review official application pathways, required submission protocols, and verified government portals.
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
      <div className="rounded-2xl border border-amber-300 bg-amber-50/80 p-5 text-xs text-amber-950 space-y-2">
        <div className="flex items-start gap-3">
          <AlertCircle className="h-5 w-5 text-amber-700 shrink-0 mt-0.5" />
          <div>
            <h4 className="font-bold text-sm text-amber-900">
              Scheme Application Persistence Unavailable
            </h4>
            <p className="mt-1 text-amber-900/90 leading-relaxed">
              Scheme application persistence is not available in the current API/database.
              In accordance with MediNexus AI&apos;s strict architectural safety protocol (preserving the 11 baseline Alembic migrations and preventing unauthorized database schema changes),
              MediNexus AI does not store, adjudicate, or submit citizen welfare applications.
            </p>
            <p className="mt-2 text-amber-800 font-medium">
              Citizens and beneficiaries must submit applications directly through official state/national portals (e.g. National Health Authority, state welfare portals). The catalog below outlines authoritative guidance for each configured scheme.
            </p>
          </div>
        </div>
      </div>

      {/* Filter / Search Bar */}
      <div className="rounded-2xl border border-slate-200/80 bg-white p-4 shadow-xs">
        <div className="relative">
          <Search className="absolute left-3.5 top-1/2 -translate-y-1/2 h-4 w-4 text-slate-400" />
          <input
            type="text"
            placeholder="Search scheme application procedures by name, category, or region..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            className="w-full rounded-xl border border-slate-200 bg-slate-50/50 pl-10 pr-4 py-2.5 text-xs text-slate-900 placeholder:text-slate-400 focus:bg-white focus:border-indigo-500 focus:outline-none transition"
          />
        </div>
      </div>

      {/* Scheme Application Procedures Directory */}
      <div className="space-y-4">
        {schemesQuery.isLoading ? (
          <div className="space-y-3">
            {[1, 2, 3].map((i) => (
              <Skeleton key={i} className="h-32 w-full rounded-2xl" />
            ))}
          </div>
        ) : filteredSchemes.length === 0 ? (
          <EmptyState
            title="No scheme application instructions match"
            body="Try adjusting your search criteria or review the complete schemes catalog."
          />
        ) : (
          filteredSchemes.map((scheme) => (
            <div
              key={scheme.id}
              className="rounded-2xl border border-slate-200/80 bg-white p-6 shadow-xs space-y-4"
            >
              <div className="flex flex-col sm:flex-row sm:items-start justify-between gap-3 border-b border-slate-100 pb-4">
                <div>
                  <div className="flex items-center gap-2">
                    <h3 className="text-base font-bold text-slate-900">{scheme.name}</h3>
                    <Verification status={scheme.verificationStatus} />
                  </div>
                  <p className="mt-1 text-xs text-slate-500">
                    Jurisdiction: <span className="font-semibold text-slate-700">{scheme.stateOrRegion || "National"}</span> | Target Beneficiary: <span className="font-semibold text-slate-700">{scheme.targetGroup || "General Public"}</span>
                  </p>
                </div>

                {scheme.officialReferenceUrl && (
                  <a
                    href={scheme.officialReferenceUrl}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="inline-flex items-center gap-1.5 shrink-0 rounded-xl bg-indigo-50 px-3.5 py-2 text-xs font-semibold text-indigo-700 hover:bg-indigo-100 transition"
                  >
                    <span>Official Portal</span>
                    <ExternalLink className="h-3.5 w-3.5" />
                  </a>
                )}
              </div>

              {/* Guidance Content */}
              <div className="grid grid-cols-1 md:grid-cols-2 gap-4 text-xs">
                <div className="p-4 rounded-xl border border-slate-100 bg-slate-50/60 space-y-2">
                  <h4 className="font-bold text-slate-800 flex items-center gap-1.5">
                    <Info className="h-4 w-4 text-indigo-600" />
                    Application Protocol &amp; Guidance
                  </h4>
                  <p className="text-slate-600 leading-relaxed whitespace-pre-line">
                    {scheme.applicationGuidance ||
                      "Official submission guidance has not been configured for this entry. Please consult the official reference URL above for statutory guidelines."}
                  </p>
                </div>

                <div className="p-4 rounded-xl border border-slate-100 bg-slate-50/60 space-y-2">
                  <h4 className="font-bold text-slate-800 flex items-center gap-1.5">
                    <CheckCircle className="h-4 w-4 text-emerald-600" />
                    Required Documents Checklist
                  </h4>
                  {scheme.requiredDocuments && scheme.requiredDocuments.length > 0 ? (
                    <ul className="space-y-1.5 text-slate-600">
                      {scheme.requiredDocuments.map((doc, idx) => (
                        <li key={idx} className="flex items-start gap-1.5">
                          <span className="text-emerald-600 font-bold">•</span>
                          <span>
                            <strong>{doc.name}</strong>{" "}
                            {doc.officiallyRequired ? (
                              <span className="text-2xs font-semibold text-red-600">(Mandatory)</span>
                            ) : (
                              <span className="text-2xs text-slate-400">(Optional)</span>
                            )}
                          </span>
                        </li>
                      ))}
                    </ul>
                  ) : (
                    <p className="text-slate-500 italic">No document requirements configured.</p>
                  )}
                </div>
              </div>

              <div className="flex items-center justify-between pt-2 text-2xs text-slate-400 border-t border-slate-100">
                <span>Version {scheme.version} | Scheme Status: {scheme.schemeStatus}</span>
                <Link
                  href={`/government/schemes/${scheme.id}`}
                  className="font-semibold text-indigo-600 hover:text-indigo-800"
                >
                  View Full Scheme Details &rarr;
                </Link>
              </div>
            </div>
          ))
        )}
      </div>
    </div>
  );
}
