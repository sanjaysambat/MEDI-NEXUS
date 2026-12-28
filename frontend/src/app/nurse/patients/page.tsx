"use client";

import { useEffect, useState, useMemo, useCallback } from "react";
import Link from "next/link";
import {
  Users,
  Search,
  Filter,
  Activity,
  CalendarDays,
  FileText,
  AlertCircle,
  RefreshCw,
  ShieldAlert,
  ChevronRight,
  Droplet,
  Heart,
  X,
} from "lucide-react";
import { nurseService, type NursePatientRecord } from "@/services/nurse.service";
import { patientService, type PatientProfileData } from "@/services/patient.service";

export default function NursePatientsPage() {
  const [patients, setPatients] = useState<NursePatientRecord[]>([]);
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState("");
  const [selectedPatientId, setSelectedPatientId] = useState<string | null>(null);
  const [selectedProfile, setSelectedProfile] = useState<PatientProfileData | null>(null);
  const [profileLoading, setProfileLoading] = useState(false);

  const loadPatients = useCallback(async () => {
    setLoading(true);
    try {
      const records = await nurseService.getAssignedPatients();
      setPatients(records);
    } catch {
      setPatients([]);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadPatients();
  }, [loadPatients]);

  const filteredPatients = useMemo(() => {
    return patients.filter((p) => {
      const q = search.toLowerCase().trim();
      if (!q) return true;
      return (
        p.fullName.toLowerCase().includes(q) ||
        p.id.toLowerCase().includes(q) ||
        (p.bloodGroup && p.bloodGroup.toLowerCase().includes(q))
      );
    });
  }, [patients, search]);

  const handleSelectPatient = async (patientId: string) => {
    setSelectedPatientId(patientId);
    setProfileLoading(true);
    try {
      const profile = await patientService.getPatientById(patientId);
      setSelectedProfile(profile);
    } catch {
      setSelectedProfile(null);
    } finally {
      setProfileLoading(false);
    }
  };

  return (
    <div className="space-y-6">
      {/* ── Page Header ── */}
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-900 sm:text-3xl">
            Assigned Clinical Patients Roster
          </h1>
          <p className="mt-1 text-sm text-slate-600">
            Nurse-authorized patient records, clinical history, known allergies, and active clinical encounters.
          </p>
        </div>

        <button
          onClick={loadPatients}
          className="inline-flex items-center gap-2 rounded-xl border border-slate-200 bg-white px-4 py-2 text-sm font-semibold text-slate-700 shadow-sm hover:bg-slate-50 transition-colors"
        >
          <RefreshCw className="h-4 w-4" />
          Refresh Roster
        </button>
      </div>

      {/* ── Search & Filter Controls ── */}
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div className="relative flex-1 max-w-md">
          <Search className="absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
          <input
            aria-label="Search assigned patients by name, UUID, or blood group"
            type="text"
            placeholder="Search by patient name, UUID or blood group..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            className="w-full rounded-xl border border-slate-200 bg-white pl-10 pr-4 py-2 text-sm text-slate-900 placeholder:text-slate-400 focus:border-sky-500 focus:outline-none focus:ring-1 focus:ring-sky-500"
          />
        </div>
        <div className="text-xs text-slate-500 font-medium">
          Showing {filteredPatients.length} of {patients.length} assigned patients
        </div>
      </div>

      {/* ── Patients Table ── */}
      <div className="overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-sm">
        {loading ? (
          <div className="py-12 text-center text-sm text-slate-500">Loading clinical patient records...</div>
        ) : filteredPatients.length === 0 ? (
          <div className="p-12 text-center">
            <Users className="mx-auto h-10 w-10 text-slate-400" />
            <h3 className="mt-3 text-sm font-semibold text-slate-900">No assigned clinical data available.</h3>
            <p className="mt-1 text-xs text-slate-500">
              {search ? "No patients match your search criteria." : "There are currently no patients assigned to your active schedule."}
            </p>
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm text-slate-600">
              <thead className="bg-slate-50/80 text-xs uppercase tracking-wider text-slate-500 border-b border-slate-200">
                <tr>
                  <th className="px-6 py-3.5 font-semibold">Patient Information</th>
                  <th className="px-6 py-3.5 font-semibold">Blood Group</th>
                  <th className="px-6 py-3.5 font-semibold">Allergies / Flags</th>
                  <th className="px-6 py-3.5 font-semibold">Active Encounters</th>
                  <th className="px-6 py-3.5 font-semibold text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {filteredPatients.map((p) => (
                  <tr key={p.id} className="hover:bg-slate-50/60 transition-colors">
                    <td className="px-6 py-4">
                      <div className="font-semibold text-slate-900">{p.fullName}</div>
                      <div className="text-xs text-slate-400 font-mono mt-0.5">ID: {p.id.slice(0, 13)}...</div>
                    </td>
                    <td className="px-6 py-4">
                      {p.bloodGroup ? (
                        <span className="inline-flex items-center gap-1 rounded-full bg-rose-50 px-2.5 py-0.5 text-xs font-semibold text-rose-700 border border-rose-100">
                          <Droplet className="h-3 w-3" />
                          {p.bloodGroup}
                        </span>
                      ) : (
                        <span className="text-xs text-slate-400">Not recorded</span>
                      )}
                    </td>
                    <td className="px-6 py-4">
                      {p.allergies && p.allergies.length > 0 ? (
                        <div className="flex flex-wrap gap-1">
                          {p.allergies.map((a, i) => (
                            <span key={i} className="rounded bg-amber-50 px-2 py-0.5 text-[11px] font-semibold text-amber-700">
                              {a}
                            </span>
                          ))}
                        </div>
                      ) : (
                        <span className="text-xs text-slate-400">None documented</span>
                      )}
                    </td>
                    <td className="px-6 py-4">
                      <span className="inline-flex items-center gap-1.5 rounded-full bg-sky-50 px-2.5 py-0.5 text-xs font-semibold text-sky-700">
                        <CalendarDays className="h-3 w-3" />
                        {p.activeAppointments.length} scheduled
                      </span>
                    </td>
                    <td className="px-6 py-4 text-right space-x-2">
                      <button
                        onClick={() => handleSelectPatient(p.id)}
                        className="rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs font-semibold text-slate-700 shadow-sm hover:bg-slate-50"
                      >
                        Clinical Summary
                      </button>
                      <Link
                        href={`/nurse/vitals?patientId=${p.id}`}
                        className="inline-flex items-center gap-1 rounded-lg bg-sky-600 px-3 py-1.5 text-xs font-semibold text-white shadow-sm hover:bg-sky-500"
                      >
                        <Activity className="h-3 w-3" />
                        Record Vitals
                      </Link>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* ── Slide-over / Modal Patient Clinical Summary ── */}
      {selectedPatientId && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 p-4 backdrop-blur-sm">
          <div className="relative w-full max-w-xl rounded-2xl bg-white p-6 shadow-2xl space-y-5">
            <div className="flex items-center justify-between border-b border-slate-100 pb-3">
              <div className="flex items-center gap-2">
                <Users className="h-5 w-5 text-sky-600" />
                <h3 className="text-lg font-bold text-slate-900">Patient Clinical Summary</h3>
              </div>
              <button
                onClick={() => {
                  setSelectedPatientId(null);
                  setSelectedProfile(null);
                }}
                className="rounded-lg p-1 text-slate-400 hover:bg-slate-100 hover:text-slate-700"
              >
                <X className="h-5 w-5" />
              </button>
            </div>

            {profileLoading ? (
              <div className="py-8 text-center text-sm text-slate-500">Querying patient electronic record...</div>
            ) : selectedProfile ? (
              <div className="space-y-4">
                <div className="grid grid-cols-2 gap-4 rounded-xl bg-slate-50 p-4 text-xs">
                  <div>
                    <span className="text-slate-400 uppercase font-semibold">Full Name</span>
                    <div className="text-sm font-bold text-slate-900 mt-0.5">{selectedProfile.fullName}</div>
                  </div>
                  <div>
                    <span className="text-slate-400 uppercase font-semibold">Contact Email</span>
                    <div className="text-sm font-medium text-slate-700 mt-0.5">{selectedProfile.email}</div>
                  </div>
                  <div>
                    <span className="text-slate-400 uppercase font-semibold">Blood Group</span>
                    <div className="text-sm font-semibold text-rose-700 mt-0.5">{selectedProfile.bloodGroup || "Not recorded"}</div>
                  </div>
                  <div>
                    <span className="text-slate-400 uppercase font-semibold">Gender</span>
                    <div className="text-sm font-medium text-slate-700 mt-0.5">{selectedProfile.gender || "Not specified"}</div>
                  </div>
                </div>

                <div>
                  <h4 className="text-xs font-bold uppercase tracking-wider text-slate-500 mb-2">Documented Allergies</h4>
                  {selectedProfile.allergies && selectedProfile.allergies.length > 0 ? (
                    <div className="flex flex-wrap gap-1.5">
                      {selectedProfile.allergies.map((a, i) => (
                        <span key={i} className="rounded-lg bg-rose-50 border border-rose-200 px-2.5 py-1 text-xs font-semibold text-rose-700">
                          {a}
                        </span>
                      ))}
                    </div>
                  ) : (
                    <p className="text-xs text-slate-500">No known allergies documented in EHR profile.</p>
                  )}
                </div>

                <div>
                  <h4 className="text-xs font-bold uppercase tracking-wider text-slate-500 mb-2">Medical History</h4>
                  {selectedProfile.medicalHistory && selectedProfile.medicalHistory.length > 0 ? (
                    <ul className="list-disc pl-5 text-xs text-slate-600 space-y-1">
                      {selectedProfile.medicalHistory.map((h, i) => (
                        <li key={i}>{h}</li>
                      ))}
                    </ul>
                  ) : (
                    <p className="text-xs text-slate-500">No prior medical history conditions recorded.</p>
                  )}
                </div>

                <div className="pt-2 flex justify-end gap-2">
                  <Link
                    href={`/nurse/vitals?patientId=${selectedPatientId}`}
                    className="rounded-xl bg-sky-600 px-4 py-2 text-xs font-semibold text-white shadow-sm hover:bg-sky-500"
                  >
                    Proceed to Vitals Intake
                  </Link>
                </div>
              </div>
            ) : (
              <div className="py-6 text-center text-sm text-slate-500">
                Patient profile could not be loaded or unauthorized relationship.
              </div>
            )}
          </div>
        </div>
      )}

      {/* ── Security & IDOR Disclosures ── */}
      <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm space-y-1 text-xs text-slate-500">
        <div className="flex items-center gap-2 font-bold text-slate-700">
          <ShieldAlert className="h-4 w-4 text-slate-600" />
          PATIENT DATA PRIVACY & ACCESS CONTROL GUARANTEE
        </div>
        <p className="leading-relaxed">
          Nurses are authorized to view clinical and encounter metadata for patients currently active in their facility schedule. Sensitive credential secrets, authentication tokens, and administrative user data are strictly excluded. Arbitrary IDOR parameters are verified server-side.
        </p>
      </div>
    </div>
  );
}
