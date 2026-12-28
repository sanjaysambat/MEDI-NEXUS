"use client";

import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import {
  AlertCircle,
  ArrowRight,
  BarChart3,
  Building,
  CalendarClock,
  Clock,
  FileCheck,
  FileText,
  RefreshCw,
  ShieldCheck,
} from "lucide-react";
import { insuranceService } from "@/services/insurance.service";
import { analyticsService } from "@/services/analytics.service";
import {
  PurpleRoundedBarChart,
  VioletDonutGauge,
  VioletProgressRow,
} from "@/components/charts/dashboard-visuals";
import {
  BoundaryNotice,
  EnterpriseDataTable,
  KpiCard,
  PageHeader,
  SectionCard,
  StatusPill,
  WorkspaceErrorBoundary,
  type TableColumn,
} from "@/components/ui/enterprise";

interface ClaimRow {
  id: string;
  claimRef: string;
  status: string;
  claimType: string;
  providerName: string;
  amount: number | null;
  serviceDate: string;
}

interface PreAuthRow {
  id: string;
  reference: string;
  status: string;
  procedure: string;
  hospitalName: string;
  estimatedCost: number | null;
}

function extractList(raw: unknown): Record<string, unknown>[] {
  if (Array.isArray(raw)) return raw as Record<string, unknown>[];
  if (raw && typeof raw === "object") {
    const obj = raw as Record<string, unknown>;
    if (Array.isArray(obj.items)) return obj.items as Record<string, unknown>[];
    if (Array.isArray(obj.data)) return obj.data as Record<string, unknown>[];
  }
  return [];
}

function claimTone(status: string): "ok" | "warn" | "danger" | "info" | "neutral" {
  switch (status) {
    case "APPROVED":
    case "SETTLED":
      return "ok";
    case "UNDER_REVIEW":
    case "SUBMITTED":
      return "info";
    case "ADDITIONAL_INFORMATION_REQUIRED":
    case "PENDING":
      return "warn";
    case "REJECTED":
    case "CANCELLED":
      return "danger";
    default:
      return "neutral";
  }
}

