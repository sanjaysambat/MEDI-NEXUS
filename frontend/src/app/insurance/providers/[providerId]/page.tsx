"use client";

import Link from "next/link";
import { use } from "react";
import { useQuery } from "@tanstack/react-query";
import {
  Building2,
  Phone,
  Mail,
  ExternalLink,
  ShieldCheck,
  ArrowLeft,
  FileText,
} from "lucide-react";
import { insuranceService, InsuranceProvider, InsurancePolicy } from "@/services/insurance.service";
import { StatusBadge, toneFor } from "@/components/ui/badge";
import { Skeleton } from "@/components/ui/skeleton";
import { EmptyState, ErrorState } from "@/components/ui/states";

export default function InsuranceProviderDetailPage({
  params,
}: {
  params: Promise<{ providerId: string }>;
}) {
  const { providerId } = use(params);

  const providersQuery = useQuery({
    queryKey: ["insurance-providers-directory"],
    queryFn: insuranceService.providers,
  });

  const policiesQuery = useQuery({
    queryKey: ["insurance-policies-dashboard"],
    queryFn: insuranceService.policies,
  });

  const providers = (providersQuery.data as any)?.data ?? providersQuery.data ?? [];
  const provider = providers.find((p: InsuranceProvider) => p.id === providerId);

  const policies = (policiesQuery.data as any)?.items ?? (policiesQuery.data as any)?.data ?? policiesQuery.data ?? [];
  const providerPolicies = policies.filter((pol: InsurancePolicy) => pol.providerId === providerId);

  if (providersQuery.isLoading) {
    return (
      <div className="mx-auto max-w-5xl space-y-4">
        <Skeleton className="h-8 w-40" />
        <Skeleton className="h-44 w-full rounded-2xl" />
      </div>
    );
  }

  if (!provider) {
    return (
      <div className="mx-auto max-w-5xl space-y-4">
        <Link href="/insurance/providers" className="inline-flex items-center gap-1 text-xs text-slate-500 hover:text-slate-800">
          <ArrowLeft className="h-3.5 w-3.5" /> Back to Providers
        </Link>
        <EmptyState title="Insurance provider not found" body="The specified insurance provider organization does not exist." />
      </div>
    );
  }

  return (
    <div className="mx-auto max-w-5xl space-y-6">
      <Link href="/insurance/providers" className="inline-flex items-center gap-1 text-xs font-semibold text-slate-500 hover:text-slate-800">
        <ArrowLeft className="h-3.5 w-3.5" /> Back to Providers Directory
      </Link>

      {/* Provider Details Card */}
      <div className="rounded-2xl border border-slate-200/80 bg-white p-6 shadow-xs space-y-4">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 border-b border-slate-100 pb-4">
          <div>
            <div className="flex items-center gap-2">
              <span className="font-mono text-xs font-bold text-slate-400">
                {provider.code || "UNASSIGNED"}
              </span>
              <StatusBadge tone={provider.verificationStatus === "VERIFIED" ? "ok" : "neutral"}>
                {provider.verificationStatus}
              </StatusBadge>
            </div>
            <h1 className="mt-1 text-2xl font-black text-slate-900">{provider.name}</h1>
          </div>

          {provider.website && (
            <a
              href={provider.website}
              target="_blank"
              rel="noopener noreferrer"
              className="inline-flex items-center gap-1.5 rounded-xl border border-slate-200 px-3.5 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-50 transition"
            >
              <span>Visit Official Website</span>
              <ExternalLink className="h-3.5 w-3.5 text-slate-400" />
            </a>
          )}
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 text-xs">
          <div className="p-3.5 rounded-xl bg-slate-50 border border-slate-100 space-y-1">
            <span className="text-2xs font-bold uppercase tracking-wider text-slate-400">Phone Support</span>
            <p className="font-medium text-slate-800">{provider.phone || "Not specified"}</p>
          </div>
          <div className="p-3.5 rounded-xl bg-slate-50 border border-slate-100 space-y-1">
            <span className="text-2xs font-bold uppercase tracking-wider text-slate-400">Email Address</span>
            <p className="font-medium text-slate-800">{provider.email || "Not specified"}</p>
          </div>
        </div>

        {provider.address && (
          <div className="text-xs text-slate-600">
            <strong>Registered Office:</strong> {provider.address}
          </div>
        )}

        {provider.supportInformation && (
          <div className="p-4 rounded-xl bg-blue-50/50 border border-blue-100 text-xs text-blue-900 space-y-1">
            <span className="font-bold">Support &amp; TPA Guidelines:</span>
            <p className="leading-relaxed">{provider.supportInformation}</p>
          </div>
        )}
      </div>

      {/* Associated Policies */}
      <div className="rounded-2xl border border-slate-200/80 bg-white p-6 shadow-xs space-y-4">
        <div className="flex items-center justify-between">
          <div>
            <h2 className="text-base font-bold text-slate-900">Registered Policies Under This Payer</h2>
            <p className="text-xs text-slate-500">Coverage contracts matching provider ID.</p>
          </div>
          <span className="rounded-full bg-slate-100 px-2.5 py-1 text-2xs font-semibold text-slate-600">
            {providerPolicies.length} Policies
          </span>
        </div>

        {providerPolicies.length === 0 ? (
          <p className="text-xs text-slate-500 italic py-2">
            No active policy contracts are currently registered under this provider.
          </p>
        ) : (
          <div className="divide-y divide-slate-100">
            {providerPolicies.map((pol: InsurancePolicy) => (
              <div key={pol.id} className="py-3 flex items-center justify-between text-xs">
                <div>
                  <span className="font-bold text-slate-900">{pol.policyType}</span>
                  <div className="text-2xs text-slate-400 font-mono mt-0.5">
                    Ref: {pol.policyNumberReference} | Status: {pol.status}
                  </div>
                </div>
                <StatusBadge tone={toneFor(pol.status)}>{pol.status}</StatusBadge>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
