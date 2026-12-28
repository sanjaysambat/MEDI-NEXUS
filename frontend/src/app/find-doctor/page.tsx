"use client";

import { useState } from "react";
import { useDoctors } from "@/hooks/use-queries";
import { DoctorCard } from "@/components/cards/DoctorCard";
import { Navbar } from "@/components/layout/navbar";
import { Input, Select } from "@/components/ui/field";
import { CardSkeletonGrid } from "@/components/ui/skeleton";
import { EmptyState } from "@/components/ui/states";
import { useDebounce } from "@/hooks/use-debounce";
import { Button } from "@/components/ui/button";

export default function FindDoctorPage() {
  const [search, setSearch] = useState("");
  const [specialty, setSpecialty] = useState("");
  const [mode, setMode] = useState("");

  const debouncedSearch = useDebounce(search, 500);

  const { data: doctors, isLoading, error } = useDoctors({
    search: debouncedSearch,
    specialty: specialty || undefined,
    consultationMode: mode || undefined,
  });

  return (
    <div className="min-h-screen bg-mist flex flex-col">
      <Navbar />
      
      <main className="flex-1 max-w-7xl w-full mx-auto px-4 sm:px-6 lg:px-8 py-8">
        <div className="mb-8">
          <h1 className="text-3xl font-bold text-navy-900 mb-2">Find a Doctor</h1>
          <p className="text-slate-600">Search and book appointments with top specialists.</p>
        </div>

        <div className="bg-white rounded-card shadow-sm border border-slate-200 p-4 mb-8 grid md:grid-cols-4 gap-4">
          <div className="md:col-span-2">
            <Input 
              placeholder="Search by doctor name or condition..." 
              value={search}
              onChange={(e) => setSearch(e.target.value)}
            />
          </div>
          <Select value={specialty} onChange={(e) => setSpecialty(e.target.value)}>
            <option value="">All Specialties</option>
            <option value="Cardiology">Cardiology</option>
            <option value="Neurology">Neurology</option>
            <option value="Pediatrics">Pediatrics</option>
            <option value="Orthopedics">Orthopedics</option>
            <option value="General Practice">General Practice</option>
          </Select>
          <Select value={mode} onChange={(e) => setMode(e.target.value)}>
            <option value="">All Modes</option>
            <option value="IN_PERSON">In-Person</option>
            <option value="TELEMEDICINE">Video Consult</option>
          </Select>
        </div>

        {isLoading ? (
          <CardSkeletonGrid count={8} />
        ) : error ? (
          <div className="text-center py-12 text-red-500">Failed to load doctors. Please try again.</div>
        ) : !doctors?.length ? (
          <EmptyState 
            title="No doctors found" 
            body="Try adjusting your filters or search terms."
            action={<Button variant="secondary" onClick={() => { setSearch(""); setSpecialty(""); setMode(""); }}>Clear Filters</Button>}
          />
        ) : (
          <div className="grid sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 gap-6">
            {doctors.map(d => (
              <DoctorCard key={d.id} d={d} />
            ))}
          </div>
        )}
      </main>
    </div>
  );
}
