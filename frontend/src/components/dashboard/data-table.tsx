import { StatusBadge, toneFor } from "@/components/ui/badge";

// Table on >=sm, stacked cards on mobile. Last column renders as a status badge.
export function DataTable({ title, columns, rows }: { title: string; columns: string[]; rows: string[][] }) {
  return (
    <section className="surface overflow-hidden" aria-label={title}>
      <h3 className="border-b border-mist-200 px-5 py-4 text-base font-semibold">{title}</h3>
      <div className="hidden overflow-x-auto sm:block">
        <table className="w-full text-left text-sm">
          <thead className="bg-mist-50 text-mist-600"><tr>{columns.map((c) => <th key={c} scope="col" className="px-5 py-3 font-semibold">{c}</th>)}</tr></thead>
          <tbody>
            {rows.map((r, i) => (
              <tr key={i} className="border-t border-mist-100">
                {r.map((cell, j) => (
                  <td key={j} className="px-5 py-3">{j === r.length - 1 ? <StatusBadge tone={toneFor(cell)}>{cell}</StatusBadge> : cell}</td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <ul className="divide-y divide-mist-100 sm:hidden">
        {rows.map((r, i) => (
          <li key={i} className="space-y-1 px-5 py-3 text-sm">
            {r.map((cell, j) => (
              <div key={j} className="flex justify-between gap-3"><span className="text-mist-600">{columns[j]}</span><span className="text-right font-medium">{j === r.length - 1 ? <StatusBadge tone={toneFor(cell)}>{cell}</StatusBadge> : cell}</span></div>
            ))}
          </li>
        ))}
      </ul>
    </section>
  );
}
