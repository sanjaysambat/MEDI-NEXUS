import { roleConfigs, type RoleKey } from "@/mock-data/dashboards";
import { StatCard } from "./stat-card";
import { DataTable } from "./data-table";
import { TrendChart } from "@/components/charts/trend-chart";

export function RoleDashboard({ role }: { role: RoleKey }) {
  const c = roleConfigs[role];
  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold">{c.title}</h1>
        <p className="text-sm text-mist-600">{c.subtitle}. Sample data shown.</p>
      </div>
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">{c.metrics.map((m) => <StatCard key={m.label} m={m} />)}</div>
      <div className="grid gap-6 xl:grid-cols-2">
        <TrendChart title={c.chartTitle} data={c.chart} />
        <DataTable title={c.tableTitle} columns={c.columns} rows={c.rows} />
      </div>
    </div>
  );
}
