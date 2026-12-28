"use client";

import Link from "next/link";
import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import {
  Users,
  AlertTriangle,
  Search,
  UserCheck,
  ShieldAlert,
  ArrowRight,
  Info,
  Lock,
} from "lucide-react";
import { patientService, PatientProfileData } from "@/services/patient.service";
import { Skeleton } from "@/components/ui/skeleton";
import { EmptyState } from "@/components/ui/states";

export default function GovernmentBeneficiariesPage() {
  const [searchTerm, setSearchTerm] = useState("");
  const [selectedPatient, setSelectedPatient] = useState<{
    id: string;
    fullName?: string;
    email?: string;
  } | null>(null);

  const patientsQuery = useQuery({
    queryKey: ["beneficiary-patient-list"],
    queryFn: () => patientService.list(),
    staleTime: 30_000,
  });

  const allPatients = patientsQuery.data ?? [];
  const searchResults = searchTerm.trim().length >= 2
    ? allPatients.filter(
        (p) =>
          (p.fullName && p.fullName.toLowerCase().includes(searchTerm.toLowerCase())) ||
          (p.id && p.id.toLowerCase().includes(searchTerm.toLowerCase())) ||
          (p.email && p.email.toLowerCase().includes(searchTerm.toLowerCase()))
      )
    : [];

  return (
    <div className="mx-auto max-w-7xl space-y-6">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 border-b border-slate-200/80 pb-6">
        <div>
          <div className="inline-flex items-center gap-1.5 rounded-full bg-blue-50 px-3 py-1 text-xs font-semibold text-blue-800 border border-blue-200">
            <Users className="h-3.5 w-3.5 text-blue-600" />
            Beneficiary Administration
          </div>
          <h1 className="mt-2 text-2xl sm:text-3xl font-extrabold text-slate-900">
            Beneficiary Registry &amp; Verification
          </h1>
          <p className="mt-1 text-sm text-slate-600">
            Citizen verification and healthcare identifier lookup for public assistance schemes.
          </p>
        </div>

        <Link
          href="/government/dashboard"
          className="inline-flex items-center gap-1.5 rounded-xl border border-slate-200 bg-white px-4 py-2.5 text-xs font-semibold text-slate-700 shadow-xs hover:bg-slate-50 transition"
        >
          &larr; Back to Dashboard
        </Link>
      </div>

      {/* Mandatory Architectural Restraint Notice */}
      <div className="rounded-2xl border border-amber-300 bg-amber-50/80 p-5 text-xs text-amber-950 space-y-2">
        <div className="flex items-start gap-3">
          <AlertTriangle className="h-5 w-5 text-amber-700 shrink-0 mt-0.5" />
          <div>
            <h4 className="font-bold text-sm text-amber-900">
              Beneficiary Enrollment Workflow Not Connected
            </h4>
            <p className="mt-1 text-amber-900/90 leading-relaxed">
              Beneficiary enrollment workflow is not connected to the current backend.
              In accordance with database integrity and privacy guidelines, MediNexus AI does not maintain a custom beneficiary enrollment table, nor does it issue government scheme beneficiary cards.
            </p>
            <p className="mt-2 text-amber-800 font-medium">
              Sensitive national identifiers (such as Aadhaar numbers) are never collected, stored, or processed on this platform. The search tool below enables administrative lookup of registered patient IDs for informational verification only.
            </p>
          </div>
        </div>
      </div>

      {/* Patient Search Section */}
      <div className="rounded-2xl border border-slate-200/80 bg-white p-6 shadow-xs space-y-4">
        <div>
          <h3 className="text-sm font-bold text-slate-900">
            Administrative Citizen / Patient Lookup
          </h3>
          <p className="text-xs text-slate-500">
            Search registered patients by name or UUID to verify existing healthcare account records.
          </p>
        </div>

        <div className="relative">
          <Search className="absolute left-3.5 top-1/2 -translate-y-1/2 h-4 w-4 text-slate-400" />
          <input
            type="text"
            placeholder="Type at least 2 characters of patient name or UUID..."
            value={searchTerm}
            onChange={(e) => setSearchTerm(e.target.value)}
            className="w-full rounded-xl border border-slate-200 bg-slate-50/50 pl-10 pr-4 py-2.5 text-xs text-slate-900 placeholder:text-slate-400 focus:bg-white focus:border-indigo-500 focus:outline-none transition"
          />
        </div>

        {patientsQuery.isLoading && (
          <div className="space-y-2">
            {[1, 2].map((i) => (
              <Skeleton key={i} className="h-12 w-full rounded-xl" />
            ))}
          </div>
        )}

        {searchTerm.trim().length >= 2 && !patientsQuery.isLoading && searchResults.length === 0 && (
          <p className="text-xs text-slate-500 italic py-2">
            No matching patient records found.
          </p>
        )}

        {searchResults.length > 0 && (
          <div className="divide-y divide-slate-100 border border-slate-200 rounded-xl overflow-hidden">
            {searchResults.map((patient: PatientProfileData) => (
              <div
                key={patient.id}
                className="p-3.5 flex flex-col sm:flex-row sm:items-center justify-between gap-2 hover:bg-slate-50 transition"
              >
                <div>
                  <span className="text-xs font-bold text-slate-900">
                    {patient.fullName || "Registered Patient"}
                  </span>
                  <div className="text-2xs text-slate-400 font-mono mt-0.5">
                    UUID: {patient.id}
                  </div>
                </div>

                <button
                  type="button"
                  onClick={() =>
                    setSelectedPatient({
                      id: patient.id || "",
                      fullName: patient.fullName,
                      email: patient.email,
                    })
                  }
                  className="inline-flex items-center gap-1 rounded-lg bg-indigo-50 px-3 py-1.5 text-2xs font-semibold text-indigo-700 hover:bg-indigo-100 transition"
                >
                  <UserCheck className="h-3 w-3" />
                  Select for Verification
                </button>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* Selected Citizen Verification Card */}
      {selectedPatient && (
        <div className="rounded-2xl border border-indigo-200 bg-indigo-50/40 p-6 shadow-xs space-y-4">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2">
              <UserCheck className="h-5 w-5 text-indigo-600" />
              <h3 className="text-sm font-bold text-slate-900">
                Citizen Account Identity Verification
              </h3>
            </div>
            <span className="rounded-full bg-indigo-100 px-2.5 py-1 text-2xs font-bold text-indigo-800">
              Account Active
            </span>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 text-xs">
            <div className="p-3 rounded-xl bg-white border border-indigo-100">
              <span className="text-2xs uppercase tracking-wider text-slate-400 font-semibold block">
                Full Name
              </span>
              <span className="text-xs font-bold text-slate-900 mt-1 block">
                {selectedPatient.fullName || "Not Specified"}
              </span>
            </div>

            <div className="p-3 rounded-xl bg-white border border-indigo-100">
              <span className="text-2xs uppercase tracking-wider text-slate-400 font-semibold block">
                Platform Identifier (UUID)
              </span>
              <span className="text-xs font-mono text-slate-700 mt-1 block">
                {selectedPatient.id}
              </span>
            </div>
          </div>

          {/* Privacy & IDOR Safeguard */}
          <div className="flex items-start gap-2.5 p-3 rounded-xl bg-white/80 border border-indigo-200/60 text-2xs text-slate-600">
            <Lock className="h-4 w-4 text-indigo-600 shrink-0 mt-0.5" />
            <div>
              <strong className="text-slate-800">PHI Minimization Safeguard:</strong> Clinical medical records, prescription details, and lab diagnostic findings are protected and excluded from the government administration workspace.
            </div>
          </div>

          <div className="pt-2 flex justify-end">
            <button
              type="button"
              onClick={() => setSelectedPatient(null)}
              className="text-xs text-slate-500 hover:text-slate-700"
            >
              Clear Selection
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
