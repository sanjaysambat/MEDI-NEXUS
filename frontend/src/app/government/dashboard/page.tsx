"use client";

import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import {
  ArrowRight,
  BarChart3,
  Building2,
  CheckCircle2,
  ExternalLink,
  FileCheck,
  FileText,
  PhoneCall,
  RefreshCw,
  ShieldCheck,
  Users,
} from "lucide-react";
import { useAuthStore } from "@/store/auth-store";
import { governmentService, type GovernmentScheme } from "@/services/government.service";
import { analyticsService } from "@/services/analytics.service";
import { Verification, VerifiedAt } from "@/components/government/info";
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

export default function GovernmentDashboardPage() {
  const session = useAuthStore((state) => state.session);
  const isSystemAdmin = session?.user?.role === "SYSTEM_ADMIN";
  const includeInactive = Boolean(isSystemAdmin && !session?.user?.isDemo);

  const schemesQuery = useQuery({
    queryKey: ["government-schemes", "dashboard", includeInactive],
    queryFn: () => governmentService.schemes({ limit: 50, includeInactive }),
  });

  const hospitalsQuery = useQuery({
    queryKey: ["government-hospitals", "dashboard"],
    queryFn: () => governmentService.hospitals({ limit: 50 }),
  });

  const resourcesQuery = useQuery({
    queryKey: ["government-resources", "dashboard"],
    queryFn: () => governmentService.resources({ limit: 50 }),
  });

  const platformSummaryQuery = useQuery({
    queryKey: ["government-platform-summary"],
    queryFn: () => analyticsService.systemSummary(),
    enabled: includeInactive,
    retry: false,
  });

  const schemes = schemesQuery.data?.data ?? [];
  const hospitals = hospitalsQuery.data?.data ?? [];
  const resources = resourcesQuery.data?.data ?? [];

  const totalSchemes = schemesQuery.data?.meta?.total ?? schemes.length;
  const verifiedSchemes = schemes.filter((s) => s.verificationStatus === "VERIFIED").length;
  const totalHospitals = hospitalsQuery.data?.meta?.total ?? hospitals.length;
  const totalResources = resourcesQuery.data?.meta?.total ?? resources.length;

  const isRefreshing =
    schemesQuery.isFetching || hospitalsQuery.isFetching || resourcesQuery.isFetching;

  const handleRefresh = () => {
    void Promise.all([
      schemesQuery.refetch(),
      hospitalsQuery.refetch(),
      resourcesQuery.refetch(),
      isSystemAdmin ? platformSummaryQuery.refetch() : Promise.resolve(),
    ]);
  };

  const schemeColumns: TableColumn<GovernmentScheme>[] = [
    {
      key: "name",
      header: "Scheme Name",
      render: (scheme) => (
        <div className="min-w-[200px]">
          <p className="font-semibold text-slate-900">{scheme.name}</p>
          <p className="mt-0.5 line-clamp-1 text-xs text-slate-500">
            {scheme.description || "Official assistance scheme record"}
          </p>
        </div>
      ),
    },
    {
      key: "category",
      header: "Category & Region",
      render: (scheme) => (
        <div>
          <p className="text-xs font-semibold text-slate-800">{scheme.category || "General"}</p>
          <p className="text-xs text-slate-500">{scheme.stateOrRegion || "National"}</p>
        </div>
      ),
    },
    {
      key: "verification",
      header: "Source Freshness",
      render: (scheme) => (
        <div className="space-y-1">
          <Verification status={scheme.verificationStatus} />
          <VerifiedAt date={scheme.lastVerifiedAt} />
        </div>
      ),
    },
    {
      key: "action",
      header: "Inspect",
      align: "right",
      render: (scheme) => (
        <Link
          href={`/government/schemes/${scheme.id}`}
          className="inline-flex items-center gap-1 rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs font-semibold text-slate-700 transition-colors hover:bg-slate-50"
        >
          Details
          <ArrowRight className="h-3.5 w-3.5" />
        </Link>
      ),
    },
  ];

  const platformMetrics = platformSummaryQuery.data?.system_summary;

  return (
    <WorkspaceErrorBoundary fallbackTitle="Government Healthcare Dashboard unavailable">
      <div className="space-y-6">
        <PageHeader
          eyebrow="Public Health Registry & Program Oversight"
          title="Government Healthcare Dashboard"
          subtitle="Non-PHI public healthcare oversight: official scheme catalogs, verified government hospital registries, eligibility guidelines, and helpline advisories."
          actions={
            <>
              <button
                type="button"
                onClick={handleRefresh}
                disabled={isRefreshing}
                className="inline-flex items-center gap-2 rounded-lg border border-slate-200 bg-white px-3.5 py-2 text-xs font-semibold text-slate-700 shadow-xs transition-colors hover:bg-slate-50 disabled:opacity-50"
              >
                <RefreshCw className={`h-3.5 w-3.5 ${isRefreshing ? "animate-spin" : ""}`} />
                Refresh Catalogs
              </button>
              <Link
                href="/government/admin"
                className="inline-flex items-center gap-1.5 rounded-xl bg-gradient-to-r from-[#4B0082] via-[#7000D8] to-[#9400FF] px-4 py-2 text-xs font-semibold text-white shadow-[0_8px_18px_rgba(112,0,216,0.24)] transition-all hover:brightness-110"
              >
                Manage Catalog
                <ArrowRight className="h-3.5 w-3.5" />
              </Link>
            </>
          }
        />

        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <KpiCard
            label="Registered Schemes"
            value={schemesQuery.isLoading ? "..." : totalSchemes}
            detail={`${verifiedSchemes} verified URLs`}
            icon={ShieldCheck}
            tone="ok"
            href="/government/schemes"
            loading={schemesQuery.isLoading}
          />
          <KpiCard
            label="Public Hospitals"
            value={hospitalsQuery.isLoading ? "..." : totalHospitals}
            detail="Government facilities"
            icon={Building2}
            tone="info"
            href="/government/hospitals"
            loading={hospitalsQuery.isLoading}
          />
          <KpiCard
            label="Helplines & Resources"
            value={resourcesQuery.isLoading ? "..." : totalResources}
            detail="Official portals"
            icon={PhoneCall}
            tone="neutral"
            href="/government/providers"
            loading={resourcesQuery.isLoading}
          />
          <KpiCard
            label="Aggregate Metrics"
            value={
              platformMetrics
                ? platformMetrics.total_appointments
                : totalSchemes + totalHospitals
            }
            detail={
              platformMetrics
                ? `${platformMetrics.total_users} platform accounts`
                : "Zero patient PHI"
            }
            icon={BarChart3}
            tone="info"
            href="/government/reports"
            loading={includeInactive && platformSummaryQuery.isLoading}
          />
        </div>

        {/* Public Health Catalog Overview */}
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
          <SectionCard
            className="lg:col-span-7"
            title="Public Health Catalog Composition"
            subtitle="Live counts across registered schemes, government facilities, and official portals."
          >
            <PurpleRoundedBarChart
              data={[
                { name: "Schemes", value: totalSchemes },
                { name: "Verified", value: verifiedSchemes },
                { name: "Hospitals", value: totalHospitals },
                { name: "Resources", value: totalResources },
              ]}
              valueLabel="Entries"
              heightClass="h-44"
            />
          </SectionCard>

          <SectionCard
            className="lg:col-span-5"
            title="Scheme Verification Readiness"
            subtitle="Source-verified official program links vs. total catalog."
          >
            <div className="flex flex-col gap-4 sm:flex-row sm:items-center">
              <VioletDonutGauge
                percentage={totalSchemes > 0 ? (verifiedSchemes / totalSchemes) * 100 : 0}
                centerValue={`${totalSchemes > 0 ? Math.round((verifiedSchemes / totalSchemes) * 100) : 0}%`}
                centerLabel="Verified"
                size={104}
              />
              <div className="flex-1 space-y-2.5">
                <VioletProgressRow
                  label="Verified Schemes"
                  valueLabel={`${verifiedSchemes} / ${totalSchemes}`}
                  percentage={totalSchemes > 0 ? (verifiedSchemes / totalSchemes) * 100 : 0}
                />
                <VioletProgressRow
                  label="Public Hospitals"
                  valueLabel={totalHospitals}
                  percentage={totalHospitals > 0 ? Math.min(100, totalHospitals * 5) : 0}
                />
              </div>
            </div>
          </SectionCard>
        </div>

        <EnterpriseDataTable
          title="Registered Schemes Catalog"
          subtitle="Live program entries retrieved from PostgreSQL government_schemes with source freshness provenance."
          rows={schemes}
          columns={schemeColumns}
          rowKey={(s) => s.id}
          loading={schemesQuery.isLoading}
          pageSize={6}
          searchPlaceholder="Search scheme name, category, or region..."
          searchFilter={(s, q) =>
            s.name.toLowerCase().includes(q) ||
            (s.category || "").toLowerCase().includes(q) ||
            (s.stateOrRegion || "").toLowerCase().includes(q)
          }
          filterOptions={[
            { label: "Verified", value: "VERIFIED" },
            { label: "Needs Review", value: "NEEDS_REVIEW" },
            { label: "Unverified", value: "UNVERIFIED" },
          ]}
          filterPredicate={(s, val) => (s.verificationStatus || "UNVERIFIED") === val}
          emptyTitle="No government schemes found"
          emptyBody="No schemes are currently configured in the catalog database."
          headerActions={
            <Link
              href="/government/eligibility"
              className="inline-flex items-center gap-1 rounded-xl border border-[#EDE2FF] bg-white px-3 py-1.5 text-xs font-semibold text-[#4B0082] hover:bg-[#FAF6FF]"
            >
              Eligibility Checker
            </Link>
          }
        />

        <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
          <SectionCard
            title="National Health Helplines & Public Portals"
            subtitle="Configured advisory endpoints and official portal citations"
            actions={
              <Link
                href="/government/providers"
                className="text-xs font-semibold text-[#7000D8] hover:text-[#4B0082]"
              >
                All Hospitals &rarr;
              </Link>
            }
          >
            {resources.length === 0 ? (
              <p className="py-6 text-center text-xs text-[#6B5F8D]">
                No national helplines or advisory portals are currently recorded.
              </p>
            ) : (
              <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                {resources.slice(0, 4).map((res) => (
                  <div
                    key={res.id}
                    className="flex flex-col justify-between rounded-xl border border-[#EDE2FF] bg-[#FAF6FF] p-3.5"
                  >
                    <div>
                      <div className="flex items-center justify-between gap-2">
                        <span className="text-[11px] font-bold uppercase tracking-wider text-[#7000D8]">
                          {res.category}
                        </span>
                        <Verification status={res.verificationStatus} />
                      </div>
                      <h4 className="mt-1 line-clamp-1 text-xs font-bold text-[#17132B]">
                        {res.title}
                      </h4>
                      <p className="mt-1 line-clamp-2 text-xs text-[#6B5F8D]">
                        {res.description || "Official advisory resource."}
                      </p>
                    </div>
                    {res.officialReferenceUrl && (
                      <a
                        href={res.officialReferenceUrl}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="mt-2 inline-flex items-center gap-1 text-xs font-semibold text-[#7000D8] hover:underline"
                      >
                        Official Portal
                        <ExternalLink className="h-3 w-3" />
                      </a>
                    )}
                  </div>
                ))}
              </div>
            )}
          </SectionCard>

          <SectionCard
            title="External Agency & Enrollment Connectivity"
            subtitle="Truthful separation between public catalog tools and deferred citizen portals"
          >
            <div className="space-y-2.5 text-xs">
              <div className="flex items-center justify-between gap-2 rounded-xl border border-[#EDE2FF] bg-[#FAF6FF] p-3">
                <div className="flex items-center gap-2 font-semibold text-[#17132B]">
                  <Users className="h-4 w-4 text-[#7000D8]" />
                  Beneficiary Registry &amp; Applications
                </div>
                <StatusPill status="Backend Missing" tone="neutral" />
              </div>
              <div className="flex items-center justify-between gap-2 rounded-xl border border-[#EDE2FF] bg-[#FAF6FF] p-3">
                <div className="flex items-center gap-2 font-semibold text-[#17132B]">
                  <FileCheck className="h-4 w-4 text-[#7000D8]" />
                  External API (Aadhaar / PM-JAY / DigiLocker):
                </div>
                <StatusPill status="Not Connected" tone="neutral" />
              </div>
              <div className="flex items-center justify-between gap-2 rounded-xl border border-[#EDE2FF] bg-[#FAF6FF] p-3">
                <div className="flex items-center gap-2 font-semibold text-[#17132B]">
                  <FileText className="h-4 w-4 text-[#7000D8]" />
                  Epidemiological Outbreak Surveillance Feed
                </div>
                <StatusPill status="Backend Missing" tone="neutral" />
              </div>
            </div>
            <div className="mt-4 grid grid-cols-2 gap-2.5">
              <Link
                href="/government/eligibility"
                className="inline-flex items-center justify-center gap-1.5 rounded-xl border border-[#EDE2FF] bg-white px-3 py-2 text-xs font-semibold text-[#4B0082] hover:bg-[#FAF6FF]"
              >
                <CheckCircle2 className="h-3.5 w-3.5 text-[#7000D8]" />
                Eligibility Tool
              </Link>
              <Link
                href="/government/documents"
                className="inline-flex items-center justify-center gap-1.5 rounded-xl border border-[#EDE2FF] bg-white px-3 py-2 text-xs font-semibold text-[#4B0082] hover:bg-[#FAF6FF]"
              >
                <FileText className="h-3.5 w-3.5 text-[#9400FF]" />
                Document Rules
              </Link>
            </div>
          </SectionCard>
        </div>

        <BoundaryNotice
          title="Non-PHI Aggregation & External API Boundary"
          tone="info"
          message="This workspace enforces zero individual patient PHI exposure. External API (Aadhaar / PM-JAY / DigiLocker): Not Connected; beneficiary enrollment and scheme application submission workflows are unavailable in the 11-migration PostgreSQL baseline."
        />
      </div>
    </WorkspaceErrorBoundary>
  );
}
