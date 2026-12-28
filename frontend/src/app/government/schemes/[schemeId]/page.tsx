"use client";

import Link from "next/link";
import { use, useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { governmentService } from "@/services/government.service";
import { Button } from "@/components/ui/button";
import { Input, Select } from "@/components/ui/field";
import { ErrorState } from "@/components/ui/states";
import { Verification, SourceLink, VerifiedAt } from "@/components/government/info";

export default function GovernmentSchemeDetailPage({
  params,
}: {
  params: Promise<{ schemeId: string }>;
}) {
  const { schemeId } = use(params);
  const [inputs, setInputs] = useState<Record<string, string | number | boolean>>({});
  const scheme = useQuery({
    queryKey: ["government-scheme", schemeId],
    queryFn: () => governmentService.scheme(schemeId),
  });
  const revisions = useQuery({
    queryKey: ["government-scheme-revisions", schemeId],
    queryFn: () => governmentService.revisions(schemeId),
    enabled: scheme.isSuccess,
  });
  const eligibility = useMutation({
    mutationFn: () => governmentService.checkEligibility(schemeId, inputs),
  });

  if (scheme.error) {
    return (
      <ErrorState
        title="Scheme information is unavailable"
        body={scheme.error instanceof Error ? scheme.error.message : "Please try again."}
        onRetry={() => void scheme.refetch()}
      />
    );
  }
  if (scheme.isLoading || !scheme.data) {
    return <p role="status" className="p-6 text-slate-600">Loading scheme details…</p>;
  }
  const item = scheme.data;
  const rules = Object.entries(item.eligibilityRules ?? {});
  const eligibleDocs = item.requiredDocuments ?? [];

  return (
    <div className="mx-auto max-w-5xl space-y-6">
      <Link href="/government/schemes" className="text-sm font-semibold text-medical-700 underline">← Back to schemes</Link>
      <header className="rounded-card border border-slate-200 bg-white p-6 shadow-sm sm:p-8">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div>
            <p className="text-sm font-semibold uppercase tracking-wide text-medical-700">{item.category || "Government scheme information"}</p>
            <h1 className="mt-1 text-3xl font-black text-navy-900">{item.name}</h1>
          </div>
          <Verification status={item.verificationStatus} />
        </div>
        <p className="mt-4 leading-7 text-slate-700">{item.description || "No overview has been configured."}</p>
        <SourceLink url={item.officialReferenceUrl} />
        <VerifiedAt date={item.lastVerifiedAt} />
        <p className="mt-1 text-xs text-slate-500">Catalog version {item.version}{item.effectiveDate ? ` · Effective ${item.effectiveDate}` : ""}</p>
        {item.verificationStatus !== "VERIFIED" && (
          <p role="note" className="mt-4 rounded-xl border border-amber-200 bg-amber-50 p-3 text-sm text-amber-950">
            This information is not marked as currently verified. Confirm details with the official authority before relying on it.
          </p>
        )}
      </header>

      <div className="grid gap-5 lg:grid-cols-2">
        <InfoSection title="Who it is for">
          <p>{item.targetGroup || "No target group information configured."}</p>
          <p className="mt-2"><strong>Region:</strong> {item.stateOrRegion || "Not specified"}</p>
          <p className="mt-2"><strong>Eligibility information:</strong> {item.eligibility || "Not configured"}</p>
        </InfoSection>
        <InfoSection title="Benefits">
          <p>{item.benefits || "No benefit details have been configured."}</p>
        </InfoSection>
        <InfoSection title="Document information">
          {eligibleDocs.length ? (
            <ul className="list-disc space-y-2 pl-5">
              {eligibleDocs.map((doc, index) => (
                <li key={`${doc.name}-${index}`}>
                  {doc.name} — {doc.officiallyRequired ? "Configured as officially required" : "Suggested information only"}
                  {doc.sourceReference && <span className="block text-xs text-slate-500">Source: {doc.sourceReference}</span>}
                </li>
              ))}
            </ul>
          ) : (
            <p>No document checklist has been configured.</p>
          )}
          <p className="mt-3 text-xs text-slate-500">
            Documents are not uploaded or stored here. Check official instructions before preparing or submitting documents.
          </p>
        </InfoSection>
        <InfoSection title="How to apply">
          <p className="whitespace-pre-wrap">{item.applicationGuidance || "No application guidance has been configured."}</p>
          <p className="mt-3 text-sm font-semibold text-amber-900">
            MediNexus does not submit or track applications for this scheme.
          </p>
          <SourceLink url={item.officialReferenceUrl} />
        </InfoSection>
      </div>

      <section className="rounded-card border border-slate-200 bg-white p-5 shadow-sm sm:p-6">
        <h2 className="text-xl font-bold text-navy-900">Preliminary information check</h2>
        <p className="mt-2 text-sm text-slate-600">
          This check uses only administrator-configured criteria. Answers are sent only to evaluate this request and are not saved.
          The result is not an official eligibility decision.
        </p>
        {rules.length === 0 ? (
          <p className="mt-4 rounded-xl bg-slate-50 p-4 text-sm text-slate-700">
            No structured criteria are configured. Please use the official source for eligibility information.
          </p>
        ) : (
          <form
            className="mt-5 space-y-4"
            onSubmit={(event) => { event.preventDefault(); eligibility.mutate(); }}
          >
            <div className="grid gap-4 sm:grid-cols-2">
              {rules.map(([key, rule]) => (
                <label key={key} className="space-y-1 text-sm font-medium text-navy-900">
                  {rule.label}
                  {rule.inputType === "boolean" ? (
                    <Select
                      value={inputs[key] === true ? "true" : inputs[key] === false ? "false" : ""}
                      onChange={(event) => setInputs((current) => ({
                        ...current,
                        [key]: event.target.value === "true",
                      }))}
                    >
                      <option value="">Choose…</option>
                      <option value="true">Yes</option>
                      <option value="false">No</option>
                    </Select>
                  ) : rule.allowedValues?.length ? (
                    <Select
                      value={String(inputs[key] ?? "")}
                      onChange={(event) => setInputs((current) => ({
                        ...current,
                        [key]: rule.inputType === "number" ? Number(event.target.value) : event.target.value,
                      }))}
                    >
                      <option value="">Choose…</option>
                      {rule.allowedValues.map((value) => (
                        <option key={String(value)} value={String(value)}>{String(value)}</option>
                      ))}
                    </Select>
                  ) : (
                    <Input
                      type={rule.inputType === "number" ? "number" : "text"}
                      min={rule.minimum ?? undefined}
                      max={rule.maximum ?? undefined}
                      value={String(inputs[key] ?? "")}
                      onChange={(event) => setInputs((current) => ({
                        ...current,
                        [key]: rule.inputType === "number" && event.target.value !== ""
                          ? Number(event.target.value)
                          : event.target.value,
                      }))}
                    />
                  )}
                </label>
              ))}
            </div>
            <Button type="submit" isLoading={eligibility.isPending}>Check configured criteria</Button>
            {eligibility.error && (
              <p role="alert" className="text-sm text-red-700">
                {eligibility.error instanceof Error ? eligibility.error.message : "The check failed. Please retry."}
              </p>
            )}
            {eligibility.data && (
              <div role="status" className="rounded-xl border border-medical-100 bg-medical-50 p-4">
                <h3 className="font-semibold text-navy-900">{resultLabel(eligibility.data.result)}</h3>
                <ul className="mt-2 list-disc space-y-1 pl-5 text-sm text-slate-700">
                  {eligibility.data.explanations.map((explanation, index) => <li key={index}>{explanation}</li>)}
                </ul>
                <p className="mt-3 text-sm font-semibold text-amber-900">
                  Official verification is still required. This is not a determination of eligibility.
                </p>
              </div>
            )}
          </form>
        )}
      </section>

      <section className="rounded-card border border-slate-200 bg-white p-5 shadow-sm">
        <h2 className="text-lg font-bold text-navy-900">Information history</h2>
        <p className="mt-1 text-sm text-slate-600">Version history is retained when catalog information changes.</p>
        {revisions.isLoading ? (
          <p className="mt-3 text-sm text-slate-500">Loading version history…</p>
        ) : revisions.error ? (
          <p role="alert" className="mt-3 text-sm text-red-700">Version history could not be loaded.</p>
        ) : (
          <ol className="mt-3 space-y-2">
            {revisions.data?.map((revision) => (
              <li key={revision.version} className="flex flex-wrap justify-between gap-2 rounded-lg bg-slate-50 p-3 text-sm">
                <span className="font-medium">Version {revision.version}</span>
                <span className="text-slate-600">{new Date(revision.createdAt).toLocaleString()}</span>
                {revision.effectiveDate && <span className="text-slate-600">Effective {revision.effectiveDate}</span>}
              </li>
            ))}
          </ol>
        )}
      </section>
    </div>
  );
}

function InfoSection({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <section className="rounded-card border border-slate-200 bg-white p-5 shadow-sm">
      <h2 className="mb-3 text-lg font-bold text-navy-900">{title}</h2>
      <div className="whitespace-pre-wrap text-sm leading-6 text-slate-700">{children}</div>
    </section>
  );
}

function resultLabel(result: string) {
  return {
    POTENTIALLY_ELIGIBLE: "Potentially matches configured criteria",
    MORE_INFORMATION_NEEDED: "More information is needed",
    NOT_MATCHED: "Does not match one or more configured criteria",
    RULES_NOT_CONFIGURED: "Structured criteria are not configured",
  }[result] ?? "Informational check complete";
}
