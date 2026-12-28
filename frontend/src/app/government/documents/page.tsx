"use client";

import Link from "next/link";
import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import {
  FileCheck,
  AlertTriangle,
  FileText,
  Search,
  ExternalLink,
  ShieldCheck,
  Info,
  CheckCircle,
  XCircle,
} from "lucide-react";
import { governmentService } from "@/services/government.service";
import { Verification } from "@/components/government/info";
import { Skeleton } from "@/components/ui/skeleton";
import { EmptyState } from "@/components/ui/states";

export default function GovernmentDocumentsPage() {
  const [searchTerm, setSearchTerm] = useState("");

  const schemesQuery = useQuery({
    queryKey: ["government-schemes", "documents-workspace"],
    queryFn: () => governmentService.schemes({ limit: 100 }),
  });

  const schemes = schemesQuery.data?.data ?? [];
  const filteredSchemes = schemes.filter(
    (s) =>
      s.name.toLowerCase().includes(searchTerm.toLowerCase()) ||
      (s.requiredDocuments &&
        s.requiredDocuments.some((d) => d.name.toLowerCase().includes(searchTerm.toLowerCase())))
  );

  return (
    <div className="mx-auto max-w-7xl space-y-6">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 border-b border-slate-200/80 pb-6">
        <div>
          <div className="inline-flex items-center gap-1.5 rounded-full bg-violet-50 px-3 py-1 text-xs font-semibold text-violet-800 border border-violet-200">
            <FileCheck className="h-3.5 w-3.5 text-violet-600" />
            Document Verification Protocols
          </div>
          <h1 className="mt-2 text-2xl sm:text-3xl font-extrabold text-slate-900">
            Document Requirements &amp; Verification Guidance
          </h1>
          <p className="mt-1 text-sm text-slate-600">
            Authoritative checklists of required documentation per government healthcare scheme.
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
          <AlertTriangle className="h-5 w-5 text-amber-700 shrink-0 mt-0.5" />
          <div>
            <h4 className="font-bold text-sm text-amber-900">
              Document Upload &amp; Storage Not Connected
            </h4>
            <p className="mt-1 text-amber-900/90 leading-relaxed">
              Document upload and storage is not connected to the current backend.
              In accordance with MediNexus AI&apos;s data minimization and privacy rules, citizen documents, national identification cards, and proof-of-income certificates are never requested, uploaded, or stored in this system.
            </p>
            <p className="mt-2 text-amber-800 font-medium">
              Aadhaar numbers and sensitive documents must be presented directly to authorized government enrollment centers or verified via DigiLocker on official government portals.
            </p>
          </div>
        </div>
      </div>

      {/* Search */}
      <div className="rounded-2xl border border-slate-200/80 bg-white p-4 shadow-xs">
        <div className="relative">
          <Search className="absolute left-3.5 top-1/2 -translate-y-1/2 h-4 w-4 text-slate-400" />
          <input
            type="text"
            placeholder="Search documentation checklists by scheme name or document type..."
            value={searchTerm}
            onChange={(e) => setSearchTerm(e.target.value)}
            className="w-full rounded-xl border border-slate-200 bg-slate-50/50 pl-10 pr-4 py-2.5 text-xs text-slate-900 placeholder:text-slate-400 focus:bg-white focus:border-indigo-500 focus:outline-none transition"
          />
        </div>
      </div>

      {/* Checklists per Scheme */}
      <div className="space-y-4">
        {schemesQuery.isLoading ? (
          <div className="space-y-3">
            {[1, 2, 3].map((i) => (
              <Skeleton key={i} className="h-28 w-full rounded-2xl" />
            ))}
          </div>
        ) : filteredSchemes.length === 0 ? (
          <EmptyState
            title="No matching document checklists found"
            body="Try another search term or inspect the overall schemes catalog."
          />
        ) : (
          filteredSchemes.map((scheme) => (
            <div
              key={scheme.id}
              className="rounded-2xl border border-slate-200/80 bg-white p-6 shadow-xs space-y-4"
            >
              <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 border-b border-slate-100 pb-3">
                <div className="flex items-center gap-2">
                  <h3 className="text-sm font-bold text-slate-900">{scheme.name}</h3>
                  <Verification status={scheme.verificationStatus} />
                </div>
                <span className="text-2xs font-semibold text-slate-500">
                  {scheme.requiredDocuments?.length ?? 0} Document Requirement(s)
                </span>
              </div>

              {scheme.requiredDocuments && scheme.requiredDocuments.length > 0 ? (
                <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                  {scheme.requiredDocuments.map((doc, idx) => (
                    <div
                      key={idx}
                      className="p-3.5 rounded-xl border border-slate-100 bg-slate-50/70 text-xs space-y-1"
                    >
                      <div className="flex items-center justify-between">
                        <span className="font-bold text-slate-900">{doc.name}</span>
                        {doc.officiallyRequired ? (
                          <span className="rounded-full bg-red-50 px-2 py-0.5 text-2xs font-bold text-red-700 border border-red-200">
                            Required
                          </span>
                        ) : (
                          <span className="rounded-full bg-slate-100 px-2 py-0.5 text-2xs font-medium text-slate-600">
                            Suggested
                          </span>
                        )}
                      </div>
                      {doc.sourceReference && (
                        <p className="text-2xs text-slate-400">
                          Source: {doc.sourceReference}
                        </p>
                      )}
                    </div>
                  ))}
                </div>
              ) : (
                <p className="text-xs text-slate-500 italic">
                  No structured document requirement checklist configured for this scheme.
                </p>
              )}

              <div className="pt-2 flex justify-between items-center text-2xs text-slate-400 border-t border-slate-100">
                <span>Category: {scheme.category || "General"}</span>
                <Link
                  href={`/government/schemes/${scheme.id}`}
                  className="font-semibold text-indigo-600 hover:text-indigo-800"
                >
                  Inspect Full Guidelines &rarr;
                </Link>
              </div>
            </div>
          ))
        )}
      </div>
    </div>
  );
}
