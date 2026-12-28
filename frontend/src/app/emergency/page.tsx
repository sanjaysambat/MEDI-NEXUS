"use client";

import Link from "next/link";
import { FormEvent, useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AlertTriangle, Building2, HeartPulse, MapPin, Phone, Siren } from "lucide-react";
import { useAuthStore } from "@/store/auth-store";
import { Button } from "@/components/ui/button";
import { Input, Select } from "@/components/ui/field";
import { EmptyState, ErrorState } from "@/components/ui/states";
import { emergencyService, EmergencyContact, EmergencyProfile } from "@/services/emergency.service";

const BLOOD_GROUPS = ["A+", "A-", "B+", "B-", "AB+", "AB-", "O+", "O-"];
const card = "rounded-card border border-slate-200 bg-white p-5 shadow-sm";

export default function EmergencyPage() {
  const queryClient = useQueryClient();
  const session = useAuthStore((state) => state.session);
  const [city, setCity] = useState("");
  const [department, setDepartment] = useState("");
  const [ambulanceType, setAmbulanceType] = useState("");
  const [ambulanceAvailability, setAmbulanceAvailability] = useState("");
  const [bloodGroup, setBloodGroup] = useState("");
  const [componentType, setComponentType] = useState("");
  const [bloodAvailability, setBloodAvailability] = useState("");
  const [location, setLocation] = useState<{ latitude: number; longitude: number } | null>(null);
  const [locationError, setLocationError] = useState("");
  const [profileDraft, setProfileDraft] = useState<EmergencyProfile | null>(null);
  const [providerPatientId, setProviderPatientId] = useState("");
  const [accessReason, setAccessReason] = useState("");
  const [grantId, setGrantId] = useState("");

  const hospitals = useQuery({
    queryKey: ["emergency-hospitals", { city, department, location }],
    queryFn: () => emergencyService.hospitals({
      city: city || undefined,
      department: department || undefined,
      latitude: location?.latitude,
      longitude: location?.longitude,
      limit: 12,
    }),
  });
  const ambulances = useQuery({
    queryKey: ["emergency-ambulances", { city, location, ambulanceType, ambulanceAvailability }],
    queryFn: () => emergencyService.ambulances({
      city: city || undefined,
      serviceType: ambulanceType || undefined,
      availabilityStatus: ambulanceAvailability || undefined,
      latitude: location?.latitude,
      longitude: location?.longitude,
      limit: 12,
    }),
  });
  const bloodBanks = useQuery({
    queryKey: ["emergency-blood-banks", { city, bloodGroup, componentType, bloodAvailability, location }],
    queryFn: () => emergencyService.bloodBanks({
      city: city || undefined,
      bloodGroup: bloodGroup || undefined,
      componentType: componentType || undefined,
      availabilityStatus: bloodAvailability || undefined,
      latitude: location?.latitude,
      longitude: location?.longitude,
      limit: 12,
    }),
  });
  const isPatient = session?.user.role === "PATIENT";
  const isEmergencyProvider = ["DOCTOR", "HOSPITAL_ADMIN"].includes(session?.user.role ?? "");
  const ownProfile = useQuery({
    queryKey: ["my-emergency-profile"],
    queryFn: emergencyService.ownProfile,
    enabled: isPatient,
    staleTime: 0,
  });
  const saveProfile = useMutation({
    mutationFn: emergencyService.updateOwnProfile,
    onSuccess: async (data) => {
      setProfileDraft(data);
      await queryClient.invalidateQueries({ queryKey: ["my-emergency-profile"] });
    },
  });
  const grant = useMutation({
    mutationFn: () => emergencyService.grantAccess(providerPatientId, accessReason),
    onSuccess: (result) => setGrantId(result.id),
  });
  const access = useMutation({
    mutationFn: () => emergencyService.accessProfile(grantId),
  });
  const revoke = useMutation({
    mutationFn: () => emergencyService.revokeAccess(grantId),
    onSuccess: () => {
      setGrantId("");
      access.reset();
    },
  });

  const searchError = hospitals.error || ambulances.error || bloodBanks.error;
  if (searchError) {
    const error = searchError;
    return (
      <ErrorState
        title="Emergency resource search is unavailable"
        body={`${error instanceof Error ? error.message : "Please try again."} If urgent, contact local emergency services directly.`}
        onRetry={() => {
          void hospitals.refetch();
          void ambulances.refetch();
          void bloodBanks.refetch();
        }}
      />
    );
  }

  const profile = profileDraft ?? ownProfile.data;
  return (
    <div className="space-y-6">
      <header className="rounded-card border-2 border-red-200 bg-white p-5 shadow-sm sm:p-7">
        <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
          <div className="flex gap-3">
            <span className="grid h-12 w-12 shrink-0 place-items-center rounded-xl bg-red-100 text-red-800">
              <AlertTriangle aria-hidden className="h-7 w-7" />
            </span>
            <div>
              <p className="text-sm font-bold uppercase tracking-wide text-red-800">Emergency assistance</p>
              <h1 className="mt-1 text-2xl font-black text-navy-900 sm:text-3xl">Find emergency healthcare</h1>
              <p className="mt-2 max-w-3xl text-slate-700">
                <strong>For a life-threatening emergency, contact your local emergency service immediately.</strong>
                {" "}MediNexus helps find listed resources but does not dispatch ambulances or guarantee availability.
              </p>
            </div>
          </div>
          {session?.user.role === "SYSTEM_ADMIN" && (
            <Link href="/emergency/admin">
              <Button variant="secondary">Manage emergency directory</Button>
            </Link>
          )}
        </div>
      </header>

      <section aria-label="Emergency resource search" className="grid gap-3 rounded-card border border-slate-200 bg-white p-4 sm:grid-cols-2 lg:grid-cols-4">
        <label className="space-y-1 text-sm font-semibold text-navy-900">
          City / area
          <Input value={city} onChange={(event) => setCity(event.target.value)} placeholder="Search by city or area" />
        </label>
        <label className="space-y-1 text-sm font-semibold text-navy-900">
          Hospital department
          <Input value={department} onChange={(event) => setDepartment(event.target.value)} placeholder="Optional filter" />
        </label>
        <label className="space-y-1 text-sm font-semibold text-navy-900">
          Blood group
          <Select value={bloodGroup} onChange={(event) => setBloodGroup(event.target.value)}>
            <option value="">Any blood group</option>
            {BLOOD_GROUPS.map((group) => <option key={group}>{group}</option>)}
          </Select>
        </label>
        <label className="space-y-1 text-sm font-semibold text-navy-900">
          Blood component
          <Input value={componentType} onChange={(event) => setComponentType(event.target.value)} placeholder="As listed by bank" />
        </label>
        <label className="space-y-1 text-sm font-semibold text-navy-900">
          Ambulance type
          <Input value={ambulanceType} onChange={(event) => setAmbulanceType(event.target.value)} placeholder="As configured by provider" />
        </label>
        <label className="space-y-1 text-sm font-semibold text-navy-900">
          Ambulance availability
          <Select value={ambulanceAvailability} onChange={(event) => setAmbulanceAvailability(event.target.value)}>
            <option value="">Any</option>
            <option value="AVAILABLE">Recently reported available</option>
            <option value="UNAVAILABLE">Recently reported unavailable</option>
            <option value="UNKNOWN">Unknown</option>
            <option value="STALE">Stale update</option>
          </Select>
        </label>
        <label className="space-y-1 text-sm font-semibold text-navy-900">
          Blood availability
          <Select value={bloodAvailability} onChange={(event) => setBloodAvailability(event.target.value)}>
            <option value="">Any</option>
            <option value="AVAILABLE">Recently reported available</option>
            <option value="UNAVAILABLE">Recently reported unavailable</option>
            <option value="UNKNOWN">Unknown</option>
            <option value="STALE">Stale update</option>
          </Select>
        </label>
        <div className="flex flex-wrap items-center gap-2 sm:col-span-2 lg:col-span-4">
          <Button
            type="button"
            variant="secondary"
            onClick={() => {
              setLocationError("");
              if (!navigator.geolocation) {
                setLocationError("Location access is unavailable. Search by city or area instead.");
                return;
              }
              navigator.geolocation.getCurrentPosition(
                (position) => setLocation({
                  latitude: position.coords.latitude,
                  longitude: position.coords.longitude,
                }),
                () => setLocationError("Location was not shared. Search by city or area instead."),
                { maximumAge: 60000, timeout: 10000 },
              );
            }}
          >
            <MapPin aria-hidden className="mr-2 inline h-4 w-4" />
            {location ? "Refresh nearby search" : "Use current location"}
          </Button>
          {location && <Button type="button" variant="secondary" onClick={() => setLocation(null)}>Clear location</Button>}
          <span className="text-sm text-slate-600">Location is used for this search only; it is not stored.</span>
          {locationError && <p role="alert" className="w-full text-sm text-amber-900">{locationError}</p>}
        </div>
      </section>

      <section className="grid gap-5 xl:grid-cols-2">
        <section className={card} aria-labelledby="emergency-hospital-heading">
          <SectionHeading icon={<Building2 aria-hidden />} title="Nearby verified emergency hospitals" id="emergency-hospital-heading" />
          <p className="mt-1 text-sm text-slate-600">Search relevance and distance only; not a clinical recommendation.</p>
          {hospitals.isLoading ? <Loading /> : hospitals.data?.data.length ? (
            <div className="mt-4 space-y-3">
              {hospitals.data.data.map((hospital) => (
                <article key={hospital.id} className="rounded-xl border border-slate-200 p-4">
                  <h3 className="font-bold text-navy-900">{hospital.name}</h3>
                  <p className="mt-1 text-sm text-slate-600">
                    {[hospital.address, hospital.city, hospital.state].filter(Boolean).join(", ") || "Address not listed"}
                    {hospital.distanceKm !== null && ` · ${hospital.distanceKm} km`}
                  </p>
                  <p className="mt-1 text-sm text-slate-600">
                    Emergency availability marked in verified directory
                    {hospital.departments.length ? ` · Departments: ${hospital.departments.join(", ")}` : ""}
                  </p>
                  <div className="mt-3 flex flex-wrap gap-2">
                    <a className="rounded-control border border-medical-200 px-4 py-2 text-sm font-semibold text-medical-800" href={`/hospitals/${hospital.id}`}>View details</a>
                    {hospital.phone && <a className="rounded-control bg-medical-700 px-4 py-2 text-sm font-semibold text-white" href={`tel:${hospital.phone}`}><Phone aria-hidden className="mr-1 inline h-4 w-4" /> Call hospital</a>}
                    {hospital.address && (
                      <a
                        className="rounded-control border border-slate-200 px-4 py-2 text-sm font-semibold text-navy-800"
                        href={`https://www.google.com/maps/search/?api=1&query=${encodeURIComponent(hospital.address)}`}
                        target="_blank"
                        rel="noopener noreferrer"
                      >
                        Directions
                      </a>
                    )}
                  </div>
                </article>
              ))}
            </div>
          ) : <EmptyState title="No verified emergency hospitals found" body="Try a different area. If urgent, contact your local emergency service directly." />}
        </section>

        <section className={card} aria-labelledby="ambulance-heading">
          <SectionHeading icon={<Siren aria-hidden />} title="Ambulance providers" id="ambulance-heading" />
          <p className="mt-1 rounded-lg bg-amber-50 p-3 text-sm text-amber-950">
            Directory information only. MediNexus cannot request, dispatch, or track an ambulance.
          </p>
          {ambulances.isLoading ? <Loading /> : ambulances.data?.data.length ? (
            <div className="mt-4 space-y-3">
              {ambulances.data.data.map((resource) => (
                <article key={resource.id} className="rounded-xl border border-slate-200 p-4">
                  <h3 className="font-bold text-navy-900">{resource.providerName}</h3>
                  <p className="mt-1 text-sm text-slate-600">{resource.serviceType} · {[resource.city, resource.coverageArea].filter(Boolean).join(" · ") || "Coverage not listed"}</p>
                  {resource.distanceKm !== null && <p className="mt-1 text-sm text-slate-600">{resource.distanceKm} km (approximate)</p>}
                  <p className={`mt-2 text-sm font-semibold ${resource.availabilityStatus === "AVAILABLE" ? "text-green-800" : "text-amber-900"}`}>
                    {availabilityLabel(resource.availabilityStatus)}
                    {resource.availabilityUpdatedAt && ` · Updated ${new Date(resource.availabilityUpdatedAt).toLocaleString()}`}
                  </p>
                  <div className="mt-3 flex flex-wrap gap-2">
                    {resource.contactPhone && <a href={`tel:${resource.contactPhone}`} className="rounded-control bg-medical-700 px-4 py-2 text-sm font-semibold text-white"><Phone aria-hidden className="mr-1 inline h-4 w-4" /> Contact provider</a>}
                    {resource.officialReferenceUrl && <a href={resource.officialReferenceUrl} target="_blank" rel="noopener noreferrer" className="rounded-control border border-slate-200 px-4 py-2 text-sm font-semibold">Official provider route</a>}
                  </div>
                </article>
              ))}
            </div>
          ) : <EmptyState title="No verified ambulance listings" body="No connected ambulance dispatch provider is available here. Use local emergency services for urgent help." />}
        </section>

        <section className={`${card} xl:col-span-2`} aria-labelledby="blood-bank-heading">
          <SectionHeading icon={<HeartPulse aria-hidden />} title="Blood banks and reported availability" id="blood-bank-heading" />
          <p className="mt-1 rounded-lg bg-amber-50 p-3 text-sm text-amber-950">
            Availability changes rapidly. Contact the blood bank to confirm before travelling. No units or stock counts are shown.
          </p>
          {bloodBanks.isLoading ? <Loading /> : bloodBanks.data?.data.length ? (
            <div className="mt-4 grid gap-3 md:grid-cols-2">
              {bloodBanks.data.data.map(({ bank, availability }) => (
                <article key={bank.id} className="rounded-xl border border-slate-200 p-4">
                  <h3 className="font-bold text-navy-900">{bank.name}</h3>
                  <p className="mt-1 text-sm text-slate-600">{[bank.address, bank.city, bank.state].filter(Boolean).join(", ") || "Address not listed"}{bank.distanceKm !== null && ` · ${bank.distanceKm} km`}</p>
                  {availability.length ? (
                    <ul className="mt-3 space-y-2">
                      {availability.map((item) => (
                        <li key={`${item.bloodGroup}-${item.componentType}`} className="rounded-lg bg-slate-50 p-3 text-sm">
                          <strong>{item.bloodGroup} · {item.componentType}</strong>
                          <span className="block">{availabilityLabel(item.availabilityStatus)}</span>
                          <span className="block text-xs text-slate-500">Updated {new Date(item.availabilityUpdatedAt).toLocaleString()}</span>
                        </li>
                      ))}
                    </ul>
                  ) : <p className="mt-3 text-sm text-slate-600">No matching availability information.</p>}
                  <div className="mt-3 flex flex-wrap gap-2">
                    {bank.phone && <a href={`tel:${bank.phone}`} className="rounded-control bg-medical-700 px-4 py-2 text-sm font-semibold text-white"><Phone aria-hidden className="mr-1 inline h-4 w-4" /> Confirm availability</a>}
                    {bank.officialReferenceUrl && <a href={bank.officialReferenceUrl} target="_blank" rel="noopener noreferrer" className="rounded-control border border-slate-200 px-4 py-2 text-sm font-semibold">Official information</a>}
                  </div>
                </article>
              ))}
            </div>
          ) : <EmptyState title="No verified blood-bank data found" body="Availability is shown only when a verified source has provided it. Contact local providers directly for urgent needs." />}
        </section>
      </section>

      {isPatient && (
        <EmergencyProfileEditor
          profile={profile}
          loading={ownProfile.isLoading}
          error={ownProfile.error}
          onRetry={() => void ownProfile.refetch()}
          onSave={(data) => saveProfile.mutate(data)}
          isSaving={saveProfile.isPending}
          saveError={saveProfile.error}
          saved={saveProfile.isSuccess}
        />
      )}

      {isEmergencyProvider && (
        <section className={card} aria-labelledby="break-glass-heading">
          <h2 id="break-glass-heading" className="text-xl font-bold text-navy-900">Authorized emergency profile access</h2>
          <p className="mt-2 text-sm text-slate-700">
            For a genuine emergency only. A verified provider role and a reason are required. Access is limited to a minimal patient-provided profile, expires after 15 minutes, and is audited. Not for routine access.
          </p>
          <form
            className="mt-4 grid gap-3 md:grid-cols-[1fr_2fr_auto]"
            onSubmit={(event) => {
              event.preventDefault();
              grant.mutate();
            }}
          >
            <label className="space-y-1 text-sm font-semibold">Patient profile ID
              <Input required value={providerPatientId} onChange={(event) => setProviderPatientId(event.target.value)} />
            </label>
            <label className="space-y-1 text-sm font-semibold">Emergency reason (minimum 10 characters)
              <Input required minLength={10} value={accessReason} onChange={(event) => setAccessReason(event.target.value)} />
            </label>
            <Button type="submit" className="self-end" isLoading={grant.isPending} disabled={!!grantId}>Request access</Button>
          </form>
          {grant.error && <p role="alert" className="mt-3 text-sm text-red-700">{grant.error instanceof Error ? grant.error.message : "Access could not be granted."}</p>}
          {grantId && (
            <div className="mt-4 flex flex-wrap items-center gap-2">
              <Button onClick={() => access.mutate()} isLoading={access.isPending}>Open minimal emergency profile</Button>
              <Button variant="secondary" onClick={() => revoke.mutate()} isLoading={revoke.isPending}>Revoke access</Button>
              <p className="text-sm text-slate-600">Grant ID: {grantId}. Access is audited.</p>
            </div>
          )}
          {access.error && <p role="alert" className="mt-3 text-sm text-red-700">{access.error instanceof Error ? access.error.message : "Access could not be used."}</p>}
          {access.data && <EmergencyProfileView profile={access.data.profile} />}
        </section>
      )}
    </div>
  );
}

