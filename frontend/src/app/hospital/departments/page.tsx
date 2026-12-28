"use client";

import { useState } from "react";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { hospitalService, type HospitalDepartmentCreatePayload } from "@/services/hospital.service";
import { Button } from "@/components/ui/button";
import {
  FolderTree,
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

export default function HospitalDepartmentsPage() {
  const queryClient = useQueryClient();
  const [searchTerm, setSearchTerm] = useState("");
  const [statusFilter, setStatusFilter] = useState<"all" | "active" | "inactive">("all");
  const [isAddModalOpen, setIsAddModalOpen] = useState(false);
  const [editingDeptId, setEditingDeptId] = useState<string | null>(null);
  const [formError, setFormError] = useState<string | null>(null);
  const [actionFeedback, setActionFeedback] = useState<{ type: "success" | "error"; text: string } | null>(null);

  // Department Form State (used for both Add & Edit)
  const [newDeptName, setNewDeptName] = useState("");
  const [newDeptDesc, setNewDeptDesc] = useState("");
  const [newDeptHeadDoctorId, setNewDeptHeadDoctorId] = useState<string>("");
  const [newDeptActive, setNewDeptActive] = useState(true);

  // Queries
  const { data: hospital } = useQuery({
    queryKey: ["my-hospital-profile"],
    queryFn: () => hospitalService.getMyHospital(),
  });

  const { data: departments = [], isLoading } = useQuery({
    queryKey: ["my-hospital-departments"],
    queryFn: () => hospitalService.getMyDepartments(),
  });

  const { data: doctors = [] } = useQuery({
    queryKey: ["my-hospital-doctors"],
    queryFn: () => hospitalService.getMyDoctors(),
  });

  const addDepartmentMutation = useMutation({
    mutationFn: async (payload: HospitalDepartmentCreatePayload) => {
      if (!hospital?.id) throw new Error("Hospital facility ID not found");
      if (editingDeptId) {
        return hospitalService.updateDepartment(hospital.id, editingDeptId, payload);
      }
      return hospitalService.createDepartment(hospital.id, payload);
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["my-hospital-departments"] });
      queryClient.invalidateQueries({ queryKey: ["my-hospital-stats"] });
      setActionFeedback({
        type: "success",
        text: editingDeptId ? "Clinical department updated." : "Clinical department added.",
      });
      setIsAddModalOpen(false);
      setEditingDeptId(null);
      setNewDeptName("");
      setNewDeptDesc("");
      setNewDeptHeadDoctorId("");
      setNewDeptActive(true);
      setFormError(null);
    },
    onError: (err: any) => {
      setFormError(err?.message || "Failed to save clinical department.");
    },
  });

  const deleteDepartmentMutation = useMutation({
    mutationFn: async (departmentId: string) => {
      if (!hospital?.id) throw new Error("Hospital facility ID not found");
      await hospitalService.deleteDepartment(hospital.id, departmentId);
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["my-hospital-departments"] });
      queryClient.invalidateQueries({ queryKey: ["my-hospital-stats"] });
      setActionFeedback({ type: "success", text: "Clinical department removed." });
    },
    onError: (err: any) => {
      setActionFeedback({ type: "error", text: err?.message || "Failed to delete clinical department." });
    },
  });

  const handleAddSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (!newDeptName.trim()) {
      setFormError("Department name is required.");
      return;
    }
    addDepartmentMutation.mutate({
      name: newDeptName.trim(),
      description: newDeptDesc.trim() || undefined,
      headDoctorId: newDeptHeadDoctorId || null,
      isActive: newDeptActive,
    });
  };

  // Filter departments
  const filteredDepartments = departments.filter((dept) => {
    const matchesSearch =
      dept.name.toLowerCase().includes(searchTerm.toLowerCase()) ||
      (dept.description && dept.description.toLowerCase().includes(searchTerm.toLowerCase()));
    const matchesStatus =
      statusFilter === "all" ||
      (statusFilter === "active" && dept.isActive) ||
      (statusFilter === "inactive" && !dept.isActive);
    return matchesSearch && matchesStatus;
  });

  return (
    <div className="mx-auto max-w-7xl space-y-8">
      {/* Header */}
      <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between rounded-2xl border border-slate-200 bg-white p-6 shadow-xs">
        <div>
          <div className="inline-flex items-center gap-1.5 rounded-full bg-sky-50 px-3 py-1 text-xs font-semibold text-sky-800 border border-sky-200/80 mb-2">
            <FolderTree className="h-3.5 w-3.5 text-sky-700" />
            Clinical Units
          </div>
          <h1 className="text-2xl font-black text-slate-900 tracking-tight">Hospital Departments</h1>
          <p className="text-xs text-slate-500 mt-1">
            Organize specialized healthcare units, clinical leadership, and medical service divisions.
          </p>
        </div>

        <Button
          onClick={() => {
            setEditingDeptId(null);
            setNewDeptName("");
            setNewDeptDesc("");
            setNewDeptHeadDoctorId("");
            setNewDeptActive(true);
            setIsAddModalOpen(true);
            setFormError(null);
          }}
          className="inline-flex items-center gap-2 rounded-xl bg-sky-700 px-4 py-2 text-xs font-semibold text-white shadow-xs hover:bg-sky-800 shrink-0"
        >
          <Plus className="h-4 w-4" />
          Add Department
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

      {/* Filter & Search Bar */}
      <div className="flex flex-col sm:flex-row items-center gap-4 justify-between bg-white p-4 rounded-xl border border-slate-200">
        <div className="relative w-full sm:w-80">
          <Search className="absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
          <input
            type="text"
            placeholder="Search departments..."
            value={searchTerm}
            onChange={(e) => setSearchTerm(e.target.value)}
            className="w-full rounded-lg border border-slate-300 pl-9 pr-3 py-2 text-xs text-slate-900 focus:border-sky-500 focus:outline-hidden"
          />
        </div>

        <div className="flex items-center gap-2 w-full sm:w-auto">
          <span className="text-xs font-medium text-slate-500">Status:</span>
          {(["all", "active", "inactive"] as const).map((s) => (
            <button
              key={s}
              onClick={() => setStatusFilter(s)}
              className={`rounded-lg px-3 py-1 text-xs font-semibold capitalize transition ${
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

      {/* Department Grid */}
      {isLoading ? (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          <Skeleton className="h-44 rounded-2xl" />
          <Skeleton className="h-44 rounded-2xl" />
          <Skeleton className="h-44 rounded-2xl" />
        </div>
      ) : filteredDepartments.length === 0 ? (
        <div className="rounded-2xl border border-dashed border-slate-300 bg-white p-12 text-center">
          <FolderTree className="mx-auto h-12 w-12 text-slate-300" />
          <h3 className="mt-3 text-sm font-bold text-slate-800">No departments found</h3>
          <p className="mt-1 text-xs text-slate-500 max-w-sm mx-auto">
            {departments.length === 0
              ? "No clinical departments have been registered for this facility. Click 'Add Department' to configure one."
              : "No departments match your filter parameters."}
          </p>
        </div>
      ) : (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {filteredDepartments.map((dept) => {
            const headDoc = doctors.find((d) => d.id === dept.headDoctorId);
            return (
              <div
                key={dept.id}
                className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs flex flex-col justify-between hover:border-slate-300 transition"
              >
                <div>
                  <div className="flex items-start justify-between gap-2">
                    <h3 className="font-bold text-slate-900 text-base">{dept.name}</h3>
                    <span
                      className={`inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-2xs font-bold uppercase tracking-wider ${
                        dept.isActive
                          ? "bg-emerald-50 text-emerald-800 border border-emerald-200"
                          : "bg-slate-100 text-slate-600 border border-slate-200"
                      }`}
                    >
                      {dept.isActive ? (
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

                  <p className="mt-2 text-xs text-slate-600 line-clamp-3">
                    {dept.description || "Specialized clinical and diagnostic unit."}
                  </p>
                </div>

                <div className="mt-4 pt-3 border-t border-slate-100 flex items-center justify-between text-xs text-slate-500 gap-2">
                  <div className="inline-flex items-center gap-1.5 truncate">
                    <Stethoscope className="h-3.5 w-3.5 text-sky-700 shrink-0" />
                    <span className="truncate">
                      {headDoc ? `Head: ${headDoc.name}` : "Head: Department Lead"}
                    </span>
                  </div>
                  <div className="flex items-center gap-1.5 shrink-0">
                    <button
                      type="button"
                      onClick={() => {
                        setEditingDeptId(dept.id);
                        setNewDeptName(dept.name);
                        setNewDeptDesc(dept.description || "");
                        setNewDeptHeadDoctorId(dept.headDoctorId || "");
                        setNewDeptActive(dept.isActive);
                        setFormError(null);
                        setIsAddModalOpen(true);
                      }}
                      className="inline-flex items-center gap-1 rounded-lg border border-slate-200 px-2 py-1 text-[11px] font-semibold text-slate-700 hover:bg-slate-50"
                    >
                      <Pencil className="h-3 w-3" /> Edit
                    </button>
                    <button
                      type="button"
                      disabled={deleteDepartmentMutation.isPending}
                      onClick={() => {
                        if (window.confirm(`Remove clinical department "${dept.name}"?`)) {
                          deleteDepartmentMutation.mutate(dept.id);
                        }
                      }}
                      className="inline-flex items-center gap-1 rounded-lg border border-rose-200 px-2 py-1 text-[11px] font-semibold text-rose-700 hover:bg-rose-50 disabled:opacity-50"
                    >
                      <Trash2 className="h-3 w-3" /> Delete
                    </button>
                  </div>
                </div>
              </div>
            );
          })}
        </div>
      )}

      {/* Add Department Modal */}
      {isAddModalOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 p-4">
          <div className="w-full max-w-md rounded-2xl bg-white p-6 shadow-xl border border-slate-200 space-y-4">
            <div className="flex items-center justify-between">
              <h3 className="text-base font-bold text-slate-900 flex items-center gap-2">
                <FolderTree className="h-5 w-5 text-sky-700" />
                {editingDeptId ? "Edit Clinical Department" : "Register Clinical Department"}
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
                  Department Name *
                </label>
                <input
                  type="text"
                  placeholder="e.g. Cardiology, Neurology, Pediatrics"
                  value={newDeptName}
                  onChange={(e) => setNewDeptName(e.target.value)}
                  className="w-full rounded-xl border border-slate-300 px-3 py-2 text-xs text-slate-900 focus:border-sky-500 focus:outline-hidden"
                  required
                />
              </div>

              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1">
                  Description
                </label>
                <textarea
                  rows={3}
                  placeholder="Clinical functions, diagnostic focus, and specialist capabilities..."
                  value={newDeptDesc}
                  onChange={(e) => setNewDeptDesc(e.target.value)}
                  className="w-full rounded-xl border border-slate-300 px-3 py-2 text-xs text-slate-900 focus:border-sky-500 focus:outline-hidden"
                />
              </div>

              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1">
                  Department Head Physician
                </label>
                <select
                  aria-label="Department Head Physician"
                  value={newDeptHeadDoctorId}
                  onChange={(e) => setNewDeptHeadDoctorId(e.target.value)}
                  className="w-full rounded-xl border border-slate-300 px-3 py-2 text-xs text-slate-900 focus:border-sky-500 focus:outline-hidden"
                >
                  <option value="">-- Unassigned --</option>
                  {doctors.map((d) => (
                    <option key={d.id} value={d.id}>
                      Dr. {d.name} {d.specialty ? `(${d.specialty})` : ""}
                    </option>
                  ))}
                </select>
              </div>

              <div className="flex items-center gap-2">
                <input
                  type="checkbox"
                  id="deptActive"
                  checked={newDeptActive}
                  onChange={(e) => setNewDeptActive(e.target.checked)}
                  className="h-4 w-4 rounded-sm border-slate-300 text-sky-600 focus:ring-sky-500"
                />
                <label htmlFor="deptActive" className="text-xs font-medium text-slate-700 cursor-pointer">
                  Department is currently operational and accepting consults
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
                  disabled={addDepartmentMutation.isPending}
                  className="bg-sky-700 text-white text-xs hover:bg-sky-800"
                >
                  {addDepartmentMutation.isPending
                    ? editingDeptId
                      ? "Saving..."
                      : "Adding..."
                    : editingDeptId
                    ? "Save Changes"
                    : "Add Department"}
                </Button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
