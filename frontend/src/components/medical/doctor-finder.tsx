"use client";
import { useMemo, useState } from "react";
import { Search } from "lucide-react";
import { useDoctors } from "@/hooks/use-queries";
import { DoctorCard } from "./doctor-card";
import { Input, Select } from "@/components/ui/field";
import { CardSkeletonGrid } from "@/components/ui/skeleton";
import { EmptyState, ErrorState } from "@/components/ui/states";
import { Button } from "@/components/ui/button";

const specialties = ["All", "Cardiology", "Orthopedics", "Dermatology", "Neurology", "Pediatrics", "General Medicine"];

export function DoctorFinder() {
  const { data, isLoading, isError, refetch } = useDoctors();
  const [q, setQ] = useState("");
  const [spec, setSpec] = useState("All");
  const [avail, setAvail] = useState(false);
  const [mode, setMode] = useState("Any");

  const list = useMemo(() => (data ?? []).filter((d) =>
    (spec === "All" || d.specialty === spec) && (!avail || d.available) && (mode === "Any" || d.mode === mode || d.mode === "Both") &&
    `${d.name} ${d.hospital} ${d.specialty}`.toLowerCase().includes(q.toLowerCase())), [data, q, spec, avail, mode]);

  return (
    <div className="space-y-6">
      <div className="surface grid gap-3 p-4 md:grid-cols-[2fr_1fr_1fr_auto]">
        <div className="relative">
          <Search aria-hidden className="pointer-events-none absolute left-3 top-3.5 h-4 w-4 text-mist-400" />
          <Input aria-label="Search doctor, hospital or specialty" placeholder="Search doctor, hospital or specialty" className="pl-9" value={q} onChange={(e) => setQ(e.target.value)} />
        </div>
        <Select aria-label="Specialty" value={spec} onChange={(e) => setSpec(e.target.value)}>{specialties.map((s) => <option key={s}>{s}</option>)}</Select>
        <Select aria-label="Consultation type" value={mode} onChange={(e) => setMode(e.target.value)}>{["Any", "In-person", "Video"].map((s) => <option key={s}>{s}</option>)}</Select>
        <label className="flex h-11 items-center gap-2 text-sm font-medium"><input type="checkbox" className="h-4 w-4" checked={avail} onChange={(e) => setAvail(e.target.checked)} />Available today</label>
      </div>
      {isLoading && <CardSkeletonGrid />}
      {isError && <ErrorState onRetry={() => refetch()} />}
      {!isLoading && !isError && list.length === 0 && (
        <EmptyState title="No doctors match these filters" body="Try a different specialty or clear the filters." action={<Button variant="secondary" onClick={() => { setQ(""); setSpec("All"); setAvail(false); setMode("Any"); }}>Clear filters</Button>} />
      )}
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">{list.map((d) => <DoctorCard key={d.id} d={d} />)}</div>
    </div>
  );
}
