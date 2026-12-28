"use client";

import { useState } from "react";
import Link from "next/link";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import {
  AlertTriangle,
  Ambulance,
  Building2,
  CheckCircle2,
  Clock,
  Droplet,
  HeartPulse,
  MapPin,
  Phone,
  PhoneCall,
  Plus,
  RefreshCw,
  ShieldAlert,
  ShieldCheck,
  Siren,
  Trash2,
  User,
  Edit3,
  X,
} from "lucide-react";
import { usePatientProfile } from "@/hooks/use-queries";
import { emergencyService, type EmergencyContact } from "@/services/emergency.service";
import { Skeleton } from "@/components/ui/skeleton";
import { EmptyState } from "@/components/ui/states";
import { Modal } from "@/components/ui/modal";

const BLOOD_GROUPS = ["ALL", "A+", "A-", "B+", "B-", "AB+", "AB-", "O+", "O-"];
const BLOOD_GROUP_OPTIONS = ["A+", "A-", "B+", "B-", "AB+", "AB-", "O+", "O-"];

export default function PatientEmergencyPage() {
  const queryClient = useQueryClient();
  const [selectedBloodGroup, setSelectedBloodGroup] = useState("ALL");
  const [activeTab, setActiveTab] = useState<"HOSPITALS" | "AMBULANCE" | "BLOOD_BANK">("HOSPITALS");
  const [isProfileModalOpen, setIsProfileModalOpen] = useState(false);
  const [profileFeedback, setProfileFeedback] = useState<{ type: "success" | "error"; text: string } | null>(null);
  const [editBloodGroup, setEditBloodGroup] = useState("");
  const [editAllergies, setEditAllergies] = useState("");
  const [editMedications, setEditMedications] = useState("");
  const [editConditions, setEditConditions] = useState("");
  const [editNotes, setEditNotes] = useState("");
  const [editContacts, setEditContacts] = useState<EmergencyContact[]>([]);

  const { data: profile } = usePatientProfile();

  const emergencyProfileQuery = useQuery({
    queryKey: ["patient-emergency-own-profile"],
    queryFn: emergencyService.ownProfile,
    staleTime: 60_000,
  });

  const hospitalsQuery = useQuery({
    queryKey: ["patient-emergency-hospitals"],
    queryFn: () => emergencyService.hospitals({ limit: 12 }),
    staleTime: 30_000,
  });

  const ambulancesQuery = useQuery({
    queryKey: ["patient-emergency-ambulances"],
    queryFn: () => emergencyService.ambulances({ limit: 12 }),
    staleTime: 30_000,
  });

  const bloodBanksQuery = useQuery({
    queryKey: ["patient-emergency-blood-banks", selectedBloodGroup],
    queryFn: () =>
      emergencyService.bloodBanks({
        bloodGroup: selectedBloodGroup === "ALL" ? undefined : selectedBloodGroup,
        limit: 12,
      }),
    staleTime: 30_000,
  });

  const emergencyProfile = emergencyProfileQuery.data;
  const hospitals = hospitalsQuery.data?.data ?? [];
  const ambulances = ambulancesQuery.data?.data ?? [];
  const bloodBanks = bloodBanksQuery.data?.data ?? [];
  const contacts = emergencyProfile?.contacts ?? [];

  const updateProfileMutation = useMutation({
    mutationFn: async () => {
      const sanitizedContacts = editContacts
        .filter((c) => c.name.trim() && c.phone.trim())
        .map((c, idx) => ({
          name: c.name.trim(),
          relationship: c.relationship?.trim() || null,
          phone: c.phone.trim(),
          priority: Number(c.priority) || idx + 1,
        }));
      return emergencyService.updateOwnProfile({
        blood_group: (editBloodGroup || null) as any,
        allergies: editAllergies.trim() || null,
        current_medications: editMedications.trim() || null,
        major_conditions: editConditions.trim() || null,
        emergency_notes: editNotes.trim() || null,
        contacts: sanitizedContacts,
      } as any);
    },
    onSuccess: async () => {
      setProfileFeedback({ type: "success", text: "Emergency safety profile and contacts saved." });
      setIsProfileModalOpen(false);
      await queryClient.invalidateQueries({ queryKey: ["patient-emergency-own-profile"] });
    },
    onError: (err: any) => {
      setProfileFeedback({
        type: "error",
        text: err?.message || "Failed to update emergency profile. Verify phone format and unique contact priorities (1-5).",
      });
    },
  });

  const openProfileEditor = () => {
    setProfileFeedback(null);
    setEditBloodGroup(emergencyProfile?.bloodGroup || emergencyProfile?.blood_group || profile?.bloodGroup || "");
    setEditAllergies(emergencyProfile?.allergies || "");
    setEditMedications(emergencyProfile?.currentMedications || emergencyProfile?.current_medications || "");
    setEditConditions(emergencyProfile?.majorConditions || emergencyProfile?.major_conditions || "");
    setEditNotes(emergencyProfile?.emergencyNotes || emergencyProfile?.emergency_notes || "");
    setEditContacts(
      contacts.length > 0
        ? contacts.map((c, idx) => ({
            name: c.name,
            relationship: c.relationship || "",
            phone: c.phone,
            priority: c.priority || idx + 1,
          }))
        : [],
    );
    setIsProfileModalOpen(true);
  };

  return (
    <div className="mx-auto max-w-7xl space-y-6">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 border-b border-rose-100 pb-6">
        <div>
          <div className="inline-flex items-center gap-1.5 rounded-full bg-rose-50 px-3 py-1 text-xs font-semibold text-rose-800 border border-rose-200">
            <Siren className="h-3.5 w-3.5 text-rose-600 animate-pulse" />
            24/7 Rapid Emergency Response
          </div>
          <h1 className="mt-2 text-2xl sm:text-3xl font-extrabold text-slate-900">
            Emergency Support & Trauma Triage
          </h1>
          <p className="mt-1 text-sm text-slate-600">
            Immediate dispatch, rapid trauma facilities, verified blood availability, and critical medical identity.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={openProfileEditor}
            className="inline-flex items-center gap-2 rounded-xl bg-rose-600 px-4 py-2.5 text-xs font-semibold text-white shadow-xs hover:bg-rose-700 transition"
          >
            <Edit3 className="h-3.5 w-3.5" />
            Update Emergency Profile &amp; Contacts
          </button>
          <button
            type="button"
            onClick={() => {
              void hospitalsQuery.refetch();
              void ambulancesQuery.refetch();
              void bloodBanksQuery.refetch();
              void emergencyProfileQuery.refetch();
            }}
            className="inline-flex items-center gap-2 rounded-xl border border-slate-200 bg-white px-4 py-2.5 text-xs font-semibold text-slate-700 shadow-xs hover:bg-slate-50 transition"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${hospitalsQuery.isFetching ? "animate-spin" : ""}`} />
            Refresh Status
          </button>
        </div>
      </div>

      {profileFeedback && (
        <div
          role={profileFeedback.type === "error" ? "alert" : "status"}
          className={`flex items-center justify-between rounded-xl border px-4 py-3 text-xs font-semibold ${
            profileFeedback.type === "error"
              ? "border-rose-200 bg-rose-50 text-rose-800"
              : "border-emerald-200 bg-emerald-50 text-emerald-800"
          }`}
        >
          <span>{profileFeedback.text}</span>
          <button type="button" aria-label="Dismiss notification" onClick={() => setProfileFeedback(null)}>
            <X className="h-4 w-4" />
          </button>
        </div>
      )}

      {/* Speed Dial Quick Cards */}
      <section aria-label="Emergency Speed Dial" className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <a
          href="tel:108"
          className="group rounded-2xl border border-rose-200 bg-gradient-to-br from-rose-500 to-rose-600 p-5 text-white shadow-md transition hover:shadow-lg hover:from-rose-600 hover:to-rose-700"
        >
          <div className="flex items-center justify-between">
            <span className="text-xs font-bold uppercase tracking-wider text-rose-100">Rapid Dispatch</span>
            <Ambulance className="h-5 w-5 text-rose-200" />
          </div>
          <p className="mt-3 text-2xl font-black">108 / 911</p>
          <p className="mt-1 text-xs text-rose-100 flex items-center gap-1.5">
            <PhoneCall className="h-3.5 w-3.5" /> Tap to Call Ambulance
          </p>
        </a>

        <a
          href="tel:112"
          className="group rounded-2xl border border-slate-200 bg-white p-5 shadow-xs transition hover:border-slate-300 hover:shadow-md"
        >
          <div className="flex items-center justify-between">
            <span className="text-xs font-semibold uppercase tracking-wider text-slate-500">National Helpline</span>
            <div className="grid h-8 w-8 place-items-center rounded-xl bg-slate-100 text-slate-700">
              <Phone className="h-4 w-4" />
            </div>
          </div>
          <p className="mt-3 text-2xl font-black text-slate-900">112</p>
          <p className="mt-1 text-xs text-slate-500 flex items-center gap-1.5">
            <PhoneCall className="h-3.5 w-3.5 text-slate-400" /> Universal Emergency Response
          </p>
        </a>

        <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs">
          <div className="flex items-center justify-between">
            <span className="text-xs font-semibold uppercase tracking-wider text-slate-500">My Emergency Pass</span>
            <div className="grid h-8 w-8 place-items-center rounded-xl bg-rose-50 text-rose-600 border border-rose-100">
              <Droplet className="h-4 w-4" />
            </div>
          </div>
          <p className="mt-3 text-2xl font-black text-slate-900">
            {profile?.bloodGroup || emergencyProfile?.bloodGroup || "Not Set"}
          </p>
          <p className="mt-1 text-xs text-slate-500">
            Recorded clinical blood type
          </p>
        </div>

        <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs">
          <div className="flex items-center justify-between">
            <span className="text-xs font-semibold uppercase tracking-wider text-slate-500">Emergency Contacts</span>
            <div className="grid h-8 w-8 place-items-center rounded-xl bg-teal-50 text-teal-600 border border-teal-100">
              <User className="h-4 w-4" />
            </div>
          </div>
          <p className="mt-3 text-2xl font-black text-slate-900">
            {contacts.length} Listed
          </p>
          <p className="mt-1 text-xs text-slate-500">Verified designated contacts</p>
        </div>
      </section>

      {/* Emergency Service Selector Tabs */}
      <div className="rounded-2xl border border-slate-200/80 bg-white p-2 shadow-xs flex flex-wrap items-center gap-2">
        <button
          onClick={() => setActiveTab("HOSPITALS")}
          className={`flex items-center gap-2 rounded-xl px-4 py-2 text-xs font-semibold transition ${
            activeTab === "HOSPITALS"
              ? "bg-rose-50 text-rose-800 ring-1 ring-rose-200/80 shadow-xs"
              : "text-slate-600 hover:bg-slate-100"
          }`}
        >
          <Building2 className="h-4 w-4 text-rose-600" />
          Emergency Trauma Centers ({hospitals.length})
        </button>

        <button
          onClick={() => setActiveTab("AMBULANCE")}
          className={`flex items-center gap-2 rounded-xl px-4 py-2 text-xs font-semibold transition ${
            activeTab === "AMBULANCE"
              ? "bg-rose-50 text-rose-800 ring-1 ring-rose-200/80 shadow-xs"
              : "text-slate-600 hover:bg-slate-100"
          }`}
        >
          <Ambulance className="h-4 w-4 text-rose-600" />
          Ambulance Fleets ({ambulances.length})
        </button>

        <button
          onClick={() => setActiveTab("BLOOD_BANK")}
          className={`flex items-center gap-2 rounded-xl px-4 py-2 text-xs font-semibold transition ${
            activeTab === "BLOOD_BANK"
              ? "bg-rose-50 text-rose-800 ring-1 ring-rose-200/80 shadow-xs"
              : "text-slate-600 hover:bg-slate-100"
          }`}
        >
          <Droplet className="h-4 w-4 text-rose-600" />
          Blood Bank Inventory ({bloodBanks.length})
        </button>
      </div>

      {/* Active Tab Content */}
      {activeTab === "HOSPITALS" && (
        <section className="space-y-4">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-bold uppercase tracking-wider text-slate-600">
              24/7 Verified Emergency Hospitals
            </h2>
            <Link href="/patient/hospitals" className="text-xs font-semibold text-sky-700 hover:underline">
              View all facilities →
            </Link>
          </div>

          {hospitalsQuery.isLoading ? (
            <div className="grid gap-4 md:grid-cols-2">
              <Skeleton className="h-40 rounded-2xl" />
              <Skeleton className="h-40 rounded-2xl" />
            </div>
          ) : hospitals.length === 0 ? (
            <EmptyState
              title="No emergency hospitals listed"
              body="No accredited emergency hospitals are reported in your area right now."
            />
          ) : (
            <div className="grid gap-4 md:grid-cols-2">
              {hospitals.map((h) => (
                <div
                  key={h.id}
                  className="rounded-2xl border border-slate-200/80 bg-white p-5 shadow-xs flex flex-col justify-between"
                >
                  <div>
                    <div className="flex items-start justify-between gap-3">
                      <div>
                        <h3 className="text-base font-bold text-slate-900">{h.name}</h3>
                        <p className="text-xs text-slate-500 mt-0.5 flex items-center gap-1">
                          <MapPin className="h-3.5 w-3.5" />
                          {h.address || h.city || "Emergency center"}
                        </p>
                      </div>
                      <span className="rounded-full bg-rose-50 px-2.5 py-0.5 text-[11px] font-semibold text-rose-800 border border-rose-200">
                        24/7 ER
                      </span>
                    </div>

                    {h.departments && h.departments.length > 0 && (
                      <p className="mt-3 text-xs text-slate-600 line-clamp-1">
                        <span className="font-semibold text-slate-800">Departments: </span>
                        {h.departments.join(", ")}
                      </p>
                    )}
                  </div>

                  <div className="mt-4 pt-3 border-t border-slate-100 flex items-center justify-between text-xs">
                    {h.phone ? (
                      <a
                        href={`tel:${h.phone}`}
                        className="inline-flex items-center gap-1.5 font-bold text-rose-600 hover:underline"
                      >
                        <Phone className="h-3.5 w-3.5" /> Call: {h.phone}
                      </a>
                    ) : (
                      <span className="text-slate-400">Emergency Desk</span>
                    )}
                    <Link
                      href={`/hospitals/${h.id}`}
                      className="font-semibold text-sky-700 hover:underline"
                    >
                      Facility Details →
                    </Link>
                  </div>
                </div>
              ))}
            </div>
          )}
        </section>
      )}

      {activeTab === "AMBULANCE" && (
        <section className="space-y-4">
          <h2 className="text-sm font-bold uppercase tracking-wider text-slate-600">
            Ambulance Units & Dispatch Availability
          </h2>

          {ambulancesQuery.isLoading ? (
            <div className="grid gap-4 md:grid-cols-2">
              <Skeleton className="h-36 rounded-2xl" />
              <Skeleton className="h-36 rounded-2xl" />
            </div>
          ) : ambulances.length === 0 ? (
            <EmptyState
              title="No ambulance units available"
              body="No ambulance services are registered in this vicinity. Call 108 or 911 directly."
            />
          ) : (
            <div className="grid gap-4 md:grid-cols-2">
              {ambulances.map((amb) => (
                <div
                  key={amb.id}
                  className="rounded-2xl border border-slate-200/80 bg-white p-5 shadow-xs flex flex-col justify-between"
                >
                  <div>
                    <div className="flex items-start justify-between gap-3">
                      <div>
                        <h3 className="text-base font-bold text-slate-900">{amb.providerName}</h3>
                        <p className="text-xs text-slate-500 mt-0.5">
                          Type: {amb.serviceType || "Advanced Life Support (ALS)"}
                        </p>
                      </div>
                      <span className="rounded-full bg-emerald-50 px-2.5 py-0.5 text-[11px] font-semibold text-emerald-800 border border-emerald-200">
                        {amb.availabilityStatus || "AVAILABLE"}
                      </span>
                    </div>
                  </div>

                  <div className="mt-4 pt-3 border-t border-slate-100 flex items-center justify-between text-xs">
                    {amb.contactPhone ? (
                      <a
                        href={`tel:${amb.contactPhone}`}
                        className="inline-flex items-center gap-1.5 font-bold text-rose-600 hover:underline"
                      >
                        <PhoneCall className="h-3.5 w-3.5" /> Dispatch: {amb.contactPhone}
                      </a>
                    ) : (
                      <a href="tel:108" className="font-bold text-rose-600">
                        Call 108
                      </a>
                    )}
                    <span className="text-slate-400">Rapid Response Unit</span>
                  </div>
                </div>
              ))}
            </div>
          )}
        </section>
      )}

      {activeTab === "BLOOD_BANK" && (
        <section className="space-y-4">
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
            <h2 className="text-sm font-bold uppercase tracking-wider text-slate-600">
              Verified Blood Bank Inventory
            </h2>

            <div className="flex flex-wrap items-center gap-1">
              <span className="text-xs font-semibold text-slate-500 mr-1">Filter Group:</span>
              {BLOOD_GROUPS.map((bg) => (
                <button
                  key={bg}
                  onClick={() => setSelectedBloodGroup(bg)}
                  className={`rounded-lg px-2.5 py-1 text-xs font-bold transition ${
                    selectedBloodGroup === bg
                      ? "bg-rose-600 text-white shadow-xs"
                      : "bg-slate-100 text-slate-700 hover:bg-slate-200"
                  }`}
                >
                  {bg}
                </button>
              ))}
            </div>
          </div>

          {bloodBanksQuery.isLoading ? (
            <div className="grid gap-4 md:grid-cols-2">
              <Skeleton className="h-36 rounded-2xl" />
              <Skeleton className="h-36 rounded-2xl" />
            </div>
          ) : bloodBanks.length === 0 ? (
            <EmptyState
              title="No blood bank records match"
              body={`No blood banks have reported stock for group ${selectedBloodGroup}. Try another group or call regional blood bank hotline.`}
            />
          ) : (
            <div className="grid gap-4 md:grid-cols-2">
              {bloodBanks.map((bb) => (
                <div
                  key={bb.bank.id}
                  className="rounded-2xl border border-slate-200/80 bg-white p-5 shadow-xs flex flex-col justify-between"
                >
                  <div>
                    <div className="flex items-start justify-between gap-3">
                      <div>
                        <h3 className="text-base font-bold text-slate-900">{bb.bank.name}</h3>
                        <p className="text-xs text-slate-500 mt-0.5 flex items-center gap-1">
                          <MapPin className="h-3.5 w-3.5" /> {bb.bank.city || bb.bank.address || "Regional Center"}
                        </p>
                      </div>
                      <span className="rounded-full bg-rose-50 px-3 py-1 text-xs font-bold text-rose-700 border border-rose-200">
                        {bb.availability?.[0]?.bloodGroup || selectedBloodGroup} · {bb.availability?.[0]?.availabilityStatus || "Available"}
                      </span>
                    </div>

                    <div className="mt-3 text-xs text-slate-600">
                      Component: {bb.availability?.[0]?.componentType || "Whole Blood"} · Verified Status: {bb.bank.verificationStatus || "VERIFIED"}
                    </div>
                  </div>

                  <div className="mt-4 pt-3 border-t border-slate-100 flex items-center justify-between text-xs">
                    {bb.bank.phone ? (
                      <a
                        href={`tel:${bb.bank.phone}`}
                        className="inline-flex items-center gap-1.5 font-bold text-rose-600 hover:underline"
                      >
                        <Phone className="h-3.5 w-3.5" /> Call: {bb.bank.phone}
                      </a>
                    ) : (
                      <span className="text-slate-400">Emergency Desk</span>
                    )}
                    <span className="text-slate-400">
                      Verified Registry
                    </span>
                  </div>
                </div>
              ))}
            </div>
          )}
        </section>
      )}

      {/* Edit Emergency Profile & Contacts Modal */}
      {isProfileModalOpen && (
        <Modal
          open={isProfileModalOpen}
          onClose={() => setIsProfileModalOpen(false)}
          title="Update Emergency Clinical Safety Profile & Contacts"
        >
          <form
            onSubmit={(e) => {
              e.preventDefault();
              updateProfileMutation.mutate();
            }}
            className="space-y-4 text-xs"
          >
            {profileFeedback?.type === "error" && (
              <div role="alert" className="rounded-xl border border-rose-200 bg-rose-50 p-3 text-rose-800 font-semibold">
                {profileFeedback.text}
              </div>
            )}
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <div>
                <label htmlFor="emg-blood" className="block font-semibold text-slate-700 mb-1">
                  Blood Group
                </label>
                <select
                  id="emg-blood"
                  value={editBloodGroup}
                  onChange={(e) => setEditBloodGroup(e.target.value)}
                  className="w-full rounded-xl border border-slate-200 px-3 py-2"
                >
                  <option value="">Not Set</option>
                  {BLOOD_GROUP_OPTIONS.map((bg) => (
                    <option key={bg} value={bg}>
                      {bg}
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <label htmlFor="emg-allergies" className="block font-semibold text-slate-700 mb-1">
                  Critical Allergies
                </label>
                <input
                  id="emg-allergies"
                  type="text"
                  value={editAllergies}
                  onChange={(e) => setEditAllergies(e.target.value)}
                  placeholder="e.g. Penicillin, Peanuts"
                  className="w-full rounded-xl border border-slate-200 px-3 py-2"
                />
              </div>
            </div>

            <div>
              <label htmlFor="emg-meds" className="block font-semibold text-slate-700 mb-1">
                Current Medications
              </label>
              <input
                id="emg-meds"
                type="text"
                value={editMedications}
                onChange={(e) => setEditMedications(e.target.value)}
                className="w-full rounded-xl border border-slate-200 px-3 py-2"
              />
            </div>

            <div>
              <label htmlFor="emg-cond" className="block font-semibold text-slate-700 mb-1">
                Major Chronic Conditions
              </label>
              <input
                id="emg-cond"
                type="text"
                value={editConditions}
                onChange={(e) => setEditConditions(e.target.value)}
                className="w-full rounded-xl border border-slate-200 px-3 py-2"
              />
            </div>

            <div>
              <label htmlFor="emg-notes" className="block font-semibold text-slate-700 mb-1">
                First Responder Instructions
              </label>
              <textarea
                id="emg-notes"
                rows={2}
                value={editNotes}
                onChange={(e) => setEditNotes(e.target.value)}
                className="w-full rounded-xl border border-slate-200 px-3 py-2"
              />
            </div>

            <div className="space-y-2 border-t border-slate-100 pt-3">
              <div className="flex items-center justify-between">
                <span className="font-bold text-slate-800">Emergency Contacts (Max 5)</span>
                {editContacts.length < 5 && (
                  <button
                    type="button"
                    onClick={() =>
                      setEditContacts([
                        ...editContacts,
                        { name: "", relationship: "", phone: "", priority: editContacts.length + 1 },
                      ])
                    }
                    className="inline-flex items-center gap-1 rounded-lg bg-slate-100 px-2.5 py-1 font-semibold text-slate-700 hover:bg-slate-200"
                  >
                    <Plus className="h-3 w-3" /> Add Contact
                  </button>
                )}
              </div>

              {editContacts.map((c, idx) => (
                <div key={idx} className="grid grid-cols-12 gap-2 items-center">
                  <input
                    aria-label={`Contact ${idx + 1} name`}
                    type="text"
                    placeholder="Name"
                    value={c.name}
                    onChange={(e) => {
                      const next = [...editContacts];
                      next[idx] = { ...next[idx], name: e.target.value };
                      setEditContacts(next);
                    }}
                    className="col-span-4 rounded-lg border border-slate-200 px-2 py-1.5"
                  />
                  <input
                    aria-label={`Contact ${idx + 1} relationship`}
                    type="text"
                    placeholder="Relation"
                    value={c.relationship || ""}
                    onChange={(e) => {
                      const next = [...editContacts];
                      next[idx] = { ...next[idx], relationship: e.target.value };
                      setEditContacts(next);
                    }}
                    className="col-span-3 rounded-lg border border-slate-200 px-2 py-1.5"
                  />
                  <input
                    aria-label={`Contact ${idx + 1} phone`}
                    type="tel"
                    placeholder="+91..."
                    value={c.phone}
                    onChange={(e) => {
                      const next = [...editContacts];
                      next[idx] = { ...next[idx], phone: e.target.value };
                      setEditContacts(next);
                    }}
                    className="col-span-3 rounded-lg border border-slate-200 px-2 py-1.5"
                  />
                  <input
                    aria-label={`Contact ${idx + 1} priority`}
                    type="number"
                    min={1}
                    max={5}
                    value={c.priority}
                    onChange={(e) => {
                      const next = [...editContacts];
                      next[idx] = { ...next[idx], priority: Number(e.target.value) };
                      setEditContacts(next);
                    }}
                    className="col-span-1 rounded-lg border border-slate-200 px-1.5 py-1.5 text-center"
                  />
                  <button
                    type="button"
                    aria-label={`Remove contact ${idx + 1}`}
                    onClick={() => setEditContacts(editContacts.filter((_, i) => i !== idx))}
                    className="col-span-1 text-rose-600 hover:text-rose-800 flex justify-center"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </button>
                </div>
              ))}
            </div>

            <div className="flex justify-end gap-2 pt-2 border-t border-slate-100">
              <button
                type="button"
                onClick={() => setIsProfileModalOpen(false)}
                className="rounded-xl border border-slate-200 px-4 py-2 font-semibold text-slate-700"
              >
                Cancel
              </button>
              <button
                type="submit"
                disabled={updateProfileMutation.isPending}
                className="rounded-xl bg-rose-600 px-4 py-2 font-semibold text-white hover:bg-rose-700 disabled:opacity-50"
              >
                {updateProfileMutation.isPending ? "Saving..." : "Save Emergency Profile"}
              </button>
            </div>
          </form>
        </Modal>
      )}
    </div>
  );
}
