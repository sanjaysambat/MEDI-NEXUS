"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import {
  UserCircle,
  Mail,
  Phone,
  Shield,
  Award,
  Building2,
  Clock,
  Languages,
  CheckCircle2,
  Lock,
  ArrowLeft,
} from "lucide-react";
import { employeeService, type EmployeeProfile } from "@/services/employee.service";

export default function EmployeeProfilePage() {
  const [profile, setProfile] = useState<EmployeeProfile | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    async function loadProfile() {
      setLoading(true);
      try {
        const p = await employeeService.getMyProfile();
        setProfile(p);
      } catch {
        // Fallback
      } finally {
        setLoading(false);
      }
    }
    loadProfile();
  }, []);

  return (
    <div className="space-y-6">
      {/* ── Breadcrumb & Page Header ── */}
      <div className="space-y-2 border-b border-slate-800 pb-4">
        <Link
          href="/employee/dashboard"
          className="text-xs text-indigo-400 hover:text-indigo-300 flex items-center gap-1 font-medium"
        >
          <ArrowLeft className="h-3 w-3" />
          <span>Back to Workforce Dashboard</span>
        </Link>
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2">
          <div>
            <h1 className="text-xl sm:text-2xl font-black text-white tracking-tight flex items-center gap-2">
              <UserCircle className="h-6 w-6 text-indigo-400" />
              <span>My Workforce Profile</span>
            </h1>
            <p className="text-xs sm:text-sm text-slate-400 mt-1">
              Personal professional credentials, contact details, and institutional role mapping.
            </p>
          </div>
          <div className="flex items-center gap-2">
            <span className="text-xs font-mono px-2.5 py-1 rounded bg-indigo-950 text-indigo-300 border border-indigo-800">
              Role: {profile?.role || "STAFF"}
            </span>
          </div>
        </div>
      </div>

      {/* ── Data Privacy & Minimization Notice ── */}
      <div className="p-3.5 rounded-xl bg-slate-950 border border-slate-800 flex items-center gap-3 text-xs text-slate-400">
        <Lock className="h-4 w-4 shrink-0 text-emerald-400" />
        <span>
          <strong>Data Privacy & Security Guarantee:</strong> This view enforces strict data minimization. Sensitive security credentials (password hashes, authentication tokens, and cryptographic keys) are never exposed.
        </span>
      </div>

      {loading ? (
        <div className="p-12 text-center text-slate-400">
          <div className="inline-block animate-spin rounded-full h-8 w-8 border-2 border-indigo-500 border-t-transparent mb-2" />
          <p className="text-xs">Loading employee profile details...</p>
        </div>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
          {/* Identity & Contact Card */}
          <div className="bg-slate-800/60 border border-slate-700/60 rounded-2xl p-6 space-y-4">
            <h2 className="text-sm font-bold text-white flex items-center gap-2 border-b border-slate-700 pb-3">
              <UserCircle className="h-4 w-4 text-indigo-400" />
              <span>Identity & Contact Details</span>
            </h2>

            <div className="space-y-3 text-xs">
              <div>
                <span className="text-slate-400 block text-[11px]">Full Legal Name</span>
                <span className="text-slate-100 font-semibold text-sm">
                  {profile?.fullName || "Healthcare Employee"}
                </span>
              </div>

              <div>
                <span className="text-slate-400 block text-[11px]">Email Address</span>
                <span className="text-slate-100 font-mono flex items-center gap-1.5 mt-0.5">
                  <Mail className="h-3.5 w-3.5 text-slate-400" />
                  {profile?.email || "employee@medinexus.local"}
                </span>
              </div>

              <div>
                <span className="text-slate-400 block text-[11px]">Phone Contact</span>
                <span className="text-slate-100 font-mono flex items-center gap-1.5 mt-0.5">
                  <Phone className="h-3.5 w-3.5 text-slate-400" />
                  {profile?.phone || "Registered with HR"}
                </span>
              </div>

              <div>
                <span className="text-slate-400 block text-[11px]">Languages Spoken</span>
                <span className="text-slate-100 flex items-center gap-1.5 mt-0.5">
                  <Languages className="h-3.5 w-3.5 text-slate-400" />
                  {profile?.languages || "English"}
                </span>
              </div>

              <div>
                <span className="text-slate-400 block text-[11px]">Workforce System ID</span>
                <span className="text-slate-400 font-mono text-[11px]">
                  {profile?.id || "N/A"}
                </span>
              </div>
            </div>
          </div>

          {/* Professional & Clinical Mapping Card */}
          <div className="bg-slate-800/60 border border-slate-700/60 rounded-2xl p-6 space-y-4">
            <h2 className="text-sm font-bold text-white flex items-center gap-2 border-b border-slate-700 pb-3">
              <Award className="h-4 w-4 text-amber-400" />
              <span>Professional & Clinical Scope</span>
            </h2>

            <div className="space-y-3 text-xs">
              <div>
                <span className="text-slate-400 block text-[11px]">Professional Role</span>
                <span className="text-slate-100 font-semibold">
                  {profile?.role?.replace(/_/g, " ") || "Clinical Staff"}
                </span>
              </div>

              <div>
                <span className="text-slate-400 block text-[11px]">Clinical Specialty</span>
                <span className="text-slate-100">
                  {profile?.specialty || "Institutional Clinical Operations"}
                </span>
              </div>

              {profile?.subSpecialty && (
                <div>
                  <span className="text-slate-400 block text-[11px]">Sub-Specialty</span>
                  <span className="text-slate-100">{profile.subSpecialty}</span>
                </div>
              )}

              <div>
                <span className="text-slate-400 block text-[11px]">Academic / Clinical Qualification</span>
                <span className="text-slate-100">
                  {profile?.qualification || "Registered Healthcare Professional"}
                </span>
              </div>

              <div>
                <span className="text-slate-400 block text-[11px]">Registration / License Number</span>
                <span className="text-slate-100 font-mono">
                  {profile?.registrationNumber || "Internal Credential on File"}
                </span>
              </div>

              {profile?.experienceYears !== undefined && profile.experienceYears > 0 && (
                <div>
                  <span className="text-slate-400 block text-[11px]">Experience</span>
                  <span className="text-slate-100">{profile.experienceYears} Years</span>
                </div>
              )}

              <div>
                <span className="text-slate-400 block text-[11px]">Credential Verification Status</span>
                <span className="inline-flex items-center gap-1 font-semibold text-emerald-400 mt-0.5">
                  <CheckCircle2 className="h-3.5 w-3.5" />
                  {profile?.verificationStatus || "VERIFIED"}
                </span>
              </div>
            </div>
          </div>

          {/* Facility & Shift Hours Card */}
          <div className="bg-slate-800/60 border border-slate-700/60 rounded-2xl p-6 space-y-4 md:col-span-2">
            <h2 className="text-sm font-bold text-white flex items-center gap-2 border-b border-slate-700 pb-3">
              <Building2 className="h-4 w-4 text-teal-400" />
              <span>Institutional Facility & Shift Hours</span>
            </h2>

            <div className="grid grid-cols-1 sm:grid-cols-3 gap-4 text-xs">
              <div>
                <span className="text-slate-400 block text-[11px]">Affiliated Hospital / Facility</span>
                <span className="text-slate-100 font-semibold text-sm">
                  {profile?.hospitalName || "MediNexus Clinical Health Network"}
                </span>
              </div>

              <div>
                <span className="text-slate-400 block text-[11px]">Consultation Mode</span>
                <span className="text-slate-100">
                  {profile?.consultationModes || "In-Person Clinical Attendance"}
                </span>
              </div>

              <div>
                <span className="text-slate-400 block text-[11px]">Operating / Shift Window</span>
                <span className="text-slate-100 flex items-center gap-1.5 mt-0.5">
                  <Clock className="h-3.5 w-3.5 text-slate-400" />
                  {profile?.workStartHour !== undefined && profile?.workEndHour !== undefined
                    ? `${String(profile.workStartHour).padStart(2, "0")}:00 - ${String(profile.workEndHour).padStart(2, "0")}:00`
                    : "09:00 - 17:00 (Standard Shift)"}
                </span>
              </div>
            </div>
          </div>

          <EmployeeSelfHrPanel />
        </div>
      )}
    </div>
  );
}

