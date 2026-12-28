"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import {
  ClipboardList,
  Search,
  Filter,
  ArrowRight,
  ShieldCheck,
  CheckCircle2,
  Clock,
  AlertTriangle,
  Inbox,
  Trash2,
} from "lucide-react";
import {
  qualityService,
  type ClinicalAuditItem,
} from "@/services/quality.service";

export default function QualityAuditsPage() {
  const [audits, setAudits] = useState<ClinicalAuditItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState("");
  const [categoryFilter, setCategoryFilter] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [loadError, setLoadError] = useState<string | null>(null);
  const [showCreateForm, setShowCreateForm] = useState(false);
  const [newTitle, setNewTitle] = useState("");
  const [newCategory, setNewCategory] = useState("MEDICATION_SAFETY");
  const [newDepartment, setNewDepartment] = useState("");
  const [newAuditDate, setNewAuditDate] = useState("2026-12-20");
  const [newFindings, setNewFindings] = useState("");
  const [creating, setCreating] = useState(false);
  const [createError, setCreateError] = useState<string | null>(null);

  const loadAudits = async () => {
    setLoading(true);
    setLoadError(null);
    try {
      const data = await qualityService.listClinicalAudits({
        category: categoryFilter || undefined,
        status: statusFilter || undefined,
      });
      setAudits(data);
    } catch (err: any) {
      setAudits([]);
      setLoadError(err?.message || "Failed to load persisted quality audits.");
    } finally {
      setLoading(false);
    }
  };

  const handleDeleteAudit = async (auditId: string, title: string) => {
    if (!window.confirm(`Delete quality audit "${title}"?`)) return;
    setLoadError(null);
    try {
      await qualityService.deletePersistedAudit(auditId);
      await loadAudits();
    } catch (err: any) {
      setLoadError(err?.message || "Failed to delete quality audit.");
    }
  };

  const handleCompleteAudit = async (auditId: string) => {
    setLoadError(null);
    try {
      await qualityService.updatePersistedAudit(auditId, { status: "COMPLETED" });
      await loadAudits();
    } catch (err: any) {
      setLoadError(err?.message || "Failed to update quality audit status.");
    }
  };

  const handleCreateAudit = async (e: React.FormEvent) => {
    e.preventDefault();
    setCreating(true);
    setCreateError(null);
    try {
      await qualityService.createPersistedAudit({
        title: newTitle,
        category: newCategory,
        department: newDepartment,
        auditDate: newAuditDate,
        status: "OPEN",
        findingsSummary: newFindings,
        correctiveActionRequired: false,
      });
      setNewTitle("");
      setNewDepartment("");
      setNewFindings("");
      setShowCreateForm(false);
      await loadAudits();
    } catch (err: any) {
      setCreateError(err?.message || "Failed to create quality audit.");
    } finally {
      setCreating(false);
    }
  };

  useEffect(() => {
    loadAudits();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [categoryFilter, statusFilter]);

  const filteredAudits = audits.filter((a) => {
    if (!search) return true;
    return (
      a.title.toLowerCase().includes(search.toLowerCase()) ||
      a.department.toLowerCase().includes(search.toLowerCase()) ||
      a.auditorName.toLowerCase().includes(search.toLowerCase())
    );
  });

  return (
    <div className="space-y-6">
      {/* ── Page Header ── */}
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4 border-b border-slate-800 pb-4">
        <div>
          <div className="flex items-center gap-2">
            <ClipboardList className="h-6 w-6 text-teal-400" />
            <h1 className="text-xl sm:text-2xl font-black text-white tracking-tight">
              Clinical Quality Audits & Evaluation Programs
            </h1>
          </div>
          <p className="text-sm text-slate-400 mt-1">
            PostgreSQL-persisted clinical peer reviews, medication safety evaluations, and documentation completeness audits.
          </p>
        </div>

        <button
          type="button"
          onClick={() => setShowCreateForm((v) => !v)}
          className="inline-flex items-center gap-1.5 rounded-xl bg-teal-600 hover:bg-teal-500 text-white font-bold text-xs px-4 py-2.5 min-h-[40px]"
        >
          <span>{showCreateForm ? "Close Form" : "+ New Clinical Audit"}</span>
        </button>
      </div>

      {loadError && (
        <div role="alert" className="rounded-xl border border-rose-800 bg-rose-950/60 p-3 text-xs text-rose-200">
          {loadError}
        </div>
      )}

      {showCreateForm && (
        <form
          onSubmit={handleCreateAudit}
          className="bg-slate-800/80 rounded-2xl p-5 border border-slate-700/60 space-y-3"
        >
          {createError && (
            <div role="alert" className="rounded-lg border border-rose-700 bg-rose-950/60 p-2.5 text-xs text-rose-200">
              {createError}
            </div>
          )}
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
            <input
              required
              value={newTitle}
              onChange={(e) => setNewTitle(e.target.value)}
              placeholder="Audit title..."
              className="rounded-xl bg-slate-900 border border-slate-700 px-3 py-2 text-xs text-white"
            />
            <select
              value={newCategory}
              onChange={(e) => setNewCategory(e.target.value)}
              className="rounded-xl bg-slate-900 border border-slate-700 px-3 py-2 text-xs text-white"
            >
              <option value="MEDICATION_SAFETY">MEDICATION_SAFETY</option>
              <option value="DOCUMENTATION_QUALITY">DOCUMENTATION_QUALITY</option>
              <option value="INFECTION_PREVENTION">INFECTION_PREVENTION</option>
              <option value="EMERGENCY_CARE">EMERGENCY_CARE</option>
              <option value="LABORATORY_QUALITY">LABORATORY_QUALITY</option>
              <option value="CONSENT_GOVERNANCE">CONSENT_GOVERNANCE</option>
            </select>
            <input
              required
              value={newDepartment}
              onChange={(e) => setNewDepartment(e.target.value)}
              placeholder="Department..."
              className="rounded-xl bg-slate-900 border border-slate-700 px-3 py-2 text-xs text-white"
            />
            <input
              type="date"
              required
              value={newAuditDate}
              onChange={(e) => setNewAuditDate(e.target.value)}
              className="rounded-xl bg-slate-900 border border-slate-700 px-3 py-2 text-xs text-white"
            />
          </div>
          <textarea
            required
            rows={2}
            value={newFindings}
            onChange={(e) => setNewFindings(e.target.value)}
            placeholder="Findings summary..."
            className="w-full rounded-xl bg-slate-900 border border-slate-700 px-3 py-2 text-xs text-white"
          />
          <button
            type="submit"
            disabled={creating}
            className="rounded-xl bg-teal-600 hover:bg-teal-500 text-white font-bold text-xs px-4 py-2 disabled:opacity-50"
          >
            {creating ? "Creating Audit..." : "Persist Clinical Audit"}
          </button>
        </form>
      )}

      {/* ── Search & Filter Controls ── */}
      <div className="bg-slate-800/80 rounded-2xl p-4 sm:p-5 border border-slate-700/60 shadow-lg space-y-3">
        <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
          <div className="relative">
            <Search className="absolute left-3.5 top-1/2 -translate-y-1/2 h-4 w-4 text-slate-400" />
            <input
              type="text"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search audit by topic or department..."
              className="w-full bg-slate-900 border border-slate-700 rounded-xl pl-10 pr-3 py-2.5 text-xs text-white placeholder-slate-500 focus:ring-2 focus:ring-teal-500 min-h-[44px]"
            />
          </div>

          <div>
            <select
              value={categoryFilter}
              onChange={(e) => setCategoryFilter(e.target.value)}
              className="w-full bg-slate-900 border border-slate-700 rounded-xl px-3 py-2.5 text-xs text-white focus:ring-2 focus:ring-teal-500 min-h-[44px]"
            >
              <option value="">All Audit Categories</option>
              <option value="MEDICATION_SAFETY">Medication Safety</option>
              <option value="DOCUMENTATION_QUALITY">Documentation Quality</option>
              <option value="INFECTION_PREVENTION">Infection Prevention</option>
              <option value="EMERGENCY_CARE">Emergency Care</option>
              <option value="LABORATORY_QUALITY">Laboratory Quality</option>
              <option value="CONSENT_GOVERNANCE">Consent Governance</option>
            </select>
          </div>

          <div>
            <select
              value={statusFilter}
              onChange={(e) => setStatusFilter(e.target.value)}
              className="w-full bg-slate-900 border border-slate-700 rounded-xl px-3 py-2.5 text-xs text-white focus:ring-2 focus:ring-teal-500 min-h-[44px]"
            >
              <option value="">All Audit Statuses</option>
              <option value="COMPLETED">Completed</option>
              <option value="IN_PROGRESS">In Progress</option>
              <option value="PENDING_REVIEW">Pending Review</option>
            </select>
          </div>
        </div>
      </div>

      {/* ── Audit Program Cards ── */}
      {loading ? (
        <div className="p-12 text-center text-slate-400">
          <div className="animate-spin h-8 w-8 border-2 border-teal-500 border-t-transparent rounded-full mx-auto mb-3" />
          <p className="text-xs">Loading clinical audit registries...</p>
        </div>
      ) : filteredAudits.length === 0 ? (
        /* Empty State */
        <div className="bg-slate-800/40 rounded-2xl p-12 border border-dashed border-slate-800 text-center">
          <Inbox className="h-12 w-12 text-slate-600 mx-auto mb-3" />
          <h3 className="text-base font-bold text-slate-300">No clinical audits found</h3>
          <p className="text-xs text-slate-500 max-w-md mx-auto mt-1">
            No clinical quality audit records match your selected criteria.
          </p>
        </div>
      ) : (
        <div className="space-y-3">
          {filteredAudits.map((item) => (
            <div
              key={item.id}
              className="bg-slate-800/70 border border-slate-700/60 rounded-2xl p-5 hover:border-slate-600 transition-all flex flex-col sm:flex-row sm:items-center justify-between gap-4"
            >
              <div className="space-y-1.5 flex-1">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="font-mono text-xs text-slate-400 bg-slate-900 px-2 py-0.5 rounded border border-slate-700">
                    {item.id}
                  </span>
                  <span className="font-bold text-sm text-white">{item.title}</span>
                  <span
                    className={`text-[10px] font-bold px-2 py-0.5 rounded border ${
                      item.status === "COMPLETED"
                        ? "bg-teal-950/60 text-teal-300 border-teal-800/60"
                        : "bg-amber-950/60 text-amber-300 border-amber-800/60"
                    }`}
                  >
                    {item.status}
                  </span>
                </div>

                <p className="text-xs text-slate-400 line-clamp-2">
                  Findings: <span className="text-slate-300">{item.findingsSummary}</span>
                </p>

                <div className="flex flex-wrap items-center gap-4 text-[11px] text-slate-500 pt-1">
                  <span>Department: <strong className="text-slate-300">{item.department}</strong></span>
                  <span>•</span>
                  <span>Auditor: {item.auditorName}</span>
                  <span>•</span>
                  <span>Audit Date: {item.auditDate}</span>
                </div>
              </div>

              <div className="shrink-0 flex flex-wrap items-center gap-2">
                {item.status !== "COMPLETED" && (
                  <button
                    type="button"
                    onClick={() => void handleCompleteAudit(item.id)}
                    className="rounded-xl border border-teal-700 bg-teal-950/60 px-3 py-2 text-xs font-bold text-teal-300 hover:bg-teal-900/60 min-h-[40px]"
                  >
                    Mark Completed
                  </button>
                )}
                <button
                  type="button"
                  aria-label={`Delete audit ${item.title}`}
                  onClick={() => void handleDeleteAudit(item.id, item.title)}
                  className="inline-flex items-center gap-1 rounded-xl border border-rose-800/70 bg-rose-950/60 px-3 py-2 text-xs font-bold text-rose-300 hover:bg-rose-900/60 min-h-[40px]"
                >
                  <Trash2 className="h-3.5 w-3.5" />
                  Delete
                </button>
                <Link
                  href={`/quality/audits/${item.id}`}
                  className="inline-flex items-center gap-1.5 bg-teal-600 hover:bg-teal-500 text-white font-bold text-xs px-3.5 py-2 rounded-xl transition-colors shadow-md shadow-teal-600/20 min-h-[40px]"
                >
                  <span>Audit Report</span>
                  <ArrowRight className="h-3.5 w-3.5" />
                </Link>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