function EmergencyProfileEditor({
  profile,
  loading,
  error,
  onRetry,
  onSave,
  isSaving,
  saveError,
  saved,
}: {
  profile: EmergencyProfile | undefined;
  loading: boolean;
  error: Error | null;
  onRetry: () => void;
  onSave: (data: Omit<EmergencyProfile, "patientName" | "source" | "lastUpdatedAt">) => void;
  isSaving: boolean;
  saveError: Error | null;
  saved: boolean;
}) {
  const [contacts, setContacts] = useState<EmergencyContact[]>([]);
  useEffect(() => {
    setContacts((profile?.contacts ?? []).map((contact, index) => ({
      ...contact,
      priority: index + 1,
    })));
  }, [profile?.lastUpdatedAt, profile?.contacts]);
  const submit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    onSave({
      bloodGroup: String(form.get("bloodGroup") || "") || null,
      allergies: String(form.get("allergies") || "") || null,
      currentMedications: String(form.get("medications") || "") || null,
      majorConditions: String(form.get("conditions") || "") || null,
      emergencyNotes: String(form.get("notes") || "") || null,
      contacts: contacts.map(({ name, relationship, phone }, index) => ({
        name, relationship, phone, priority: index + 1,
      })),
    });
  };
  if (loading) return <p role="status">Loading your emergency profile…</p>;
  if (error) return <ErrorState title="Your emergency profile is unavailable" body={error.message} onRetry={onRetry} />;

  return (
    <section className={card} aria-labelledby="own-emergency-profile">
      <h2 id="own-emergency-profile" className="text-xl font-bold text-navy-900">My emergency medical profile</h2>
      <p className="mt-2 text-sm text-slate-600">
        Patient-provided information only. Keep it current. Emergency profile is not a substitute for your medical record.
      </p>
      <form key={profile?.lastUpdatedAt ?? "new"} className="mt-4 space-y-4" onSubmit={submit}>
        <div className="grid gap-3 sm:grid-cols-2">
          <label className="space-y-1 text-sm font-semibold">Blood group
            <Select name="bloodGroup" defaultValue={profile?.bloodGroup ?? ""}>
              <option value="">Not provided</option>
              {BLOOD_GROUPS.map((group) => <option key={group}>{group}</option>)}
            </Select>
          </label>
          <ProfileText name="allergies" label="Allergies" initial={profile?.allergies} />
          <ProfileText name="medications" label="Current medications" initial={profile?.currentMedications} />
          <ProfileText name="conditions" label="Major medical conditions" initial={profile?.majorConditions} />
          <ProfileText name="notes" label="Important emergency notes" initial={profile?.emergencyNotes} />
        </div>
        <fieldset className="space-y-3 rounded-xl border border-slate-200 p-4">
          <legend className="px-1 font-semibold text-navy-900">Emergency contacts (up to 5)</legend>
          {contacts.map((contact, index) => (
            <div key={index} className="grid gap-2 sm:grid-cols-[1fr_1fr_1fr_auto]">
              <Input aria-label={`Contact ${index + 1} name`} placeholder="Name" value={contact.name} onChange={(event) => setContacts((current) => current.map((item, itemIndex) => itemIndex === index ? { ...item, name: event.target.value } : item))} />
              <Input aria-label={`Contact ${index + 1} relationship`} placeholder="Relationship" value={contact.relationship ?? ""} onChange={(event) => setContacts((current) => current.map((item, itemIndex) => itemIndex === index ? { ...item, relationship: event.target.value } : item))} />
              <Input aria-label={`Contact ${index + 1} phone`} placeholder="Phone" type="tel" value={contact.phone} onChange={(event) => setContacts((current) => current.map((item, itemIndex) => itemIndex === index ? { ...item, phone: event.target.value } : item))} />
              <Button type="button" variant="secondary" onClick={() => setContacts((current) => current.filter((_, itemIndex) => itemIndex !== index))}>Remove</Button>
            </div>
          ))}
          {contacts.length < 5 && (
            <Button type="button" variant="secondary" onClick={() => setContacts((current) => [...current, { name: "", phone: "", priority: current.length + 1 }])}>
              Add emergency contact
            </Button>
          )}
          <p className="text-xs text-slate-500">Contact numbers are shown only to you and authorized temporary emergency access.</p>
        </fieldset>
        <Button type="submit" isLoading={isSaving}>Save emergency profile</Button>
        {saved && <p role="status" className="text-sm text-green-800">Emergency profile saved.</p>}
        {saveError && <p role="alert" className="text-sm text-red-700">{saveError.message}</p>}
      </form>
      {profile && <p className="mt-3 text-xs text-slate-500">Last updated: {profile.lastUpdatedAt ? new Date(profile.lastUpdatedAt).toLocaleString() : "Not recorded"}</p>}
    </section>
  );
}

