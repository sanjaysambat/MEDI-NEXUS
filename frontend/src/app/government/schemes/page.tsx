"use client";

import Link from "next/link";
import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/field";
import { EmptyState, ErrorState } from "@/components/ui/states";
import { Verification, VerifiedAt } from "@/components/government/info";
import { governmentService } from "@/services/government.service";

export default function GovernmentSchemesPage() {
  const [search, setSearch] = useState("");
  const [category, setCategory] = useState("");
  const [region, setRegion] = useState("");
  const [targetGroup, setTargetGroup] = useState("");
  const [page, setPage] = useState(1);
  const query = useQuery({
    queryKey: ["government-schemes", { search, category, region, targetGroup, page }],
    queryFn: () =>
      governmentService.schemes({
        search: search || undefined,
        category: category || undefined,
        region: region || undefined,
        targetGroup: targetGroup || undefined,
        page,
        limit: 12,
      }),
  });
  if (query.error) {
    return (
      <ErrorState
        title="Scheme catalog is unavailable"
        body={query.error instanceof Error ? query.error.message : "Please try again."}
        onRetry={() => void query.refetch()}
      />
    );
  }

  const schemes = query.data?.data ?? [];
  const pageCount = Math.max(1, Math.ceil((query.data?.meta.total ?? 0) / 12));

  return (
    <div className="mx-auto max-w-6xl space-y-6">
      <header>
        <p className="text-sm font-semibold uppercase tracking-wider text-medical-700">Information catalog</p>
        <h1 className="mt-1 text-3xl font-black text-navy-900">Health schemes</h1>
        <p className="mt-2 max-w-3xl text-slate-600">
          Catalog information is informational only. Scheme rules and applications
          are governed by the official authority, not MediNexus.
        </p>
      </header>

      <section aria-label="Filter schemes" className="grid gap-3 rounded-card border border-slate-200 bg-white p-4 sm:grid-cols-2 lg:grid-cols-4">
        <label className="space-y-1 text-sm font-medium text-navy-900">
          Search
          <Input value={search} onChange={(event) => { setSearch(event.target.value); setPage(1); }} placeholder="Name or description" />
        </label>
        <label className="space-y-1 text-sm font-medium text-navy-900">
          Category
          <Input value={category} onChange={(event) => { setCategory(event.target.value); setPage(1); }} placeholder="Category" />
        </label>
        <label className="space-y-1 text-sm font-medium text-navy-900">
          State or region
          <Input value={region} onChange={(event) => { setRegion(event.target.value); setPage(1); }} placeholder="Filter by region" />
        </label>
        <label className="space-y-1 text-sm font-medium text-navy-900">
          Target group
          <Input value={targetGroup} onChange={(event) => { setTargetGroup(event.target.value); setPage(1); }} placeholder="Filter by group" />
        </label>
      </section>

      {query.isLoading ? (
        <p className="rounded-card border border-slate-200 bg-white p-6 text-slate-600" role="status">Loading scheme information…</p>
      ) : schemes.length === 0 ? (
        <EmptyState
          title="No configured schemes match"
          body="Try another search, or consult the relevant official government source."
        />
      ) : (
        <div className="grid gap-4 md:grid-cols-2">
          {schemes.map((scheme) => (
            <article key={scheme.id} className="rounded-card border border-slate-200 bg-white p-5 shadow-sm">
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div>
                  <p className="text-xs font-semibold uppercase tracking-wide text-medical-700">{scheme.category || "Category not specified"}</p>
                  <h2 className="mt-1 text-xl font-bold text-navy-900">{scheme.name}</h2>
                </div>
                <Verification status={scheme.verificationStatus} />
              </div>
              <p className="mt-3 line-clamp-3 text-sm leading-6 text-slate-600">
                {scheme.description || "No description configured."}
              </p>
              <p className="mt-3 text-sm text-slate-500">
                Region: {scheme.stateOrRegion || "Not specified"} · Target group: {scheme.targetGroup || "Not specified"}
              </p>
              <VerifiedAt date={scheme.lastVerifiedAt} />
              <Link
                href={`/government/schemes/${scheme.id}`}
                className="mt-4 inline-flex rounded-control border border-medical-200 px-4 py-2 text-sm font-semibold text-medical-800 hover:bg-medical-50"
              >
                Scheme details
              </Link>
            </article>
          ))}
        </div>
      )}
      <nav aria-label="Scheme pages" className="flex items-center justify-between">
        <p className="text-sm text-slate-600">
          {query.data?.meta.total ?? 0} catalog entries
        </p>
        <div className="flex gap-2">
          <Button variant="secondary" disabled={page <= 1} onClick={() => setPage((value) => value - 1)}>Previous</Button>
          <span className="self-center px-2 text-sm" aria-live="polite">Page {page} of {pageCount}</span>
          <Button variant="secondary" disabled={page >= pageCount} onClick={() => setPage((value) => value + 1)}>Next</Button>
        </div>
      </nav>
    </div>
  );
}
