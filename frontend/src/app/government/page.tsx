"use client";

import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { ArrowRight, Building2, BookOpenCheck, CircleHelp, Info } from "lucide-react";
import { Button } from "@/components/ui/button";
import { EmptyState, ErrorState } from "@/components/ui/states";
import { SourceLink, Verification, VerifiedAt } from "@/components/government/info";
import { governmentService } from "@/services/government.service";

const card =
  "flex h-full flex-col rounded-card border border-slate-200 bg-white p-5 shadow-sm";

export default function GovernmentHealthcarePage() {
  const schemes = useQuery({
    queryKey: ["government-schemes", "overview"],
    queryFn: () => governmentService.schemes({ limit: 5 }),
  });
  const resources = useQuery({
    queryKey: ["government-resources", "overview"],
    queryFn: () => governmentService.resources({ limit: 6 }),
  });
  if (schemes.error || resources.error) {
    const error = schemes.error ?? resources.error;
    return (
      <ErrorState
        title="Government healthcare information is unavailable"
        body={error instanceof Error ? error.message : "Please try again later."}
      />
    );
  }

  return (
    <div className="mx-auto max-w-6xl space-y-7">
      <header className="rounded-card border border-medical-100 bg-gradient-to-br from-white to-medical-50 p-6 sm:p-8">
        <p className="text-sm font-semibold uppercase tracking-wider text-medical-700">
          Government healthcare
        </p>
        <h1 className="mt-2 text-3xl font-black text-navy-900">
          Trusted information, with its source in view
        </h1>
        <p className="mt-3 max-w-3xl text-slate-600">
          Browse configured scheme information, public hospitals, and health
          resources. MediNexus provides guidance only; official authorities
          determine current benefits and eligibility.
        </p>
        <div className="mt-5 inline-flex items-center gap-2 rounded-xl border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-950">
          <Info aria-hidden className="h-5 w-5 shrink-0" />
          Informational only. Verify details with the linked official source.
        </div>
      </header>

      <section aria-label="Government healthcare areas" className="grid gap-4 md:grid-cols-3">
        <HubCard
          href="/government/schemes"
          icon={<BookOpenCheck aria-hidden />}
          title="Health schemes"
          body="Review configured descriptions, sources, verification dates, and application guidance."
          action="Browse schemes"
        />
        <HubCard
          href="/government/hospitals"
          icon={<Building2 aria-hidden />}
          title="Public hospitals"
          body="Find verified government hospitals using the existing hospital directory."
          action="Find a hospital"
        />
        <HubCard
          href="/government/eligibility"
          icon={<CircleHelp aria-hidden />}
          title="Eligibility guidance"
          body="Where an administrator has configured sourced criteria, the checker can provide a preliminary estimate. It does not store your answers."
          action="Check eligibility"
        />
      </section>

      <section className="rounded-card border border-slate-200 bg-white p-5 shadow-sm sm:p-6">
        <div className="flex flex-wrap items-end justify-between gap-3">
          <div>
            <h2 className="text-xl font-bold text-navy-900">Configured schemes</h2>
            <p className="mt-1 text-sm text-slate-600">
              No government program is assumed or added without configured data.
            </p>
          </div>
          <Link href="/government/schemes">
            <Button variant="secondary">View catalog</Button>
          </Link>
        </div>
        {schemes.isLoading ? (
          <p className="mt-5 text-sm text-slate-500">Loading scheme catalog…</p>
        ) : !schemes.data?.data.length ? (
          <div className="mt-5">
            <EmptyState
              title="No scheme information configured"
              body="This catalog has no entries yet. Check official government sources for current programs."
            />
          </div>
        ) : (
          <div className="mt-5 grid gap-3 sm:grid-cols-2">
            {schemes.data.data.map((scheme) => (
              <Link
                key={scheme.id}
                href={`/government/schemes/${scheme.id}`}
                className="rounded-xl border border-slate-200 p-4 transition hover:border-medical-300 hover:bg-medical-50/40"
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <h3 className="font-semibold text-navy-900">{scheme.name}</h3>
                  <Verification status={scheme.verificationStatus} />
                </div>
                <p className="mt-2 line-clamp-2 text-sm text-slate-600">
                  {scheme.description || "No overview has been configured."}
                </p>
              </Link>
            ))}
          </div>
        )}
      </section>

      <section className="rounded-card border border-slate-200 bg-white p-5 shadow-sm sm:p-6">
        <h2 className="text-xl font-bold text-navy-900">Healthcare resources</h2>
        {resources.isLoading ? (
          <p className="mt-4 text-sm text-slate-500">Loading configured resources…</p>
        ) : !resources.data?.data.length ? (
          <p className="mt-3 text-sm text-slate-600">
            No healthcare resources have been configured. We do not show unverified or fabricated contacts.
          </p>
        ) : (
          <div className="mt-4 grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
            {resources.data.data.map((resource) => (
              <article key={resource.id} className="rounded-xl border border-slate-200 p-4">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <h3 className="font-semibold text-navy-900">{resource.title}</h3>
                  <Verification status={resource.verificationStatus} />
                </div>
                <p className="mt-2 text-sm text-slate-600">{resource.description || resource.category}</p>
                <SourceLink url={resource.officialReferenceUrl} />
                <VerifiedAt date={resource.lastVerifiedAt} />
              </article>
            ))}
          </div>
        )}
      </section>
    </div>
  );
}

function HubCard({
  href,
  icon,
  title,
  body,
  action,
}: {
  href: string;
  icon: React.ReactNode;
  title: string;
  body: string;
  action: string;
}) {
  return (
    <Link href={href} className={`${card} transition hover:border-medical-300 hover:shadow-md`}>
      <span className="text-medical-600">{icon}</span>
      <h2 className="mt-4 text-lg font-bold text-navy-900">{title}</h2>
      <p className="mt-2 flex-1 text-sm leading-6 text-slate-600">{body}</p>
      <span className="mt-4 inline-flex items-center gap-2 text-sm font-semibold text-medical-700">
        {action} <ArrowRight aria-hidden className="h-4 w-4" />
      </span>
    </Link>
  );
}
