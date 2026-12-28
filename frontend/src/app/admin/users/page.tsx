"use client";

import { useEffect, useState, useMemo, useCallback } from "react";
import {
  Users,
  ShieldCheck,
  Search,
  Filter,
  CheckCircle2,
  XCircle,
  Lock,
  RefreshCw,
  AlertCircle,
  KeyRound,
  Building2,
  Trash2,
  Unlock,
} from "lucide-react";
import { useAuthStore } from "@/store/auth-store";
import { hospitalService } from "@/services/hospital.service";
import { pharmacyService } from "@/services/pharmacy.service";
import { insuranceService } from "@/services/insurance.service";
import { ALL_BACKEND_ROLES } from "@/constants/roles";
import { adminService, type SystemSummary } from "@/services/admin.service";

interface PlatformUserDisplay {
  id: string;
  email: string;
  fullName: string;
  role: string;
  isActive: boolean;
  emailVerified: boolean;
  failedLogins: number;
  lockedUntil: string | null;
  hospitalId?: string | null;
  insuranceProviderId?: string | null;
  pharmacyId?: string | null;
  source: string;
}

export default function AdminUsersGovernancePage() {
  const session = useAuthStore((state) => state.session);
  const [summary, setSummary] = useState<SystemSummary | null>(null);
  const [persistedUsers, setPersistedUsers] = useState<PlatformUserDisplay[]>([]);
  const [usersError, setUsersError] = useState<string | null>(null);
  const [hospitals, setHospitals] = useState<Array<{ id: string; name: string }>>([]);
  const [pharmacies, setPharmacies] = useState<Array<{ id: string; name: string }>>([]);
  const [providers, setProviders] = useState<Array<{ id: string; name: string }>>([]);
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState("");
  const [roleFilter, setRoleFilter] = useState<string>("ALL");
  const [statusFilter, setStatusFilter] = useState<string>("ALL");
  const [actionMsg, setActionMsg] = useState<string | null>(null);
  const [creating, setCreating] = useState(false);
  const [newFullName, setNewFullName] = useState("");
  const [newEmail, setNewEmail] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [newRole, setNewRole] = useState<string>("DOCTOR");

  const [assignTarget, setAssignTarget] = useState<PlatformUserDisplay | null>(null);
  const [assignForm, setAssignForm] = useState({
    hospitalId: "",
    insuranceProviderId: "",
    pharmacyId: "",
    department: "",
    roleTitle: "",
    licenseNumber: "",
  });
  const [assigning, setAssigning] = useState(false);

  const loadData = useCallback(async () => {
    setLoading(true);
    setUsersError(null);
    try {
      const [sumRes, usersRes, hospRes, pharmRes, provRes] = await Promise.allSettled([
        adminService.getSystemSummary(),
        adminService.listPlatformUsers({ page: 1, limit: 100 }),
        hospitalService.list({ limit: 50 }),
        pharmacyService.list({ limit: 50 }),
        insuranceService.providers(),
      ]);

      if (sumRes.status === "fulfilled") {
        setSummary(sumRes.value);
      }
      if (hospRes.status === "fulfilled" && Array.isArray(hospRes.value)) {
        setHospitals(hospRes.value.map((h) => ({ id: h.id, name: h.name })));
      }
      if (pharmRes.status === "fulfilled" && Array.isArray(pharmRes.value)) {
        setPharmacies(pharmRes.value.map((p) => ({ id: p.id, name: p.name })));
      }
      if (provRes.status === "fulfilled" && Array.isArray(provRes.value)) {
        setProviders(provRes.value.map((p) => ({ id: p.id, name: p.name })));
      }

      if (usersRes.status === "fulfilled" && Array.isArray(usersRes.value?.items)) {
        setPersistedUsers(
          usersRes.value.items.map((u) => ({
            id: u.id,
            email: u.email,
            fullName: u.fullName,
            role: u.role,
            isActive: u.isActive,
            emailVerified: u.emailVerified,
            failedLogins: u.failedLogins,
            lockedUntil: u.lockedUntil,
            hospitalId: u.hospitalId ?? null,
            insuranceProviderId: u.insuranceProviderId ?? null,
            pharmacyId: u.pharmacyId ?? null,
            source: "PostgreSQL IAM",
          })),
        );
      } else {
        setPersistedUsers([]);
        const err = usersRes.status === "rejected" ? usersRes.reason : null;
        setUsersError(err?.message || "Failed to load persisted IAM users from /api/v1/admin/users.");
      }
    } catch (err: any) {
      setPersistedUsers([]);
      setUsersError(err?.message || "Failed to load persisted IAM directory.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadData();
  }, [loadData]);

  const handleToggleActive = async (u: PlatformUserDisplay) => {
    setActionMsg(null);
    try {
      await adminService.updatePlatformUser(u.id, { isActive: !u.isActive });
      setActionMsg(`Updated active status for ${u.email}`);
      await loadData();
    } catch (err: any) {
      setActionMsg(err?.message || "Unable to update account status");
    }
  };

  const handleRoleChange = async (u: PlatformUserDisplay, nextRole: string) => {
    setActionMsg(null);
    try {
      await adminService.updatePlatformUser(u.id, { role: nextRole });
      setActionMsg(`Assigned role ${nextRole} to ${u.email}`);
      await loadData();
    } catch (err: any) {
      setActionMsg(err?.message || "Unable to update role assignment");
    }
  };

  const handleCreateUser = async (e: React.FormEvent) => {
    e.preventDefault();
    setActionMsg(null);
    setCreating(true);
    try {
      await adminService.createPlatformUser({
        fullName: newFullName,
        email: newEmail,
        password: newPassword,
        role: newRole,
      });
      setNewFullName("");
      setNewEmail("");
      setNewPassword("");
      setActionMsg("Provisioned new platform account.");
      await loadData();
    } catch (err: any) {
      setActionMsg(err?.message || "Failed to provision user account");
    } finally {
      setCreating(false);
    }
  };

  const handleDeleteUser = async (u: PlatformUserDisplay) => {
    if (!window.confirm(`Soft-delete and deactivate platform account "${u.email}"?`)) return;
    setActionMsg(null);
    try {
      await adminService.deletePlatformUser(u.id);
      setActionMsg(`Deactivated and soft-deleted ${u.email}`);
      await loadData();
    } catch (err: any) {
      setActionMsg(err?.message || "Unable to delete user account");
    }
  };

  const handleResetLockout = async (u: PlatformUserDisplay) => {
    setActionMsg(null);
    try {
      await adminService.updatePlatformUser(u.id, { resetLockout: true });
      setActionMsg(`Reset lockout counters for ${u.email}`);
      await loadData();
    } catch (err: any) {
      setActionMsg(err?.message || "Unable to reset account lockout");
    }
  };

  const handleAssignFacility = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!assignTarget) return;
    setAssigning(true);
    setActionMsg(null);
    try {
      await adminService.assignUserFacilityOwnership(assignTarget.id, {
        hospitalId: assignForm.hospitalId || undefined,
        insuranceProviderId: assignForm.insuranceProviderId || undefined,
        pharmacyId: assignForm.pharmacyId || undefined,
        department: assignForm.department.trim() || undefined,
        roleTitle: assignForm.roleTitle.trim() || undefined,
        licenseNumber: assignForm.licenseNumber.trim() || undefined,
      });
      setActionMsg(`Updated facility ownership assignment for ${assignTarget.email}.`);
      setAssignTarget(null);
      await loadData();
    } catch (err: any) {
      setActionMsg(err?.message || "Failed to update facility ownership assignment.");
    } finally {
      setAssigning(false);
    }
  };

  const users: PlatformUserDisplay[] = persistedUsers;

  const filteredUsers = useMemo(() => {
    return users.filter((u) => {
      const matchSearch =
        u.fullName.toLowerCase().includes(search.toLowerCase()) ||
        u.email.toLowerCase().includes(search.toLowerCase());
      const matchRole = roleFilter === "ALL" || u.role === roleFilter;
      const matchStatus =
        statusFilter === "ALL" ||
        (statusFilter === "ACTIVE" && u.isActive) ||
        (statusFilter === "INACTIVE" && !u.isActive);
      return matchSearch && matchRole && matchStatus;
    });
  }, [users, search, roleFilter, statusFilter]);

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <div className="inline-flex items-center gap-1.5 rounded-full bg-blue-50 px-3 py-1 text-xs font-semibold text-blue-800 border border-blue-200">
            <Users className="h-3.5 w-3.5 text-blue-600" />
            Identity Directory
          </div>
          <h1 className="mt-2 text-2xl font-bold tracking-tight text-slate-900">
            User & Identity Governance
          </h1>
          <p className="mt-1 text-sm text-slate-500">
            Platform account registry, credentials lifecycle, lockout status, and role assignments.
          </p>
        </div>

        <button
          onClick={loadData}
          disabled={loading}
          className="inline-flex items-center gap-1.5 rounded-xl border border-slate-200 bg-white px-3 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-50 transition shadow-xs disabled:opacity-50"
        >
          <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} />
          Refresh Registry
        </button>
      </div>

      {usersError && (
        <div role="alert" className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-xs font-semibold text-rose-800 flex items-center gap-2">
          <AlertCircle className="h-4 w-4 text-rose-600 shrink-0" />
          <span>{usersError}</span>
        </div>
      )}

      {/* Aggregate User Metrics */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
          <p className="text-xs font-semibold uppercase tracking-wider text-slate-500">Total System Users</p>
          <p className="mt-2 text-2xl font-bold text-slate-900">
            {summary?.system_summary?.total_users ?? users.length}
          </p>
          <p className="mt-1 text-xs text-slate-500">Recorded across PostgreSQL database</p>
        </div>

        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
          <p className="text-xs font-semibold uppercase tracking-wider text-slate-500">Active User Accounts</p>
          <p className="mt-2 text-2xl font-bold text-emerald-700">
            {summary?.system_summary?.active_users ?? users.filter((u) => u.isActive).length}
          </p>
          <p className="mt-1 text-xs text-slate-500">Permitted for API authentication</p>
        </div>

        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
          <p className="text-xs font-semibold uppercase tracking-wider text-slate-500">Lockout Security Threshold</p>
          <p className="mt-2 text-2xl font-bold text-slate-900">5 Attempts</p>
          <p className="mt-1 text-xs text-slate-500">15-minute temporary lockout policy</p>
        </div>
      </div>

      {/* Quick Provisioning Bar */}
      <form
        onSubmit={handleCreateUser}
        className="rounded-2xl border border-slate-200 bg-white p-4 shadow-xs grid grid-cols-1 md:grid-cols-5 gap-3 items-end"
      >
        <div>
          <label className="block text-[11px] font-semibold text-slate-600 mb-1">Full Name</label>
          <input
            type="text"
            required
            placeholder="Dr. Ada Lovelace"
            value={newFullName}
            onChange={(e) => setNewFullName(e.target.value)}
            className="w-full rounded-xl border border-slate-200 px-3 py-1.5 text-xs focus:border-sky-500 focus:outline-none"
          />
        </div>
        <div>
          <label className="block text-[11px] font-semibold text-slate-600 mb-1">Email</label>
          <input
            type="email"
            required
            placeholder="clinician@hospital.org"
            value={newEmail}
            onChange={(e) => setNewEmail(e.target.value)}
            className="w-full rounded-xl border border-slate-200 px-3 py-1.5 text-xs focus:border-sky-500 focus:outline-none"
          />
        </div>
        <div>
          <label className="block text-[11px] font-semibold text-slate-600 mb-1">Initial Password</label>
          <input
            type="password"
            required
            placeholder="StrongPass1!"
            value={newPassword}
            onChange={(e) => setNewPassword(e.target.value)}
            className="w-full rounded-xl border border-slate-200 px-3 py-1.5 text-xs focus:border-sky-500 focus:outline-none"
          />
        </div>
        <div>
          <label className="block text-[11px] font-semibold text-slate-600 mb-1">Role</label>
          <select
            value={newRole}
            onChange={(e) => setNewRole(e.target.value)}
            className="w-full rounded-xl border border-slate-200 bg-white px-3 py-1.5 text-xs text-slate-700 focus:border-sky-500 focus:outline-none"
          >
            {ALL_BACKEND_ROLES.map((r) => (
              <option key={r} value={r}>
                {r}
              </option>
            ))}
          </select>
        </div>
        <button
          type="submit"
          disabled={creating}
          className="rounded-xl bg-slate-900 hover:bg-slate-800 text-white px-4 py-2 text-xs font-semibold transition disabled:opacity-50"
        >
          {creating ? "Provisioning..." : "Provision User"}
        </button>
      </form>

      {actionMsg && (
        <div className="rounded-xl border border-sky-200 bg-sky-50 px-4 py-2.5 text-xs text-sky-900 font-medium flex items-center gap-2">
          <AlertCircle className="h-4 w-4 text-sky-600 shrink-0" />
          <span>{actionMsg}</span>
        </div>
      )}

      {/* Search & Filters */}
      <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs space-y-4">
        <div className="flex flex-col gap-3 md:flex-row md:items-center">
          <div className="relative flex-1">
            <Search className="absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
            <input
              type="text"
              placeholder="Search by full name or email address..."
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              className="w-full rounded-xl border border-slate-200 pl-9 pr-4 py-2 text-xs focus:border-sky-500 focus:outline-none"
            />
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <div className="flex items-center gap-1.5 text-xs text-slate-500">
              <Filter className="h-3.5 w-3.5" />
              <span>Role:</span>
            </div>
            <select
              value={roleFilter}
              onChange={(e) => setRoleFilter(e.target.value)}
              className="rounded-xl border border-slate-200 bg-white px-3 py-1.5 text-xs text-slate-700 focus:border-sky-500 focus:outline-none"
            >
              <option value="ALL">All Roles ({ALL_BACKEND_ROLES.length})</option>
              {ALL_BACKEND_ROLES.map((r) => (
                <option key={r} value={r}>
                  {r}
                </option>
              ))}
            </select>

            <select
              value={statusFilter}
              onChange={(e) => setStatusFilter(e.target.value)}
              className="rounded-xl border border-slate-200 bg-white px-3 py-1.5 text-xs text-slate-700 focus:border-sky-500 focus:outline-none"
            >
              <option value="ALL">All Statuses</option>
              <option value="ACTIVE">Active Only</option>
              <option value="INACTIVE">Inactive Only</option>
            </select>
          </div>
        </div>

        {/* User Table */}
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead>
              <tr className="border-b border-slate-200 bg-slate-50/70 text-slate-600 font-semibold">
                <th className="py-3 px-4">User Account</th>
                <th className="py-3 px-4">Role</th>
                <th className="py-3 px-4">Status</th>
                <th className="py-3 px-4">Email Verification</th>
                <th className="py-3 px-4">Failed Logins</th>
                <th className="py-3 px-4">Lockout Status</th>
                <th className="py-3 px-4">Source / Governance</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {filteredUsers.length === 0 ? (
                <tr>
                  <td colSpan={7} className="py-8 text-center text-slate-400">
                    No matching user identities found.
                  </td>
                </tr>
              ) : (
                filteredUsers.map((u) => (
                  <tr key={u.id} className="hover:bg-slate-50/60 transition">
                    <td className="py-3 px-4">
                      <p className="font-semibold text-slate-900">{u.fullName}</p>
                      <p className="text-[11px] text-slate-500">{u.email}</p>
                    </td>
                    <td className="py-3 px-4">
                      {u.source === "PostgreSQL IAM" ? (
                        <select
                          aria-label={`Role for ${u.email}`}
                          value={u.role}
                          onChange={(e) => handleRoleChange(u, e.target.value)}
                          className="rounded-md border border-slate-200 bg-slate-50 px-2 py-1 text-[11px] font-semibold text-slate-700"
                        >
                          {ALL_BACKEND_ROLES.map((r) => (
                            <option key={r} value={r}>
                              {r}
                            </option>
                          ))}
                        </select>
                      ) : (
                        <span className="inline-flex items-center gap-1 rounded-md bg-slate-100 px-2 py-0.5 text-[11px] font-semibold text-slate-700">
                          <KeyRound className="h-3 w-3 text-slate-500" />
                          {u.role}
                        </span>
                      )}
                    </td>
                    <td className="py-3 px-4">
                      {u.isActive ? (
                        <span className="inline-flex items-center gap-1 text-emerald-700 font-medium">
                          <CheckCircle2 className="h-3.5 w-3.5 text-emerald-600" />
                          Active
                        </span>
                      ) : (
                        <span className="inline-flex items-center gap-1 text-rose-700 font-medium">
                          <XCircle className="h-3.5 w-3.5 text-rose-600" />
                          Disabled
                        </span>
                      )}
                    </td>
                    <td className="py-3 px-4">
                      {u.emailVerified ? (
                        <span className="text-emerald-700">Verified</span>
                      ) : (
                        <span className="text-amber-700">Unverified</span>
                      )}
                    </td>
                    <td className="py-3 px-4 text-slate-600">{u.failedLogins} / 5</td>
                    <td className="py-3 px-4">
                      {u.lockedUntil ? (
                        <span className="inline-flex items-center gap-1 text-rose-700 font-medium">
                          <Lock className="h-3 w-3" />
                          Locked until {u.lockedUntil}
                        </span>
                      ) : (
                        <span className="text-slate-500">Unlocked</span>
                      )}
                    </td>
                    <td className="py-3 px-4 text-slate-500 text-[11px]">
                      <div className="flex flex-wrap items-center gap-1.5">
                        {u.source === "PostgreSQL IAM" && (
                          <button
                            type="button"
                            onClick={() => {
                              setAssignTarget(u);
                              setAssignForm({
                                hospitalId: u.hospitalId || "",
                                insuranceProviderId: u.insuranceProviderId || "",
                                pharmacyId: u.pharmacyId || "",
                                department: "",
                                roleTitle: "",
                                licenseNumber: "",
                              });
                            }}
                            className="inline-flex items-center gap-1 rounded-md border border-indigo-200 bg-indigo-50 px-2 py-0.5 text-[10px] font-semibold text-indigo-700 hover:bg-indigo-100"
                          >
                            <Building2 className="h-3 w-3" /> Facility
                          </button>
                        )}
                        {u.source === "PostgreSQL IAM" && (u.lockedUntil || u.failedLogins > 0) && (
                          <button
                            type="button"
                            onClick={() => void handleResetLockout(u)}
                            className="inline-flex items-center gap-1 rounded-md border border-amber-200 bg-amber-50 px-2 py-0.5 text-[10px] font-semibold text-amber-800 hover:bg-amber-100"
                          >
                            <Unlock className="h-3 w-3" /> Unlock
                          </button>
                        )}
                        {u.source === "PostgreSQL IAM" && session?.user?.id !== u.id && (
                          <>
                            <button
                              type="button"
                              onClick={() => handleToggleActive(u)}
                              className="rounded-md border border-slate-200 px-2 py-0.5 text-[10px] font-semibold text-slate-700 hover:bg-slate-100"
                            >
                              {u.isActive ? "Deactivate" : "Activate"}
                            </button>
                            <button
                              type="button"
                              onClick={() => void handleDeleteUser(u)}
                              className="inline-flex items-center gap-1 rounded-md border border-rose-200 px-2 py-0.5 text-[10px] font-semibold text-rose-700 hover:bg-rose-50"
                            >
                              <Trash2 className="h-3 w-3" /> Delete
                            </button>
                          </>
                        )}
                      </div>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>

      {/* Security Privacy Notice */}
      <div className="rounded-xl border border-slate-200 bg-slate-50 p-4 text-xs text-slate-600 flex items-start gap-2">
        <ShieldCheck className="h-4 w-4 text-sky-600 shrink-0 mt-0.5" />
        <div>
          <p className="font-semibold text-slate-800">Zero-Trust Credential Security Notice:</p>
          <p className="mt-0.5 leading-relaxed text-slate-500">
            Hashed passwords and refresh token secrets are strictly excluded from API responses and administrative views. Account lockout transitions enforce 15-minute cool-offs upon 5 consecutive failed authentication attempts.
          </p>
        </div>
      </div>

      {assignTarget && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 p-4 backdrop-blur-xs">
          <div className="w-full max-w-md rounded-2xl bg-white p-6 shadow-xl border border-slate-200 space-y-4 text-xs">
            <h2 className="text-base font-bold text-slate-900">
              Assign Facility Ownership: {assignTarget.email}
            </h2>
            <form onSubmit={handleAssignFacility} className="space-y-3">
              <div>
                <label className="block font-semibold text-slate-700 mb-1">Hospital Facility</label>
                <select
                  aria-label="Hospital Facility"
                  value={assignForm.hospitalId}
                  onChange={(e) => setAssignForm({ ...assignForm, hospitalId: e.target.value })}
                  className="w-full rounded-xl border border-slate-200 px-3 py-2"
                >
                  <option value="">-- None / Unassigned --</option>
                  {hospitals.map((h) => (
                    <option key={h.id} value={h.id}>
                      {h.name}
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <label className="block font-semibold text-slate-700 mb-1">Insurance Provider</label>
                <select
                  aria-label="Insurance Provider"
                  value={assignForm.insuranceProviderId}
                  onChange={(e) => setAssignForm({ ...assignForm, insuranceProviderId: e.target.value })}
                  className="w-full rounded-xl border border-slate-200 px-3 py-2"
                >
                  <option value="">-- None / Unassigned --</option>
                  {providers.map((p) => (
                    <option key={p.id} value={p.id}>
                      {p.name}
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <label className="block font-semibold text-slate-700 mb-1">Pharmacy Dispensary</label>
                <select
                  aria-label="Pharmacy Dispensary"
                  value={assignForm.pharmacyId}
                  onChange={(e) => setAssignForm({ ...assignForm, pharmacyId: e.target.value })}
                  className="w-full rounded-xl border border-slate-200 px-3 py-2"
                >
                  <option value="">-- None / Unassigned --</option>
                  {pharmacies.map((p) => (
                    <option key={p.id} value={p.id}>
                      {p.name}
                    </option>
                  ))}
                </select>
              </div>
              <div className="grid grid-cols-2 gap-2">
                <input
                  type="text"
                  placeholder="Department (optional)"
                  value={assignForm.department}
                  onChange={(e) => setAssignForm({ ...assignForm, department: e.target.value })}
                  className="rounded-xl border border-slate-200 px-3 py-2"
                />
                <input
                  type="text"
                  placeholder="Role Title (optional)"
                  value={assignForm.roleTitle}
                  onChange={(e) => setAssignForm({ ...assignForm, roleTitle: e.target.value })}
                  className="rounded-xl border border-slate-200 px-3 py-2"
                />
              </div>
              <div className="flex justify-end gap-2 pt-2 border-t border-slate-100">
                <button
                  type="button"
                  onClick={() => setAssignTarget(null)}
                  className="rounded-xl border border-slate-200 px-4 py-2 font-semibold text-slate-700"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={assigning}
                  className="rounded-xl bg-sky-600 px-4 py-2 font-semibold text-white hover:bg-sky-700 disabled:opacity-50"
                >
                  {assigning ? "Saving..." : "Save Ownership"}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
