"use client";

import Link from "next/link";
import { useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import {
  CheckCircle2,
  AlertCircle,
  HelpCircle,
  XCircle,
  FileSearch,
  ArrowRight,
  ShieldCheck,
  Info,
  RefreshCw,
} from "lucide-react";
import { governmentService, GovernmentScheme } from "@/services/government.service";
import { Verification } from "@/components/government/info";
import { Skeleton } from "@/components/ui/skeleton";
import { EmptyState, ErrorState } from "@/components/ui/states";

export default function GovernmentEligibilityStationPage() {
  const [selectedSchemeId, setSelectedSchemeId] = useState<string>("");
  const [inputs, setInputs] = useState<Record<string, string | number | boolean>>({});

  const schemesQuery = useQuery({
    queryKey: ["government-schemes", "eligibility-station"],
    queryFn: () => governmentService.schemes({ limit: 100 }),
  });

  const schemes = schemesQuery.data?.data ?? [];
  const selectedScheme = schemes.find((s) => s.id === selectedSchemeId);

  const eligibilityMutation = useMutation({
    mutationFn: () => governmentService.checkEligibility(selectedSchemeId, inputs),
  });

  const handleInputChange = (key: string, value: string | number | boolean) => {
    setInputs((prev) => ({ ...prev, [key]: value }));
  };

  const rules = Object.entries(selectedScheme?.eligibilityRules ?? {});

  return (
    <div className="mx-auto max-w-5xl space-y-6">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 border-b border-slate-200/80 pb-6">
        <div>
          <div className="inline-flex items-center gap-1.5 rounded-full bg-emerald-50 px-3 py-1 text-xs font-semibold text-emerald-800 border border-emerald-200">
            <CheckCircle2 className="h-3.5 w-3.5 text-emerald-600" />
            Decision Support &amp; Criteria Verification
          </div>
          <h1 className="mt-2 text-2xl sm:text-3xl font-extrabold text-slate-900">
            Eligibility Estimation Station
          </h1>
          <p className="mt-1 text-sm text-slate-600">
            Evaluate applicant circumstances against configured scheme criteria without storing protected health information.
          </p>
        </div>

        <Link
          href="/government/dashboard"
          className="inline-flex items-center gap-1.5 rounded-xl border border-slate-200 bg-white px-4 py-2.5 text-xs font-semibold text-slate-700 shadow-xs hover:bg-slate-50 transition"
        >
          &larr; Back to Dashboard
        </Link>
      </div>

      {/* Official Legal Advisory */}
      <div className="rounded-2xl border border-blue-200 bg-blue-50/70 p-4 text-xs text-blue-950 flex items-start gap-3">
        <Info className="h-5 w-5 text-blue-600 shrink-0 mt-0.5" />
        <div>
          <span className="font-bold">Authoritative Verification Requirement: </span>
          The eligibility estimator performs non-binding heuristic evaluation against rule schemas stored in the catalog.
          Evaluations do not constitute official approval. Real-world eligibility, benefits, and disbursements are decided exclusively by the respective government ministries.
        </div>
      </div>

      {/* Scheme Selection */}
      <div className="rounded-2xl border border-slate-200/80 bg-white p-6 shadow-xs space-y-4">
        <div>
          <label className="block text-xs font-bold uppercase tracking-wider text-slate-700 mb-1.5">
            Select Scheme for Evaluation
          </label>
          {schemesQuery.isLoading ? (
            <Skeleton className="h-10 w-full rounded-xl" />
          ) : (
            <select
              value={selectedSchemeId}
              onChange={(e) => {
                setSelectedSchemeId(e.target.value);
                setInputs({});
                eligibilityMutation.reset();
              }}
              className="w-full rounded-xl border border-slate-200 bg-slate-50/50 px-3.5 py-2.5 text-xs font-medium text-slate-900 focus:bg-white focus:border-indigo-500 focus:outline-none transition"
            >
              <option value="">-- Choose a Government Healthcare Scheme --</option>
              {schemes.map((s) => (
                <option key={s.id} value={s.id}>
                  {s.name} ({s.category || "General"} — {s.stateOrRegion || "National"})
                </option>
              ))}
            </select>
          )}
        </div>

        {selectedScheme && (
          <div className="rounded-xl border border-slate-100 bg-slate-50 p-4 text-xs space-y-2">
            <div className="flex items-center justify-between">
              <span className="font-bold text-slate-900">{selectedScheme.name}</span>
              <Verification status={selectedScheme.verificationStatus} />
            </div>
            <p className="text-slate-600 line-clamp-2">
              {selectedScheme.description || "No overview provided."}
            </p>
            <div className="text-2xs text-slate-500">
              <strong>Official Eligibility Criteria:</strong> {selectedScheme.eligibility || "Standard statutory guidelines apply."}
            </div>
          </div>
        )}
      </div>

      {/* Dynamic Rule Form */}
      {selectedScheme && (
        <div className="rounded-2xl border border-slate-200/80 bg-white p-6 shadow-xs space-y-5">
          <div>
            <h3 className="text-sm font-bold text-slate-900">
              Configured Rule Parameters ({rules.length})
            </h3>
            <p className="text-xs text-slate-500">
              Answers are evaluated ephemerally and are never stored in the database.
            </p>
          </div>

          {rules.length === 0 ? (
            <div className="rounded-xl border border-dashed border-slate-200 bg-slate-50 p-5 text-center text-xs text-slate-500">
              No structured JSON eligibility rules are configured for this scheme in the database.
              <div className="mt-1 text-2xs text-slate-400">
                You can still run evaluation to inspect general scheme guidelines.
              </div>
            </div>
          ) : (
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
              {rules.map(([key, criterion]) => (
                <div key={key} className="space-y-1">
                  <label className="block text-xs font-semibold text-slate-700">
                    {criterion.label || key}
                    {criterion.minimum !== undefined && criterion.minimum !== null && (
                      <span className="text-2xs font-normal text-slate-400 ml-1">
                        (min: {criterion.minimum})
                      </span>
                    )}
                    {criterion.maximum !== undefined && criterion.maximum !== null && (
                      <span className="text-2xs font-normal text-slate-400 ml-1">
                        (max: {criterion.maximum})
                      </span>
                    )}
                  </label>

                  {criterion.inputType === "boolean" ? (
                    <select
                      value={String(inputs[key] ?? "")}
                      onChange={(e) => handleInputChange(key, e.target.value === "true")}
                      className="w-full rounded-xl border border-slate-200 bg-slate-50/50 px-3 py-2 text-xs text-slate-900 focus:bg-white focus:border-indigo-500 focus:outline-none"
                    >
                      <option value="">-- Select --</option>
                      <option value="true">Yes / True</option>
                      <option value="false">No / False</option>
                    </select>
                  ) : criterion.inputType === "number" ? (
                    <input
                      type="number"
                      placeholder={`Enter ${criterion.label || key}`}
                      value={inputs[key] !== undefined ? String(inputs[key]) : ""}
                      onChange={(e) => handleInputChange(key, Number(e.target.value))}
                      className="w-full rounded-xl border border-slate-200 bg-slate-50/50 px-3 py-2 text-xs text-slate-900 focus:bg-white focus:border-indigo-500 focus:outline-none"
                    />
                  ) : (
                    <input
                      type="text"
                      placeholder={`Enter ${criterion.label || key}`}
                      value={inputs[key] !== undefined ? String(inputs[key]) : ""}
                      onChange={(e) => handleInputChange(key, e.target.value)}
                      className="w-full rounded-xl border border-slate-200 bg-slate-50/50 px-3 py-2 text-xs text-slate-900 focus:bg-white focus:border-indigo-500 focus:outline-none"
                    />
                  )}
                </div>
              ))}
            </div>
          )}

          <div className="pt-3 border-t border-slate-100 flex justify-end">
            <button
              type="button"
              disabled={eligibilityMutation.isPending}
              onClick={() => eligibilityMutation.mutate()}
              className="inline-flex items-center gap-1.5 rounded-xl bg-emerald-600 px-5 py-2.5 text-xs font-semibold text-white shadow-xs hover:bg-emerald-700 disabled:opacity-50 transition"
            >
              <RefreshCw
                className={`h-3.5 w-3.5 ${eligibilityMutation.isPending ? "animate-spin" : ""}`}
              />
              Evaluate Eligibility Estimate
            </button>
          </div>
        </div>
      )}

      {/* Result Display */}
      {eligibilityMutation.isSuccess && eligibilityMutation.data && (
        <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-xs space-y-4">
          <div className="flex items-center justify-between">
            <h3 className="text-sm font-bold text-slate-900">
              Informational Evaluation Result
            </h3>
            <span
              className={`rounded-full px-3 py-1 text-xs font-bold ${
                eligibilityMutation.data.result === "POTENTIALLY_ELIGIBLE"
                  ? "bg-emerald-50 text-emerald-800 border border-emerald-200"
                  : eligibilityMutation.data.result === "MORE_INFORMATION_NEEDED"
                  ? "bg-amber-50 text-amber-800 border border-amber-200"
                  : eligibilityMutation.data.result === "NOT_MATCHED"
                  ? "bg-red-50 text-red-800 border border-red-200"
                  : "bg-slate-100 text-slate-700 border border-slate-200"
              }`}
            >
              {eligibilityMutation.data.result.replace(/_/g, " ")}
            </span>
          </div>

          <div className="space-y-2">
            <h4 className="text-xs font-bold text-slate-700">Criteria Analysis:</h4>
            <ul className="space-y-1.5 text-xs text-slate-600">
              {eligibilityMutation.data.explanations.map((exp, idx) => (
                <li key={idx} className="flex items-start gap-2">
                  <span className="text-indigo-600 font-bold">•</span>
                  <span>{exp}</span>
                </li>
              ))}
            </ul>
          </div>

          <div className="pt-3 border-t border-slate-100 flex items-center justify-between text-2xs text-slate-400">
            <span>Inputs Stored: <strong>False (Privacy Enforced)</strong></span>
            <span>Official Verification Required: <strong>True</strong></span>
          </div>
        </div>
      )}
    </div>
  );
}
