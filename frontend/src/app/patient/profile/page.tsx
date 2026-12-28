"use client";

import { useEffect, useState } from "react";
import { User, Mail, Calendar, Droplet, ShieldCheck, CheckCircle2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { usePatientProfile, useUpdatePatientProfile } from "@/hooks/use-queries";

const BLOOD_GROUPS = ["A+", "A-", "B+", "B-", "AB+", "AB-", "O+", "O-"];
const GENDERS = ["MALE", "FEMALE", "OTHER"];

export default function PatientProfilePage() {
  const { data: profile, isLoading, isError, error, refetch } = usePatientProfile();
  const { mutateAsync: updateProfile, isPending: isSaving } = useUpdatePatientProfile();

  const [dateOfBirth, setDateOfBirth] = useState("");
  const [gender, setGender] = useState("");
  const [bloodGroup, setBloodGroup] = useState("");
  const [successMessage, setSuccessMessage] = useState("");
  const [errorMessage, setErrorMessage] = useState("");

  useEffect(() => {
    if (profile) {
      setDateOfBirth(profile.dateOfBirth ?? "");
      setGender(profile.gender ?? "");
      setBloodGroup(profile.bloodGroup ?? "");
    }
  }, [profile]);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setSuccessMessage("");
    setErrorMessage("");

    try {
      await updateProfile({
        dateOfBirth: dateOfBirth || null,
        gender: gender || null,
        bloodGroup: bloodGroup || null,
      });
      setSuccessMessage("Profile updated successfully in clinical record.");
    } catch (err: any) {
      setErrorMessage(err?.message || "Failed to update profile. Please try again.");
    }
  };

  return (
    <div className="space-y-6 max-w-4xl">
      <div>
        <h1 className="text-2xl font-bold text-navy-900">Personal Health Profile</h1>
        <p className="text-slate-600">View and update your clinical profile and demographic details</p>
      </div>

      {isLoading ? (
        <div className="bg-white rounded-card shadow-sm border border-slate-200 p-8 space-y-4">
          <Skeleton className="h-8 w-48" />
          <Skeleton className="h-12 w-full" />
          <Skeleton className="h-12 w-full" />
          <Skeleton className="h-12 w-full" />
        </div>
      ) : isError ? (
        <div className="bg-white rounded-card shadow-sm border border-slate-200 p-8 text-center space-y-4">
          <p className="text-rose-600 font-medium">Failed to load profile: {(error as Error)?.message || "Unknown error"}</p>
          <Button onClick={() => void refetch()} variant="secondary">Retry</Button>
        </div>
      ) : (
        <form onSubmit={handleSubmit} className="bg-white rounded-card shadow-sm border border-slate-200 overflow-hidden">
          <div className="bg-gradient-to-r from-navy-900 to-medical-700 p-6 text-white flex items-center justify-between">
            <div>
              <p className="text-xs uppercase tracking-[0.2em] text-cyan-electric/80">Account details</p>
              <h2 className="text-xl font-bold mt-1">{profile?.fullName}</h2>
              <p className="text-sm text-slate-300 flex items-center gap-2 mt-1">
                <Mail className="w-4 h-4" /> {profile?.email}
              </p>
            </div>
            <div className="rounded-2xl bg-white/10 p-3">
              <ShieldCheck className="w-8 h-8 text-cyan-electric" />
            </div>
          </div>

          <div className="p-6 md:p-8 space-y-6">
            {successMessage && (
              <div className="flex items-center gap-3 p-4 rounded-xl bg-emerald-50 border border-emerald-200 text-emerald-800 text-sm">
                <CheckCircle2 className="w-5 h-5 text-emerald-600 shrink-0" />
                <span>{successMessage}</span>
              </div>
            )}

            {errorMessage && (
              <div className="p-4 rounded-xl bg-rose-50 border border-rose-200 text-rose-800 text-sm">
                {errorMessage}
              </div>
            )}

            <div className="grid md:grid-cols-2 gap-6">
              <div>
                <label className="block text-sm font-semibold text-navy-900 mb-2">
                  Full Name (Identity Verified)
                </label>
                <div className="relative">
                  <User className="absolute left-3.5 top-3.5 h-4 w-4 text-slate-400" />
                  <input
                    type="text"
                    disabled
                    value={profile?.fullName ?? ""}
                    className="input-field pl-10 bg-slate-50 text-slate-500 cursor-not-allowed"
                  />
                </div>
                <p className="text-xs text-slate-500 mt-1">Contact hospital administration to change legal name.</p>
              </div>

              <div>
                <label className="block text-sm font-semibold text-navy-900 mb-2">
                  Email Address
                </label>
                <div className="relative">
                  <Mail className="absolute left-3.5 top-3.5 h-4 w-4 text-slate-400" />
                  <input
                    type="email"
                    disabled
                    value={profile?.email ?? ""}
                    className="input-field pl-10 bg-slate-50 text-slate-500 cursor-not-allowed"
                  />
                </div>
                <p className="text-xs text-slate-500 mt-1">Verified login credential.</p>
              </div>

              <div>
                <label className="block text-sm font-semibold text-navy-900 mb-2">
                  Date of Birth
                </label>
                <div className="relative">
                  <Calendar className="absolute left-3.5 top-3.5 h-4 w-4 text-slate-400" />
                  <input
                    type="date"
                    value={dateOfBirth}
                    onChange={(e) => setDateOfBirth(e.target.value)}
                    className="input-field pl-10"
                  />
                </div>
              </div>

              <div>
                <label className="block text-sm font-semibold text-navy-900 mb-2">
                  Biological Gender
                </label>
                <select
                  value={gender}
                  onChange={(e) => setGender(e.target.value)}
                  className="input-field"
                >
                  <option value="">Not selected</option>
                  {GENDERS.map((g) => (
                    <option key={g} value={g}>{g}</option>
                  ))}
                </select>
              </div>

              <div>
                <label className="block text-sm font-semibold text-navy-900 mb-2">
                  Blood Group
                </label>
                <div className="relative">
                  <Droplet className="absolute left-3.5 top-3.5 h-4 w-4 text-slate-400" />
                  <select
                    value={bloodGroup}
                    onChange={(e) => setBloodGroup(e.target.value)}
                    className="input-field pl-10"
                  >
                    <option value="">Not selected</option>
                    {BLOOD_GROUPS.map((bg) => (
                      <option key={bg} value={bg}>{bg}</option>
                    ))}
                  </select>
                </div>
                <p className="text-xs text-slate-500 mt-1">Required for emergency cross-matching and triage.</p>
              </div>
            </div>

            <div className="pt-4 border-t border-slate-100 flex items-center justify-end gap-3">
              <Button type="button" variant="secondary" onClick={() => void refetch()} disabled={isSaving}>
                Reset
              </Button>
              <Button type="submit" disabled={isSaving}>
                {isSaving ? "Saving..." : "Save Profile Changes"}
              </Button>
            </div>
          </div>
        </form>
      )}
    </div>
  );
}
