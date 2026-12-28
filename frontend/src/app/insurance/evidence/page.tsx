"use client";

import Link from "next/link";
import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import {
  FileCheck,
  Search,
  ShieldCheck,
  AlertTriangle,
  ArrowRight,
  Info,
  Calendar,
  Lock,
} from "lucide-react";
import { insuranceService, InsuranceClaim } from "@/services/insurance.service";
import { StatusBadge, toneFor } from "@/components/ui/badge";
import { Skeleton } from "@/components/ui/skeleton";
import { EmptyState } from "@/components/ui/states";

export default function InsuranceEvidencePage() {
  const [searchTerm, setSearchTerm] = useState("");

  const claimsQuery = useQuery({
    queryKey: ["insurance-claims-evidence"],
    queryFn: insuranceService.claims,
  });

  const claims = (claimsQuery.data as any)?.items ?? (claimsQuery.data as any)?.data ?? claimsQuery.data ?? [];
  const filtered = claims.filter((c: any) => {
    const ref = c.claim_reference || c.claimReference || "";
    const prov = c.provider_name || c.providerName || "";
    return (
      ref.toLowerCase().includes(searchTerm.toLowerCase()) ||
      prov.toLowerCase().includes(searchTerm.toLowerCase())
    );
  });

  return (
    <div className="mx-auto max-w-7xl space-y-6">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 border-b border-slate-200/80 pb-6">
        <div>
          <div className="inline-flex items-center gap-1.5 rounded-full bg-emerald-50 px-3 py-1 text-xs font-semibold text-emerald-800 border border-emerald-200">
            <FileCheck className="h-3.5 w-3.5 text-emerald-600" />
            Clinical Documentation
          </div>
          <h1 className="mt-2 text-2xl sm:text-3xl font-extrabold text-slate-900">
            Claim Evidence Verification Workspace
          </h1>
          <p className="mt-1 text-sm text-slate-600">
            Verify clinical EHR provenance, diagnostic laboratory records, and consultation linkages associated with claims.
          </p>
        </div>

        <Link
          href="/insurance/dashboard"
          className="inline-flex items-center gap-1.5 rounded-xl border border-slate-200 bg-white px-4 py-2.5 text-xs font-semibold text-slate-700 shadow-xs hover:bg-slate-50 transition"
        >
          &larr; Back to Dashboard
        </Link>
      </div>

      {/* Mandatory Architectural Notice */}
      <div className="rounded-2xl border border-amber-200 bg-amber-50/70 p-4 text-xs text-amber-950 flex items-start gap-3">
        <AlertTriangle className="h-5 w-5 text-amber-600 shrink-0 mt-0.5" />
        <div>
          <span className="font-bold">Evidence Architecture &amp; Storage Notice: </span>
          Direct citizen file upload and custom claim document storage is not connected to the current backend.
          Clinical evidence in MediNexus AI is established via authoritative cryptographic electronic health record linkages (consultation appointment UUIDs, verified laboratory test IDs, and physician prescription references).
        </div>
      </div>

      {/* Search */}
      <div className="rounded-2xl border border-slate-200/80 bg-white p-4 shadow-xs">
        <div className="relative">
          <Search className="absolute left-3.5 top-1/2 -translate-y-1/2 h-4 w-4 text-slate-400" />
          <input
            type="text"
            placeholder="Search evidence records by claim reference or payer..."
            value={searchTerm}
            onChange={(e) => setSearchTerm(e.target.value)}
            className="w-full rounded-xl border border-slate-200 bg-slate-50/50 pl-10 pr-4 py-2 text-xs text-slate-900 focus:bg-white focus:border-emerald-500 focus:outline-none transition"
          />
        </div>
      </div>

      {/* Claims Evidence Directory */}
      {claimsQuery.isLoading ? (
        <div className="space-y-3">
          {[1, 2, 3].map((i) => (
            <Skeleton key={i} className="h-32 w-full rounded-2xl" />
          ))}
        </div>
      ) : filtered.length === 0 ? (
        <EmptyState
          title="No claims matching query"
          body="No claims found with associated evidence records."
        />
      ) : (
        <div className="space-y-4">
          {filtered.map((claim: any) => (
            <div
              key={claim.id}
              className="rounded-2xl border border-slate-200/80 bg-white p-5 shadow-xs space-y-3"
            >
              <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2 border-b border-slate-100 pb-3">
                <div className="flex items-center gap-2">
                  <span className="font-mono text-xs font-bold text-slate-900">
                    {claim.claim_reference || claim.claimReference}
                  </span>
                  <StatusBadge tone={toneFor(claim.status)}>{claim.status}</StatusBadge>
                  <span className="rounded-md bg-slate-100 px-2 py-0.5 text-2xs font-semibold text-slate-600">
                    {claim.claim_type || claim.claimType}
                  </span>
                </div>
                <Link
                  href={`/insurance/claims/${claim.id}`}
                  className="inline-flex items-center gap-1 text-xs font-semibold text-emerald-600 hover:text-emerald-800"
                >
                  Inspect Claim <ArrowRight className="h-3 w-3" />
                </Link>
              </div>

              {/* Evidence Checklist Guidelines */}
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-xs">
                <div className="p-3 rounded-xl bg-slate-50 border border-slate-100 space-y-1">
                  <span className="text-2xs font-bold uppercase tracking-wider text-slate-400">
                    EHR Medical Record Linkage
                  </span>
                  <p className="font-mono text-2xs text-slate-700 truncate">
                    {claim.medical_record_id || (claim.clinical_evidence?.medical_record_id ? String(claim.clinical_evidence.medical_record_id) : "Platform Internal Reference")}
                  </p>
                </div>

                <div className="p-3 rounded-xl bg-slate-50 border border-slate-100 space-y-1">
                  <span className="text-2xs font-bold uppercase tracking-wider text-slate-400">
                    Diagnostic Lab Report Linkage
                  </span>
                  <p className="font-mono text-2xs text-slate-700 truncate">
                    {claim.diagnostic_report_id || (claim.clinical_evidence?.diagnostic_report_id ? String(claim.clinical_evidence.diagnostic_report_id) : "Linked on Adjudication")}
                  </p>
                </div>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
