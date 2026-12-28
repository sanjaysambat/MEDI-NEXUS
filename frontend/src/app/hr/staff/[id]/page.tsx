"use client";

import { use, useEffect, useState, useCallback } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import {
  Users,
  Building2,
  Award,
  FileBadge,
  CheckCircle2,
  Clock,
  ArrowLeft,
  ShieldAlert,
  ShieldCheck,
  Lock,
  Globe,
  Briefcase,
  AlertTriangle,
} from "lucide-react";
import {
  hrService,
  type StaffDetail,
} from "@/services/hr.service";

export default function HrStaffDetailPage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const resolvedParams = use(params);
  const staffId = resolvedParams.id;

  const router = useRouter();
  const [staff, setStaff] = useState<StaffDetail | null>(null);
  const [loading, setLoading] = useState(true);
  const [updating, setUpdating] = useState(false);
  const [actionFeedback, setActionFeedback] = useState<{ type: "success" | "error"; text: string } | null>(null);

  const credentialNotice = hrService.getCredentialNotice();

  const loadStaffProfile = useCallback(async () => {
    setLoading(true);
    try {
      const data = await hrService.getStaffById(staffId);
      setStaff(data);
    } catch {
      setStaff(null);
    } finally {
      setLoading(false);
    }
  }, [staffId]);

  useEffect(() => {
    void loadStaffProfile();
  }, [loadStaffProfile]);

  const handleStatusUpdate = async (payload: Partial<{
    verificationStatus: "VERIFIED" | "PENDING" | "EXPIRED";
    employmentStatus: "ACTIVE" | "ON_LEAVE" | "INACTIVE";
  }>) => {
    if (!staff?.employeeCode) return;
    setUpdating(true);
    setActionFeedback(null);
    try {
      await hrService.updatePersistedStaff(staff.id, payload);
      setActionFeedback({ type: "success", text: "Persisted HR credential/employment status updated." });
      await loadStaffProfile();
    } catch (err: any) {
      setActionFeedback({ type: "error", text: err?.message || "Failed to update HR staff record." });
    } finally {
      setUpdating(false);
    }
  };

  const handleDelete = async () => {
    if (!staff?.employeeCode) return;
    if (!window.confirm(`Delete persisted HR record for "${staff.fullName}"?`)) return;
    setUpdating(true);
    try {
      await hrService.deletePersistedStaff(staff.id);
      router.push("/hr/staff");
    } catch (err: any) {
      setActionFeedback({ type: "error", text: err?.message || "Failed to delete HR staff record." });
      setUpdating(false);
    }
  };

  if (loading) {
    return (
      <div className="p-12 text-center text-slate-400">
        <div className="animate-spin h-8 w-8 border-2 border-indigo-500 border-t-transparent rounded-full mx-auto mb-3" />
        <p className="text-xs">Loading staff credentialing profile...</p>
      </div>
    );
  }

  if (!staff) {
    return (
      <div className="bg-slate-800/40 rounded-2xl p-12 border border-dashed border-slate-800 text-center space-y-3">
        <Users className="h-12 w-12 text-slate-600 mx-auto" />
        <h3 className="text-base font-bold text-slate-300">Staff profile not found</h3>
        <p className="text-xs text-slate-500 max-w-md mx-auto">
          The requested clinical staff record could not be found or has been deactivated.
        </p>
        <Link
          href="/hr/staff"
          className="inline-flex items-center gap-1.5 bg-slate-800 text-slate-300 hover:text-white px-4 py-2 rounded-xl text-xs font-semibold"
        >
          <ArrowLeft className="h-3.5 w-3.5" />
          <span>Back to Staff Directory</span>
        </Link>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      {/* ── Top Bar with Back Button ── */}
      <div className="flex items-center justify-between border-b border-slate-800 pb-4">
        <Link
          href="/hr/staff"
          className="inline-flex items-center gap-1.5 text-xs text-slate-400 hover:text-white font-semibold transition-colors"
        >
          <ArrowLeft className="h-4 w-4" />
          <span>Back to Staff Directory</span>
        </Link>

        <div className="flex flex-wrap items-center gap-2">
          {staff.employeeCode && (
            <>
              <button
                type="button"
                disabled={updating}
                onClick={() =>
                  void handleStatusUpdate({
                    verificationStatus: staff.verificationStatus === "VERIFIED" ? "PENDING" : "VERIFIED",
                  })
                }
                className="rounded-xl bg-emerald-600 hover:bg-emerald-500 text-white px-3 py-1.5 text-xs font-bold disabled:opacity-50"
              >
                {staff.verificationStatus === "VERIFIED" ? "Set Pending" : "Verify Credential"}
              </button>
              <button
                type="button"
                disabled={updating}
                onClick={() =>
                  void handleStatusUpdate({
                    employmentStatus: staff.isActive ? "ON_LEAVE" : "ACTIVE",
                  })
                }
                className="rounded-xl border border-slate-700 bg-slate-800 hover:bg-slate-700 text-slate-200 px-3 py-1.5 text-xs font-bold disabled:opacity-50"
              >
                {staff.isActive ? "Mark On Leave" : "Mark Active"}
              </button>
              <button
                type="button"
                disabled={updating}
                onClick={() => void handleDelete()}
                className="rounded-xl border border-rose-800 bg-rose-950/70 hover:bg-rose-900/70 text-rose-300 px-3 py-1.5 text-xs font-bold disabled:opacity-50"
              >
                Delete Record
              </button>
            </>
          )}
          <span
            className={`text-xs font-bold px-3 py-1 rounded-xl border flex items-center gap-1.5 ${
              staff.verificationStatus === "VERIFIED"
                ? "bg-emerald-950/70 text-emerald-400 border-emerald-800/80"
                : "bg-amber-950/70 text-amber-400 border-amber-800/80"
            }`}
          >
            <ShieldCheck className="h-3.5 w-3.5" />
            <span>{staff.verificationStatus}</span>
          </span>
        </div>
      </div>

      {actionFeedback && (
        <div
          role={actionFeedback.type === "error" ? "alert" : "status"}
          className={`rounded-xl border p-3 text-xs ${
            actionFeedback.type === "error"
              ? "border-rose-800 bg-rose-950/60 text-rose-200"
              : "border-emerald-800 bg-emerald-950/60 text-emerald-200"
          }`}
        >
          {actionFeedback.text}
        </div>
      )}

      {/* ── Staff Identity Header Card ── */}
      <div className="bg-slate-800/90 rounded-2xl p-6 border border-slate-700/60 shadow-xl flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div className="flex items-center gap-4">
          <div className="h-16 w-16 rounded-2xl bg-indigo-950/80 border border-indigo-700/50 flex items-center justify-center text-indigo-400 font-extrabold text-2xl">
            {staff.fullName.charAt(0)}
          </div>
          <div>
            <div className="flex items-center gap-3">
              <h1 className="text-xl font-bold text-white">{staff.fullName}</h1>
              <span className="rounded bg-indigo-950 text-indigo-300 border border-indigo-800 px-2 py-0.5 text-xs font-bold">
                {staff.role}
              </span>
            </div>
            <p className="text-xs text-slate-400 mt-1">
              Specialty: <strong className="text-slate-200">{staff.specialty}</strong> • Hospital:{" "}
              <strong className="text-slate-200">{staff.hospitalName}</strong>
            </p>
            <div className="flex items-center gap-3 text-[11px] text-slate-500 font-mono mt-1">
              <span>Staff ID: {staff.id.slice(0, 8)}...</span>
              {staff.userId && <span>User ID: {staff.userId.slice(0, 8)}...</span>}
            </div>
          </div>
        </div>
      </div>

      {/* ── Details Grid ── */}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-5">
        {/* Employment & Facility Assignment */}
        <div className="bg-slate-800/70 rounded-2xl p-5 border border-slate-700/50 space-y-4">
          <div className="flex items-center gap-2 border-b border-slate-700/40 pb-3">
            <Briefcase className="h-5 w-5 text-indigo-400" />
            <h2 className="font-bold text-white text-sm">Employment & Facility Assignment</h2>
          </div>

          <div className="space-y-3 text-xs">
            <div className="flex items-center justify-between">
              <span className="text-slate-400">Assigned Facility:</span>
              <span className="text-slate-200 font-bold">{staff.hospitalName || "Not assigned"}</span>
            </div>
            <div className="flex items-center justify-between">
              <span className="text-slate-400">Department:</span>
              <span className="text-slate-200 font-medium">{staff.department || "Not recorded"}</span>
            </div>
            <div className="flex items-center justify-between">
              <span className="text-slate-400">Clinical Experience:</span>
              <span className="text-slate-200 font-medium">
                {staff.experienceYears !== undefined ? `${staff.experienceYears} Years` : "Not recorded"}
              </span>
            </div>
            <div className="flex items-center justify-between">
              <span className="text-slate-400">Languages:</span>
              <span className="text-slate-200 font-medium">{staff.languages || "Not recorded"}</span>
            </div>
            <div className="flex items-center justify-between">
              <span className="text-slate-400">Consultation Modes:</span>
              <span className="text-slate-200 font-medium">{staff.consultationModes || "Not recorded"}</span>
            </div>
            <div className="flex items-center justify-between">
              <span className="text-slate-400">Working Hours:</span>
              <span className="text-slate-200 font-mono font-medium">
                {staff.workStartHour !== undefined && staff.workEndHour !== undefined
                  ? `${staff.workStartHour}:00 — ${staff.workEndHour}:00`
                  : "Not recorded"}
              </span>
            </div>
          </div>
        </div>

        {/* Professional Credentials & Licensure */}
        <div className="bg-slate-800/70 rounded-2xl p-5 border border-slate-700/50 space-y-4">
          <div className="flex items-center gap-2 border-b border-slate-700/40 pb-3">
            <Award className="h-5 w-5 text-amber-400" />
            <h2 className="font-bold text-white text-sm">Professional Credentials & Licensure</h2>
          </div>

          <div className="space-y-3 text-xs">
            <div>
              <span className="text-slate-400 block mb-1">Primary Medical Qualification:</span>
              <span className="inline-block px-3 py-1 bg-indigo-950/60 text-indigo-300 border border-indigo-800 font-mono font-bold rounded-lg text-xs">
                {staff.qualification || staff.specialty || "Not recorded"}
              </span>
            </div>

            <div>
              <span className="text-slate-400 block mb-1">Medical Council / License Number:</span>
              <span className="inline-block px-3 py-1 bg-slate-900 text-slate-200 border border-slate-700 font-mono font-bold rounded-lg text-xs">
                {staff.registrationNumber || staff.licenseNumber || "Not recorded"}
              </span>
            </div>

            <div className="flex items-center justify-between pt-1">
              <span className="text-slate-400">Licensing Authority:</span>
              <span className="text-slate-200 font-medium">{staff.licenseAuthority || "Not recorded"}</span>
            </div>

            <div className="flex items-center justify-between">
              <span className="text-slate-400">License Expiry Date:</span>
              <span className="text-slate-200 font-mono font-medium">{staff.licenseExpiry || "Not recorded"}</span>
            </div>
          </div>
        </div>
      </div>

      {/* ── Certifications Section ── */}
      <div className="bg-slate-800/70 rounded-2xl p-5 border border-slate-700/50 space-y-3">
        <div className="flex items-center justify-between border-b border-slate-700/40 pb-3">
          <div className="flex items-center gap-2">
            <FileBadge className="h-5 w-5 text-sky-400" />
            <h2 className="font-bold text-white text-sm">Clinical Certifications & CME</h2>
          </div>
          <span className="text-[10px] text-slate-400">
            {staff.certifications.length} Registered Certifications
          </span>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
          {staff.certifications.length === 0 ? (
            <div className="sm:col-span-2 rounded-xl border border-dashed border-slate-700 bg-slate-900/50 p-4 text-xs text-slate-400">
              No persisted board certifications or CME credentials are recorded for this staff member.
            </div>
          ) : (
            staff.certifications.map((cert) => (
              <div
                key={cert.id}
                className="bg-slate-900/60 border border-slate-800 rounded-xl p-3.5 space-y-1.5"
              >
                <div className="flex items-center justify-between">
                  <span className="font-bold text-xs text-white">{cert.name}</span>
                  <span className="text-[10px] bg-emerald-950 text-emerald-400 border border-emerald-800 px-2 py-0.5 rounded font-bold">
                    {cert.status}
                  </span>
                </div>
                <p className="text-[11px] text-slate-400">Issuing Body: {cert.issuingAuthority}</p>
                <div className="flex items-center gap-3 text-[10px] font-mono text-slate-500 pt-1">
                  <span>Issued: {cert.issueDate || "Not recorded"}</span>
                  <span>Expires: {cert.expiryDate || "Not recorded"}</span>
                </div>
              </div>
            ))
          )}
        </div>
      </div>

      {/* ── Security / Privacy Guarantee Banner ── */}
      <div className="p-4 rounded-xl bg-slate-950 border border-slate-800 text-xs text-slate-400 flex flex-col sm:flex-row items-start sm:items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <Lock className="h-4 w-4 text-emerald-400 shrink-0" />
          <span>Zero Credential Secrets: Password hashes, private keys, and session tokens are strictly excluded from administrative views.</span>
        </div>
        <span className="text-[11px] text-slate-500 font-mono">
          HIPAA & DPDP Data Minimization Compliant
        </span>
      </div>
    </div>
  );
}
