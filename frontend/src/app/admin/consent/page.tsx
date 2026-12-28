"use client";

import { useEffect, useState, useMemo, useCallback } from "react";
import {
  FileCheck2,
  Search,
  Filter,
  CheckCircle2,
  XCircle,
  Clock,
  RefreshCw,
  ShieldCheck,
  Calendar,
  Lock,
} from "lucide-react";
import { adminService, type ConsentRecord } from "@/services/admin.service";

export default function AdminConsentGovernancePage() {
  const [consents, setConsents] = useState<ConsentRecord[]>([]);
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState<string>("ALL");

  const loadData = useCallback(async () => {
    setLoading(true);
    try {
      const res = await adminService.getConsents({ limit: 50 });
      setConsents(res.items || []);
    } catch {
      // error handled
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadData();
  }, [loadData]);

  const filteredConsents = useMemo(() => {
    return consents.filter((c) => {
      const matchSearch =
        c.patient_id.toLowerCase().includes(search.toLowerCase()) ||
        c.consent_type.toLowerCase().includes(search.toLowerCase()) ||
        (c.doctor_id && c.doctor_id.toLowerCase().includes(search.toLowerCase()));
      const matchStatus = statusFilter === "ALL" || c.status.toUpperCase() === statusFilter;
      return matchSearch && matchStatus;
    });
  }, [consents, search, statusFilter]);

  const stats = useMemo(() => {
    const total = consents.length;
    const active = consents.filter((c) => c.status.toUpperCase() === "ACTIVE").length;
    const revoked = consents.filter((c) => c.status.toUpperCase() === "REVOKED").length;
    const expired = consents.filter((c) => c.status.toUpperCase() === "EXPIRED").length;
    return { total, active, revoked, expired };
  }, [consents]);

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <div className="inline-flex items-center gap-1.5 rounded-full bg-purple-50 px-3 py-1 text-xs font-semibold text-purple-800 border border-purple-200">
            <FileCheck2 className="h-3.5 w-3.5 text-purple-600" />
            Patient Data Privacy
          </div>
          <h1 className="mt-2 text-2xl font-bold tracking-tight text-slate-900">
            Patient Consent & Privacy Governance
          </h1>
          <p className="mt-1 text-sm text-slate-500">
            Granular electronic consent artifacts, clinical data access scopes, and revocation audit trails.
          </p>
        </div>

        <button
          onClick={loadData}
          disabled={loading}
          className="inline-flex items-center gap-1.5 rounded-xl border border-slate-200 bg-white px-3 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-50 transition shadow-xs disabled:opacity-50"
        >
          <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} />
          Refresh Consents
        </button>
      </div>

      {/* Aggregate Consent Lifecycle Metrics */}
      <div className="grid grid-cols-2 gap-4 sm:grid-cols-4">
        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
          <p className="text-xs font-semibold uppercase tracking-wider text-slate-500">Total Consent Artifacts</p>
          <p className="mt-2 text-2xl font-bold text-slate-900">{stats.total}</p>
          <p className="mt-1 text-xs text-slate-500">Registered electronic authorizations</p>
        </div>

        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
          <p className="text-xs font-semibold uppercase tracking-wider text-slate-500">Active Unexpired</p>
          <p className="mt-2 text-2xl font-bold text-emerald-700">{stats.active}</p>
          <p className="mt-1 text-xs text-slate-500">Permitting clinical data sharing</p>
        </div>

        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
          <p className="text-xs font-semibold uppercase tracking-wider text-slate-500">Revoked by Patient</p>
          <p className="mt-2 text-2xl font-bold text-rose-700">{stats.revoked}</p>
          <p className="mt-1 text-xs text-slate-500">Immediate access terminated</p>
        </div>

        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
          <p className="text-xs font-semibold uppercase tracking-wider text-slate-500">Expired Validity</p>
          <p className="mt-2 text-2xl font-bold text-slate-600">{stats.expired}</p>
          <p className="mt-1 text-xs text-slate-500">Lapsed authorization windows</p>
        </div>
      </div>

      {/* Consents Table */}
      <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs space-y-4">
        <div className="flex flex-col gap-3 md:flex-row md:items-center">
          <div className="relative flex-1">
            <Search className="absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
            <input
              type="text"
              placeholder="Search consents by patient ID, doctor ID, or scope type..."
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              className="w-full rounded-xl border border-slate-200 pl-9 pr-4 py-2 text-xs focus:border-sky-500 focus:outline-none"
            />
          </div>

          <div className="flex items-center gap-2">
            <select
              value={statusFilter}
              onChange={(e) => setStatusFilter(e.target.value)}
              className="rounded-xl border border-slate-200 bg-white px-3 py-1.5 text-xs text-slate-700 focus:border-sky-500 focus:outline-none"
            >
              <option value="ALL">All Statuses</option>
              <option value="ACTIVE">Active Only</option>
              <option value="REVOKED">Revoked Only</option>
              <option value="EXPIRED">Expired Only</option>
            </select>
          </div>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead>
              <tr className="border-b border-slate-200 bg-slate-50/70 text-slate-600 font-semibold">
                <th className="py-3 px-4">Consent Reference</th>
                <th className="py-3 px-4">Patient Profile</th>
                <th className="py-3 px-4">Clinician / Facility Target</th>
                <th className="py-3 px-4">Scope / Data Type</th>
                <th className="py-3 px-4">Validity Window</th>
                <th className="py-3 px-4">Status</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {filteredConsents.length === 0 ? (
                <tr>
                  <td colSpan={6} className="py-8 text-center text-slate-400">
                    No matching patient consent artifacts found.
                  </td>
                </tr>
              ) : (
                filteredConsents.map((c) => (
                  <tr key={c.id} className="hover:bg-slate-50/60 transition">
                    <td className="py-3 px-4 font-mono font-semibold text-slate-900">
                      {c.id.slice(0, 8)}...
                    </td>
                    <td className="py-3 px-4 font-mono text-slate-600">
                      {c.patient_id.slice(0, 8)}...
                    </td>
                    <td className="py-3 px-4 text-slate-700">
                      {c.doctor_id ? `Doctor: ${c.doctor_id.slice(0, 8)}...` : "Hospital Facility"}
                    </td>
                    <td className="py-3 px-4">
                      <span className="inline-flex items-center rounded-md bg-purple-50 px-2 py-0.5 text-[11px] font-semibold text-purple-800 border border-purple-200">
                        {c.consent_type}
                      </span>
                    </td>
                    <td className="py-3 px-4 text-slate-600">
                      <div className="flex items-center gap-1">
                        <Calendar className="h-3.5 w-3.5 text-slate-400" />
                        <span>Valid until {new Date(c.valid_until).toLocaleDateString()}</span>
                      </div>
                    </td>
                    <td className="py-3 px-4">
                      {c.status.toUpperCase() === "ACTIVE" ? (
                        <span className="inline-flex items-center gap-1 text-emerald-700 font-semibold">
                          <CheckCircle2 className="h-3.5 w-3.5 text-emerald-600" />
                          Active
                        </span>
                      ) : c.status.toUpperCase() === "REVOKED" ? (
                        <span className="inline-flex items-center gap-1 text-rose-700 font-semibold">
                          <XCircle className="h-3.5 w-3.5 text-rose-600" />
                          Revoked
                        </span>
                      ) : (
                        <span className="inline-flex items-center gap-1 text-slate-500">
                          <Clock className="h-3.5 w-3.5 text-slate-400" />
                          Expired
                        </span>
                      )}
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>

      {/* ABDM & DPDP Notice */}
      <div className="rounded-xl border border-slate-200 bg-slate-50 p-4 text-xs text-slate-600 flex items-start gap-2">
        <Lock className="h-4 w-4 text-purple-600 shrink-0 mt-0.5" />
        <div>
          <p className="font-semibold text-slate-800">Consent Management Compliance Notice:</p>
          <p className="mt-0.5 leading-relaxed text-slate-500">
            MediNexus AI complies with the ABDM Electronic Consent Framework and India DPDP 2023 principles. Patients possess unconditional rights to revoke data-sharing authorizations at any time through their patient portal.
          </p>
        </div>
      </div>
    </div>
  );
}
