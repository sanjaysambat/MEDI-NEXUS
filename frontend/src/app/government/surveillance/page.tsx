"use client";

import { useCallback, useEffect, useState } from "react";
import { Activity, Download, Info, PlusCircle, RefreshCw, ShieldAlert } from "lucide-react";
import {
  surveillanceService,
  type SurveillanceAggregate,
  type SurveillanceCaseDefinition,
  type SurveillanceSummaryExport,
} from "@/services/phase20-ops.service";
import {
  KpiCard,
  PageHeader,
  SectionCard,
  StatusPill,
  WorkspaceErrorBoundary,
} from "@/components/ui/enterprise";

const field = (obj: any, camel: string, snake: string) => obj?.[camel] ?? obj?.[snake];

export default function GovernmentDiseaseSurveillancePage() {
  const [definitions, setDefinitions] = useState<SurveillanceCaseDefinition[]>([]);
  const [aggregates, setAggregates] = useState<SurveillanceAggregate[]>([]);
  const [exportSummary, setExportSummary] = useState<SurveillanceSummaryExport | null>(null);
  const [loading, setLoading] = useState(true);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [successMsg, setSuccessMsg] = useState<string | null>(null);

  // Case definition form
  const [defCode, setDefCode] = useState("");
  const [defTitle, setDefTitle] = useState("");
  const [defCriteria, setDefCriteria] = useState("");
  const [defSeverity, setDefSeverity] = useState<"ROUTINE" | "NOTIFIABLE" | "IMMEDIATE_ALERT">("NOTIFIABLE");

  // Aggregate form
  const [hospitalId, setHospitalId] = useState("");
  const [selectedDefId, setSelectedDefId] = useState("");
  const [periodStart, setPeriodStart] = useState("");
  const [periodEnd, setPeriodEnd] = useState("");
  const [confirmedCnt, setConfirmedCnt] = useState("0");
  const [suspectedCnt, setSuspectedCnt] = useState("0");
  const [hospCnt, setHospCnt] = useState("0");

  const loadData = useCallback(async () => {
    setLoading(true);
    setErrorMsg(null);
    try {
      const [defs, aggs] = await Promise.all([
        surveillanceService.listDefinitions(),
        surveillanceService.listAggregates(),
      ]);
      setDefinitions(defs);
      setAggregates(aggs);
      if (!selectedDefId && defs.length > 0) setSelectedDefId(defs[0].id);
    } catch (err: any) {
      setErrorMsg(err?.message || "Failed to load disease surveillance data.");
    } finally {
      setLoading(false);
    }
  }, [selectedDefId]);

  useEffect(() => {
    void loadData();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const handleCreateDefinition = async (e: React.FormEvent) => {
    e.preventDefault();
    setErrorMsg(null);
    setSuccessMsg(null);
    try {
      await surveillanceService.createDefinition({
        code: defCode,
        title: defTitle,
        clinicalCriteria: defCriteria,
        icd10OrLoincCodes: [],
        severityTier: defSeverity,
      });
      setDefCode("");
      setDefTitle("");
      setDefCriteria("");
      setSuccessMsg("Epidemiological case definition published.");
      await loadData();
    } catch (err: any) {
      setErrorMsg(err?.message || "Failed to publish case definition.");
    }
  };

  const handleSubmitAggregate = async (e: React.FormEvent) => {
    e.preventDefault();
    setErrorMsg(null);
    setSuccessMsg(null);
    try {
      await surveillanceService.submitAggregate({
        hospitalId: hospitalId || undefined,
        caseDefinitionId: selectedDefId,
        reportingPeriodStart: periodStart,
        reportingPeriodEnd: periodEnd,
        confirmedCaseCount: Number(confirmedCnt) || 0,
        suspectedCaseCount: Number(suspectedCnt) || 0,
        hospitalizedCount: Number(hospCnt) || 0,
      });
      setSuccessMsg("De-identified aggregate surveillance report submitted.");
      await loadData();
    } catch (err: any) {
      setErrorMsg(err?.message || "Failed to submit aggregate counts.");
    }
  };

  const handleExport = async () => {
    setErrorMsg(null);
    try {
      const summary = await surveillanceService.exportSummary();
      setExportSummary(summary);
      setSuccessMsg("De-identified population health export generated.");
    } catch (err: any) {
      setErrorMsg(err?.message || "Export failed.");
    }
  };

  const totalConfirmed = aggregates.reduce((acc, a) => acc + Number(field(a, "confirmedCaseCount", "confirmed_case_count") || 0), 0);
  const totalSuspected = aggregates.reduce((acc, a) => acc + Number(field(a, "suspectedCaseCount", "suspected_case_count") || 0), 0);

  return (
    <WorkspaceErrorBoundary fallbackTitle="Disease Surveillance workspace encountered an unexpected error">
      <div className="space-y-6">
        <PageHeader
          eyebrow="Phase 20 • Public Health & Population Reporting"
          title="Disease Surveillance (De-Identified Aggregates)"
          subtitle="Configurable epidemiological case definitions, facility aggregate reporting with zero PII, and authorized public-health exports."
          breadcrumbs={[{ label: "Government", href: "/government/dashboard" }, { label: "Disease Surveillance" }]}
          actions={
            <div className="flex flex-wrap gap-2">
              <button
                type="button"
                onClick={() => void handleExport()}
                className="inline-flex items-center gap-2 rounded-xl bg-gradient-to-r from-[#7000D8] to-[#5600B3] px-4 py-2 text-sm font-semibold text-white"
              >
                <Download className="h-4 w-4" />
                Generate Summary Export
              </button>
              <button
                type="button"
                onClick={() => void loadData()}
                className="inline-flex items-center gap-2 rounded-xl border border-purple-200 bg-white px-4 py-2 text-sm font-semibold text-[#4B0082]"
              >
                <RefreshCw className="h-4 w-4" />
                Refresh
              </button>
            </div>
          }
        />

        <div className="flex items-start gap-2 rounded-xl border border-purple-200 bg-purple-50 px-4 py-3 text-xs text-[#3B286B]">
          <Info className="mt-0.5 h-4 w-4 shrink-0" />
          <span>
            <strong>Privacy & External Gateway Boundary:</strong> Reports contain strictly de-identified aggregate facility
            counts (zero patient PII). Automated external government public-health gateway integration (IDSP / IHIP / CDC) is
            not connected.
          </span>
        </div>

        {errorMsg && (
          <div className="flex items-start gap-2 rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">
            <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0" />
            <span>{errorMsg}</span>
          </div>
        )}
        {successMsg && (
          <div className="rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-700">
            {successMsg}
          </div>
        )}

        <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
          <KpiCard label="Case Definitions" value={definitions.length} detail="Configured epidemiological rules" icon={Activity} tone="info" />
          <KpiCard label="Confirmed Cases" value={totalConfirmed} detail="Aggregate across periods" icon={Activity} tone="warn" />
          <KpiCard label="Suspected Cases" value={totalSuspected} detail="Under epidemiological review" icon={Activity} tone="neutral" />
        </div>

        <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
          <SectionCard title="Publish Case Definition" subtitle="Requires System Admin or Clinical Quality Admin">
            <form onSubmit={handleCreateDefinition} className="space-y-3">
              <div className="grid grid-cols-2 gap-3">
                <input required placeholder="Code (e.g. DENGUE_SARI)" value={defCode} onChange={(e) => setDefCode(e.target.value)} className="rounded-xl border border-purple-200 px-3 py-2 text-sm" />
                <select value={defSeverity} onChange={(e) => setDefSeverity(e.target.value as any)} className="rounded-xl border border-purple-200 px-3 py-2 text-sm">
                  <option value="ROUTINE">ROUTINE</option>
                  <option value="NOTIFIABLE">NOTIFIABLE</option>
                  <option value="IMMEDIATE_ALERT">IMMEDIATE_ALERT</option>
                </select>
              </div>
              <input required placeholder="Title" value={defTitle} onChange={(e) => setDefTitle(e.target.value)} className="w-full rounded-xl border border-purple-200 px-3 py-2 text-sm" />
              <textarea required placeholder="Clinical & diagnostic case criteria" value={defCriteria} onChange={(e) => setDefCriteria(e.target.value)} className="w-full rounded-xl border border-purple-200 px-3 py-2 text-sm" />
              <button type="submit" className="inline-flex items-center gap-2 rounded-xl bg-[#7000D8] px-4 py-2 text-sm font-semibold text-white">
                <PlusCircle className="h-4 w-4" />
                Save Case Definition
              </button>
            </form>
          </SectionCard>

          <SectionCard title="Submit De-Identified Aggregate" subtitle="Zero patient identifiers permitted">
            <form onSubmit={handleSubmitAggregate} className="space-y-3">
              <select required value={selectedDefId} onChange={(e) => setSelectedDefId(e.target.value)} className="w-full rounded-xl border border-purple-200 px-3 py-2 text-sm">
                <option value="">Select Case Definition</option>
                {definitions.map((d) => (
                  <option key={d.id} value={d.id}>
                    {d.code} — {d.title}
                  </option>
                ))}
              </select>
              <input placeholder="Hospital UUID (optional for facility admins)" value={hospitalId} onChange={(e) => setHospitalId(e.target.value)} className="w-full rounded-xl border border-purple-200 px-3 py-2 text-sm" />
              <div className="grid grid-cols-2 gap-3">
                <input required type="date" value={periodStart} onChange={(e) => setPeriodStart(e.target.value)} className="rounded-xl border border-purple-200 px-3 py-2 text-sm" />
                <input required type="date" value={periodEnd} onChange={(e) => setPeriodEnd(e.target.value)} className="rounded-xl border border-purple-200 px-3 py-2 text-sm" />
              </div>
              <div className="grid grid-cols-3 gap-3">
                <input type="number" min={0} placeholder="Confirmed" value={confirmedCnt} onChange={(e) => setConfirmedCnt(e.target.value)} className="rounded-xl border border-purple-200 px-3 py-2 text-sm" />
                <input type="number" min={0} placeholder="Suspected" value={suspectedCnt} onChange={(e) => setSuspectedCnt(e.target.value)} className="rounded-xl border border-purple-200 px-3 py-2 text-sm" />
                <input type="number" min={0} placeholder="Hospitalized" value={hospCnt} onChange={(e) => setHospCnt(e.target.value)} className="rounded-xl border border-purple-200 px-3 py-2 text-sm" />
              </div>
              <button type="submit" className="inline-flex items-center gap-2 rounded-xl bg-[#7000D8] px-4 py-2 text-sm font-semibold text-white">
                Submit Aggregate Report
              </button>
            </form>
          </SectionCard>
        </div>

        <SectionCard title="Aggregate Surveillance Reports" subtitle="Facility period reporting without patient PII">
          {exportSummary && (
            <div className="mb-4 rounded-xl border border-emerald-200 bg-emerald-50 p-3 text-xs text-emerald-900">
              Export Snapshot: {field(exportSummary, "totalReports", "total_reports")} reports •{" "}
              {field(exportSummary, "totalConfirmedCases", "total_confirmed_cases")} confirmed • External Gateway Connected:{" "}
              {String(field(exportSummary, "externalGatewayConnected", "external_gateway_connected") ?? false)}
            </div>
          )}
          {loading ? (
            <p className="text-sm text-[#6B5B8E]">Loading surveillance aggregates...</p>
          ) : aggregates.length === 0 ? (
            <p className="text-sm text-[#6B5B8E]">No aggregate surveillance reports submitted yet.</p>
          ) : (
            <div className="space-y-2.5">
              {aggregates.map((a) => (
                <div key={a.id} className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-purple-100 bg-purple-50/40 p-3.5 text-xs">
                  <div>
                    <p className="font-semibold text-[#17132B]">
                      {field(a, "reportingPeriodStart", "reporting_period_start")} → {field(a, "reportingPeriodEnd", "reporting_period_end")}
                    </p>
                    <p className="text-[#5F5282]">
                      Confirmed: {field(a, "confirmedCaseCount", "confirmed_case_count")} • Suspected:{" "}
                      {field(a, "suspectedCaseCount", "suspected_case_count")} • Hospitalized:{" "}
                      {field(a, "hospitalizedCount", "hospitalized_count")}
                    </p>
                  </div>
                  <StatusPill status={field(a, "deidentificationStatus", "deidentification_status") || "DEIDENTIFIED_AGGREGATE_ONLY"} tone="ok" />
                </div>
              ))}
            </div>
          )}
        </SectionCard>
      </div>
    </WorkspaceErrorBoundary>
  );
}
