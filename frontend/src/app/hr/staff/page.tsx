"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import {
  Users,
  Search,
  Filter,
  ArrowRight,
  ShieldCheck,
  Building2,
  Award,
  Inbox,
  UserCheck,
  Plus,
  X,
  Trash2,
  AlertTriangle,
} from "lucide-react";
import {
  hrService,
  type StaffMember,
} from "@/services/hr.service";

export default function HrStaffDirectoryPage() {
  const [staff, setStaff] = useState<StaffMember[]>([]);
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState("");
  const [selectedRole, setSelectedRole] = useState("");
  const [selectedSpecialty, setSelectedSpecialty] = useState("");
  const [loadError, setLoadError] = useState<string | null>(null);
  const [showCreateForm, setShowCreateForm] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);
  const [actionMsg, setActionMsg] = useState<string | null>(null);
  const [form, setForm] = useState({
    employeeCode: "",
    fullName: "",
    email: "",
    phone: "",
    roleTitle: "",
    department: "",
    employmentStatus: "ACTIVE" as "ACTIVE" | "ON_LEAVE" | "INACTIVE",
    licenseNumber: "",
    licenseExpiry: "",
    verificationStatus: "PENDING" as "VERIFIED" | "PENDING" | "EXPIRED",
  });

  const loadStaff = async () => {
    setLoading(true);
    setLoadError(null);
    try {
      const data = await hrService.listStaff({
        search: search || undefined,
        specialty: selectedSpecialty || undefined,
      });
      setStaff(data);
    } catch (err: any) {
      setStaff([]);
      setLoadError(err?.message || "Failed to load workforce directory.");
    } finally {
      setLoading(false);
    }
  };

  const handleCreateStaff = async (e: React.FormEvent) => {
    e.preventDefault();
    setSubmitting(true);
    setFormError(null);
    setActionMsg(null);
    try {
      await hrService.createPersistedStaff({
        employeeCode: form.employeeCode.trim(),
        fullName: form.fullName.trim(),
        email: form.email.trim(),
        phone: form.phone.trim() || undefined,
        roleTitle: form.roleTitle.trim(),
        department: form.department.trim(),
        employmentStatus: form.employmentStatus,
        licenseNumber: form.licenseNumber.trim() || undefined,
        licenseExpiry: form.licenseExpiry.trim() || undefined,
        verificationStatus: form.verificationStatus,
      });
      setShowCreateForm(false);
      setForm({
        employeeCode: "",
        fullName: "",
        email: "",
        phone: "",
        roleTitle: "",
        department: "",
        employmentStatus: "ACTIVE",
        licenseNumber: "",
        licenseExpiry: "",
        verificationStatus: "PENDING",
      });
      setActionMsg("Staff member persisted in PostgreSQL HR roster.");
      await loadStaff();
    } catch (err: any) {
      setFormError(err?.message || "Failed to create HR staff record.");
    } finally {
      setSubmitting(false);
    }
  };

  const handleDeleteStaff = async (member: StaffMember) => {
    if (!window.confirm(`Remove persisted HR record for "${member.fullName}"?`)) return;
    setActionMsg(null);
    try {
      await hrService.deletePersistedStaff(member.id);
      setActionMsg(`Removed staff record for ${member.fullName}.`);
      await loadStaff();
    } catch (err: any) {
      setLoadError(err?.message || "Unable to remove staff record.");
    }
  };

  useEffect(() => {
    loadStaff();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [selectedSpecialty]);

  const handleSearchSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    loadStaff();
  };

  const filteredStaff = staff.filter((s) => {
    if (!selectedRole) return true;
    return s.role === selectedRole;
  });

  return (
    <div className="space-y-6">
      {/* ── Page Header ── */}
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4 border-b border-slate-800 pb-4">
        <div>
          <div className="flex items-center gap-2">
            <Users className="h-6 w-6 text-indigo-400" />
            <h1 className="text-xl sm:text-2xl font-black text-white tracking-tight">
              Clinical Staff Directory & Employment Roster
            </h1>
          </div>
          <p className="text-sm text-slate-400 mt-1">
            Searchable registry of verified medical practitioners, affiliated clinicians, and departmental assignments.
          </p>
        </div>

        <button
          type="button"
          onClick={() => {
            setFormError(null);
            setShowCreateForm((v) => !v);
          }}
          className="inline-flex items-center gap-1.5 rounded-xl bg-indigo-600 hover:bg-indigo-500 text-white font-bold text-xs px-4 py-2.5 min-h-[40px]"
        >
          {showCreateForm ? <X className="h-4 w-4" /> : <Plus className="h-4 w-4" />}
          <span>{showCreateForm ? "Close Form" : "Add Staff Record"}</span>
        </button>
      </div>

      {loadError && (
        <div role="alert" className="rounded-xl border border-rose-800 bg-rose-950/60 p-3 text-xs text-rose-200 flex items-center gap-2">
          <AlertTriangle className="h-4 w-4 shrink-0 text-rose-400" />
          <span>{loadError}</span>
        </div>
      )}

      {actionMsg && (
        <div role="status" className="rounded-xl border border-emerald-800 bg-emerald-950/60 p-3 text-xs text-emerald-200">
          {actionMsg}
        </div>
      )}

      {showCreateForm && (
        <form onSubmit={handleCreateStaff} className="bg-slate-800/80 rounded-2xl p-5 border border-slate-700/60 space-y-3">
          {formError && (
            <div role="alert" className="rounded-lg border border-rose-700 bg-rose-950/60 p-2.5 text-xs text-rose-200">
              {formError}
            </div>
          )}
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3 text-xs">
            <input
              aria-label="Employee code"
              required
              minLength={2}
              value={form.employeeCode}
              onChange={(e) => setForm({ ...form, employeeCode: e.target.value })}
              placeholder="Employee Code (e.g. EMP-101) *"
              className="rounded-xl bg-slate-900 border border-slate-700 px-3 py-2 text-white"
            />
            <input
              aria-label="Full name"
              required
              minLength={2}
              value={form.fullName}
              onChange={(e) => setForm({ ...form, fullName: e.target.value })}
              placeholder="Full Name *"
              className="rounded-xl bg-slate-900 border border-slate-700 px-3 py-2 text-white"
            />
            <input
              aria-label="Email address"
              type="email"
              required
              value={form.email}
              onChange={(e) => setForm({ ...form, email: e.target.value })}
              placeholder="Work Email *"
              className="rounded-xl bg-slate-900 border border-slate-700 px-3 py-2 text-white"
            />
            <input
              aria-label="Role title"
              required
              minLength={2}
              value={form.roleTitle}
              onChange={(e) => setForm({ ...form, roleTitle: e.target.value })}
              placeholder="Role Title (e.g. Senior Nurse) *"
              className="rounded-xl bg-slate-900 border border-slate-700 px-3 py-2 text-white"
            />
            <input
              aria-label="Department"
              required
              minLength={2}
              value={form.department}
              onChange={(e) => setForm({ ...form, department: e.target.value })}
              placeholder="Department (e.g. ICU) *"
              className="rounded-xl bg-slate-900 border border-slate-700 px-3 py-2 text-white"
            />
            <input
              aria-label="License number"
              value={form.licenseNumber}
              onChange={(e) => setForm({ ...form, licenseNumber: e.target.value })}
              placeholder="License / Registration #"
              className="rounded-xl bg-slate-900 border border-slate-700 px-3 py-2 text-white"
            />
            <input
              aria-label="License expiry"
              type="date"
              value={form.licenseExpiry}
              onChange={(e) => setForm({ ...form, licenseExpiry: e.target.value })}
              className="rounded-xl bg-slate-900 border border-slate-700 px-3 py-2 text-white"
            />
            <select
              aria-label="Verification status"
              value={form.verificationStatus}
              onChange={(e) => setForm({ ...form, verificationStatus: e.target.value as any })}
              className="rounded-xl bg-slate-900 border border-slate-700 px-3 py-2 text-white"
            >
              <option value="PENDING">PENDING Verification</option>
              <option value="VERIFIED">VERIFIED</option>
              <option value="EXPIRED">EXPIRED</option>
            </select>
          </div>
          <button
            type="submit"
            disabled={submitting}
            className="rounded-xl bg-indigo-600 hover:bg-indigo-500 text-white font-bold text-xs px-4 py-2 disabled:opacity-50"
          >
            {submitting ? "Persisting Staff..." : "Save HR Staff Record"}
          </button>
        </form>
      )}

      {/* ── Search & Filter Bar ── */}
      <div className="bg-slate-800/80 rounded-2xl p-4 sm:p-5 border border-slate-700/60 shadow-lg space-y-3">
        <form onSubmit={handleSearchSubmit} className="grid grid-cols-1 sm:grid-cols-3 gap-3">
          <div className="relative sm:col-span-1">
            <Search className="absolute left-3.5 top-1/2 -translate-y-1/2 h-4 w-4 text-slate-400" />
            <input
              type="text"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search staff by name..."
              className="w-full bg-slate-900 border border-slate-700 rounded-xl pl-10 pr-3 py-2.5 text-xs text-white placeholder-slate-500 focus:ring-2 focus:ring-indigo-500 min-h-[44px]"
            />
          </div>

          <div>
            <select
              value={selectedRole}
              onChange={(e) => setSelectedRole(e.target.value)}
              className="w-full bg-slate-900 border border-slate-700 rounded-xl px-3 py-2.5 text-xs text-white focus:ring-2 focus:ring-indigo-500 min-h-[44px]"
            >
              <option value="">All Professional Roles</option>
              <option value="DOCTOR">Medical Doctor / Specialist</option>
              <option value="NURSE">Nursing & Clinical Staff</option>
              <option value="HOSPITAL_ADMIN">Hospital Administrator</option>
            </select>
          </div>

          <div>
            <select
              value={selectedSpecialty}
              onChange={(e) => setSelectedSpecialty(e.target.value)}
              className="w-full bg-slate-900 border border-slate-700 rounded-xl px-3 py-2.5 text-xs text-white focus:ring-2 focus:ring-indigo-500 min-h-[44px]"
            >
              <option value="">All Specializations</option>
              <option value="General Medicine">General Medicine</option>
              <option value="Cardiology">Cardiology</option>
              <option value="Emergency Medicine">Emergency Medicine</option>
              <option value="Pediatrics">Pediatrics</option>
              <option value="Orthopedics">Orthopedics</option>
              <option value="Neurology">Neurology</option>
            </select>
          </div>
        </form>
      </div>

      {/* ── Staff List ── */}
      {loading ? (
        <div className="p-12 text-center text-slate-400">
          <div className="animate-spin h-8 w-8 border-2 border-indigo-500 border-t-transparent rounded-full mx-auto mb-3" />
          <p className="text-xs">Querying workforce registry...</p>
        </div>
      ) : filteredStaff.length === 0 ? (
        /* Empty State */
        <div className="bg-slate-800/40 rounded-2xl p-12 border border-dashed border-slate-800 text-center">
          <Inbox className="h-12 w-12 text-slate-600 mx-auto mb-3" />
          <h3 className="text-base font-bold text-slate-300">No staff records available</h3>
          <p className="text-xs text-slate-500 max-w-md mx-auto mt-1">
            No clinical staff or practitioner records match your search criteria. Try modifying your search keywords or specialty filter.
          </p>
        </div>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          {filteredStaff.map((member) => (
            <div
              key={member.id}
              className="bg-slate-800/70 border border-slate-700/60 rounded-2xl p-5 hover:border-slate-600 transition-all flex flex-col justify-between space-y-4"
            >
              <div>
                <div className="flex items-start justify-between gap-2 mb-2">
                  <div className="flex items-center gap-3">
                    <div className="h-10 w-10 rounded-xl bg-slate-900 flex items-center justify-center text-indigo-400 font-bold border border-slate-700">
                      {member.fullName.charAt(0)}
                    </div>
                    <div>
                      <h3 className="font-bold text-white text-sm">{member.fullName}</h3>
                      <span className="text-xs text-slate-400">{member.specialty}</span>
                    </div>
                  </div>

                  <span
                    className={`text-[10px] font-bold px-2 py-0.5 rounded border ${
                      member.verificationStatus === "VERIFIED"
                        ? "bg-emerald-950/60 text-emerald-400 border-emerald-800/60"
                        : "bg-amber-950/60 text-amber-400 border-amber-800/60"
                    }`}
                  >
                    {member.verificationStatus}
                  </span>
                </div>

                <div className="space-y-1.5 mt-3 text-xs">
                  <div className="flex items-center justify-between">
                    <span className="text-slate-400">Department:</span>
                    <span className="text-slate-200 font-medium">{member.department || "General"}</span>
                  </div>

                  <div className="flex items-center justify-between">
                    <span className="text-slate-400">Facility:</span>
                    <span className="text-slate-200 font-medium">{member.hospitalName || "Affiliated Network"}</span>
                  </div>

                  <div className="flex items-center justify-between">
                    <span className="text-slate-400">Qualification / Role:</span>
                    <span className="text-indigo-300 font-mono text-[11px] font-bold">
                      {member.qualification || member.specialty || member.role}
                    </span>
                  </div>

                  {member.registrationNumber && (
                    <div className="flex items-center justify-between">
                      <span className="text-slate-400">Registration / License:</span>
                      <span className="font-mono text-slate-300 text-[11px]">
                        {member.registrationNumber}
                      </span>
                    </div>
                  )}
                </div>
              </div>

              <div className="pt-3 border-t border-slate-700/40 flex items-center justify-between">
                <span className="text-[11px] text-slate-400">
                  {member.employeeCode ? (
                    <>Employee: <strong className="text-white">{member.employeeCode}</strong></>
                  ) : (
                    <>Experience: <strong className="text-white">{member.experienceYears ?? 0} Years</strong></>
                  )}
                </span>

                <div className="flex items-center gap-2">
                  {member.employeeCode && (
                    <button
                      type="button"
                      onClick={() => void handleDeleteStaff(member)}
                      aria-label={`Delete staff record ${member.fullName}`}
                      className="inline-flex items-center gap-1 rounded-xl border border-rose-800/70 bg-rose-950/60 px-3 py-2 text-xs font-bold text-rose-300 hover:bg-rose-900/60 min-h-[44px]"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                      Delete
                    </button>
                  )}
                  <Link
                    href={`/hr/staff/${member.id}`}
                    className="inline-flex items-center gap-1.5 bg-indigo-600 hover:bg-indigo-500 text-white font-bold text-xs px-3.5 py-2 rounded-xl transition-colors shadow-md shadow-indigo-600/20 min-h-[44px]"
                  >
                    <span>Staff Profile</span>
                    <ArrowRight className="h-3.5 w-3.5" />
                  </Link>
                </div>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
