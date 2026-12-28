"use client";

import { useState } from "react";
import Link from "next/link";
import {
  ShieldCheck,
  KeyRound,
  Lock,
  CheckCircle2,
  AlertCircle,
  ArrowLeft,
  Info,
  Shield,
  Clock,
} from "lucide-react";
import { employeeService } from "@/services/employee.service";

export default function EmployeeSecurityPage() {
  const securityInfo = employeeService.getSecurityInfo();

  const [currentPassword, setCurrentPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [statusMessage, setStatusMessage] = useState<{
    type: "success" | "error";
    text: string;
  } | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);

  const handlePasswordChange = async (e: React.FormEvent) => {
    e.preventDefault();
    setStatusMessage(null);

    if (!currentPassword) {
      setStatusMessage({ type: "error", text: "Please enter your current password." });
      return;
    }
    if (newPassword.length < 8) {
      setStatusMessage({ type: "error", text: "New password must be at least 8 characters long." });
      return;
    }
    if (newPassword !== confirmPassword) {
      setStatusMessage({ type: "error", text: "New password and confirmation do not match." });
      return;
    }

    setIsSubmitting(true);
    try {
      const res = await employeeService.changePassword(currentPassword, newPassword);
      setStatusMessage({
        type: "success",
        text: res.message || "Password updated successfully. Other active sessions revoked.",
      });
      setCurrentPassword("");
      setNewPassword("");
      setConfirmPassword("");
    } catch (err) {
      setStatusMessage({
        type: "error",
        text: err instanceof Error ? err.message : "Password update failed. Verify your current password.",
      });
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <div className="space-y-6">
      {/* ── Breadcrumb & Header ── */}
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
              <ShieldCheck className="h-6 w-6 text-emerald-400" />
              <span>Account Security & Credential Protection</span>
            </h1>
            <p className="text-xs sm:text-sm text-slate-400 mt-1">
              Active session monitoring, password management, and clinical account protection.
            </p>
          </div>
        </div>
      </div>

      {/* ── Security Architecture Guarantee ── */}
      <div className="p-3.5 rounded-xl bg-slate-950 border border-slate-800 flex items-center gap-3 text-xs text-slate-400">
        <Lock className="h-4 w-4 shrink-0 text-emerald-400" />
        <span>
          <strong>Cryptographic Safeguard:</strong> JSON Web Tokens (JWT) and refresh tokens are handled securely. Raw tokens, signature keys, and password hashes are strictly barred from UI rendering and telemetry logs.
        </span>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
        {/* Session & Account Security Context */}
        <div className="bg-slate-800/60 border border-slate-700/60 rounded-2xl p-6 space-y-4">
          <h2 className="text-sm font-bold text-white flex items-center gap-2 border-b border-slate-700 pb-3">
            <Shield className="h-4 w-4 text-emerald-400" />
            <span>Active Session Telemetry</span>
          </h2>

          <div className="space-y-3 text-xs">
            <div>
              <span className="text-slate-400 block text-[11px]">User Account Email</span>
              <span className="text-slate-100 font-mono font-semibold">
                {securityInfo?.email || "employee@medinexus.local"}
              </span>
            </div>

            <div>
              <span className="text-slate-400 block text-[11px]">Assigned Workforce Role</span>
              <span className="text-slate-100 font-semibold">
                {securityInfo?.role || "CLINICAL_STAFF"}
              </span>
            </div>

            <div>
              <span className="text-slate-400 block text-[11px]">Email Verification Standing</span>
              <span className="inline-flex items-center gap-1 font-semibold text-emerald-400 mt-0.5">
                <CheckCircle2 className="h-3.5 w-3.5" />
                <span>{securityInfo?.emailVerified ? "Verified Email Address" : "Pending Verification"}</span>
              </span>
            </div>

            <div>
              <span className="text-slate-400 block text-[11px]">Session Authentication Scheme</span>
              <span className="text-slate-300 font-mono">
                {securityInfo?.authMethod || "Password + Signed Bearer Token"}
              </span>
            </div>

            <div>
              <span className="text-slate-400 block text-[11px]">Active Browser Session</span>
              <span className="text-slate-300 flex items-center gap-1.5 mt-0.5">
                <Clock className="h-3.5 w-3.5 text-slate-400" />
                <span>{securityInfo?.lastLoginNotice || "Active browser session"}</span>
              </span>
            </div>
          </div>
        </div>

        {/* Change Password Form */}
        <div className="bg-slate-800/60 border border-slate-700/60 rounded-2xl p-6 space-y-4">
          <h2 className="text-sm font-bold text-white flex items-center gap-2 border-b border-slate-700 pb-3">
            <KeyRound className="h-4 w-4 text-indigo-400" />
            <span>Change Account Password</span>
          </h2>

          <form onSubmit={handlePasswordChange} className="space-y-3 text-xs">
            {statusMessage && (
              <div
                className={`p-3 rounded-xl border flex items-start gap-2 ${
                  statusMessage.type === "success"
                    ? "bg-emerald-950/40 border-emerald-800 text-emerald-300"
                    : "bg-rose-950/40 border-rose-800 text-rose-300"
                }`}
              >
                {statusMessage.type === "success" ? (
                  <CheckCircle2 className="h-4 w-4 shrink-0 mt-0.5" />
                ) : (
                  <AlertCircle className="h-4 w-4 shrink-0 mt-0.5" />
                )}
                <span>{statusMessage.text}</span>
              </div>
            )}

            <div>
              <label className="text-slate-400 block text-[11px] mb-1">
                Current Password
              </label>
              <input
                type="password"
                value={currentPassword}
                onChange={(e) => setCurrentPassword(e.target.value)}
                placeholder="Enter current password"
                className="w-full px-3 py-2 rounded-xl bg-slate-900 border border-slate-700 text-slate-100 placeholder-slate-500 focus:outline-none focus:border-indigo-500 font-mono"
              />
            </div>

            <div>
              <label className="text-slate-400 block text-[11px] mb-1">
                New Password (Minimum 8 characters)
              </label>
              <input
                type="password"
                value={newPassword}
                onChange={(e) => setNewPassword(e.target.value)}
                placeholder="Enter new password"
                className="w-full px-3 py-2 rounded-xl bg-slate-900 border border-slate-700 text-slate-100 placeholder-slate-500 focus:outline-none focus:border-indigo-500 font-mono"
              />
            </div>

            <div>
              <label className="text-slate-400 block text-[11px] mb-1">
                Confirm New Password
              </label>
              <input
                type="password"
                value={confirmPassword}
                onChange={(e) => setConfirmPassword(e.target.value)}
                placeholder="Confirm new password"
                className="w-full px-3 py-2 rounded-xl bg-slate-900 border border-slate-700 text-slate-100 placeholder-slate-500 focus:outline-none focus:border-indigo-500 font-mono"
              />
            </div>

            <button
              type="submit"
              disabled={isSubmitting}
              className="w-full mt-2 py-2.5 px-4 rounded-xl bg-indigo-600 hover:bg-indigo-500 disabled:bg-indigo-800 text-white font-bold transition-colors shadow-md shadow-indigo-900/30 flex items-center justify-center gap-2"
            >
              {isSubmitting ? (
                <>
                  <div className="h-3.5 w-3.5 border-2 border-white border-t-transparent rounded-full animate-spin" />
                  <span>Updating Password...</span>
                </>
              ) : (
                <span>Update Password</span>
              )}
            </button>
          </form>
        </div>
      </div>
    </div>
  );
}
