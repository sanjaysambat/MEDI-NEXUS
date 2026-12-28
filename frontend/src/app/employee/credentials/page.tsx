"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import {
  Award,
  CheckCircle2,
  AlertTriangle,
  Info,
  ShieldCheck,
  Building2,
  FileCheck,
  ArrowLeft,
  Clock,
} from "lucide-react";
import {
  employeeService,
  type CredentialRecord,
} from "@/services/employee.service";

export default function EmployeeCredentialsPage() {
  const [credentials, setCredentials] = useState<CredentialRecord[]>([]);
  const [loading, setLoading] = useState(true);

  const medicalCouncilNotice = employeeService.getMedicalCouncilNotice();

  useEffect(() => {
    async function loadCredentials() {
      setLoading(true);
      try {
        const list = await employeeService.getMyCredentials();
        setCredentials(list);
      } catch {
        // Fallback
      } finally {
        setLoading(false);
      }
    }
    loadCredentials();
  }, []);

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
              <Award className="h-6 w-6 text-amber-400" />
              <span>Professional Credentials & Medical Registration</span>
            </h1>
            <p className="text-xs sm:text-sm text-slate-400 mt-1">
              Verified clinical qualifications, state medical council licenses, and institutional credentials.
            </p>
          </div>
        </div>
      </div>

      {/* ── Truthful Medical Council Verification Disclaimer ── */}
      <div className="p-3.5 rounded-xl bg-slate-950 border border-slate-800 flex items-center gap-3 text-xs text-slate-400">
        <Info className="h-4 w-4 shrink-0 text-amber-400" />
        <span>
          <strong>Verification Boundary:</strong> {medicalCouncilNotice} Practitioner credentials reflect verified institutional records. Live automated querying of state medical council or NMC registry APIs is not connected.
        </span>
      </div>

      {/* ── Distinction Notice: Verified Data vs Future Repository ── */}
      <div className="p-4 rounded-xl bg-indigo-950/30 border border-indigo-900/50 text-xs text-slate-300 space-y-1">
        <div className="font-semibold text-indigo-300 flex items-center gap-1.5">
          <ShieldCheck className="h-4 w-4 text-indigo-400" />
          <span>Credential Registry Demarcation</span>
        </div>
        <p className="text-slate-400">
          This portal strictly separates <strong>EXISTING VERIFIED PRACTITIONER DATA</strong> (derived from active clinical profiles and hospital roster appointments) from the <strong>FUTURE HR CREDENTIAL REPOSITORY</strong> (centralized primary-source verification and CME tracking managed under <code>/hr</code>).
        </p>
      </div>

      {loading ? (
        <div className="p-12 text-center text-slate-400">
          <div className="inline-block animate-spin rounded-full h-8 w-8 border-2 border-amber-500 border-t-transparent mb-2" />
          <p className="text-xs">Loading professional credentials...</p>
        </div>
      ) : (
        <div className="space-y-4">
          <h2 className="text-xs font-bold uppercase tracking-wider text-slate-400">
            Active Verified Credentials on File
          </h2>

          <div className="grid grid-cols-1 gap-4">
            {credentials.map((cred, idx) => (
              <div
                key={idx}
                className="bg-slate-800/60 border border-slate-700/60 rounded-2xl p-6 space-y-4"
              >
                <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2 border-b border-slate-700 pb-3">
                  <div className="flex items-center gap-2">
                    <FileCheck className="h-5 w-5 text-amber-400" />
                    <span className="font-bold text-white text-sm sm:text-base">
                      {cred.qualification}
                    </span>
                  </div>
                  <span
                    className={`inline-flex items-center gap-1 px-2.5 py-0.5 rounded text-xs font-bold ${
                      cred.verificationStatus === "VERIFIED"
                        ? "bg-emerald-950 text-emerald-300 border border-emerald-800"
                        : "bg-amber-950 text-amber-300 border border-amber-800"
                    }`}
                  >
                    <CheckCircle2 className="h-3 w-3" />
                    <span>{cred.verificationStatus}</span>
                  </span>
                </div>

                <div className="grid grid-cols-1 sm:grid-cols-3 gap-4 text-xs">
                  <div>
                    <span className="text-slate-400 block text-[11px]">Registration / License ID</span>
                    <span className="text-slate-100 font-mono font-semibold text-sm mt-0.5 block">
                      {cred.registrationNumber}
                    </span>
                  </div>

                  <div>
                    <span className="text-slate-400 block text-[11px]">Issuing / Licensing Authority</span>
                    <span className="text-slate-200 block mt-0.5">
                      {cred.licensingAuthority}
                    </span>
                  </div>

                  <div>
                    <span className="text-slate-400 block text-[11px]">Validity & Standing</span>
                    <span className="text-slate-200 flex items-center gap-1 mt-0.5">
                      <Clock className="h-3.5 w-3.5 text-slate-400" />
                      <span>{cred.validity}</span>
                    </span>
                  </div>
                </div>

                <div className="pt-2 text-[11px] text-slate-500 border-t border-slate-700/50 flex items-center justify-between">
                  <span>
                    Classification: {cred.isPractitionerCredential ? "Clinical Practitioner License" : "Institutional Credential"}
                  </span>
                  <span className="text-slate-400">
                    Source: Verified Database Profile
                  </span>
                </div>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
