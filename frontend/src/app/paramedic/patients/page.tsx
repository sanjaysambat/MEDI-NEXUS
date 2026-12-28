"use client";

import { useState } from "react";
import {
  Users,
  Search,
  ShieldAlert,
  AlertTriangle,
  HeartPulse,
  Pill,
  Phone,
  FileText,
  Clock,
  CheckCircle,
  XCircle,
  Lock,
  Unlock,
} from "lucide-react";
import {
  paramedicService,
} from "@/services/paramedic.service";
import {
  emergencyService,
  type EmergencyGrant,
  type EmergencyAccessProfile,
} from "@/services/emergency.service";
import type { PatientProfileData } from "@/services/patient.service";
import type { ClinicalAlertOut } from "@/services/clinical-ai.service";

export default function ParamedicPatientsPage() {
  const [searchId, setSearchId] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // Patient data & grant state
  const [patient, setPatient] = useState<PatientProfileData | null>(null);
  const [activeGrant, setActiveGrant] = useState<EmergencyGrant | null>(null);
  const [accessProfile, setAccessProfile] = useState<EmergencyAccessProfile | null>(null);
  const [clinicalAlerts, setClinicalAlerts] = useState<ClinicalAlertOut[]>([]);

  // Break-glass modal/form state
  const [showBreakGlassModal, setShowBreakGlassModal] = useState(false);
  const [justification, setJustification] = useState("");
  const [breakGlassLoading, setBreakGlassLoading] = useState(false);
  const [breakGlassError, setBreakGlassError] = useState<string | null>(null);

  const handleSearch = async (e?: React.FormEvent) => {
    if (e) e.preventDefault();
    const id = searchId.trim();
    if (!id) return;

    setLoading(true);
    setError(null);
    setPatient(null);
    setActiveGrant(null);
    setAccessProfile(null);
    setClinicalAlerts([]);

    try {
      const res = await paramedicService.lookupEmergencyPatient(id);
      setPatient(res.profile);
      setActiveGrant(res.activeGrant);

      if (res.activeGrant) {
        // Active grant exists: automatically load emergency profile and clinical alerts
        try {
          const profile = await paramedicService.getEmergencyAccessProfile(res.activeGrant.id);
          setAccessProfile(profile);
        } catch {
          // If profile access fails, continue
        }

        try {
          const alerts = await paramedicService.getClinicalAlerts(id);
          setClinicalAlerts(alerts);
        } catch {
          // Non-blocking clinical alerts
        }
      }
    } catch (err: any) {
      setError(
        err.message || "Patient not found or unauthorized. Please verify the Patient ID."
      );
    } finally {
      setLoading(false);
    }
  };

  const handleExecuteBreakGlass = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!patient?.id || !justification.trim() || justification.trim().length < 8) {
      setBreakGlassError("Clinical justification is required (minimum 8 characters).");
      return;
    }

    setBreakGlassLoading(true);
    setBreakGlassError(null);

    try {
      const grant = await paramedicService.requestBreakGlass(patient.id, justification.trim());
      setActiveGrant(grant);
      setShowBreakGlassModal(false);

      // Fetch the emergency clinical profile using newly issued grant
      const profile = await paramedicService.getEmergencyAccessProfile(grant.id);
      setAccessProfile(profile);

      // Fetch clinical AI alerts
      try {
        const alerts = await paramedicService.getClinicalAlerts(patient.id);
        setClinicalAlerts(alerts);
      } catch {
        // Non-blocking
      }
    } catch (err: any) {
      setBreakGlassError(err.message || "Failed to execute emergency break-glass access.");
    } finally {
      setBreakGlassLoading(false);
    }
  };

  const handleRevokeGrant = async () => {
    if (!activeGrant?.id) return;
    try {
      await emergencyService.revokeAccess(activeGrant.id);
      setActiveGrant(null);
      setAccessProfile(null);
    } catch (err: any) {
      setError(err.message || "Failed to revoke emergency access grant.");
    }
  };

  return (
    <div className="space-y-6">
      {/* ── Page Header ── */}
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4 border-b border-slate-800 pb-4">
        <div>
          <div className="flex items-center gap-2">
            <Users className="h-6 w-6 text-rose-500" />
            <h1 className="text-xl sm:text-2xl font-black text-white tracking-tight">
              Emergency Patient Verification & Break-Glass Access
            </h1>
          </div>
          <p className="text-sm text-slate-400 mt-1">
            Rapid patient identification, life-saving clinical profile retrieval, and audited break-glass authorization.
          </p>
        </div>
      </div>

      {/* ── Search Station ── */}
      <div className="bg-slate-800/80 rounded-2xl p-4 sm:p-6 border border-slate-700/60 shadow-lg">
        <form onSubmit={handleSearch} className="flex flex-col sm:flex-row items-stretch sm:items-center gap-3">
          <div className="relative flex-1">
            <Search className="absolute left-3.5 top-1/2 -translate-y-1/2 h-5 w-5 text-slate-400" />
            <input
              type="text"
              value={searchId}
              onChange={(e) => setSearchId(e.target.value)}
              placeholder="Enter Patient ID (UUID or National Health ID)..."
              className="w-full bg-slate-900 border border-slate-700 rounded-xl pl-11 pr-4 py-3 text-sm text-white placeholder-slate-500 focus:outline-none focus:ring-2 focus:ring-rose-500 transition-all font-mono"
            />
          </div>
          <button
            type="submit"
            disabled={loading || !searchId.trim()}
            className="inline-flex items-center justify-center gap-2 bg-rose-600 hover:bg-rose-500 disabled:opacity-50 text-white font-bold px-6 py-3 rounded-xl transition-colors shadow-md shadow-rose-600/30 text-sm whitespace-nowrap min-h-[44px]"
          >
            {loading ? "Searching..." : "Lookup Patient"}
          </button>
        </form>

        {error && (
          <div className="mt-4 p-3 rounded-xl bg-rose-950/40 border border-rose-800/60 text-rose-300 text-xs flex items-center gap-2">
            <AlertTriangle className="h-4 w-4 shrink-0 text-rose-400" />
            <span>{error}</span>
          </div>
        )}
      </div>

      {/* ── Patient Content View ── */}
      {!patient ? (
        /* Empty State */
        <div className="bg-slate-800/40 rounded-2xl p-12 border border-dashed border-slate-800 text-center">
          <Users className="h-12 w-12 text-slate-600 mx-auto mb-3" />
          <h3 className="text-base font-bold text-slate-300">No emergency patient selected</h3>
          <p className="text-xs text-slate-500 max-w-md mx-auto mt-1">
            Search by verified Patient ID or National ID to look up emergency demographics and request audited break-glass clinical access.
          </p>
        </div>
      ) : (
        <div className="space-y-6">
          {/* Patient Header Card */}
          <div className="bg-slate-800/90 rounded-2xl p-5 border border-slate-700/60 shadow-xl flex flex-col sm:flex-row sm:items-center justify-between gap-4">
            <div className="flex items-center gap-4">
              <div className="h-14 w-14 rounded-2xl bg-rose-950/60 border border-rose-700/50 flex items-center justify-center text-rose-400 font-extrabold text-xl">
                {patient.fullName.charAt(0)}
              </div>
              <div>
                <div className="flex items-center gap-3">
                  <h2 className="text-lg font-bold text-white">{patient.fullName}</h2>
                  <span className="rounded bg-slate-700 px-2 py-0.5 text-[11px] font-mono text-slate-300">
                    ID: {patient.id?.slice(0, 8)}...
                  </span>
                </div>
                <div className="flex flex-wrap items-center gap-3 text-xs text-slate-400 mt-1">
                  <span>Gender: <strong className="text-slate-200">{patient.gender || "Unspecified"}</strong></span>
                  <span>•</span>
                  <span>Blood Group: <strong className="text-rose-400">{patient.bloodGroup || "Unknown"}</strong></span>
                  <span>•</span>
                  <span>DOB: <strong className="text-slate-200">{patient.dateOfBirth || "Unspecified"}</strong></span>
                </div>
              </div>
            </div>

            {/* Break-Glass Action / Status */}
            <div>
              {activeGrant ? (
                <div className="flex items-center gap-2">
                  <div className="bg-emerald-950/60 border border-emerald-700/60 px-3 py-1.5 rounded-xl flex items-center gap-2 text-xs text-emerald-400">
                    <Unlock className="h-4 w-4 text-emerald-400" />
                    <span>Break-Glass Active (Grant #{activeGrant.id.slice(0, 8)})</span>
                  </div>
                  <button
                    onClick={handleRevokeGrant}
                    className="bg-slate-800 hover:bg-slate-700 text-slate-300 px-3 py-1.5 rounded-xl text-xs font-semibold border border-slate-700 transition-colors"
                  >
                    Revoke Access
                  </button>
                </div>
              ) : (
                <button
                  onClick={() => setShowBreakGlassModal(true)}
                  className="w-full sm:w-auto inline-flex items-center justify-center gap-2 bg-rose-600 hover:bg-rose-500 text-white font-bold px-4 py-2.5 rounded-xl transition-colors shadow-lg shadow-rose-600/30 text-xs min-h-[44px]"
                >
                  <Lock className="h-4 w-4" />
                  Initiate Break-Glass Access
                </button>
              )}
            </div>
          </div>

          {/* Profile Details (Only when access profile is unlocked) */}
          {activeGrant && accessProfile ? (
            <div className="grid grid-cols-1 md:grid-cols-2 gap-5">
              {/* Clinical Safety Profile */}
              <div className="bg-slate-800/60 rounded-2xl p-5 border border-slate-700/50 space-y-4">
                <div className="flex items-center justify-between border-b border-slate-700/40 pb-3">
                  <div className="flex items-center gap-2">
                    <HeartPulse className="h-5 w-5 text-rose-500" />
                    <h3 className="font-bold text-white text-sm">Emergency Clinical Summary</h3>
                  </div>
                  <span className="text-[10px] bg-rose-500/20 text-rose-400 border border-rose-500/30 rounded px-2 py-0.5">
                    UNLOCKED
                  </span>
                </div>

                <div className="space-y-3">
                  <div>
                    <span className="text-xs text-slate-400 block mb-1">Blood Group:</span>
                    <span className="inline-block px-3 py-1 bg-rose-950/50 text-rose-300 border border-rose-800/60 font-mono font-bold rounded-lg text-sm">
                      {accessProfile.profile.bloodGroup || accessProfile.profile.blood_group || "Unknown"}
                    </span>
                  </div>

                  <div>
                    <span className="text-xs text-slate-400 block mb-1">Known Allergies:</span>
                    {accessProfile.profile.allergies ? (
                      <div className="p-3 bg-rose-950/30 border border-rose-800/40 rounded-xl text-xs text-rose-300 font-semibold flex items-center gap-2">
                        <AlertTriangle className="h-4 w-4 text-rose-400 shrink-0" />
                        <span>{accessProfile.profile.allergies}</span>
                      </div>
                    ) : (
                      <span className="text-xs text-slate-500 italic">No recorded allergies</span>
                    )}
                  </div>

                  <div>
                    <span className="text-xs text-slate-400 block mb-1">Current Medications:</span>
                    <div className="p-3 bg-slate-900/60 border border-slate-800 rounded-xl text-xs text-slate-300">
                      {accessProfile.profile.currentMedications || accessProfile.profile.current_medications || "No active medications recorded"}
                    </div>
                  </div>

                  <div>
                    <span className="text-xs text-slate-400 block mb-1">Major Medical Conditions:</span>
                    <div className="p-3 bg-slate-900/60 border border-slate-800 rounded-xl text-xs text-slate-300">
                      {accessProfile.profile.majorConditions || accessProfile.profile.major_conditions || "No prior major conditions on file"}
                    </div>
                  </div>
                </div>
              </div>

              {/* Emergency Contacts & Alerts */}
              <div className="space-y-5">
                {/* Emergency Contacts */}
                <div className="bg-slate-800/60 rounded-2xl p-5 border border-slate-700/50 space-y-3">
                  <div className="flex items-center gap-2 border-b border-slate-700/40 pb-3">
                    <Phone className="h-5 w-5 text-emerald-500" />
                    <h3 className="font-bold text-white text-sm">Emergency Contacts</h3>
                  </div>

                  {accessProfile.profile.contacts && accessProfile.profile.contacts.length > 0 ? (
                    <div className="space-y-2">
                      {accessProfile.profile.contacts.map((contact, idx) => (
                        <div
                          key={idx}
                          className="flex items-center justify-between p-3 bg-slate-900/60 border border-slate-800 rounded-xl text-xs"
                        >
                          <div>
                            <span className="font-bold text-white block">{contact.name}</span>
                            <span className="text-slate-400 text-[11px]">
                              {contact.relationship || "Contact"} • Priority #{contact.priority}
                            </span>
                          </div>
                          <a
                            href={`tel:${contact.phone}`}
                            className="bg-emerald-600/20 text-emerald-400 hover:bg-emerald-600/30 px-3 py-1.5 rounded-lg font-mono font-bold transition-colors"
                          >
                            {contact.phone}
                          </a>
                        </div>
                      ))}
                    </div>
                  ) : (
                    <p className="text-xs text-slate-500 italic">No emergency contacts listed for this patient.</p>
                  )}
                </div>

                {/* Clinical AI Alerts */}
                {clinicalAlerts.length > 0 && (
                  <div className="bg-slate-800/60 rounded-2xl p-5 border border-amber-900/40 space-y-3">
                    <div className="flex items-center gap-2 border-b border-slate-700/40 pb-3">
                      <ShieldAlert className="h-5 w-5 text-amber-500" />
                      <h3 className="font-bold text-white text-sm">Clinical AI Medication Safety Warnings</h3>
                    </div>
                    <div className="space-y-2">
                      {clinicalAlerts.map((alert, idx) => (
                        <div
                          key={idx}
                          className="p-3 bg-amber-950/30 border border-amber-800/50 rounded-xl text-xs text-amber-300"
                        >
                          <div className="font-bold flex items-center justify-between">
                            <span>{alert.alert_type}</span>
                            <span className="text-[10px] bg-amber-500/20 px-1.5 py-0.5 rounded">
                              {alert.severity}
                            </span>
                          </div>
                          <p className="mt-1 text-slate-300 text-[11px]">{alert.message}</p>
                        </div>
                      ))}
                    </div>
                  </div>
                )}
              </div>
            </div>
          ) : (
            /* Locked State */
            <div className="bg-slate-800/50 rounded-2xl p-8 border border-slate-700/60 text-center">
              <Lock className="h-10 w-10 text-rose-500 mx-auto mb-3" />
              <h3 className="text-base font-bold text-white">Emergency Clinical Profile Locked</h3>
              <p className="text-xs text-slate-400 max-w-lg mx-auto mt-1 mb-4">
                To access allergies, active medications, emergency contacts, and vital medical history for this patient, execute audited emergency break-glass authorization.
              </p>
              <button
                onClick={() => setShowBreakGlassModal(true)}
                className="inline-flex items-center justify-center gap-2 bg-rose-600 hover:bg-rose-500 text-white font-bold px-5 py-2.5 rounded-xl transition-colors shadow-lg shadow-rose-600/30 text-xs min-h-[44px]"
              >
                <Unlock className="h-4 w-4" />
                Authorize Break-Glass Access
              </button>
            </div>
          )}
        </div>
      )}

      {/* ── Break-Glass Modal ── */}
      {showBreakGlassModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/80 backdrop-blur-sm p-4">
          <div className="bg-slate-900 border border-rose-800/80 rounded-2xl max-w-lg w-full p-6 shadow-2xl space-y-4">
            <div className="flex items-center gap-3 border-b border-rose-900/60 pb-3">
              <div className="h-10 w-10 rounded-xl bg-rose-600 flex items-center justify-center text-white shrink-0 shadow-lg shadow-rose-600/30">
                <ShieldAlert className="h-6 w-6" />
              </div>
              <div>
                <h3 className="font-extrabold text-white text-base">
                  Emergency Break-Glass Authorization
                </h3>
                <p className="text-xs text-rose-400">
                  Patient: {patient?.fullName} ({patient?.id?.slice(0, 8)}...)
                </p>
              </div>
            </div>

            <div className="bg-rose-950/40 border border-rose-800/50 rounded-xl p-3 text-xs text-rose-300 space-y-1">
              <p className="font-bold flex items-center gap-1.5">
                <AlertTriangle className="h-4 w-4 shrink-0 text-rose-400" />
                Audited Clinical Override
              </p>
              <p className="text-[11px] text-slate-300">
                This action grants temporary emergency access to the patient&apos;s protected health information. This event is cryptographically audited and permanently logged with your credentials, timestamp, and clinical justification.
              </p>
            </div>

            <form onSubmit={handleExecuteBreakGlass} className="space-y-4">
              <div>
                <label className="block text-xs font-bold text-slate-200 mb-1">
                  Mandatory Clinical Justification:
                </label>
                <textarea
                  required
                  rows={3}
                  value={justification}
                  onChange={(e) => setJustification(e.target.value)}
                  placeholder="e.g., Unconscious trauma victim requiring immediate airway management and medication cross-check..."
                  className="w-full bg-slate-950 border border-slate-700 rounded-xl p-3 text-xs text-white placeholder-slate-500 focus:outline-none focus:ring-2 focus:ring-rose-500"
                />
              </div>

              {breakGlassError && (
                <div className="text-xs text-rose-400 font-semibold bg-rose-950/30 p-2.5 rounded-lg border border-rose-900">
                  {breakGlassError}
                </div>
              )}

              <div className="flex items-center justify-end gap-3 pt-2">
                <button
                  type="button"
                  onClick={() => setShowBreakGlassModal(false)}
                  className="px-4 py-2 rounded-xl bg-slate-800 hover:bg-slate-700 text-slate-300 text-xs font-semibold transition-colors"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={breakGlassLoading}
                  className="inline-flex items-center gap-2 px-5 py-2 rounded-xl bg-rose-600 hover:bg-rose-500 disabled:opacity-50 text-white text-xs font-bold transition-colors shadow-lg shadow-rose-600/30"
                >
                  {breakGlassLoading ? "Authorizing..." : "Grant Emergency Access"}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* ── Compliance Footer Banner ── */}
      <div className="p-4 rounded-xl bg-slate-950 border border-slate-800/80 text-xs text-slate-400 flex flex-col sm:flex-row items-start sm:items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <Clock className="h-4 w-4 text-slate-500 shrink-0" />
          <span>Emergency access grants expire automatically after 15 minutes unless renewed.</span>
        </div>
        <span className="text-[11px] text-slate-500 font-mono">
          HIPAA §164.512(j) & DPDP §9(2) Compliant
        </span>
      </div>
    </div>
  );
}
