"use client";

import { useState } from "react";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { hospitalService, type HospitalUpdatePayload } from "@/services/hospital.service";
import { Button } from "@/components/ui/button";
import {
  Building2,
  ShieldCheck,
  MapPin,
  Phone,
  Mail,
  Globe,
  Clock,
  AlertTriangle,
  Ambulance,
  Compass,
  CheckCircle2,
  AlertCircle,
  Save,
  Building,
} from "lucide-react";
import { Skeleton } from "@/components/ui/skeleton";

export default function HospitalProfilePage() {
  const queryClient = useQueryClient();
  const [successMessage, setSuccessMessage] = useState<string | null>(null);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  const { data: hospital, isLoading } = useQuery({
    queryKey: ["my-hospital-profile"],
    queryFn: () => hospitalService.getMyHospital(),
  });

  const [formData, setFormData] = useState<HospitalUpdatePayload | null>(null);

  const updateMutation = useMutation({
    mutationFn: async (payload: HospitalUpdatePayload) => {
      if (!hospital?.id) throw new Error("Hospital facility ID not found");
      return hospitalService.updateHospital(hospital.id, payload);
    },
    onSuccess: () => {
      setSuccessMessage("Hospital facility profile updated successfully.");
      setErrorMessage(null);
      queryClient.invalidateQueries({ queryKey: ["my-hospital-profile"] });
      queryClient.invalidateQueries({ queryKey: ["my-hospital-stats"] });
    },
    onError: (err: any) => {
      setErrorMessage(err?.message || "Failed to update hospital facility profile.");
      setSuccessMessage(null);
    },
  });

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (!formData) return;
    updateMutation.mutate(formData);
  };

  const handleFieldChange = (field: keyof HospitalUpdatePayload, value: any) => {
    setFormData((prev) => ({
      ...(prev || {}),
      [field]: value,
    }));
  };

  if (isLoading) {
    return (
      <div className="mx-auto max-w-5xl space-y-6">
        <Skeleton className="h-10 w-64 rounded-xl" />
        <Skeleton className="h-96 rounded-2xl" />
      </div>
    );
  }

  const currentName = formData?.name ?? hospital?.name ?? "";
  const currentDesc = formData?.description ?? hospital?.description ?? "";
  const currentAddress = formData?.address ?? hospital?.address ?? "";
  const currentCity = formData?.city ?? hospital?.city ?? "";
  const currentState = formData?.state ?? hospital?.state ?? "";
  const currentPostalCode = formData?.postalCode ?? hospital?.postalCode ?? "";
  const currentPhone = formData?.phone ?? hospital?.phone ?? "";
  const currentEmail = formData?.email ?? hospital?.email ?? "";
  const currentWebsite = formData?.website ?? hospital?.website ?? "";
  const currentOperatingHours = formData?.operatingHours ?? hospital?.operatingHours ?? "";
  const currentEmergency = formData?.emergency ?? hospital?.emergency ?? false;
  const currentAmbulance = formData?.ambulanceAvailable ?? hospital?.ambulanceAvailable ?? false;

  const hasCoordinates =
    hospital?.latitude !== null &&
    hospital?.latitude !== undefined &&
    hospital?.longitude !== null &&
    hospital?.longitude !== undefined;

  return (
    <div className="mx-auto max-w-5xl space-y-8">
      {/* Header Banner */}
      <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between rounded-2xl border border-slate-200 bg-white p-6 shadow-xs">
        <div>
          <div className="inline-flex items-center gap-1.5 rounded-full bg-sky-50 px-3 py-1 text-xs font-semibold text-sky-800 border border-sky-200/80 mb-2">
            <Building2 className="h-3.5 w-3.5 text-sky-700" />
            Institutional Governance
          </div>
          <h1 className="text-2xl font-black text-slate-900 tracking-tight">Hospital Facility Profile</h1>
          <p className="text-xs text-slate-500 mt-1">
            Registered healthcare provider credentials, operational hours, trauma capability, and physical location.
          </p>
        </div>

        <div className="flex items-center gap-2">
          <span className={`inline-flex items-center gap-1.5 rounded-xl px-3 py-1.5 text-xs font-semibold ${
            hospital?.verification === "VERIFIED"
              ? "bg-emerald-50 text-emerald-800 border border-emerald-200"
              : "bg-amber-50 text-amber-800 border border-amber-200"
          }`}>
            <ShieldCheck className="h-4 w-4" />
            {hospital?.verification || "PENDING"} ACCREDITATION
          </span>
        </div>
      </div>

      {successMessage && (
        <div className="rounded-xl border border-emerald-200 bg-emerald-50 p-4 text-xs font-medium text-emerald-900 flex items-center gap-2">
          <CheckCircle2 className="h-4 w-4 text-emerald-600 shrink-0" />
          <span>{successMessage}</span>
        </div>
      )}

      {errorMessage && (
        <div className="rounded-xl border border-red-200 bg-red-50 p-4 text-xs font-medium text-red-900 flex items-center gap-2">
          <AlertCircle className="h-4 w-4 text-red-600 shrink-0" />
          <span>{errorMessage}</span>
        </div>
      )}

      <form onSubmit={handleSubmit} className="space-y-6">
        {/* Core Identity Card */}
        <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-xs space-y-5">
          <h2 className="text-base font-bold text-slate-900 flex items-center gap-2">
            <Building className="h-4 w-4 text-sky-700" />
            Institutional Details
          </h2>

          <div className="grid gap-4 sm:grid-cols-2">
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">
                Facility Name
              </label>
              <input
                type="text"
                value={currentName}
                onChange={(e) => handleFieldChange("name", e.target.value)}
                className="w-full rounded-xl border border-slate-300 px-3.5 py-2 text-sm text-slate-900 focus:border-sky-500 focus:outline-hidden"
                required
              />
            </div>

            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">
                Hospital Classification
              </label>
              <input
                type="text"
                value={hospital?.type || "PRIVATE"}
                disabled
                className="w-full rounded-xl border border-slate-200 bg-slate-50 px-3.5 py-2 text-sm text-slate-500 cursor-not-allowed"
              />
              <p className="mt-1 text-2xs text-slate-400">Classification governed by licensing authority</p>
            </div>
          </div>

          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">
              Clinical Facility Description
            </label>
            <textarea
              rows={3}
              value={currentDesc}
              onChange={(e) => handleFieldChange("description", e.target.value)}
              className="w-full rounded-xl border border-slate-300 px-3.5 py-2 text-sm text-slate-900 focus:border-sky-500 focus:outline-hidden"
              placeholder="Provide a clinical description of healthcare services, trauma levels, and care capacity..."
            />
          </div>
        </div>

        {/* Location & Coordinates Card */}
        <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-xs space-y-5">
          <h2 className="text-base font-bold text-slate-900 flex items-center gap-2">
            <MapPin className="h-4 w-4 text-sky-700" />
            Physical Address & Location Coordinates
          </h2>

          <div className="grid gap-4 sm:grid-cols-3">
            <div className="sm:col-span-3">
              <label className="block text-xs font-semibold text-slate-700 mb-1">
                Street Address
              </label>
              <input
                type="text"
                value={currentAddress}
                onChange={(e) => handleFieldChange("address", e.target.value)}
                className="w-full rounded-xl border border-slate-300 px-3.5 py-2 text-sm text-slate-900 focus:border-sky-500 focus:outline-hidden"
              />
            </div>

            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">
                City
              </label>
              <input
                type="text"
                value={currentCity}
                onChange={(e) => handleFieldChange("city", e.target.value)}
                className="w-full rounded-xl border border-slate-300 px-3.5 py-2 text-sm text-slate-900 focus:border-sky-500 focus:outline-hidden"
              />
            </div>

            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">
                State / Province
              </label>
              <input
                type="text"
                value={currentState}
                onChange={(e) => handleFieldChange("state", e.target.value)}
                className="w-full rounded-xl border border-slate-300 px-3.5 py-2 text-sm text-slate-900 focus:border-sky-500 focus:outline-hidden"
              />
            </div>

            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">
                Postal Code
              </label>
              <input
                type="text"
                value={currentPostalCode}
                onChange={(e) => handleFieldChange("postalCode", e.target.value)}
                className="w-full rounded-xl border border-slate-300 px-3.5 py-2 text-sm text-slate-900 focus:border-sky-500 focus:outline-hidden"
              />
            </div>
          </div>

          {/* Verified Geospatial Coordinates */}
          <div className="rounded-xl border border-slate-200 bg-slate-50 p-4">
            <div className="flex items-center justify-between mb-2">
              <div className="inline-flex items-center gap-1.5 text-xs font-bold text-slate-800">
                <Compass className="h-4 w-4 text-sky-700" />
                Verified GPS Coordinates
              </div>
              <span className={`text-2xs font-semibold px-2 py-0.5 rounded-full ${
                hasCoordinates ? "bg-emerald-100 text-emerald-800" : "bg-slate-200 text-slate-700"
              }`}>
                {hasCoordinates ? "COORDINATES ACTIVE" : "COORDINATES NOT CONFIGURED"}
              </span>
            </div>

            {hasCoordinates ? (
              <div className="grid grid-cols-2 gap-4 text-xs mt-3">
                <div className="bg-white p-3 rounded-lg border border-slate-200">
                  <span className="text-slate-500 block text-2xs uppercase">Latitude:</span>
                  <span className="font-mono font-semibold text-slate-900">{hospital?.latitude}</span>
                </div>
                <div className="bg-white p-3 rounded-lg border border-slate-200">
                  <span className="text-slate-500 block text-2xs uppercase">Longitude:</span>
                  <span className="font-mono font-semibold text-slate-900">{hospital?.longitude}</span>
                </div>
              </div>
            ) : (
              <p className="text-xs text-slate-500 italic mt-1">
                Location coordinates not configured. Geolocation proximity discovery requires registered latitude and longitude.
              </p>
            )}
            <p className="mt-2 text-2xs text-slate-400">
              Deterministic Haversine distance calculations use only verified GPS coordinates; simulated tracking is prohibited.
            </p>
          </div>
        </div>

        {/* Contact & Communications Card */}
        <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-xs space-y-5">
          <h2 className="text-base font-bold text-slate-900 flex items-center gap-2">
            <Phone className="h-4 w-4 text-sky-700" />
            Communications & Operating Hours
          </h2>

          <div className="grid gap-4 sm:grid-cols-2">
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1 flex items-center gap-1">
                <Phone className="h-3 w-3 text-slate-400" />
                Official Contact Phone
              </label>
              <input
                type="text"
                value={currentPhone}
                onChange={(e) => handleFieldChange("phone", e.target.value)}
                className="w-full rounded-xl border border-slate-300 px-3.5 py-2 text-sm text-slate-900 focus:border-sky-500 focus:outline-hidden"
              />
            </div>

            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1 flex items-center gap-1">
                <Mail className="h-3 w-3 text-slate-400" />
                Official Facility Email
              </label>
              <input
                type="email"
                value={currentEmail}
                onChange={(e) => handleFieldChange("email", e.target.value)}
                className="w-full rounded-xl border border-slate-300 px-3.5 py-2 text-sm text-slate-900 focus:border-sky-500 focus:outline-hidden"
              />
            </div>

            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1 flex items-center gap-1">
                <Globe className="h-3 w-3 text-slate-400" />
                Facility Website URL
              </label>
              <input
                type="text"
                value={currentWebsite}
                onChange={(e) => handleFieldChange("website", e.target.value)}
                className="w-full rounded-xl border border-slate-300 px-3.5 py-2 text-sm text-slate-900 focus:border-sky-500 focus:outline-hidden"
              />
            </div>

            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1 flex items-center gap-1">
                <Clock className="h-3 w-3 text-slate-400" />
                Operating Hours
              </label>
              <input
                type="text"
                value={currentOperatingHours}
                onChange={(e) => handleFieldChange("operatingHours", e.target.value)}
                className="w-full rounded-xl border border-slate-300 px-3.5 py-2 text-sm text-slate-900 focus:border-sky-500 focus:outline-hidden"
                placeholder="e.g. 24/7 or Mon-Sat 08:00 - 20:00"
              />
            </div>
          </div>
        </div>

        {/* Emergency Capabilities Card */}
        <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-xs space-y-4">
          <h2 className="text-base font-bold text-slate-900 flex items-center gap-2">
            <AlertTriangle className="h-4 w-4 text-red-600" />
            Trauma & Emergency Fleet Capabilities
          </h2>

          <div className="grid gap-4 sm:grid-cols-2">
            <label className="flex items-start gap-3 rounded-xl border border-slate-200 p-4 cursor-pointer hover:bg-slate-50 transition">
              <input
                type="checkbox"
                checked={currentEmergency}
                onChange={(e) => handleFieldChange("emergency", e.target.checked)}
                className="mt-1 h-4 w-4 rounded-sm border-slate-300 text-red-600 focus:ring-red-500"
              />
              <div>
                <span className="text-xs font-bold text-slate-900 block flex items-center gap-1.5">
                  <AlertTriangle className="h-3.5 w-3.5 text-red-600" />
                  24/7 Emergency Trauma Service
                </span>
                <span className="text-2xs text-slate-500 block mt-0.5">
                  Enable public discovery for acute trauma intake and emergency break-glass clinician access.
                </span>
              </div>
            </label>

            <label className="flex items-start gap-3 rounded-xl border border-slate-200 p-4 cursor-pointer hover:bg-slate-50 transition">
              <input
                type="checkbox"
                checked={currentAmbulance}
                onChange={(e) => handleFieldChange("ambulanceAvailable", e.target.checked)}
                className="mt-1 h-4 w-4 rounded-sm border-slate-300 text-sky-600 focus:ring-sky-500"
              />
              <div>
                <span className="text-xs font-bold text-slate-900 block flex items-center gap-1.5">
                  <Ambulance className="h-3.5 w-3.5 text-sky-700" />
                  Dedicated Ambulance Service
                </span>
                <span className="text-2xs text-slate-500 block mt-0.5">
                  Designate active hospital-operated patient transport and critical care ambulance vehicles.
                </span>
              </div>
            </label>
          </div>
        </div>

        {/* Form Submission */}
        <div className="flex items-center justify-end gap-3 pt-4">
          <Button
            type="submit"
            disabled={updateMutation.isPending || !formData}
            className="inline-flex items-center gap-2 rounded-xl bg-sky-700 px-5 py-2.5 text-xs font-semibold text-white shadow-xs hover:bg-sky-800 disabled:opacity-50"
          >
            <Save className="h-4 w-4" />
            {updateMutation.isPending ? "Saving Profile..." : "Save Facility Changes"}
          </Button>
        </div>
      </form>
    </div>
  );
}
