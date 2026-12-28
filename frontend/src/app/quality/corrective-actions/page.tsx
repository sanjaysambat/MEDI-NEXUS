"use client";

import { useCallback, useEffect, useState } from "react";
import { Wrench, Info, Plus, Trash2, CheckCircle2 } from "lucide-react";
import { qualityService } from "@/services/quality.service";

interface CapaRecord {
  id: string;
  title: string;
  ownerName: string;
  dueDate: string;
  priority: string;
  status: string;
  closureNotes?: string | null;
}

export default function QualityCorrectiveActionsPage() {
  const capaNotice = qualityService.getCorrectiveActionsNotice();
  const [items, setItems] = useState<CapaRecord[]>([]);
  const [loading, setLoading] = useState(true);
  const [title, setTitle] = useState("");
  const [ownerName, setOwnerName] = useState("");
  const [dueDate, setDueDate] = useState("2026-12-31");
  const [priority, setPriority] = useState<"LOW" | "MEDIUM" | "HIGH" | "CRITICAL">("MEDIUM");
  const [saving, setSaving] = useState(false);
  const [actionError, setActionError] = useState<string | null>(null);

  const loadItems = useCallback(async () => {
    setLoading(true);
    setActionError(null);
    try {
      const res = await qualityService.listCapaItems({ page: 1, limit: 50 });
      setItems(Array.isArray(res?.items) ? res.items : []);
    } catch (err: any) {
      setItems([]);
      setActionError(err?.message || "Failed to load CAPA items.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadItems();
  }, [loadItems]);

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    setActionError(null);
    try {
      await qualityService.createCapaItem({ title, ownerName, dueDate, priority });
      setTitle("");
      setOwnerName("");
      await loadItems();
    } catch (err: any) {
      setActionError(err?.message || "Failed to log CAPA item.");
    } finally {
      setSaving(false);
    }
  };

  const handleAdvanceStatus = async (item: CapaRecord) => {
    setActionError(null);
    try {
      const next = item.status === "OPEN" ? "IN_PROGRESS" : "VERIFIED_CLOSED";
      await qualityService.updateCapaItem(item.id, { status: next });
      await loadItems();
    } catch (err: any) {
      setActionError(err?.message || "Failed to update CAPA status.");
    }
  };

  const handleDelete = async (id: string) => {
    setActionError(null);
    try {
      await qualityService.deleteCapaItem(id);
      await loadItems();
    } catch (err: any) {
      setActionError(err?.message || "Failed to delete CAPA item.");
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4 border-b border-slate-800 pb-4">
        <div>
          <div className="flex items-center gap-2">
            <Wrench className="h-6 w-6 text-amber-400" />
            <h1 className="text-xl sm:text-2xl font-black text-white tracking-tight">
              Corrective & Preventive Actions (CAPA) Tracking
            </h1>
          </div>
          <p className="text-sm text-slate-400 mt-1">
            Institutional quality improvement plans, non-conformance remediation, and root cause analysis resolution.
          </p>
        </div>
      </div>

      <div className="p-3.5 rounded-xl bg-slate-950 border border-slate-800 flex items-center gap-3 text-xs text-slate-400">
        <Info className="h-5 w-5 shrink-0 text-amber-400" />
        <span>
          <strong className="text-amber-300">PostgreSQL CAPA Registry:</strong> {capaNotice}
        </span>
      </div>

      {actionError && (
        <div role="alert" className="rounded-xl border border-rose-800 bg-rose-950/60 p-3 text-xs text-rose-200">
          {actionError}
        </div>
      )}

      <form
        onSubmit={handleCreate}
        className="bg-slate-800/60 border border-slate-700/60 rounded-2xl p-4 grid grid-cols-1 md:grid-cols-5 gap-3 items-end"
      >
        <div className="md:col-span-2">
          <label className="block text-[11px] font-semibold text-slate-300 mb-1">CAPA Action Title</label>
          <input
            required
            value={title}
            onChange={(e) => setTitle(e.target.value)}
            placeholder="Remediation plan title..."
            className="w-full rounded-xl bg-slate-900 border border-slate-700 px-3 py-2 text-xs text-white"
          />
        </div>
        <div>
          <label className="block text-[11px] font-semibold text-slate-300 mb-1">Responsible Owner</label>
          <input
            required
            value={ownerName}
            onChange={(e) => setOwnerName(e.target.value)}
            placeholder="Infection Control Officer"
            className="w-full rounded-xl bg-slate-900 border border-slate-700 px-3 py-2 text-xs text-white"
          />
        </div>
        <div>
          <label className="block text-[11px] font-semibold text-slate-300 mb-1">Priority & Due</label>
          <div className="flex gap-2">
            <select
              value={priority}
              onChange={(e) => setPriority(e.target.value as any)}
              className="rounded-xl bg-slate-900 border border-slate-700 px-2 py-2 text-xs text-white"
            >
              <option value="LOW">LOW</option>
              <option value="MEDIUM">MEDIUM</option>
              <option value="HIGH">HIGH</option>
              <option value="CRITICAL">CRITICAL</option>
            </select>
            <input
              type="date"
              required
              value={dueDate}
              onChange={(e) => setDueDate(e.target.value)}
              className="w-full rounded-xl bg-slate-900 border border-slate-700 px-2 py-2 text-xs text-white"
            />
          </div>
        </div>
        <button
          type="submit"
          disabled={saving}
          className="inline-flex items-center justify-center gap-1.5 rounded-xl bg-amber-600 hover:bg-amber-500 text-white font-bold text-xs px-4 py-2 min-h-[38px]"
        >
          <Plus className="h-3.5 w-3.5" />
          <span>{saving ? "Saving..." : "Log CAPA"}</span>
        </button>
      </form>

      {loading ? (
        <div className="p-8 text-center text-xs text-slate-400">Loading CAPA items...</div>
      ) : items.length === 0 ? (
        <div className="bg-slate-800/40 rounded-2xl p-10 border border-dashed border-slate-800 text-center text-xs text-slate-400">
          No CAPA corrective action items logged yet. Use the form above to record one.
        </div>
      ) : (
        <div className="space-y-3">
          {items.map((item) => (
            <div
              key={item.id}
              className="bg-slate-800/70 border border-slate-700/60 rounded-2xl p-5 hover:border-slate-600 transition-all space-y-3"
            >
              <div className="flex items-start justify-between gap-2">
                <div className="flex items-center gap-2">
                  <span className="font-mono text-xs font-bold text-amber-400 bg-amber-950 px-2.5 py-1 rounded-lg border border-amber-800">
                    {item.id.slice(0, 8)}
                  </span>
                  <span className="text-[10px] font-bold bg-slate-700 text-slate-300 px-2 py-0.5 rounded">
                    Priority: {item.priority}
                  </span>
                </div>
                <span className="text-[10px] font-bold bg-amber-950 text-amber-300 border border-amber-800 px-2 py-0.5 rounded">
                  {item.status}
                </span>
              </div>

              <div className="space-y-1 text-xs">
                <p className="text-white font-semibold">{item.title}</p>
                {item.closureNotes && <p className="text-slate-400">{item.closureNotes}</p>}
              </div>

              <div className="flex flex-wrap items-center justify-between gap-2 border-t border-slate-700/40 pt-3 text-[11px] text-slate-400">
                <span>Owner: {item.ownerName} • Due: {item.dueDate}</span>
                <div className="flex items-center gap-2">
                  {item.status !== "VERIFIED_CLOSED" && (
                    <button
                      type="button"
                      onClick={() => handleAdvanceStatus(item)}
                      className="inline-flex items-center gap-1 rounded-lg bg-teal-600/80 hover:bg-teal-500 text-white px-2.5 py-1 text-[11px] font-semibold"
                    >
                      <CheckCircle2 className="h-3 w-3" />
                      <span>Advance</span>
                    </button>
                  )}
                  <button
                    type="button"
                    onClick={() => handleDelete(item.id)}
                    className="inline-flex items-center gap-1 rounded-lg bg-rose-950/70 hover:bg-rose-900 text-rose-300 px-2.5 py-1 text-[11px] font-semibold"
                  >
                    <Trash2 className="h-3 w-3" />
                    <span>Delete</span>
                  </button>
                </div>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
