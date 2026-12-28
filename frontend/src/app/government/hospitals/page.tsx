"use client";

import Link from "next/link";
import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { MapPin, Siren } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/field";
import { EmptyState, ErrorState } from "@/components/ui/states";
import { governmentService } from "@/services/government.service";

export default function GovernmentHospitalsPage() {
  const [search, setSearch] = useState("");
  const [city, setCity] = useState("");
  const [state, setState] = useState("");
  const [departmentOrService, setDepartmentOrService] = useState("");
  const [emergency, setEmergency] = useState(false);
  const [location, setLocation] = useState<{ latitude: number; longitude: number } | null>(null);
  const [locationError, setLocationError] = useState("");
  const [page, setPage] = useState(1);
  const query = useQuery({
    queryKey: ["government-hospitals", { search, city, state, departmentOrService, emergency, page }],
    queryFn: () => governmentService.hospitals({
      search: search || undefined,
      city: city || undefined,
      state: state || undefined,
      departmentOrService: departmentOrService || undefined,
      emergency: emergency || undefined,
      latitude: location?.latitude,
      longitude: location?.longitude,
      page,
      limit: 12,
    }),
  });
  if (query.error) {
    return (
      <ErrorState
        title="Public hospital directory is unavailable"
        body={query.error instanceof Error ? query.error.message : "Please try again."}
        onRetry={() => void query.refetch()}
      />
    );
  }
  const hospitals = query.data?.data ?? [];
  const pageCount = Math.max(1, Math.ceil((query.data?.meta.total ?? 0) / 12));

  return (
    <div className="mx-auto max-w-6xl space-y-6">
      <header>
        <p className="text-sm font-semibold uppercase tracking-wider text-medical-700">Existing hospital directory</p>
        <h1 className="mt-1 text-3xl font-black text-navy-900">Government hospitals</h1>
        <p className="mt-2 max-w-3xl text-slate-600">
          Results reuse verified Government-type hospital profiles. Confirm services,
          emergency availability, and contact details with the hospital before travelling.
        </p>
      </header>

      <section aria-label="Search public hospitals" className="grid gap-3 rounded-card border border-slate-200 bg-white p-4 sm:grid-cols-2 lg:grid-cols-4">
        <label className="space-y-1 text-sm font-medium text-navy-900">
          Hospital or department
          <Input value={search} onChange={(event) => { setSearch(event.target.value); setPage(1); }} />
        </label>
        <label className="space-y-1 text-sm font-medium text-navy-900">
          City
          <Input value={city} onChange={(event) => { setCity(event.target.value); setPage(1); }} />
        </label>
        <label className="space-y-1 text-sm font-medium text-navy-900">
          State or region
          <Input value={state} onChange={(event) => { setState(event.target.value); setPage(1); }} />
        </label>
        <label className="space-y-1 text-sm font-medium text-navy-900">
          Department or service
          <Input value={departmentOrService} onChange={(event) => { setDepartmentOrService(event.target.value); setPage(1); }} />
        </label>
        <label className="flex items-center gap-2 text-sm font-medium text-navy-900 sm:col-span-2 lg:col-span-4">
          <input
            type="checkbox"
            checked={emergency}
            onChange={(event) => { setEmergency(event.target.checked); setPage(1); }}
            className="h-4 w-4 rounded border-slate-300 text-medical-600 focus:ring-medical-500"
          />
          Only show facilities marked as providing emergency services
        </label>
      </section>

      <div className="flex flex-wrap items-center gap-3">
        <Button
          type="button"
          variant="secondary"
          onClick={() => {
            setLocationError("");
            if (!navigator.geolocation) {
              setLocationError("Location access is not available in this browser.");
              return;
            }
            navigator.geolocation.getCurrentPosition(
              (position) => {
                setLocation({
                  latitude: position.coords.latitude,
                  longitude: position.coords.longitude,
                });
                setPage(1);
              },
              () => setLocationError("Location was not shared. You can still search by city or region."),
              { maximumAge: 60000, timeout: 10000 },
            );
          }}
        >
          {location ? "Refresh nearby results" : "Sort by my location"}
        </Button>
        {location && (
          <Button type="button" variant="secondary" onClick={() => setLocation(null)}>
            Clear location
          </Button>
        )}
        <p className="text-sm text-slate-600">
          Location is used for this search only and is not saved.
        </p>
        {locationError && <p role="alert" className="w-full text-sm text-amber-900">{locationError}</p>}
      </div>

      {query.isLoading ? (
        <p role="status" className="rounded-card border border-slate-200 bg-white p-6 text-slate-600">Searching verified hospital profiles…</p>
      ) : hospitals.length === 0 ? (
        <EmptyState title="No verified government hospitals found" body="Adjust the filters or browse all hospitals in the existing directory." />
      ) : (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {hospitals.map((hospital) => (
            <article key={hospital.id} className="flex flex-col rounded-card border border-slate-200 bg-white p-5 shadow-sm">
              <span className="w-fit rounded-full bg-blue-50 px-3 py-1 text-xs font-semibold text-blue-900">Verified government profile</span>
              <h2 className="mt-3 text-lg font-bold text-navy-900">{hospital.name}</h2>
              {hospital.distanceKm !== null && (
                <p className="mt-2 flex items-center gap-2 text-sm text-slate-600">
                  <MapPin aria-hidden className="h-4 w-4" /> {hospital.distanceKm} km
                </p>
              )}
              <p className="mt-2 text-sm text-slate-600">
                Departments: {hospital.departments.length ? hospital.departments.join(", ") : "Not listed"}
              </p>
              {hospital.emergency && (
                <p className="mt-3 inline-flex items-center gap-2 text-sm font-semibold text-red-800">
                  <Siren aria-hidden className="h-4 w-4" /> Emergency availability marked in directory
                </p>
              )}
              <Link href={`/hospitals/${hospital.id}`} className="mt-auto pt-5">
                <Button variant="secondary" className="w-full">Open hospital details</Button>
              </Link>
            </article>
          ))}
        </div>
      )}

      <nav aria-label="Hospital result pages" className="flex items-center justify-between">
        <p className="text-sm text-slate-600">{query.data?.meta.total ?? 0} verified profiles</p>
        <div className="flex gap-2">
          <Button variant="secondary" disabled={page <= 1} onClick={() => setPage((value) => value - 1)}>Previous</Button>
          <span className="self-center px-2 text-sm" aria-live="polite">Page {page} of {pageCount}</span>
          <Button variant="secondary" disabled={page >= pageCount} onClick={() => setPage((value) => value + 1)}>Next</Button>
        </div>
      </nav>
    </div>
  );
}
