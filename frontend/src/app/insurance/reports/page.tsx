"use client";

import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import {
  BarChart3,
  PieChart,
  ShieldCheck,
  FileText,
  AlertTriangle,
  Info,
  Clock,
  Layers,
  CheckCircle2,
  XCircle,
} from "lucide-react";
import { insuranceService } from "@/services/insurance.service";
import { analyticsService } from "@/services/analytics.service";
import { Skeleton } from "@/components/ui/skeleton";

export default function InsuranceReportsPage() {
  const analyticsQuery = useQuery({
    queryKey: ["insurance-analytics-reports"],
    queryFn: () => analyticsService.insuranceAnalytics(),
    retry: false,
  });

  const summaryQuery = useQuery({
    queryKey: ["insurance-summary-reports"],
    queryFn: insuranceService.summary,
  });

  const claimsQuery = useQuery({
    queryKey: ["insurance-claims-reports"],
    queryFn: insuranceService.claims,
  });

  const policiesQuery = useQuery({
    queryKey: ["insurance-policies-reports"],
    queryFn: insuranceService.policies,
  });

  const claims = (claimsQuery.data as any)?.items ?? (claimsQuery.data as any)?.data ?? claimsQuery.data ?? [];
  const policies = (policiesQuery.data as any)?.items ?? (policiesQuery.data as any)?.data ?? policiesQuery.data ?? [];
  const analyticsData = analyticsQuery.data;

  // Prefer full-table backend status counts when available, fallback to loaded claims
  const claimStatusCounts: Record<string, number> = {
    DRAFT: analyticsData?.claims_by_status?.DRAFT ?? 0,
    SUBMITTED: analyticsData?.claims_by_status?.SUBMITTED ?? 0,
    UNDER_REVIEW: analyticsData?.claims_by_status?.UNDER_REVIEW ?? 0,
    ADDITIONAL_INFORMATION_REQUIRED: analyticsData?.claims_by_status?.ADDITIONAL_INFORMATION_REQUIRED ?? 0,
    APPROVED: analyticsData?.claims_by_status?.APPROVED ?? 0,
    REJECTED: analyticsData?.claims_by_status?.REJECTED ?? 0,
    SETTLED: analyticsData?.claims_by_status?.SETTLED ?? 0,
    CANCELLED: analyticsData?.claims_by_status?.CANCELLED ?? 0,
  };

  const claimTypeCounts: Record<string, number> = {
    CASHLESS: 0,
    REIMBURSEMENT: 0,
    PHARMACY: 0,
  };

  if (!analyticsData?.claims_by_status) {
    claims.forEach((c: any) => {
      const st = c.status || "DRAFT";
      claimStatusCounts[st] = (claimStatusCounts[st] || 0) + 1;
    });
  }

  claims.forEach((c: any) => {
    const ct = c.claim_type || c.claimType || "REIMBURSEMENT";
    claimTypeCounts[ct] = (claimTypeCounts[ct] || 0) + 1;
  });

  const totalClaimsDisplay = analyticsData?.total_claims ?? claims.length;

  return (
    <div className="mx-auto max-w-7xl space-y-6">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 border-b border-slate-200/80 pb-6">
        <div>
          <div className="inline-flex items-center gap-1.5 rounded-full bg-slate-100 px-3 py-1 text-xs font-semibold text-slate-800 border border-slate-300">
            <BarChart3 className="h-3.5 w-3.5 text-slate-600" />
            Operations Analytics
          </div>
          <h1 className="mt-2 text-2xl sm:text-3xl font-extrabold text-slate-900">
            Insurance &amp; Claims Analytics Reporting
          </h1>
          <p className="mt-1 text-sm text-slate-600">
            Empirical lifecycle metrics derived directly from verified platform claim records.
          </p>
        </div>

        <Link
          href="/insurance/dashboard"
          className="inline-flex items-center gap-1.5 rounded-xl border border-slate-200 bg-white px-4 py-2.5 text-xs font-semibold text-slate-700 shadow-xs hover:bg-slate-50 transition"
        >
          &larr; Back to Dashboard
        </Link>
      </div>

      {/* Mandatory Empirical Reporting Notice */}
      <div className="rounded-2xl border border-slate-200 bg-white p-4 text-xs text-slate-700 flex items-start gap-3 shadow-xs">
        <Info className="h-5 w-5 text-emerald-600 shrink-0 mt-0.5" />
        <div>
          <span className="font-bold text-slate-900">Empirical Integrity Rule: </span>
          All metrics presented below are computed strictly from authentic database records in PostgreSQL <code className="font-mono text-2xs">insurance_claims</code> and <code className="font-mono text-2xs">insurance_policies</code> tables.
          MediNexus AI does not synthesize simulated financial savings, fake fraud scores, or speculative payment forecasts.
        </div>
      </div>

      {/* Total Empirical Volume Summary Banner */}
      {analyticsData && (
        <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
          <div className="rounded-2xl border border-slate-200 bg-white p-4 shadow-xs">
            <span className="text-xs font-semibold uppercase text-slate-500">Total PostgreSQL Claims</span>
            <p className="mt-1 text-2xl font-black text-slate-900">{analyticsData.total_claims}</p>
          </div>
          <div className="rounded-2xl border border-slate-200 bg-white p-4 shadow-xs">
            <span className="text-xs font-semibold uppercase text-slate-500">Claimed Volume (INR)</span>
            <p className="mt-1 text-2xl font-black text-emerald-700">
              ₹{Number(analyticsData.total_claimed_amount || 0).toLocaleString()}
            </p>
          </div>
          <div className="rounded-2xl border border-slate-200 bg-white p-4 shadow-xs">
            <span className="text-xs font-semibold uppercase text-slate-500">Pre-Authorizations</span>
            <p className="mt-1 text-2xl font-black text-purple-700">
              {analyticsData.pre_authorizations_total}
            </p>
          </div>
        </div>
      )}

      {/* Charts / Distribution Grid */}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
        {/* Claims Status Breakdown */}
        <div className="rounded-2xl border border-slate-200/80 bg-white p-6 shadow-xs space-y-4">
          <div className="flex items-center justify-between">
            <h3 className="text-sm font-bold text-slate-900 flex items-center gap-2">
              <FileText className="h-4 w-4 text-emerald-600" />
              Claims Adjudication Status Distribution
            </h3>
            <span className="text-2xs text-slate-400">Total: {totalClaimsDisplay}</span>
          </div>

          <div className="space-y-3 pt-2">
            {Object.entries(claimStatusCounts).map(([status, count]) => {
              const pct = totalClaimsDisplay > 0 ? Math.round((count / totalClaimsDisplay) * 100) : 0;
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
                        status === "APPROVED" || status === "SETTLED"
                          ? "bg-emerald-500"
                          : status === "REJECTED" || status === "CANCELLED"
                          ? "bg-red-400"
                          : status === "UNDER_REVIEW" || status === "SUBMITTED"
                          ? "bg-amber-500"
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

        {/* Claim Types Breakdown */}
        <div className="rounded-2xl border border-slate-200/80 bg-white p-6 shadow-xs space-y-4">
          <div className="flex items-center justify-between">
            <h3 className="text-sm font-bold text-slate-900 flex items-center gap-2">
              <Layers className="h-4 w-4 text-indigo-600" />
              Claim Types Breakdown
            </h3>
            <span className="text-2xs text-slate-400">Types: 3</span>
          </div>

          <div className="space-y-3 pt-2">
            {Object.entries(claimTypeCounts).map(([type, count]) => {
              const pct = claims.length > 0 ? Math.round((count / claims.length) * 100) : 0;
              return (
                <div key={type} className="space-y-1">
                  <div className="flex justify-between text-xs font-semibold">
                    <span className="text-slate-700">{type}</span>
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
            })}
          </div>
        </div>
      </div>
    </div>
  );
}