export default function InsuranceDashboardPage() {
  const summaryQuery = useQuery({
    queryKey: ["insurance-summary"],
    queryFn: insuranceService.summary,
  });

  const claimsQuery = useQuery({
    queryKey: ["insurance-claims-dashboard"],
    queryFn: insuranceService.claims,
  });

  const preauthsQuery = useQuery({
    queryKey: ["insurance-preauths-dashboard"],
    queryFn: insuranceService.preauthorizations,
  });

  const policiesQuery = useQuery({
    queryKey: ["insurance-policies-dashboard"],
    queryFn: insuranceService.policies,
  });

  const providersQuery = useQuery({
    queryKey: ["insurance-providers-dashboard"],
    queryFn: insuranceService.providers,
  });

  const analyticsQuery = useQuery({
    queryKey: ["insurance-analytics-dashboard"],
    queryFn: () => analyticsService.insuranceAnalytics(),
    retry: false,
  });

  const summary = summaryQuery.data as Record<string, unknown> | undefined;
  const rawClaims = extractList(claimsQuery.data);
  const rawPreauths = extractList(preauthsQuery.data);
  const policies = extractList(policiesQuery.data);
  const providers = extractList(providersQuery.data);

  const claims: ClaimRow[] = rawClaims.map((c, idx) => ({
    id: String(c.id ?? c.claimReference ?? c.claim_reference ?? `claim-${idx}`),
    claimRef: String(c.claimReference ?? c.claim_reference ?? c.id ?? "CLM-N/A"),
    status: String(c.status ?? "DRAFT"),
    claimType: String(c.claimType ?? c.claim_type ?? "STANDARD"),
    providerName: String(c.providerName ?? c.provider_name ?? "Insurer"),
    amount:
      c.amount !== undefined && c.amount !== null ? Number(c.amount) : null,
    serviceDate: String(c.serviceDate ?? c.service_date ?? "Not recorded"),
  }));

  const preauths: PreAuthRow[] = rawPreauths.map((p, idx) => ({
    id: String(p.id ?? p.requestReference ?? p.request_reference ?? `preauth-${idx}`),
    reference: String(
      p.requestReference ?? p.request_reference ?? p.preauthReference ?? p.preauth_reference ?? p.id ?? "PA-N/A"
    ),
    status: String(p.status ?? "SUBMITTED"),
    procedure: String(
      p.description ?? p.procedureName ?? p.procedure_name ?? p.treatment_description ?? "Scheduled Procedure",
    ),
    hospitalName: String(p.hospitalName ?? p.hospital_name ?? "Network Facility"),
    estimatedCost:
      p.amount !== undefined && p.amount !== null
        ? Number(p.amount)
        : p.estimatedCost !== undefined && p.estimatedCost !== null
          ? Number(p.estimatedCost)
          : p.estimated_cost !== undefined && p.estimated_cost !== null
            ? Number(p.estimated_cost)
            : null,
  }));

  const totalClaims = Number(
    summary?.totalClaims ??
      summary?.total_claims ??
      analyticsQuery.data?.total_claims ??
      claims.length,
  );
  const pendingClaims = Number(
    summary?.pendingClaims ??
      summary?.pending_claims ??
      claims.filter((c) =>
        ["SUBMITTED", "UNDER_REVIEW", "ADDITIONAL_INFORMATION_REQUIRED"].includes(c.status),
      ).length,
  );
  const pendingPreauths = Number(
    summary?.pendingPreauthorizations ??
      summary?.pending_preauthorizations ??
      preauths.filter((p) => ["SUBMITTED", "UNDER_REVIEW"].includes(p.status)).length,
  );
  const expiringPolicies = Number(
    summary?.expiringPolicies ?? summary?.expiring_policies_count ?? summary?.expiring_policies ?? 0,
  );
  const totalClaimedVolume = analyticsQuery.data?.total_claimed_amount ?? null;

  const isRefreshing =
    summaryQuery.isFetching || claimsQuery.isFetching || preauthsQuery.isFetching;

  const handleRefresh = () => {
    void Promise.all([
      summaryQuery.refetch(),
      claimsQuery.refetch(),
      preauthsQuery.refetch(),
      policiesQuery.refetch(),
      providersQuery.refetch(),
      analyticsQuery.refetch(),
    ]);
  };

  const claimColumns: TableColumn<ClaimRow>[] = [
    {
      key: "reference",
      header: "Claim Reference",
      render: (c) => (
        <div>
          <span className="font-mono text-xs font-bold text-slate-900">{c.claimRef}</span>
          <p className="mt-0.5 text-[11px] text-slate-500">{c.claimType}</p>
        </div>
      ),
    },
    {
      key: "provider",
      header: "Payer / Organization",
      render: (c) => <span className="text-sm text-slate-700">{c.providerName}</span>,
    },
    {
      key: "amount",
      header: "Claimed Amount",
      render: (c) => (
        <span className="font-semibold tabular-nums text-slate-900">
          {c.amount !== null ? `₹${c.amount.toLocaleString()}` : "Not specified"}
        </span>
      ),
    },
    {
      key: "serviceDate",
      header: "Date of Service",
      render: (c) => <span className="font-mono text-xs text-slate-500">{c.serviceDate}</span>,
    },
    {
      key: "status",
      header: "Adjudication Status",
      render: (c) => <StatusPill status={c.status} tone={claimTone(c.status)} />,
    },
    {
      key: "action",
      header: "Review",
      align: "right",
      render: (c) => (
        <Link
          href={`/insurance/claims/${c.id}`}
          className="inline-flex items-center gap-1 rounded-lg border border-[#C8A2FF] bg-[#FAF6FF] px-2.5 py-1.5 text-xs font-semibold text-[#4B0082] transition-colors hover:bg-[#EDE2FF]"
        >
          Adjudicate
          <ArrowRight className="h-3.5 w-3.5" />
        </Link>
      ),
    },
  ];

  const preauthColumns: TableColumn<PreAuthRow>[] = [
    {
      key: "reference",
      header: "Pre-Auth Ref",
      render: (p) => <span className="font-mono text-xs font-bold text-slate-900">{p.reference}</span>,
    },
    {
      key: "procedure",
      header: "Requested Procedure",
      render: (p) => (
        <div>
          <p className="font-medium text-slate-900">{p.procedure}</p>
          <p className="text-xs text-slate-500">{p.hospitalName}</p>
        </div>
      ),
    },
    {
      key: "cost",
      header: "Est. Cost",
      render: (p) => (
        <span className="font-semibold tabular-nums text-slate-900">
          {p.estimatedCost !== null ? `₹${p.estimatedCost.toLocaleString()}` : "Pending quote"}
        </span>
      ),
    },
    {
      key: "status",
      header: "Status",
      render: (p) => <StatusPill status={p.status} tone={claimTone(p.status)} />,
    },
  ];

  return (
    <WorkspaceErrorBoundary fallbackTitle="Insurance Command Dashboard unavailable">
      <div className="space-y-6">
        <PageHeader
          eyebrow="Payer & Adjudication Operations"
          title="Insurance Command Dashboard"
          subtitle="Live adjudication queue for reimbursement claims, prior authorizations, policy coverage verification, and payer analytics."
          actions={
            <>
              <button
                type="button"
                onClick={handleRefresh}
                disabled={isRefreshing}
                className="inline-flex items-center gap-2 rounded-lg border border-slate-200 bg-white px-3.5 py-2 text-xs font-semibold text-slate-700 shadow-xs transition-colors hover:bg-slate-50 disabled:opacity-50"
              >
                <RefreshCw className={`h-3.5 w-3.5 ${isRefreshing ? "animate-spin" : ""}`} />
                Refresh Queue
              </button>
              <Link
                href="/insurance/claims"
                className="inline-flex items-center gap-1.5 rounded-xl bg-gradient-to-r from-[#4B0082] via-[#7000D8] to-[#9400FF] px-4 py-2 text-xs font-semibold text-white shadow-[0_8px_18px_rgba(112,0,216,0.24)] transition-all hover:brightness-110"
              >
                Claims Adjudication
                <ArrowRight className="h-3.5 w-3.5" />
              </Link>
            </>
          }
        />

        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <KpiCard
            label="Total Claims"
            value={summaryQuery.isLoading ? "..." : totalClaims}
            detail={
              totalClaimedVolume !== null
                ? `₹${Number(totalClaimedVolume).toLocaleString()} cumulative volume`
                : "All persisted claim records"
            }
            icon={FileText}
            tone="info"
            href="/insurance/claims"
            loading={summaryQuery.isLoading}
          />
          <KpiCard
            label="Pending Claims"
            value={summaryQuery.isLoading ? "..." : pendingClaims}
            detail="Awaiting insurer adjudication"
            icon={Clock}
            tone={pendingClaims > 0 ? "warn" : "neutral"}
            href="/insurance/agent"
            loading={summaryQuery.isLoading}
          />
          <KpiCard
            label="Pending Pre-Auths"
            value={summaryQuery.isLoading ? "..." : pendingPreauths}
            detail="Medical necessity review"
            icon={CalendarClock}
            tone={pendingPreauths > 0 ? "info" : "neutral"}
            href="/insurance/pre-authorizations"
            loading={summaryQuery.isLoading}
          />
          <KpiCard
            label="Policies & Payers"
            value={policiesQuery.isLoading ? "..." : `${policies.length} / ${providers.length}`}
            detail={`${expiringPolicies} policies expiring within 30d`}
            icon={AlertCircle}
            tone="ok"
            href="/insurance/policies"
            loading={policiesQuery.isLoading}
          />
        </div>

        {/* Claims & Pre-Auth Visualization Strip */}
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
          <SectionCard
            className="lg:col-span-7"
            title="Claims Lifecycle Distribution"
            subtitle="Live adjudication status counts across persisted insurance claims."
          >
            <PurpleRoundedBarChart
              data={[
                { name: "Submitted", value: claims.filter((c) => c.status === "SUBMITTED").length },
                { name: "Review", value: claims.filter((c) => c.status === "UNDER_REVIEW").length },
                { name: "Approved", value: claims.filter((c) => c.status === "APPROVED").length },
                { name: "Rejected", value: claims.filter((c) => c.status === "REJECTED").length },
              ]}
              valueLabel="Claims"
              heightClass="h-44"
            />
          </SectionCard>

          <SectionCard
            className="lg:col-span-5"
            title="Pre-Authorization & Adjudication Progress"
            subtitle="Live claims clearance and prior-authorization queue ratios."
          >
            <div className="flex flex-col gap-4 sm:flex-row sm:items-center">
              <VioletDonutGauge
                percentage={
                  totalClaims > 0
                    ? (claims.filter((c) => c.status === "APPROVED").length / totalClaims) * 100
                    : 0
                }
                centerValue={totalClaims}
                centerLabel="Claims"
                size={108}
              />
              <div className="flex-1 space-y-2.5">
                <VioletProgressRow
                  label="Approved Claims"
                  valueLabel={claims.filter((c) => c.status === "APPROVED").length}
                  percentage={
                    totalClaims > 0
                      ? (claims.filter((c) => c.status === "APPROVED").length / totalClaims) * 100
                      : 0
                  }
                />
                <VioletProgressRow
                  label="Pending Pre-Auths"
                  valueLabel={pendingPreauths}
                  percentage={
                    preauths.length > 0 ? (pendingPreauths / preauths.length) * 100 : 0
                  }
                />
              </div>
            </div>
          </SectionCard>
        </div>

        <EnterpriseDataTable
          title="Claims Adjudication Queue"
          subtitle="Claims tracked via /api/v1/insurance/claims in SUBMITTED, UNDER_REVIEW, APPROVED, or REJECTED lifecycle states."
          rows={claims}
          columns={claimColumns}
          rowKey={(c) => c.id}
          loading={claimsQuery.isLoading}
          pageSize={8}
          searchPlaceholder="Search claim reference, type, or provider..."
          searchFilter={(c, q) =>
            c.claimRef.toLowerCase().includes(q) ||
            c.providerName.toLowerCase().includes(q) ||
            c.claimType.toLowerCase().includes(q)
          }
          filterOptions={[
            { label: "Submitted", value: "SUBMITTED" },
            { label: "Under Review", value: "UNDER_REVIEW" },
            { label: "Needs Info", value: "ADDITIONAL_INFORMATION_REQUIRED" },
            { label: "Approved", value: "APPROVED" },
            { label: "Rejected", value: "REJECTED" },
          ]}
          filterPredicate={(c, val) => c.status === val}
          emptyTitle="No claims in the system"
          emptyBody="No insurance claims have been drafted or submitted to the adjudication queue yet."
          headerActions={
            <Link
              href="/insurance/evidence"
              className="inline-flex items-center gap-1 rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-50"
            >
              Evidence Vault
            </Link>
          }
        />

        <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
          <EnterpriseDataTable
            title="Prior Authorizations Queue"
            subtitle="Pre-procedure hospital admission and surgery approvals."
            rows={preauths}
            columns={preauthColumns}
            rowKey={(p) => p.id}
            loading={preauthsQuery.isLoading}
            pageSize={5}
            emptyTitle="No prior authorizations"
            emptyBody="No hospital pre-authorization requests are pending review."
            headerActions={
              <Link
                href="/insurance/pre-authorizations"
                className="inline-flex items-center gap-1 rounded-xl border border-[#EDE2FF] bg-white px-3 py-1.5 text-xs font-semibold text-[#4B0082] hover:bg-[#FAF6FF]"
              >
                Open Pre-Auths
              </Link>
            }
          />

          <SectionCard
            title="Insurance Operations & Settlement Boundaries"
            subtitle="Quick access to registries plus truthful status of external insurer & clearinghouse integrations"
          >
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              <Link
                href="/insurance/policies"
                className="flex items-start gap-3 rounded-xl border border-[#EDE2FF] bg-white/85 p-3.5 transition-all hover:border-[#C8A2FF] hover:bg-[#FAF6FF]"
              >
                <ShieldCheck className="mt-0.5 h-5 w-5 shrink-0 text-[#7000D8]" />
                <div>
                  <p className="text-sm font-semibold text-[#17132B]">Insurance Policies</p>
                  <p className="text-xs text-[#6B5F8D]">Coverage terms &amp; masked IDs</p>
                </div>
              </Link>
              <Link
                href="/insurance/providers"
                className="flex items-start gap-3 rounded-xl border border-[#EDE2FF] bg-white/85 p-3.5 transition-all hover:border-[#C8A2FF] hover:bg-[#FAF6FF]"
              >
                <Building className="mt-0.5 h-5 w-5 shrink-0 text-[#9400FF]" />
                <div>
                  <p className="text-sm font-semibold text-[#17132B]">Payer Providers</p>
                  <p className="text-xs text-[#6B5F8D]">{providers.length} registered payer orgs</p>
                </div>
              </Link>
              <Link
                href="/insurance/evidence"
                className="flex items-start gap-3 rounded-xl border border-[#EDE2FF] bg-white/85 p-3.5 transition-all hover:border-[#C8A2FF] hover:bg-[#FAF6FF]"
              >
                <FileCheck className="mt-0.5 h-5 w-5 shrink-0 text-[#7000D8]" />
                <div>
                  <p className="text-sm font-semibold text-[#17132B]">Clinical Evidence</p>
                  <p className="text-xs text-[#6B5F8D]">Attached EHR &amp; billing records</p>
                </div>
              </Link>
              <Link
                href="/insurance/reports"
                className="flex items-start gap-3 rounded-xl border border-[#EDE2FF] bg-white/85 p-3.5 transition-all hover:border-[#C8A2FF] hover:bg-[#FAF6FF]"
              >
                <BarChart3 className="mt-0.5 h-5 w-5 shrink-0 text-[#4B0082]" />
                <div>
                  <p className="text-sm font-semibold text-[#17132B]">Reports &amp; Analytics</p>
                  <p className="text-xs text-[#6B5F8D]">Claims &amp; payer distributions</p>
                </div>
              </Link>
            </div>

            <div className="mt-4 space-y-2.5 border-t border-[#EDE2FF] pt-4 text-xs">
              <div className="flex items-center justify-between gap-2 rounded-xl border border-[#EDE2FF] bg-[#FAF6FF] px-3 py-2">
                <span className="font-semibold text-[#17132B]">
                  Automated Fraud/Risk Scoring:
                </span>
                <StatusPill status="Not Connected" tone="neutral" />
              </div>
              <div className="flex items-center justify-between gap-2 rounded-xl border border-[#EDE2FF] bg-[#FAF6FF] px-3 py-2">
                <span className="font-semibold text-[#17132B]">
                  Payment &amp; Clearinghouse Settlement:
                </span>
                <StatusPill status="Not Connected" tone="neutral" />
              </div>
            </div>
          </SectionCard>
        </div>

        <BoundaryNotice
          title="Payer Governance & External Clearinghouse Disclosure"
          tone="warning"
          message="Adjudication actions update persistent PostgreSQL claim and prior-authorization workflows with audit trails. Live external Payment / TPA Clearinghouse Settlement and Automated Fraud/Risk Scoring remain Not Connected in this environment."
        />
      </div>
    </WorkspaceErrorBoundary>
  );
}