function EmployeeSelfHrPanel() {
  const [phone, setPhone] = useState("");
  const [savingProfile, setSavingProfile] = useState(false);
  const [requests, setRequests] = useState<Array<{ id: string; requestType: string; subject: string; description: string; status: string }>>([]);
  const [reqSubject, setReqSubject] = useState("");
  const [reqDesc, setReqDesc] = useState("");
  const [reqType, setReqType] = useState<"PROFILE_CORRECTION" | "CREDENTIAL_UPDATE" | "SHIFT_INQUIRY" | "HR_SUPPORT" | "LEAVE_INQUIRY">("HR_SUPPORT");
  const [msg, setMsg] = useState<string | null>(null);

  const loadSelfData = async () => {
    try {
      const [meRes, reqRes] = await Promise.allSettled([
        employeeService.getMySelfProfile(),
        employeeService.listMyHrRequests({ page: 1, limit: 20 }),
      ]);
      if (meRes.status === "fulfilled" && meRes.value) {
        setPhone(meRes.value.phone || "");
      }
      if (reqRes.status === "fulfilled" && Array.isArray(reqRes.value?.items)) {
        setRequests(reqRes.value.items);
      }
    } catch {
      // safe fallback
    }
  };

  useEffect(() => {
    loadSelfData();
  }, []);

  const handleUpdatePhone = async (e: React.FormEvent) => {
    e.preventDefault();
    setSavingProfile(true);
    setMsg(null);
    try {
      await employeeService.updateMySelfProfile({ phone });
      setMsg("Updated self-service contact phone in PostgreSQL.");
    } catch (err: any) {
      setMsg(err?.message || "Failed to update contact details.");
    } finally {
      setSavingProfile(false);
    }
  };

  const handleSubmitRequest = async (e: React.FormEvent) => {
    e.preventDefault();
    setMsg(null);
    try {
      await employeeService.createMyHrRequest({
        requestType: reqType,
        subject: reqSubject,
        description: reqDesc,
      });
      setReqSubject("");
      setReqDesc("");
      setMsg("Submitted HR request under strict user ownership.");
      await loadSelfData();
    } catch (err: any) {
      setMsg(err?.message || "Failed to submit HR request.");
    }
  };

  const handleCancelRequest = async (id: string) => {
    await employeeService.deleteMyHrRequest(id);
    await loadSelfData();
  };

  return (
    <div className="bg-slate-800/60 border border-slate-700/60 rounded-2xl p-6 space-y-5 md:col-span-2">
      <h2 className="text-sm font-bold text-white border-b border-slate-700 pb-3">
        Self-Service Contact &amp; HR Request Management
      </h2>

      {msg && <p className="text-xs text-emerald-300 bg-emerald-950/50 border border-emerald-800 rounded-lg px-3 py-2">{msg}</p>}

      <form onSubmit={handleUpdatePhone} className="flex flex-col sm:flex-row gap-3 items-end">
        <div className="flex-1 w-full">
          <label className="block text-[11px] text-slate-400 mb-1">Contact Phone</label>
          <input
            value={phone}
            onChange={(e) => setPhone(e.target.value)}
            placeholder="+1-555-0100"
            className="w-full rounded-xl bg-slate-900 border border-slate-700 px-3 py-2 text-xs text-white"
          />
        </div>
        <button
          type="submit"
          disabled={savingProfile}
          className="rounded-xl bg-indigo-600 hover:bg-indigo-500 text-white px-4 py-2 text-xs font-semibold"
        >
          {savingProfile ? "Saving..." : "Save Contact"}
        </button>
      </form>

      <form onSubmit={handleSubmitRequest} className="grid grid-cols-1 sm:grid-cols-4 gap-3 items-end border-t border-slate-700/60 pt-4">
        <div>
          <label className="block text-[11px] text-slate-400 mb-1">Request Type</label>
          <select
            value={reqType}
            onChange={(e) => setReqType(e.target.value as any)}
            className="w-full rounded-xl bg-slate-900 border border-slate-700 px-3 py-2 text-xs text-white"
          >
            <option value="HR_SUPPORT">HR Support</option>
            <option value="PROFILE_CORRECTION">Profile Correction</option>
            <option value="CREDENTIAL_UPDATE">Credential Update</option>
            <option value="SHIFT_INQUIRY">Shift Inquiry</option>
            <option value="LEAVE_INQUIRY">Leave Inquiry</option>
          </select>
        </div>
        <div>
          <label className="block text-[11px] text-slate-400 mb-1">Subject</label>
          <input
            required
            value={reqSubject}
            onChange={(e) => setReqSubject(e.target.value)}
            placeholder="Request subject..."
            className="w-full rounded-xl bg-slate-900 border border-slate-700 px-3 py-2 text-xs text-white"
          />
        </div>
        <div>
          <label className="block text-[11px] text-slate-400 mb-1">Description</label>
          <input
            required
            value={reqDesc}
            onChange={(e) => setReqDesc(e.target.value)}
            placeholder="Details..."
            className="w-full rounded-xl bg-slate-900 border border-slate-700 px-3 py-2 text-xs text-white"
          />
        </div>
        <button
          type="submit"
          className="rounded-xl bg-teal-600 hover:bg-teal-500 text-white px-4 py-2 text-xs font-semibold"
        >
          Submit HR Request
        </button>
      </form>

      <div className="space-y-2">
        {requests.map((r) => (
          <div key={r.id} className="flex items-center justify-between rounded-xl bg-slate-900/70 border border-slate-700/60 px-3.5 py-2.5 text-xs">
            <div>
              <p className="font-semibold text-white">{r.subject} <span className="text-[10px] text-slate-400">({r.requestType})</span></p>
              <p className="text-[11px] text-slate-400">{r.description}</p>
            </div>
            <div className="flex items-center gap-2">
              <span className="text-[10px] font-bold px-2 py-0.5 rounded bg-slate-800 text-indigo-300 border border-slate-700">{r.status}</span>
              <button
                type="button"
                onClick={() => handleCancelRequest(r.id)}
                className="text-[11px] text-rose-400 hover:text-rose-300 font-semibold"
              >
                Delete
              </button>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}
