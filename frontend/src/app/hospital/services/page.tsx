"use client";

import { useState } from "react";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { hospitalService, type HospitalServiceCreatePayload } from "@/services/hospital.service";
import { Button } from "@/components/ui/button";
import {
  Briefcase,
  Plus,
  Search,
  CheckCircle2,
  XCircle,
  AlertCircle,
  Stethoscope,
  X,
  Pencil,
  Trash2,
} from "lucide-react";
import { Skeleton } from "@/components/ui/skeleton";

export default function HospitalServicesPage() {
  const queryClient = useQueryClient();
  const [searchTerm, setSearchTerm] = useState("");
  const [isAddModalOpen, setIsAddModalOpen] = useState(false);
  const [editingServiceId, setEditingServiceId] = useState<string | null>(null);
  const [formError, setFormError] = useState<string | null>(null);
  const [actionFeedback, setActionFeedback] = useState<{ type: "success" | "error"; text: string } | null>(null);

  // Service Form State (Add & Edit)
  const [newServiceName, setNewServiceName] = useState("");
  const [newServiceType, setNewServiceType] = useState("CLINICAL");
  const [newServiceDesc, setNewServiceDesc] = useState("");
  const [newServiceActive, setNewServiceActive] = useState(true);

  const { data: hospital } = useQuery({
    queryKey: ["my-hospital-profile"],
    queryFn: () => hospitalService.getMyHospital(),
  });

  const { data: services = [], isLoading } = useQuery({
    queryKey: ["my-hospital-services"],
    queryFn: () => hospitalService.getMyServices(),
  });

  const addServiceMutation = useMutation({
    mutationFn: async (payload: HospitalServiceCreatePayload) => {
      if (!hospital?.id) throw new Error("Hospital facility ID not found");
      if (editingServiceId) {
        return hospitalService.updateService(hospital.id, editingServiceId, payload);
      }
      return hospitalService.createService(hospital.id, payload);
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["my-hospital-services"] });
      queryClient.invalidateQueries({ queryKey: ["my-hospital-stats"] });
      setActionFeedback({
        type: "success",
        text: editingServiceId ? "Clinical service updated." : "Clinical service registered.",
      });
      setIsAddModalOpen(false);
      setEditingServiceId(null);
      setNewServiceName("");
      setNewServiceDesc("");
      setNewServiceActive(true);
      setFormError(null);
    },
    onError: (err: any) => {
      setFormError(err?.message || "Failed to save clinical service.");
    },
  });

  const deleteServiceMutation = useMutation({
    mutationFn: async (serviceId: string) => {
      if (!hospital?.id) throw new Error("Hospital facility ID not found");
      await hospitalService.deleteService(hospital.id, serviceId);
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["my-hospital-services"] });
      queryClient.invalidateQueries({ queryKey: ["my-hospital-stats"] });
      setActionFeedback({ type: "success", text: "Clinical service removed." });
    },
    onError: (err: any) => {
      setActionFeedback({ type: "error", text: err?.message || "Failed to delete clinical service." });
    },
  });

  const handleAddSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (!newServiceName.trim()) {
      setFormError("Service name is required.");
      return;
    }
    addServiceMutation.mutate({
      name: newServiceName.trim(),
      serviceType: newServiceType,
      description: newServiceDesc.trim() || undefined,
      isActive: newServiceActive,
    });
  };

  const filteredServices = services.filter((svc) => {
    return (
      svc.name.toLowerCase().includes(searchTerm.toLowerCase()) ||
      svc.serviceType.toLowerCase().includes(searchTerm.toLowerCase()) ||
      (svc.description && svc.description.toLowerCase().includes(searchTerm.toLowerCase()))
    );
  });

  return (
    <div className="mx-auto max-w-7xl space-y-8">
      {/* Header */}
      <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between rounded-2xl border border-slate-200 bg-white p-6 shadow-xs">
        <div>
          <div className="inline-flex items-center gap-1.5 rounded-full bg-indigo-50 px-3 py-1 text-xs font-semibold text-indigo-800 border border-indigo-200/80 mb-2">
            <Briefcase className="h-3.5 w-3.5 text-indigo-700" />
            Clinical Formulary
          </div>
          <h1 className="text-2xl font-black text-slate-900 tracking-tight">Hospital Clinical Services</h1>
          <p className="text-xs text-slate-500 mt-1">
            Institutional diagnostic tests, treatments, specialized therapies, and surgical capabilities.
          </p>
        </div>

        <Button
          onClick={() => {
            setEditingServiceId(null);
            setNewServiceName("");
            setNewServiceType("CLINICAL");
            setNewServiceDesc("");
            setNewServiceActive(true);
            setIsAddModalOpen(true);
            setFormError(null);
          }}
          className="inline-flex items-center gap-2 rounded-xl bg-indigo-700 px-4 py-2 text-xs font-semibold text-white shadow-xs hover:bg-indigo-800 shrink-0"
        >
          <Plus className="h-4 w-4" />
          Add Service
        </Button>
      </div>

      {actionFeedback && (
        <div
          role={actionFeedback.type === "error" ? "alert" : "status"}
          className={`rounded-xl border px-4 py-3 text-xs font-semibold ${
            actionFeedback.type === "error"
              ? "border-rose-200 bg-rose-50 text-rose-800"
              : "border-emerald-200 bg-emerald-50 text-emerald-800"
          }`}
        >
          {actionFeedback.text}
        </div>
      )}

      {/* Filter and Search Bar */}
      <div className="flex flex-col sm:flex-row items-center gap-4 justify-between bg-white p-4 rounded-xl border border-slate-200">
        <div className="relative w-full sm:w-80">
          <Search className="absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
          <input
            type="text"
            placeholder="Search clinical services..."
            value={searchTerm}
            onChange={(e) => setSearchTerm(e.target.value)}
            className="w-full rounded-lg border border-slate-300 pl-9 pr-3 py-2 text-xs text-slate-900 focus:border-indigo-500 focus:outline-hidden"
          />
        </div>

        <span className="text-xs font-medium text-slate-500">
          Total Services: <strong>{services.length}</strong>
        </span>
      </div>

      {/* Services Grid */}
      {isLoading ? (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          <Skeleton className="h-44 rounded-2xl" />
          <Skeleton className="h-44 rounded-2xl" />
          <Skeleton className="h-44 rounded-2xl" />
        </div>
      ) : filteredServices.length === 0 ? (
        <div className="rounded-2xl border border-dashed border-slate-300 bg-white p-12 text-center">
          <Briefcase className="mx-auto h-12 w-12 text-slate-300" />
          <h3 className="mt-3 text-sm font-bold text-slate-800">No clinical services found</h3>
          <p className="mt-1 text-xs text-slate-500 max-w-sm mx-auto">
            {services.length === 0
              ? "No clinical services have been registered for this facility yet."
              : "No services match your active search filter."}
          </p>
        </div>
      ) : (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {filteredServices.map((svc) => (
            <div
              key={svc.id}
              className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs flex flex-col justify-between hover:border-slate-300 transition"
            >
              <div>
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <h3 className="font-bold text-slate-900 text-sm leading-tight">{svc.name}</h3>
                    <span className="text-2xs font-semibold text-indigo-700 bg-indigo-50 border border-indigo-200 px-2 py-0.5 rounded-full inline-block mt-1 uppercase">
                      {svc.serviceType}
                    </span>
                  </div>

                  <span
                    className={`inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-2xs font-bold uppercase ${
                      svc.isActive
                        ? "bg-emerald-50 text-emerald-800 border border-emerald-200"
                        : "bg-slate-100 text-slate-600 border border-slate-200"
                    }`}
                  >
                    {svc.isActive ? (
                      <>
                        <CheckCircle2 className="h-3 w-3 text-emerald-600" />
                        Active
                      </>
                    ) : (
                      <>
                        <XCircle className="h-3 w-3 text-slate-400" />
                        Inactive
                      </>
                    )}
                  </span>
                </div>

                <p className="mt-3 text-xs text-slate-600 line-clamp-3">
                  {svc.description || "Healthcare facility treatment, procedure, or diagnostic service."}
                </p>
              </div>

              <div className="mt-4 pt-3 border-t border-slate-100 flex items-center justify-between text-2xs text-slate-500">
                <span className="inline-flex items-center gap-1 text-slate-600">
                  <Stethoscope className="h-3 w-3 text-indigo-600" />
                  {svc.id.slice(0, 8)}
                </span>
                <div className="flex items-center gap-1.5">
                  <button
                    type="button"
                    onClick={() => {
                      setEditingServiceId(svc.id);
                      setNewServiceName(svc.name);
                      setNewServiceType(svc.serviceType || "CLINICAL");
                      setNewServiceDesc(svc.description || "");
                      setNewServiceActive(svc.isActive);
                      setFormError(null);
                      setIsAddModalOpen(true);
                    }}
                    className="inline-flex items-center gap-1 rounded-lg border border-slate-200 px-2 py-1 text-[11px] font-semibold text-slate-700 hover:bg-slate-50"
                  >
                    <Pencil className="h-3 w-3" /> Edit
                  </button>
                  <button
                    type="button"
                    disabled={deleteServiceMutation.isPending}
                    onClick={() => {
                      if (window.confirm(`Remove clinical service "${svc.name}"?`)) {
                        deleteServiceMutation.mutate(svc.id);
                      }
                    }}
                    className="inline-flex items-center gap-1 rounded-lg border border-rose-200 px-2 py-1 text-[11px] font-semibold text-rose-700 hover:bg-rose-50 disabled:opacity-50"
                  >
                    <Trash2 className="h-3 w-3" /> Delete
                  </button>
                </div>
              </div>
            </div>
          ))}
        </div>
      )}

      {/* Add Service Modal */}
      {isAddModalOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 p-4">
          <div className="w-full max-w-md rounded-2xl bg-white p-6 shadow-xl border border-slate-200 space-y-4">
            <div className="flex items-center justify-between">
              <h3 className="text-base font-bold text-slate-900 flex items-center gap-2">
                <Briefcase className="h-5 w-5 text-indigo-700" />
                {editingServiceId ? "Edit Clinical Service" : "Register Clinical Service"}
              </h3>
              <button
                onClick={() => setIsAddModalOpen(false)}
                className="text-slate-400 hover:text-slate-600"
              >
                <X className="h-5 w-5" />
              </button>
            </div>

            {formError && (
              <div className="rounded-xl border border-red-200 bg-red-50 p-3 text-xs text-red-900 flex items-center gap-2">
                <AlertCircle className="h-4 w-4 text-red-600 shrink-0" />
                <span>{formError}</span>
              </div>
            )}

            <form onSubmit={handleAddSubmit} className="space-y-4">
              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1">
                  Service Name *
                </label>
                <input
                  type="text"
                  placeholder="e.g. Echocardiogram, Hemodialysis, MRI Scan"
                  value={newServiceName}
                  onChange={(e) => setNewServiceName(e.target.value)}
                  className="w-full rounded-xl border border-slate-300 px-3 py-2 text-xs text-slate-900 focus:border-indigo-500 focus:outline-hidden"
                  required
                />
              </div>

              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1">
                  Service Classification
                </label>
                <select
                  value={newServiceType}
                  onChange={(e) => setNewServiceType(e.target.value)}
                  className="w-full rounded-xl border border-slate-300 px-3 py-2 text-xs text-slate-900 focus:border-indigo-500 focus:outline-hidden"
                >
                  <option value="CLINICAL">Clinical Procedure</option>
                  <option value="DIAGNOSTIC">Diagnostic Testing</option>
                  <option value="SURGICAL">Surgical Treatment</option>
                  <option value="THERAPEUTIC">Therapeutic Care</option>
                  <option value="EMERGENCY">Emergency Care</option>
                </select>
              </div>

              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1">
                  Description
                </label>
                <textarea
                  rows={3}
                  placeholder="Clinical procedures, prerequisites, and operational capabilities..."
                  value={newServiceDesc}
                  onChange={(e) => setNewServiceDesc(e.target.value)}
                  className="w-full rounded-xl border border-slate-300 px-3 py-2 text-xs text-slate-900 focus:border-indigo-500 focus:outline-hidden"
                />
              </div>

              <div className="flex items-center gap-2">
                <input
                  type="checkbox"
                  id="svcActive"
                  checked={newServiceActive}
                  onChange={(e) => setNewServiceActive(e.target.checked)}
                  className="h-4 w-4 rounded-sm border-slate-300 text-indigo-600 focus:ring-indigo-500"
                />
                <label htmlFor="svcActive" className="text-xs font-medium text-slate-700 cursor-pointer">
                  Service is currently active and available for booking
                </label>
              </div>

              <div className="flex items-center justify-end gap-2 pt-2">
                <Button
                  type="button"
                  variant="secondary"
                  onClick={() => setIsAddModalOpen(false)}
                  className="text-xs"
                >
                  Cancel
                </Button>
                <Button
                  type="submit"
                  disabled={addServiceMutation.isPending}
                  className="bg-indigo-700 text-white text-xs hover:bg-indigo-800"
                >
                  {addServiceMutation.isPending
                    ? editingServiceId
                      ? "Saving..."
                      : "Adding..."
                    : editingServiceId
                    ? "Save Changes"
                    : "Add Service"}
                </Button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
