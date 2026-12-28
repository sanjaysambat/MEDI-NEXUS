"use client";

import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { emergencyService } from "@/services/emergency.service";
import { useAuthStore } from "@/store/auth-store";
import {
  Ambulance,
  Search,
  Filter,
  Phone,
  MapPin,
  ShieldCheck,
  Info,
  Clock,
  CheckCircle2,
  XCircle,
} from "lucide-react";
import { Skeleton } from "@/components/ui/skeleton";

export default function HospitalAmbulancesPage() {
  const session = useAuthStore((state) => state.session);
  const queryClient = useQueryClient();
  const isSystemAdmin = session?.user?.role === "SYSTEM_ADMIN";
  const [searchTerm, setSearchTerm] = useState("");
  const [statusFilter, setStatusFilter] = useState<string>("all");
  const [feedback, setFeedback] = useState<{ type: "success" | "error"; text: string } | null>(null);

  const { data: ambulancesPage, isLoading } = useQuery({
    queryKey: ["hospital-ambulances-list"],
    queryFn: () => emergencyService.ambulances({ limit: 50 }),
  });

  const updateAvailabilityMutation = useMutation({
    mutationFn: ({ id, nextStatus }: { id: string; nextStatus: "AVAILABLE" | "UNAVAILABLE" }) =>
      emergencyService.updateAmbulance(id, {
        availability_status: nextStatus,
        availability_updated_at: new Date().toISOString(),
      }),
    onSuccess: async () => {
      setFeedback({ type: "success", text: "Ambulance availability status updated." });
      await queryClient.invalidateQueries({ queryKey: ["hospital-ambulances-list"] });
    },
    onError: (err: any) => {
      setFeedback({ type: "error", text: err?.message || "Failed to update ambulance availability." });
    },
  });

  const ambulances = ambulancesPage?.data ?? [];

  const filteredAmbulances = ambulances.filter((item) => {
    const matchesSearch =
      item.providerName.toLowerCase().includes(searchTerm.toLowerCase()) ||
      item.serviceType.toLowerCase().includes(searchTerm.toLowerCase()) ||
      (item.city && item.city.toLowerCase().includes(searchTerm.toLowerCase())) ||
      (item.coverageArea && item.coverageArea.toLowerCase().includes(searchTerm.toLowerCase()));
    const matchesStatus =
      statusFilter === "all" ||
      item.availabilityStatus.toLowerCase() === statusFilter.toLowerCase();
    return matchesSearch && matchesStatus;
  });

  return (
    <div className="mx-auto max-w-7xl space-y-8">
      {/* Header */}
      <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between rounded-2xl border border-slate-200 bg-white p-6 shadow-xs">
        <div>
          <div className="inline-flex items-center gap-1.5 rounded-full bg-sky-50 px-3 py-1 text-xs font-semibold text-sky-800 border border-sky-200/80 mb-2">
            <Ambulance className="h-3.5 w-3.5 text-sky-700" />
            Emergency Fleet Coordination
          </div>
          <h1 className="text-2xl font-black text-slate-900 tracking-tight">Ambulance Fleet Directory</h1>
          <p className="text-xs text-slate-500 mt-1">
            Registered medical transport vehicles, Advanced Life Support (ALS) capabilities, and regional availability.
          </p>
        </div>

        <div className="flex items-center gap-2">
          <span className="rounded-xl border border-slate-200 bg-slate-50 px-3.5 py-2 text-xs font-semibold text-slate-700">
            Total Providers: <strong>{ambulances.length}</strong>
          </span>
        </div>
      </div>

      {/* Mandatory CAD Notice */}
      <div className="rounded-2xl border border-amber-300 bg-amber-50/70 p-5 shadow-xs flex items-start gap-3">
        <Info className="h-5 w-5 text-amber-700 shrink-0 mt-0.5" />
        <div className="space-y-1 text-xs text-amber-900">
          <p className="font-bold">
            Live emergency dispatch/location integration is not connected.
          </p>
          <p>
            Emergency vehicle telemetry is not simulated. No direct integration with municipal 108 CAD networks exists. All transport availability is maintained via verified facility registries.
            {!isSystemAdmin && " Directory status mutations require System Administrator privileges."}
          </p>
        </div>
      </div>

      {feedback && (
        <div
          role={feedback.type === "error" ? "alert" : "status"}
          className={`rounded-xl border px-4 py-3 text-xs font-semibold ${
            feedback.type === "error"
              ? "border-rose-200 bg-rose-50 text-rose-800"
              : "border-emerald-200 bg-emerald-50 text-emerald-800"
          }`}
        >
          {feedback.text}
        </div>
      )}

      {/* Filter and Search Bar */}
      <div className="flex flex-col sm:flex-row items-center gap-4 justify-between bg-white p-4 rounded-xl border border-slate-200">
        <div className="relative w-full sm:w-80">
          <Search className="absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
          <input
            type="text"
            placeholder="Search provider, service type, or city..."
            value={searchTerm}
            onChange={(e) => setSearchTerm(e.target.value)}
            className="w-full rounded-lg border border-slate-300 pl-9 pr-3 py-2 text-xs text-slate-900 focus:border-sky-500 focus:outline-hidden"
          />
        </div>

        <div className="flex items-center gap-2 w-full sm:w-auto">
          <Filter className="h-4 w-4 text-slate-400" />
          <span className="text-xs font-medium text-slate-500">Status:</span>
          {(["all", "available", "unavailable", "unknown", "stale"] as const).map((s) => (
            <button
              key={s}
              onClick={() => setStatusFilter(s)}
              className={`rounded-lg px-2.5 py-1 text-xs font-semibold uppercase tracking-wider transition ${
                statusFilter === s
                  ? "bg-sky-700 text-white"
                  : "bg-slate-100 text-slate-600 hover:bg-slate-200"
              }`}
            >
              {s}
            </button>
          ))}
        </div>
      </div>

      {/* Ambulances List */}
      {isLoading ? (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          <Skeleton className="h-48 rounded-2xl" />
          <Skeleton className="h-48 rounded-2xl" />
          <Skeleton className="h-48 rounded-2xl" />
        </div>
      ) : filteredAmbulances.length === 0 ? (
        <div className="rounded-2xl border border-dashed border-slate-300 bg-white p-12 text-center">
          <Ambulance className="mx-auto h-12 w-12 text-slate-300" />
          <h3 className="mt-3 text-sm font-bold text-slate-800">No ambulance services registered</h3>
          <p className="mt-1 text-xs text-slate-500 max-w-sm mx-auto">
            {ambulances.length === 0
              ? "No ambulance service providers are currently listed in the regional emergency directory."
              : "No ambulance services match your active search filter."}
          </p>
        </div>
      ) : (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {filteredAmbulances.map((amb) => {
            const isAvail = amb.availabilityStatus === "AVAILABLE";
            return (
              <div
                key={amb.id}
                className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs flex flex-col justify-between hover:border-slate-300 transition"
              >
                <div>
                  <div className="flex items-start justify-between gap-2">
                    <div>
                      <h3 className="font-bold text-slate-900 text-sm leading-tight">
                        {amb.providerName}
                      </h3>
                      <p className="text-xs font-semibold text-sky-700 mt-0.5">
                        {amb.serviceType}
                      </p>
                    </div>

                    <span
                      className={`inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-2xs font-bold uppercase tracking-wider ${
                        isAvail
                          ? "bg-emerald-50 text-emerald-800 border border-emerald-200"
                          : "bg-slate-100 text-slate-600 border border-slate-200"
                      }`}
                    >
                      {isAvail ? (
                        <>
                          <CheckCircle2 className="h-3 w-3 text-emerald-600" />
                          AVAILABLE
                        </>
                      ) : (
                        <>
                          <XCircle className="h-3 w-3 text-slate-400" />
                          {amb.availabilityStatus}
                        </>
                      )}
                    </span>
                  </div>

                  <div className="mt-4 space-y-2 text-2xs text-slate-600">
                    {amb.coverageArea && (
                      <div className="flex items-center gap-1.5">
                        <MapPin className="h-3.5 w-3.5 text-slate-400 shrink-0" />
                        <span className="truncate">Coverage: {amb.coverageArea}</span>
                      </div>
                    )}

                    {amb.city && (
                      <div className="flex items-center gap-1.5">
                        <MapPin className="h-3.5 w-3.5 text-slate-400 shrink-0" />
                        <span>{amb.city}{amb.state ? `, ${amb.state}` : ""}</span>
                      </div>
                    )}

                    {amb.contactPhone && (
                      <div className="flex items-center gap-1.5 font-medium text-slate-900">
                        <Phone className="h-3.5 w-3.5 text-sky-700 shrink-0" />
                        <span>{amb.contactPhone}</span>
                      </div>
                    )}

                    {amb.availabilityUpdatedAt && (
                      <div className="flex items-center gap-1.5 text-slate-400">
                        <Clock className="h-3.5 w-3.5 shrink-0" />
                        <span>Updated: {new Date(amb.availabilityUpdatedAt).toLocaleString()}</span>
                      </div>
                    )}
                  </div>
                </div>

                <div className="mt-4 pt-3 border-t border-slate-100 flex items-center justify-between text-2xs text-slate-500">
                  <span className="inline-flex items-center gap-1 text-slate-600">
                    <ShieldCheck className="h-3 w-3 text-slate-400" />
                    {amb.verificationStatus || "DIRECTORY VERIFIED"}
                  </span>
                  {isSystemAdmin ? (
                    <button
                      type="button"
                      disabled={updateAvailabilityMutation.isPending}
                      onClick={() =>
                        updateAvailabilityMutation.mutate({
                          id: amb.id,
                          nextStatus: isAvail ? "UNAVAILABLE" : "AVAILABLE",
                        })
                      }
                      className="rounded-lg border border-sky-200 bg-sky-50 px-2.5 py-1 text-[11px] font-semibold text-sky-800 hover:bg-sky-100 disabled:opacity-50"
                    >
                      Mark {isAvail ? "Unavailable" : "Available"}
                    </button>
                  ) : (
                    <span className="font-mono text-slate-400">
                      ID: {amb.id.slice(0, 8)}
                    </span>
                  )}
                </div>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
