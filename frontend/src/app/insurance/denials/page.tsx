"use client";

import { useCallback, useEffect, useState } from "react";
import { AlertOctagon, CheckCircle2, RefreshCw, ShieldAlert } from "lucide-react";
import {
  denialService,
  type DenialAnalytics,
  type InsuranceDenial,
} from "@/services/phase20-ops.service";
import { insuranceService, type InsuranceClaim } from "@/services/insurance.service";
import { documentsService, type VaultDocument } from "@/services/documents.service";
import {
  KpiCard,
  PageHeader,
  SectionCard,
  StatusPill,
  WorkspaceErrorBoundary,
} from "@/components/ui/enterprise";

const field = (obj: any, camel: string, snake: string) => obj?.[camel] ?? obj?.[snake];

export default function InsuranceDenialsPage() {
  const [denials, setDenials] = useState<InsuranceDenial[]>([]);
  const [claims, setClaims] = useState<InsuranceClaim[]>([]);
  const [vaultDocs, setVaultDocs] = useState<VaultDocument[]>([]);
  const [analytics, setAnalytics] = useState<DenialAnalytics | null>(null);
  const [loading, setLoading] = useState(true);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [successMsg, setSuccessMsg] = useState<string | null>(null);

  // Record denial form
  const [claimId, setClaimId] = useState("");
  const [category, setCategory] = useState("CODING_ERROR");
  const [denialCode, setDenialCode] = useState("CO-16");
  const [reason, setReason] = useState("");
  const [deniedAmount, setDeniedAmount] = useState("2500.00");
  const [deadline, setDeadline] = useState("");

  // Appeal notes
  const [appealNote, setAppealNote] = useState("");
  const [docIdsText, setDocIdsText] = useState("");

  const loadData = useCallback(async () => {
    setLoading(true);
    setErrorMsg(null);
    try {
      const [list, stats, claimsList, docsList] = await Promise.all([
        denialService.listDenials(),
        denialService.analytics(),
        insuranceService.claims().catch(() => [] as InsuranceClaim[]),
        documentsService.list().catch(() => [] as VaultDocument[]),
      ]);
      setDenials(list);
      setAnalytics(stats);
      setClaims(claimsList);
      setVaultDocs(docsList);
    } catch (err: any) {
      setErrorMsg(err?.message || "Failed to load claim denials.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  const handleRecordDenial = async (e: React.FormEvent) => {
    e.preventDefault();
    setErrorMsg(null);
    setSuccessMsg(null);
    try {
      await denialService.createDenial({
        claimId,
        denialCategory: category,
        denialCode,
        denialReason: reason,
        deniedAmount,
        followUpDeadline: deadline || undefined,
      });
      setReason("");
      setSuccessMsg("Claim denial recorded and synced with claim timeline.");
      await loadData();
    } catch (err: any) {
      setErrorMsg(err?.message || "Failed to record claim denial.");
    }
  };

  const handleAppeal = async (d: InsuranceDenial, resubmit: boolean) => {
    setErrorMsg(null);
    try {
      await denialService.appealDenial(d.id, {
        appealJustification: appealNote || "Clinical justification and supporting evidence attached.",
        supportingDocumentIds: docIdsText
          .split(",")
          .map((s) => s.trim())
          .filter(Boolean),
        resubmitClaim: resubmit,
        expectedVersion: d.version,
      });
      setSuccessMsg(resubmit ? "Denial resubmitted for payer review." : "Appeal submitted.");
      await loadData();
    } catch (err: any) {
      setErrorMsg(err?.message || "Appeal submission failed.");
    }
  };

  const handleResolve = async (d: InsuranceDenial, resolution: "OVERTURNED" | "WRITTEN_OFF") => {
    setErrorMsg(null);
    try {
      await denialService.resolveDenial(d.id, resolution);
      setSuccessMsg(`Denial marked ${resolution}.`);
      await loadData();
    } catch (err: any) {
      setErrorMsg(err?.message || "Failed to resolve denial.");
    }
  };

  return (
    <WorkspaceErrorBoundary fallbackTitle="Insurance Denial Management encountered an unexpected error">
      <div className="space-y-6">
        <PageHeader
          eyebrow="Phase 20 • Revenue Protection"
          title="Insurance Denial Management & Appeals"
          subtitle="Classify payer denials, attach MedicalDocument evidence, manage appeal deadlines & resubmissions, and track real recovery."
          breadcrumbs={[{ label: "Insurance", href: "/insurance/dashboard" }, { label: "Denials" }]}
          actions={
            <button
              type="button"
              onClick={() => void loadData()}
              className="inline-flex items-center gap-2 rounded-xl border border-purple-200 bg-white px-4 py-2 text-sm font-semibold text-[#4B0082]"
            >
              <RefreshCw className="h-4 w-4" />
              Refresh
            </button>
          }
        />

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

        <div className="grid grid-cols-1 gap-4 sm:grid-cols-4">
          <KpiCard
            label="Total Denials"
            value={field(analytics, "totalDenials", "total_denials") ?? denials.length}
            detail="Persisted denial records"
            icon={AlertOctagon}
            tone="info"
          />
          <KpiCard
            label="Open / Overdue"
            value={field(analytics, "openCount", "open_count") ?? 0}
            detail={`${field(analytics, "overdueFollowups", "overdue_followups") ?? 0} overdue follow-ups`}
            icon={AlertOctagon}
            tone="warn"
          />
          <KpiCard
            label="Denied Amount"
            value={`₹${field(analytics, "totalDeniedAmount", "total_denied_amount") ?? "0.00"}`}
            detail="Total contested"
            icon={AlertOctagon}
            tone="danger"
          />
          <KpiCard
            label="Recovered Amount"
            value={`₹${field(analytics, "recoveredAmount", "recovered_amount") ?? "0.00"}`}
            detail={`${field(analytics, "overturnedCount", "overturned_count") ?? 0} overturned`}
            icon={CheckCircle2}
            tone="ok"
          />
        </div>

        <SectionCard title="Record Claim Denial" subtitle="Classifies reason code & updates claim workflow event">
          <form onSubmit={handleRecordDenial} className="grid grid-cols-1 gap-3 md:grid-cols-3">
            <select
              required
              aria-label="Select insurance claim"
              value={claimId}
              onChange={(e) => {
                const picked = claims.find((c) => c.id === e.target.value);
                setClaimId(e.target.value);
                if (picked?.amount) setDeniedAmount(String(picked.amount));
              }}
              className="rounded-xl border border-purple-200 px-3 py-2 text-sm bg-white"
            >
              <option value="">-- Select Target Claim --</option>
              {claims.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.claimReference} · {c.providerName} · {c.status} {c.amount ? `(₹${c.amount})` : ""}
                </option>
              ))}
            </select>
            <select value={category} onChange={(e) => setCategory(e.target.value)} className="rounded-xl border border-purple-200 px-3 py-2 text-sm">
              <option value="CODING_ERROR">CODING_ERROR</option>
              <option value="MISSING_PREAUTH">MISSING_PREAUTH</option>
              <option value="ELIGIBILITY_EXPIRED">ELIGIBILITY_EXPIRED</option>
              <option value="MEDICAL_NECESSITY">MEDICAL_NECESSITY</option>
              <option value="DOCUMENTATION_INCOMPLETE">DOCUMENTATION_INCOMPLETE</option>
              <option value="DUPLICATE_CLAIM">DUPLICATE_CLAIM</option>
              <option value="OTHER">OTHER</option>
            </select>
            <input placeholder="Payer Reason Code (e.g. CO-16)" value={denialCode} onChange={(e) => setDenialCode(e.target.value)} className="rounded-xl border border-purple-200 px-3 py-2 text-sm" />
            <input required placeholder="Denied Amount" value={deniedAmount} onChange={(e) => setDeniedAmount(e.target.value)} className="rounded-xl border border-purple-200 px-3 py-2 text-sm" />
            <input type="date" value={deadline} onChange={(e) => setDeadline(e.target.value)} className="rounded-xl border border-purple-200 px-3 py-2 text-sm" />
            <input required placeholder="Denial Reason Summary" value={reason} onChange={(e) => setReason(e.target.value)} className="rounded-xl border border-purple-200 px-3 py-2 text-sm" />
            <button type="submit" className="rounded-xl bg-[#7000D8] px-4 py-2 text-sm font-semibold text-white md:col-span-3">
              Classify & Record Denial
            </button>
          </form>
        </SectionCard>

        <SectionCard title="Denials Queue & Appeal Workspace" subtitle="Attach verified MedicalDocument UUIDs for appeal or resubmission">
          <div className="mb-4 grid grid-cols-1 gap-3 md:grid-cols-3">
            <input placeholder="Appeal Justification Note" value={appealNote} onChange={(e) => setAppealNote(e.target.value)} className="rounded-xl border border-purple-200 px-3 py-2 text-sm" />
            <select
              aria-label="Add supporting medical vault document"
              value=""
              onChange={(e) => {
                const docId = e.target.value;
                if (!docId) return;
                const current = docIdsText.split(",").map((s) => s.trim()).filter(Boolean);
                if (!current.includes(docId)) {
                  setDocIdsText([...current, docId].join(", "));
                }
              }}
              className="rounded-xl border border-purple-200 px-3 py-2 text-sm bg-white"
            >
              <option value="">-- Attach Vault Document --</option>
              {vaultDocs.map((doc) => (
                <option key={doc.id} value={doc.id}>
                  {doc.fileName} ({doc.documentType})
                </option>
              ))}
            </select>
            <input placeholder="Supporting MedicalDocument UUIDs (comma-separated)" value={docIdsText} onChange={(e) => setDocIdsText(e.target.value)} className="rounded-xl border border-purple-200 px-3 py-2 text-sm" />
          </div>
          {loading ? (
            <p className="text-sm text-[#6B5B8E]">Loading denials...</p>
          ) : denials.length === 0 ? (
            <p className="text-sm text-[#6B5B8E]">No claim denials recorded.</p>
          ) : (
            <div className="space-y-3">
              {denials.map((d) => (
                <div key={d.id} className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-purple-100 bg-purple-50/40 p-4 text-xs">
                  <div className="space-y-1">
                    <div className="flex items-center gap-2">
                      <span className="font-semibold text-[#17132B]">
                        {field(d, "denialCategory", "denial_category")} ({field(d, "denialCode", "denial_code") || "N/A"})
                      </span>
                      <StatusPill status={d.status} />
                      <span className="font-bold text-[#7000D8]">₹{field(d, "deniedAmount", "denied_amount")}</span>
                    </div>
                    <p className="text-[#5F5282]">{field(d, "denialReason", "denial_reason")}</p>
                  </div>
                  {!["OVERTURNED", "WRITTEN_OFF"].includes(d.status) && (
                    <div className="flex flex-wrap gap-2">
                      <button type="button" onClick={() => void handleAppeal(d, false)} className="rounded bg-[#7000D8] px-3 py-1 font-semibold text-white">
                        Submit Appeal
                      </button>
                      <button type="button" onClick={() => void handleAppeal(d, true)} className="rounded border border-purple-300 bg-white px-3 py-1 font-semibold text-[#4B0082]">
                        Resubmit Claim
                      </button>
                      <button type="button" onClick={() => void handleResolve(d, "OVERTURNED")} className="rounded bg-emerald-600 px-3 py-1 font-semibold text-white">
                        Overturn
                      </button>
                    </div>
                  )}
                </div>
              ))}
            </div>
          )}
        </SectionCard>
      </div>
    </WorkspaceErrorBoundary>
  );
}
