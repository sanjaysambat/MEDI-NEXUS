"use client";
import { useMemo, useState } from "react";
import { MapPin, Search } from "lucide-react";
import { useHospitals } from "@/hooks/use-queries";
import { HospitalCard } from "./hospital-card";
import { Input, Select } from "@/components/ui/field";
import { CardSkeletonGrid } from "@/components/ui/skeleton";
import { EmptyState, ErrorState } from "@/components/ui/states";

export function HospitalFinder() {
  const { data, isLoading, isError, refetch } = useHospitals();
  const [q, setQ] = useState("");
  const [type, setType] = useState("All");
  const [er, setEr] = useState(false);

  const list = useMemo(() => (data ?? []).filter((h) =>
    (type === "All" || h.type === type) && (!er || h.emergency) &&
    `${h.name} ${h.departments.join(" ")}`.toLowerCase().includes(q.toLowerCase())), [data, q, type, er]);

  return (
    <div className="grid gap-6 lg:grid-cols-[1fr_380px]">
      <div className="space-y-6">
        <div className="surface grid gap-3 p-4 md:grid-cols-[2fr_1fr_auto]">
          <div className="relative">
            <Search aria-hidden className="pointer-events-none absolute left-3 top-3.5 h-4 w-4 text-mist-400" />
            <Input aria-label="Search hospital or department" placeholder="Search hospital or department" className="pl-9" value={q} onChange={(e) => setQ(e.target.value)} />
          </div>
          <Select aria-label="Hospital type" value={type} onChange={(e) => setType(e.target.value)}>{["All", "Government", "Private"].map((t) => <option key={t}>{t}</option>)}</Select>
          <label className="flex h-11 items-center gap-2 text-sm font-medium"><input type="checkbox" className="h-4 w-4" checked={er} onChange={(e) => setEr(e.target.checked)} />Emergency only</label>
        </div>
        {isLoading && <CardSkeletonGrid count={2} />}
        {isError && <ErrorState onRetry={() => refetch()} />}
        {!isLoading && !isError && list.length === 0 && <EmptyState title="No hospitals found" body="Adjust the search or filters to see more results." />}
        <div className="grid gap-4 md:grid-cols-2">{list.map((h) => <HospitalCard key={h.id} h={h} />)}</div>
      </div>
      {/* Replace this panel with a real map component (e.g. Google Maps / Mapbox) later. */}
      <aside aria-label="Map placeholder" className="surface sticky top-24 hidden h-[520px] place-items-center overflow-hidden bg-brand-50 lg:grid">
        <div className="text-center text-mist-600"><MapPin aria-hidden className="mx-auto mb-2 h-8 w-8 text-brand-600" /><p className="text-sm font-semibold text-navy-800">Map view</p><p className="text-xs">Connects to a maps provider when enabled</p></div>
      </aside>
    </div>
  );
}
