import { StatusBadge } from "@/components/ui/badge";
import type { Metric } from "@/types";

export function StatCard({ m }: { m: Metric }) {
  return (
    <div className="surface p-5">
      <p className="text-sm text-mist-600">{m.label}</p>
      <p className="mt-2 font-display text-2xl font-bold">{m.value}</p>
      {m.delta && <div className="mt-2"><StatusBadge tone={m.tone ?? "info"}>{m.delta}</StatusBadge></div>}
    </div>
  );
}
