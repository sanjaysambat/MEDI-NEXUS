"use client";

import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { emergencyService, type BloodBank } from "@/services/emergency.service";
import { useAuthStore } from "@/store/auth-store";
import {
  Droplet,
  Search,
  Filter,
  Building2,
  Phone,
  MapPin,
  Clock,
  ShieldCheck,
  CheckCircle2,
  XCircle,
  AlertCircle,
} from "lucide-react";
import { Skeleton } from "@/components/ui/skeleton";

export default function HospitalBloodBankPage() {
  const session = useAuthStore((state) => state.session);
  const queryClient = useQueryClient();
  const canUpdateStock =
    session?.user?.role === "SYSTEM_ADMIN" || session?.user?.role === "HOSPITAL_ADMIN";
  const [searchTerm, setSearchTerm] = useState("");
  const [bloodGroupFilter, setBloodGroupFilter] = useState<string>("all");
  const [editingBankId, setEditingBankId] = useState<string | null>(null);
  const [bloodForm, setBloodForm] = useState({
    blood_group: "O+",
    component_type: "Whole Blood",
    availability_status: "AVAILABLE" as "AVAILABLE" | "UNAVAILABLE" | "UNKNOWN",
  });
  const [feedback, setFeedback] = useState<{ type: "success" | "error"; text: string } | null>(null);

  const { data: bloodBanksPage, isLoading } = useQuery({
    queryKey: ["hospital-blood-banks-list"],
    queryFn: () => emergencyService.bloodBanks({ limit: 50 }),
  });

  const updateStockMutation = useMutation({
    mutationFn: ({ bankId, payload }: { bankId: string; payload: Record<string, unknown> }) =>
      emergencyService.updateBloodAvailability(bankId, payload),
    onSuccess: async () => {
      setFeedback({ type: "success", text: "Blood bank component availability updated." });
      setEditingBankId(null);
      await queryClient.invalidateQueries({ queryKey: ["hospital-blood-banks-list"] });
    },
    onError: (err: any) => {
      setFeedback({
        type: "error",
        text: err?.message || "Failed to update blood component inventory.",
      });
    },
  });

  const bloodBanks: BloodBank[] = bloodBanksPage?.data ?? [];

  const bloodGroups = ["A+", "A-", "B+", "B-", "AB+", "AB-", "O+", "O-"];

  const filteredBanks = bloodBanks.filter((item) => {
    const bank = item.bank;
    const matchesSearch =
      bank.name.toLowerCase().includes(searchTerm.toLowerCase()) ||
      (bank.city && bank.city.toLowerCase().includes(searchTerm.toLowerCase())) ||
      (bank.address && bank.address.toLowerCase().includes(searchTerm.toLowerCase()));

    const matchesGroup =
      bloodGroupFilter === "all" ||
      item.availability.some(
        (a) =>
          a.bloodGroup === bloodGroupFilter && a.availabilityStatus === "AVAILABLE"
      );

    return matchesSearch && matchesGroup;
  });

  return (
    <div className="mx-auto max-w-7xl space-y-8">
      {/* Header */}
      <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between rounded-2xl border border-slate-200 bg-white p-6 shadow-xs">
        <div>
          <div className="inline-flex items-center gap-1.5 rounded-full bg-red-50 px-3 py-1 text-xs font-semibold text-red-800 border border-red-200/80 mb-2">
            <Droplet className="h-3.5 w-3.5 text-red-600" />
            Transfusion Medicine & Critical Stocks
          </div>
          <h1 className="text-2xl font-black text-slate-900 tracking-tight">
            Blood Bank & Component Inventory
          </h1>
          <p className="text-xs text-slate-500 mt-1">
            Accredited regional blood repositories, blood group inventories, and critical transfusion product availability.
          </p>
        </div>

        <div className="flex items-center gap-2">
          <span className="rounded-xl border border-slate-200 bg-slate-50 px-3.5 py-2 text-xs font-semibold text-slate-700">
            Registered Facilities: <strong>{bloodBanks.length}</strong>
          </span>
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
            placeholder="Search blood bank by facility or city..."
            value={searchTerm}
            onChange={(e) => setSearchTerm(e.target.value)}
            className="w-full rounded-lg border border-slate-300 pl-9 pr-3 py-2 text-xs text-slate-900 focus:border-red-500 focus:outline-hidden"
          />
        </div>

        <div className="flex items-center gap-2 w-full sm:w-auto overflow-x-auto pb-1 sm:pb-0">
          <Filter className="h-4 w-4 text-slate-400 shrink-0" />
          <span className="text-xs font-medium text-slate-500 shrink-0">Blood Group:</span>
          <button
            onClick={() => setBloodGroupFilter("all")}
            className={`rounded-lg px-2.5 py-1 text-xs font-semibold transition shrink-0 ${
              bloodGroupFilter === "all"
                ? "bg-red-700 text-white"
                : "bg-slate-100 text-slate-600 hover:bg-slate-200"
            }`}
          >
            All
          </button>
          {bloodGroups.map((bg) => (
            <button
              key={bg}
              onClick={() => setBloodGroupFilter(bg)}
              className={`rounded-lg px-2 py-1 text-xs font-semibold transition shrink-0 ${
                bloodGroupFilter === bg
                  ? "bg-red-700 text-white"
                  : "bg-slate-100 text-slate-600 hover:bg-slate-200"
              }`}
            >
              {bg}
            </button>
          ))}
        </div>
      </div>

      {/* Blood Bank Directory */}
      {isLoading ? (
        <div className="space-y-4">
          <Skeleton className="h-48 rounded-2xl" />
          <Skeleton className="h-48 rounded-2xl" />
        </div>
      ) : filteredBanks.length === 0 ? (
        <div className="rounded-2xl border border-dashed border-slate-300 bg-white p-12 text-center">
          <Droplet className="mx-auto h-12 w-12 text-slate-300" />
          <h3 className="mt-3 text-sm font-bold text-slate-800">No blood banks found</h3>
          <p className="mt-1 text-xs text-slate-500 max-w-sm mx-auto">
            {bloodBanks.length === 0
              ? "No accredited blood banks are currently listed in the directory."
              : "No blood banks match your search or blood group availability criteria."}
          </p>
        </div>
      ) : (
        <div className="space-y-6">
          {filteredBanks.map((item) => {
            const bank = item.bank;
            return (
              <div
                key={bank.id}
                className="rounded-2xl border border-slate-200 bg-white p-6 shadow-xs space-y-4 hover:border-slate-300 transition"
              >
                <div className="flex flex-col sm:flex-row sm:items-start sm:justify-between gap-3">
                  <div>
                    <div className="flex items-center gap-2">
                      <h3 className="font-bold text-slate-900 text-base">{bank.name}</h3>
                      <span className="rounded-full bg-emerald-50 text-emerald-800 border border-emerald-200 px-2.5 py-0.5 text-2xs font-bold uppercase">
                        {bank.verificationStatus || "VERIFIED"}
                      </span>
                    </div>

                    <div className="mt-2 flex flex-wrap items-center gap-4 text-xs text-slate-500">
                      {bank.address && (
                        <span className="inline-flex items-center gap-1">
                          <MapPin className="h-3.5 w-3.5 text-slate-400" />
                          {bank.address}{bank.city ? `, ${bank.city}` : ""}
                        </span>
                      )}
                      {bank.phone && (
                        <span className="inline-flex items-center gap-1 font-medium text-slate-800">
                          <Phone className="h-3.5 w-3.5 text-red-600" />
                          {bank.phone}
                        </span>
                      )}
                    </div>
                  </div>

                  <div className="flex items-center gap-2 shrink-0">
                    <span className="text-2xs font-mono text-slate-400">
                      ID: {bank.id.slice(0, 8)}
                    </span>
                    {canUpdateStock && (
                      <button
                        type="button"
                        onClick={() => {
                          setEditingBankId(editingBankId === bank.id ? null : bank.id);
                          setFeedback(null);
                        }}
                        className="rounded-lg border border-red-200 bg-red-50 px-2.5 py-1 text-[11px] font-semibold text-red-800 hover:bg-red-100"
                      >
                        {editingBankId === bank.id ? "Close Form" : "Update Stock"}
                      </button>
                    )}
                  </div>
                </div>

                {editingBankId === bank.id && (
                  <form
                    onSubmit={(e) => {
                      e.preventDefault();
                      updateStockMutation.mutate({
                        bankId: bank.id,
                        payload: {
                          blood_group: bloodForm.blood_group,
                          component_type: bloodForm.component_type,
                          availability_status: bloodForm.availability_status,
                          availability_updated_at: new Date().toISOString(),
                          verification_status: "VERIFIED",
                        },
                      });
                    }}
                    className="grid gap-3 rounded-xl border border-red-100 bg-red-50/40 p-4 sm:grid-cols-4 text-xs"
                  >
                    <div>
                      <label className="block font-semibold text-slate-700 mb-1">Blood Group</label>
                      <select
                        aria-label="Blood Group"
                        value={bloodForm.blood_group}
                        onChange={(e) => setBloodForm({ ...bloodForm, blood_group: e.target.value })}
                        className="w-full rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs"
                      >
                        {bloodGroups.map((bg) => (
                          <option key={bg} value={bg}>
                            {bg}
                          </option>
                        ))}
                      </select>
                    </div>
                    <div>
                      <label className="block font-semibold text-slate-700 mb-1">Component Type</label>
                      <input
                        aria-label="Component Type"
                        type="text"
                        required
                        value={bloodForm.component_type}
                        onChange={(e) => setBloodForm({ ...bloodForm, component_type: e.target.value })}
                        className="w-full rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs"
                      />
                    </div>
                    <div>
                      <label className="block font-semibold text-slate-700 mb-1">Status</label>
                      <select
                        aria-label="Availability Status"
                        value={bloodForm.availability_status}
                        onChange={(e) =>
                          setBloodForm({
                            ...bloodForm,
                            availability_status: e.target.value as "AVAILABLE" | "UNAVAILABLE" | "UNKNOWN",
                          })
                        }
                        className="w-full rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs"
                      >
                        <option value="AVAILABLE">AVAILABLE</option>
                        <option value="UNAVAILABLE">UNAVAILABLE</option>
                        <option value="UNKNOWN">UNKNOWN</option>
                      </select>
                    </div>
                    <div className="flex items-end">
                      <button
                        type="submit"
                        disabled={updateStockMutation.isPending}
                        className="w-full rounded-lg bg-red-700 px-3 py-1.5 font-semibold text-white hover:bg-red-800 disabled:opacity-50"
                      >
                        {updateStockMutation.isPending ? "Saving..." : "Record Availability"}
                      </button>
                    </div>
                  </form>
                )}

                {/* Component Availability Matrix */}
                <div className="pt-3 border-t border-slate-100">
                  <h4 className="text-xs font-bold uppercase tracking-wider text-slate-500 mb-3">
                    Component Inventory & Availability Status
                  </h4>

                  {item.availability.length === 0 ? (
                    <p className="text-xs text-slate-400 italic">
                      No blood component inventory records reported for this facility.
                    </p>
                  ) : (
                    <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
                      {item.availability.map((comp, idx) => {
                        const isAvail = comp.availabilityStatus === "AVAILABLE";
                        return (
                          <div
                            key={`${comp.bloodGroup}-${comp.componentType}-${idx}`}
                            className={`rounded-xl border p-3 flex flex-col justify-between ${
                              isAvail
                                ? "bg-emerald-50/50 border-emerald-200"
                                : "bg-slate-50 border-slate-200"
                            }`}
                          >
                            <div className="flex items-center justify-between">
                              <span className="text-sm font-black text-slate-900 bg-white px-2 py-0.5 rounded-md border border-slate-200 shadow-2xs">
                                {comp.bloodGroup}
                              </span>
                              <span
                                className={`text-2xs font-bold uppercase px-2 py-0.5 rounded-full ${
                                  isAvail
                                    ? "bg-emerald-100 text-emerald-800"
                                    : "bg-slate-200 text-slate-700"
                                }`}
                              >
                                {comp.availabilityStatus}
                              </span>
                            </div>

                            <p className="mt-2 text-xs font-medium text-slate-700 truncate">
                              {comp.componentType}
                            </p>

                            <div className="mt-2 pt-2 border-t border-slate-200/60 flex items-center gap-1 text-3xs text-slate-400">
                              <Clock className="h-3 w-3" />
                              <span>{new Date(comp.availabilityUpdatedAt).toLocaleDateString()}</span>
                            </div>
                          </div>
                        );
                      })}
                    </div>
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
