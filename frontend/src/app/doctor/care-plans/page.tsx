"use client";

import { useCallback, useEffect, useState } from "react";
import { CheckCircle2, ClipboardCheck, Plus, RefreshCw } from "lucide-react";
import {
  carePlanService,
  type CarePlanItemStatus,
  type CarePlanItemType,
  type ClinicalCarePlan,
} from "@/services/care-plan.service";
import {
  PageHeader,
  SectionCard,
  StatusPill,
  WorkspaceErrorBoundary,
} from "@/components/ui/enterprise";

export default function DoctorCarePlansPage() {
  const [plans, setPlans] = useState<ClinicalCarePlan[]>([]);
  const [loading, setLoading] = useState(true);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [successMsg, setSuccessMsg] = useState<string | null>(null);

  // Create form
  const [patientId, setPatientId] = useState("");
  const [title, setTitle] = useState("");
  const [diagnosisCode, setDiagnosisCode] = useState("");
  const [summary, setSummary] = useState("");
  const [startDate, setStartDate] = useState(new Date().toISOString().split("T")[0]);
  const [reviewDate, setReviewDate] = useState("");
  const [goalTitle, setGoalTitle] = useState("");
  const [interventionTitle, setInterventionTitle] = useState("");
  const [saving, setSaving] = useState(false);

  // Add item / close states per plan
  const [newItemText, setNewItemText] = useState<Record<string, string>>({});
  const [newItemType, setNewItemType] = useState<Record<string, CarePlanItemType>>({});
  const [closeSummary, setCloseSummary] = useState<Record<string, string>>({});

  const loadPlans = useCallback(async () => {
    setLoading(true);
    setErrorMsg(null);
    try {
      const list = await carePlanService.list();
      setPlans(list);
    } catch (err: any) {
      setErrorMsg(err?.message || "Unable to load clinical care plans.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadPlans();
  }, [loadPlans]);

  const handleCreatePlan = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    setErrorMsg(null);
    setSuccessMsg(null);
    try {
      const items: Array<{
        itemType: CarePlanItemType;
        title: string;
        responsibleRole?: string;
      }> = [];
      if (goalTitle.trim()) {
        items.push({ itemType: "GOAL", title: goalTitle.trim(), responsibleRole: "DOCTOR" });
      }
      if (interventionTitle.trim()) {
        items.push({ itemType: "INTERVENTION", title: interventionTitle.trim(), responsibleRole: "NURSE" });
      }
      await carePlanService.create({
        patientId: patientId.trim(),
        title: title.trim(),
        primaryDiagnosisCode: diagnosisCode.trim() || undefined,
        clinicalSummary: summary.trim() || undefined,
        startDate,
        reviewDate: reviewDate || undefined,
        items,
      });
      setTitle("");
      setDiagnosisCode("");
      setSummary("");
      setGoalTitle("");
      setInterventionTitle("");
      setSuccessMsg("Multidisciplinary clinical care plan created and recorded to EHR timeline.");
      await loadPlans();
    } catch (err: any) {
      setErrorMsg(err?.message || "Failed to create clinical care plan.");
    } finally {
      setSaving(false);
    }
  };

  const handleAddItem = async (planId: string) => {
    const text = (newItemText[planId] || "").trim();
    if (!text) return;
    setErrorMsg(null);
    try {
      await carePlanService.addItem(planId, {
        itemType: newItemType[planId] || "INTERVENTION",
        title: text,
        responsibleRole: (newItemType[planId] || "INTERVENTION") === "GOAL" ? "DOCTOR" : "NURSE",
      });
      setNewItemText((prev) => ({ ...prev, [planId]: "" }));
      await loadPlans();
    } catch (err: any) {
      setErrorMsg(err?.message || "Failed to add care plan item.");
    }
  };

  const handleUpdateItemStatus = async (
    planId: string,
    itemId: string,
    status: CarePlanItemStatus,
  ) => {
    setErrorMsg(null);
    try {
      await carePlanService.updateItem(planId, itemId, { status });
      await loadPlans();
    } catch (err: any) {
      setErrorMsg(err?.message || "Failed to update care plan item progress.");
    }
  };

  const handleClosePlan = async (planId: string) => {
    const outcome = (closeSummary[planId] || "").trim();
    if (outcome.length < 5) {
      setErrorMsg("Closure requires a clinical outcome summary of at least 5 characters.");
      return;
    }
    setErrorMsg(null);
    try {
      await carePlanService.close(planId, { outcomeSummary: outcome, finalStatus: "CLOSED" });
      setSuccessMsg(`Care plan #${planId.slice(0, 8)} closed with clinical outcomes.`);
      await loadPlans();
    } catch (err: any) {
      setErrorMsg(err?.message || "Failed to close clinical care plan.");
    }
  };

  return (
    <WorkspaceErrorBoundary fallbackTitle="Clinical Care Plans workspace failed to load">
      <div className="space-y-6">
        <PageHeader
          eyebrow="Multidisciplinary Coordination"
          title="Clinical Care Plans"
          subtitle="Manage patient clinical goals, team interventions, review milestones, and documented care outcomes."
          breadcrumbs={[
            { label: "Doctor Portal", href: "/doctor/dashboard" },
            { label: "Care Plans" },
          ]}
          actions={
            <button type="button" onClick={() => void loadPlans()} className="btn-secondary gap-1.5 text-xs">
              <RefreshCw className="h-3.5 w-3.5" />
              Refresh Plans
            </button>
          }
        />

        {errorMsg && (
          <div role="alert" className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-xs font-semibold text-rose-800">
            {errorMsg}
          </div>
        )}
        {successMsg && (
          <div className="rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-xs font-semibold text-emerald-800">
            {successMsg}
          </div>
        )}

        <SectionCard title="Initiate Multidisciplinary Care Plan">
          <form onSubmit={handleCreatePlan} className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Patient Profile UUID *</label>
              <input
                type="text"
                required
                value={patientId}
                onChange={(e) => setPatientId(e.target.value)}
                placeholder="UUID of authorized patient..."
                className="w-full rounded-xl border border-slate-200 px-3 py-2 text-xs text-slate-900"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Care Plan Title *</label>
              <input
                type="text"
                required
                value={title}
                onChange={(e) => setTitle(e.target.value)}
                placeholder="e.g. Post-Operative Glycemic Stabilization"
                className="w-full rounded-xl border border-slate-200 px-3 py-2 text-xs text-slate-900"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Primary Diagnosis Code (Optional)</label>
              <input
                type="text"
                value={diagnosisCode}
                onChange={(e) => setDiagnosisCode(e.target.value)}
                placeholder="Validated ICD-10 / SNOMED code"
                className="w-full rounded-xl border border-slate-200 px-3 py-2 text-xs text-slate-900"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Start Date *</label>
              <input
                type="date"
                required
                value={startDate}
                onChange={(e) => setStartDate(e.target.value)}
                className="w-full rounded-xl border border-slate-200 px-3 py-2 text-xs text-slate-900"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Review Date</label>
              <input
                type="date"
                value={reviewDate}
                onChange={(e) => setReviewDate(e.target.value)}
                className="w-full rounded-xl border border-slate-200 px-3 py-2 text-xs text-slate-900"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Initial Clinical Goal</label>
              <input
                type="text"
                value={goalTitle}
                onChange={(e) => setGoalTitle(e.target.value)}
                placeholder="Measurable patient recovery target"
                className="w-full rounded-xl border border-slate-200 px-3 py-2 text-xs text-slate-900"
              />
            </div>
            <div className="sm:col-span-2">
              <label className="block text-xs font-semibold text-slate-700 mb-1">Clinical Summary</label>
              <input
                type="text"
                value={summary}
                onChange={(e) => setSummary(e.target.value)}
                placeholder="Clinical context, multidisciplinary responsibilities, and escalation triggers"
                className="w-full rounded-xl border border-slate-200 px-3 py-2 text-xs text-slate-900"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Initial Intervention</label>
              <input
                type="text"
                value={interventionTitle}
                onChange={(e) => setInterventionTitle(e.target.value)}
                placeholder="Nursing/therapy action step"
                className="w-full rounded-xl border border-slate-200 px-3 py-2 text-xs text-slate-900"
              />
            </div>
            <div className="sm:col-span-2 lg:col-span-3 flex justify-end">
              <button type="submit" disabled={saving} className="btn-primary gap-1.5 text-xs">
                <Plus className="h-3.5 w-3.5" />
                {saving ? "Creating..." : "Create Care Plan"}
              </button>
            </div>
          </form>
        </SectionCard>

        <div className="space-y-4">
          {loading ? (
            <div className="rounded-2xl border border-slate-200 bg-white p-8 text-center text-xs text-slate-500">
              Loading clinical care plans...
            </div>
          ) : plans.length === 0 ? (
            <div className="rounded-2xl border border-dashed border-slate-200 bg-white p-10 text-center text-xs text-slate-500">
              No active care plans recorded for your clinical caseload.
            </div>
          ) : (
            plans.map((plan) => {
              const isClosed = ["CLOSED", "COMPLETED", "CANCELLED"].includes(plan.status);
              return (
                <SectionCard
                  key={plan.id}
                  title={plan.title}
                  actions={<StatusPill status={plan.status} />}
                >
                  <div className="space-y-4 text-xs">
                    <div className="flex flex-wrap gap-4 text-slate-600">
                      <span>Patient: <strong className="font-mono">{plan.patientId || plan.patient_id}</strong></span>
                      <span>Start: <strong>{plan.startDate || plan.start_date}</strong></span>
                      {(plan.reviewDate || plan.review_date) && (
                        <span>Review: <strong>{plan.reviewDate || plan.review_date}</strong></span>
                      )}
                      {(plan.primaryDiagnosisCode || plan.primary_diagnosis_code) && (
                        <span>Code: <strong>{plan.primaryDiagnosisCode || plan.primary_diagnosis_code}</strong></span>
                      )}
                    </div>
                    {(plan.clinicalSummary || plan.clinical_summary) && (
                      <p className="text-slate-700">{plan.clinicalSummary || plan.clinical_summary}</p>
                    )}

                    <div className="space-y-2">
                      <h4 className="font-bold uppercase tracking-wider text-slate-500">
                        Goals &amp; Interventions ({plan.items?.length ?? 0})
                      </h4>
                      <div className="space-y-2">
                        {(plan.items ?? []).map((item) => (
                          <div
                            key={item.id}
                            className="flex flex-col gap-2 rounded-xl border border-slate-200 bg-slate-50/60 p-3 sm:flex-row sm:items-center sm:justify-between"
                          >
                            <div>
                              <span className="rounded bg-purple-100 px-1.5 py-0.5 text-[10px] font-bold text-purple-800 mr-2">
                                {item.itemType || item.item_type}
                              </span>
                              <span className="font-semibold text-slate-900">{item.title}</span>
                              {(item.responsibleRole || item.responsible_role) && (
                                <span className="ml-2 text-slate-500">
                                  ({item.responsibleRole || item.responsible_role})
                                </span>
                              )}
                            </div>
                            <div className="flex items-center gap-2">
                              <StatusPill status={item.status} />
                              {!isClosed && item.status !== "ACHIEVED" && item.status !== "MET" && (
                                <button
                                  type="button"
                                  onClick={() => void handleUpdateItemStatus(plan.id, item.id, "ACHIEVED")}
                                  className="inline-flex items-center gap-1 rounded-lg border border-emerald-200 bg-white px-2.5 py-1 text-[11px] font-semibold text-emerald-700 hover:bg-emerald-50"
                                >
                                  <CheckCircle2 className="h-3 w-3" />
                                  Mark Achieved
                                </button>
                              )}
                            </div>
                          </div>
                        ))}
                      </div>
                    </div>

                    {!isClosed ? (
                      <div className="grid gap-3 border-t border-slate-100 pt-3 sm:grid-cols-2">
                        <div className="flex gap-2">
                          <select
                            aria-label="New care plan item type"
                            value={newItemType[plan.id] || "INTERVENTION"}
                            onChange={(e) =>
                              setNewItemType((prev) => ({
                                ...prev,
                                [plan.id]: e.target.value as CarePlanItemType,
                              }))
                            }
                            className="rounded-xl border border-slate-200 px-2.5 py-1.5 text-xs"
                          >
                            <option value="INTERVENTION">Intervention</option>
                            <option value="GOAL">Goal</option>
                          </select>
                          <input
                            type="text"
                            value={newItemText[plan.id] || ""}
                            onChange={(e) =>
                              setNewItemText((prev) => ({ ...prev, [plan.id]: e.target.value }))
                            }
                            placeholder="Add goal or intervention..."
                            className="flex-1 rounded-xl border border-slate-200 px-3 py-1.5 text-xs"
                          />
                          <button
                            type="button"
                            onClick={() => void handleAddItem(plan.id)}
                            className="btn-secondary text-xs"
                          >
                            Add
                          </button>
                        </div>

                        <div className="flex gap-2">
                          <input
                            type="text"
                            value={closeSummary[plan.id] || ""}
                            onChange={(e) =>
                              setCloseSummary((prev) => ({ ...prev, [plan.id]: e.target.value }))
                            }
                            placeholder="Final outcome summary to close care plan..."
                            className="flex-1 rounded-xl border border-slate-200 px-3 py-1.5 text-xs"
                          />
                          <button
                            type="button"
                            onClick={() => void handleClosePlan(plan.id)}
                            className="inline-flex items-center gap-1 rounded-xl bg-purple-700 px-3 py-1.5 text-xs font-semibold text-white hover:bg-purple-800"
                          >
                            <ClipboardCheck className="h-3.5 w-3.5" />
                            Close Plan
                          </button>
                        </div>
                      </div>
                    ) : (
                      <div className="rounded-xl border border-slate-200 bg-slate-50 p-3 text-slate-700">
                        <strong>Outcome Summary:</strong> {plan.outcomeSummary || plan.outcome_summary}
                      </div>
                    )}
                  </div>
                </SectionCard>
              );
            })
          )}
        </div>
      </div>
    </WorkspaceErrorBoundary>
  );
}