function ProfileText({ name, label, initial }: { name: string; label: string; initial?: string | null }) {
  return (
    <label className="space-y-1 text-sm font-semibold">{label}
      <textarea name={name} defaultValue={initial ?? ""} className="min-h-20 w-full rounded-control border border-slate-200 p-3 text-sm font-normal" />
    </label>
  );
}

function EmergencyProfileView({ profile }: { profile: EmergencyProfile }) {
  return (
    <article className="mt-4 rounded-xl border border-red-200 bg-red-50 p-4">
      <h3 className="font-bold text-navy-900">Minimal patient-provided information · {profile.patientName}</h3>
      <dl className="mt-3 grid gap-3 text-sm sm:grid-cols-2">
        <ProfileItem label="Blood group" value={profile.bloodGroup} />
        <ProfileItem label="Allergies" value={profile.allergies} />
        <ProfileItem label="Current medications" value={profile.currentMedications} />
        <ProfileItem label="Major conditions" value={profile.majorConditions} />
      </dl>
      <h4 className="mt-4 font-semibold">Emergency contacts</h4>
      {profile.contacts.length ? profile.contacts.map((contact) => (
        <p key={contact.id ?? contact.priority} className="mt-1 text-sm">
          {contact.priority}. {contact.name}{contact.relationship ? ` (${contact.relationship})` : ""} — <a className="underline" href={`tel:${contact.phone}`}>{contact.phone}</a>
        </p>
      )) : <p className="mt-1 text-sm">No contacts provided.</p>}
      <p className="mt-3 text-xs text-slate-600">Emergency notes are withheld from break-glass view. Access expires automatically and all use is audited.</p>
    </article>
  );
}

function ProfileItem({ label, value }: { label: string; value: string | null }) {
  return <div><dt className="font-semibold">{label}</dt><dd>{value || "Not provided"}</dd></div>;
}

function SectionHeading({ icon, title, id }: { icon: React.ReactNode; title: string; id: string }) {
  return <h2 id={id} className="flex items-center gap-2 text-xl font-bold text-navy-900"><span className="text-red-700">{icon}</span>{title}</h2>;
}

function Loading() {
  return <p role="status" className="mt-4 text-sm text-slate-500">Loading verified information…</p>;
}

function availabilityLabel(status: string) {
  return {
    AVAILABLE: "Listed as available — confirm with provider",
    UNAVAILABLE: "Listed as unavailable",
    UNKNOWN: "Availability not known",
    STALE: "Availability update is stale — confirm directly",
  }[status] ?? "Availability not known";
}
