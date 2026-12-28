"use client";

import { useEffect, useState, useMemo, useCallback } from "react";
import {
  CheckSquare,
  Search,
  Filter,
  CheckCircle2,
  Clock,
  AlertTriangle,
  RefreshCw,
  Activity,
  FlaskConical,
  CalendarDays,
  FileCheck,
  ShieldCheck,
} from "lucide-react";
import { nurseService, type NursingTask } from "@/services/nurse.service";

export default function NurseTasksPage() {
  const [tasks, setTasks] = useState<NursingTask[]>([]);
  const [loading, setLoading] = useState(true);
  const [selectedCategory, setSelectedCategory] = useState<string>("ALL");
  const [selectedPriority, setSelectedPriority] = useState<string>("ALL");
  const [loadError, setLoadError] = useState<string | null>(null);

  const loadTasks = useCallback(async () => {
    setLoading(true);
    setLoadError(null);
    try {
      const [appts, labs] = await Promise.all([
        nurseService.getShiftAppointments(),
        nurseService.getLabOrders(),
      ]);
      const shiftTasks = nurseService.deriveShiftTasks(appts, labs);
      setTasks(shiftTasks);
    } catch (err: any) {
      setTasks([]);
      setLoadError(err?.message || "Unable to fetch shift appointments and lab orders.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadTasks();
  }, [loadTasks]);

  const toggleTaskStatus = (taskId: string) => {
    setTasks((prev) =>
      prev.map((t) => {
        if (t.id === taskId) {
          const nextStatus =
            t.status === "PENDING"
              ? "IN_PROGRESS"
              : t.status === "IN_PROGRESS"
              ? "COMPLETED"
              : "PENDING";
          return { ...t, status: nextStatus };
        }
        return t;
      })
    );
  };

  const filteredTasks = useMemo(() => {
    return tasks.filter((t) => {
      const matchCat =
        selectedCategory === "ALL" || t.category === selectedCategory;
      const matchPri =
        selectedPriority === "ALL" || t.priority === selectedPriority;
      return matchCat && matchPri;
    });
  }, [tasks, selectedCategory, selectedPriority]);

  return (
    <div className="space-y-6">
      {/* ── Page Header ── */}
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-900 sm:text-3xl">
            Shift Care Tasks & Nursing Worklist
          </h1>
          <p className="mt-1 text-sm text-slate-600">
            Operational triage items, baseline vitals intake schedules, specimen collection handoffs, and shift duties.
          </p>
        </div>

        <button
          onClick={loadTasks}
          className="inline-flex items-center gap-2 rounded-xl border border-slate-200 bg-white px-4 py-2 text-sm font-semibold text-slate-700 shadow-sm hover:bg-slate-50 transition-colors"
        >
          <RefreshCw className="h-4 w-4" />
          Refresh Worklist
        </button>
      </div>

      {loadError && (
        <div role="alert" className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-xs font-semibold text-rose-800">
          {loadError}
        </div>
      )}

      {/* ── Filter Bars ── */}
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        {/* Category Filters */}
        <div className="flex items-center gap-2 overflow-x-auto pb-1 sm:pb-0">
          {["ALL", "VITALS", "SPECIMEN", "TRIAGE", "HANDOFF"].map((cat) => (
            <button
              key={cat}
              onClick={() => setSelectedCategory(cat)}
              className={`rounded-xl px-3 py-1.5 text-xs font-semibold transition-colors ${
                selectedCategory === cat
                  ? "bg-slate-900 text-white shadow-sm"
                  : "bg-white border border-slate-200 text-slate-600 hover:bg-slate-50"
              }`}
            >
              {cat}
            </button>
          ))}
        </div>

        {/* Priority Filters */}
        <div className="flex items-center gap-2">
          {["ALL", "STAT", "URGENT", "ROUTINE"].map((pri) => (
            <button
              key={pri}
              onClick={() => setSelectedPriority(pri)}
              className={`rounded-xl px-2.5 py-1 text-xs font-bold transition-colors ${
                selectedPriority === pri
                  ? "bg-sky-600 text-white"
                  : "text-slate-500 hover:bg-slate-100"
              }`}
            >
              {pri}
            </button>
          ))}
        </div>
      </div>

      {/* ── Tasks Grid / List ── */}
      <div className="space-y-3">
        {loading ? (
          <div className="rounded-2xl border border-slate-200 bg-white py-12 text-center text-sm text-slate-500">
            Deriving shift tasks from appointments and orders...
          </div>
        ) : filteredTasks.length === 0 ? (
          <div className="rounded-2xl border border-slate-200 bg-white p-12 text-center shadow-sm">
            <CheckCircle2 className="mx-auto h-10 w-10 text-emerald-400" />
            <h3 className="mt-3 text-sm font-semibold text-slate-900">No pending shift care tasks.</h3>
            <p className="mt-1 text-xs text-slate-500">
              All baseline triage and specimen orders for this shift are completed or none scheduled.
            </p>
          </div>
        ) : (
          filteredTasks.map((task) => (
            <div
              key={task.id}
              className={`rounded-2xl border p-4.5 transition-all flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4 ${
                task.status === "COMPLETED"
                  ? "border-slate-200 bg-slate-50/50 opacity-75"
                  : "border-slate-200 bg-white shadow-sm hover:border-sky-300"
              }`}
            >
              <div className="flex items-start gap-3.5">
                <button
                  onClick={() => toggleTaskStatus(task.id)}
                  className={`mt-0.5 flex h-6 w-6 shrink-0 items-center justify-center rounded-lg border transition-colors ${
                    task.status === "COMPLETED"
                      ? "border-emerald-500 bg-emerald-500 text-white"
                      : task.status === "IN_PROGRESS"
                      ? "border-sky-500 bg-sky-50 text-sky-600"
                      : "border-slate-300 hover:border-slate-400"
                  }`}
                >
                  {task.status === "COMPLETED" && <CheckCircle2 className="h-4 w-4" />}
                  {task.status === "IN_PROGRESS" && <span className="h-2 w-2 rounded-full bg-sky-600" />}
                </button>

                <div className="space-y-1">
                  <div className="flex items-center gap-2">
                    <span
                      className={`rounded px-1.5 py-0.5 text-[10px] font-bold ${
                        task.priority === "URGENT" || task.priority === "STAT"
                          ? "bg-rose-100 text-rose-700"
                          : "bg-blue-100 text-blue-700"
                      }`}
                    >
                      {task.priority}
                    </span>
                    <span className="rounded bg-slate-100 px-1.5 py-0.5 text-[10px] font-bold text-slate-600">
                      {task.category}
                    </span>
                    <span className="text-xs text-slate-400">• Due: {task.dueTime || "Active Shift"}</span>
                  </div>

                  <h3
                    className={`text-sm font-bold ${
                      task.status === "COMPLETED" ? "line-through text-slate-400" : "text-slate-900"
                    }`}
                  >
                    {task.title}
                  </h3>

                  {task.notes && (
                    <p className="text-xs text-slate-500">{task.notes}</p>
                  )}
                </div>
              </div>

              <div className="flex items-center gap-2 self-end sm:self-auto">
                <span
                  className={`rounded-full px-2.5 py-0.5 text-xs font-bold ${
                    task.status === "COMPLETED"
                      ? "bg-emerald-50 text-emerald-700"
                      : task.status === "IN_PROGRESS"
                      ? "bg-sky-50 text-sky-700"
                      : "bg-amber-50 text-amber-700"
                  }`}
                >
                  {task.status.replace("_", " ")}
                </span>
                <button
                  onClick={() => toggleTaskStatus(task.id)}
                  className="rounded-lg border border-slate-200 bg-white px-2.5 py-1 text-xs font-semibold text-slate-700 hover:bg-slate-50"
                >
                  Advance Status
                </button>
              </div>
            </div>
          ))
        )}
      </div>

      {/* ── Shift Continuity Disclosure ── */}
      <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm text-xs text-slate-500 space-y-1">
        <div className="flex items-center gap-2 font-bold text-slate-700">
          <ShieldCheck className="h-4 w-4 text-slate-600" />
          SHIFT TASK DERIVATION GUARANTEE
        </div>
        <p className="leading-relaxed">
          Nursing care tasks are derived deterministically from confirmed clinical encounter bookings and physician diagnostic orders in PostgreSQL. Task completion toggles on this screen are session-local shift checklist states only and do not write back to PostgreSQL (no dedicated nursing-task mutation API is present in API v2).
        </p>
      </div>
    </div>
  );
}
