"use client";

import { useState } from "react";
import { Navbar } from "@/components/layout/navbar";
import { useHospitals } from "@/hooks/use-queries";
import { HospitalCard } from "@/components/medical/hospital-card";
import { Input, Select } from "@/components/ui/field";
import { CardSkeletonGrid } from "@/components/ui/skeleton";
import { EmptyState } from "@/components/ui/states";
import { useDebounce } from "@/hooks/use-debounce";
import { MapPin } from "lucide-react";

export default function HospitalsPage() {
  const [search, setSearch] = useState("");
  const [type, setType] = useState("");
  const [emergency, setEmergency] = useState(false);
  const [city, setCity] = useState("");

  const debouncedSearch = useDebounce(search, 500);
  const debouncedCity = useDebounce(city, 500);

  const { data: hospitals, isLoading, error } = useHospitals({
    search: debouncedSearch,
    type: type || undefined,
    city: debouncedCity || undefined,
    emergency: emergency ? true : undefined,
  });

  return (
    <div className="min-h-screen bg-mist flex flex-col">
      <Navbar />
      
      <main className="flex-1 max-w-7xl w-full mx-auto px-4 sm:px-6 lg:px-8 py-8">
        <div className="mb-8">
          <h1 className="text-3xl font-bold text-navy-900 mb-2">Hospitals & Clinics</h1>
          <p className="text-slate-600">Find nearby medical facilities, check emergency availability, and view services.</p>
        </div>

        <div className="grid gap-6 lg:grid-cols-[1fr_380px]">
          <div className="space-y-6">
            <div className="bg-white rounded-card shadow-sm border border-slate-200 p-4 grid gap-4 md:grid-cols-2 lg:grid-cols-4 items-end">
              <div className="lg:col-span-2">
                <label className="block text-sm font-medium text-navy-900 mb-1">Search</label>
                <Input 
                  placeholder="Hospital name or department..." 
                  value={search}
                  onChange={(e) => setSearch(e.target.value)}
                />
              </div>
              <div>
                <label className="block text-sm font-medium text-navy-900 mb-1">City</label>
                <Input 
                  placeholder="e.g. New York" 
                  value={city}
                  onChange={(e) => setCity(e.target.value)}
                />
              </div>
              <div>
                <label className="block text-sm font-medium text-navy-900 mb-1">Type</label>
                <Select value={type} onChange={(e) => setType(e.target.value)}>
                  <option value="">All Types</option>
                  <option value="GOVERNMENT">Government</option>
                  <option value="PRIVATE">Private</option>
                </Select>
              </div>
              <div className="lg:col-span-4 pt-2">
                <label className="flex items-center gap-2 text-sm font-medium text-navy-900 cursor-pointer">
                  <input type="checkbox" className="h-4 w-4 rounded border-slate-300 text-medical-600 focus:ring-medical-500" checked={emergency} onChange={(e) => setEmergency(e.target.checked)} />
                  Show only 24/7 emergency facilities
                </label>
              </div>
            </div>

            {isLoading ? (
              <CardSkeletonGrid count={4} />
            ) : error ? (
              <div className="text-center py-12 text-red-500">Failed to load hospitals.</div>
            ) : !hospitals?.length ? (
              <EmptyState 
                title="No hospitals found" 
                body="Try adjusting your filters or search area."
              />
            ) : (
              <div className="grid gap-4 md:grid-cols-2">
                {hospitals.map(h => (
                  <HospitalCard key={h.id} h={h} />
                ))}
              </div>
            )}
          </div>
          
          <aside aria-label="Map placeholder" className="bg-white border border-slate-200 rounded-card sticky top-24 hidden h-[600px] place-items-center overflow-hidden lg:grid">
            <div className="text-center text-slate-500 p-6">
              <MapPin aria-hidden className="mx-auto mb-4 h-10 w-10 text-medical-300" />
              <p className="text-lg font-semibold text-navy-900 mb-2">Map view</p>
              <p className="text-sm">Interactive map will be available here when a maps provider is connected.</p>
            </div>
          </aside>
        </div>
      </main>
    </div>
  );
}
