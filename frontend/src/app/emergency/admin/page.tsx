"use client";

import { FormEvent, useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useRouter } from "next/navigation";
import { Button } from "@/components/ui/button";
import { Input, Select } from "@/components/ui/field";
import { ErrorState } from "@/components/ui/states";
import { useAuthStore } from "@/store/auth-store";
import { emergencyService } from "@/services/emergency.service";

const field = "space-y-1 text-sm font-semibold text-navy-900";
const groups = ["A+", "A-", "B+", "B-", "AB+", "AB-", "O+", "O-"];
const verificationOptions = ["UNVERIFIED", "NEEDS_REVIEW", "VERIFIED", "OUTDATED"];

export default function EmergencyDirectoryAdminPage() {
  const session = useAuthStore((state) => state.session);
  const router = useRouter();
  const [mounted, setMounted] = useState(false);
  const queryClient = useQueryClient();
  const ambulances = useQuery({
    queryKey: ["emergency-admin-ambulances"],
    queryFn: emergencyService.adminAmbulances,
    enabled: mounted && session?.user.role === "SYSTEM_ADMIN",
  });
  const banks = useQuery({
    queryKey: ["emergency-admin-blood-banks"],
    queryFn: emergencyService.adminBloodBanks,
    enabled: mounted && session?.user.role === "SYSTEM_ADMIN",
  });
  const ambulance = useMutation({
    mutationFn: emergencyService.createAmbulance,
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["emergency-admin-ambulances"] }),
  });
  const bloodBank = useMutation({
    mutationFn: emergencyService.createBloodBank,
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["emergency-admin-blood-banks"] }),
  });
  const inventory = useMutation({
    mutationFn: ({ bankId, data }: { bankId: string; data: Record<string, unknown> }) =>
      emergencyService.updateBloodAvailability(bankId, data),
  });
  useEffect(() => setMounted(true), []);
  useEffect(() => {
    if (mounted && !session) router.replace("/login");
    if (mounted && session && session.user.role !== "SYSTEM_ADMIN") {
      router.replace("/emergency");
    }
  }, [mounted, router, session]);
  if (ambulances.error || banks.error) {
    return <ErrorState title="Emergency directory could not be loaded" body="Please refresh and try again." />;
  }
  if (!mounted || !session || session.user.role !== "SYSTEM_ADMIN") return null;

  const createAmbulance = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    ambulance.mutate({
      providerName: String(form.get("providerName")),
      serviceType: String(form.get("serviceType")),
      contactPhone: optional(form.get("contactPhone")),
      officialReferenceUrl: optional(form.get("ambulanceSource")),
      coverageArea: optional(form.get("coverageArea")),
      city: optional(form.get("ambulanceCity")),
      state: optional(form.get("ambulanceState")),
      availabilityStatus: String(form.get("ambulanceAvailability")),
      availabilityUpdatedAt: optional(form.get("ambulanceUpdatedAt")),
      verificationStatus: String(form.get("ambulanceVerification")),
      activeStatus: true,
    });
  };
  const createBank = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    bloodBank.mutate({
      name: String(form.get("bankName")),
      address: optional(form.get("bankAddress")),
      city: optional(form.get("bankCity")),
      state: optional(form.get("bankState")),
      phone: optional(form.get("bankPhone")),
      officialReferenceUrl: optional(form.get("bankSource")),
      verificationStatus: String(form.get("bankVerification")),
      activeStatus: true,
    });
  };
  const saveAvailability = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const timestamp = optional(form.get("availabilityUpdatedAt"));
    inventory.mutate({
      bankId: String(form.get("bankId")),
      data: {
        bloodGroup: String(form.get("bloodGroup")),
        componentType: String(form.get("componentType")),
        availabilityStatus: String(form.get("availabilityStatus")),
        availabilityUpdatedAt: timestamp ? new Date(timestamp).toISOString() : new Date().toISOString(),
        verificationStatus: String(form.get("inventoryVerification")),
      },
    });
  };

  return (
    <div className="mx-auto max-w-5xl space-y-6">
      <header>
        <p className="text-sm font-semibold uppercase tracking-wide text-medical-700">System administrator only</p>
        <h1 className="mt-1 text-3xl font-black text-navy-900">Emergency resource directory</h1>
        <p className="mt-2 text-slate-600">
          Enter only resourced, verified directory information. No ambulance is dispatched and no blood is reserved from this platform.
          Verified blood and ambulance availability older than one hour is presented as stale.
        </p>
      </header>

      <form onSubmit={createAmbulance} className="space-y-4 rounded-card border border-slate-200 bg-white p-5 shadow-sm">
        <h2 className="text-xl font-bold text-navy-900">Add or configure an ambulance listing</h2>
        <div className="grid gap-3 sm:grid-cols-2">
          <AdminField label="Provider name" name="providerName" required />
          <AdminField label="Configured service type" name="serviceType" placeholder="For example, provider-defined category" required />
          <AdminField label="Provider phone" name="contactPhone" type="tel" />
          <AdminField label="Official provider URL" name="ambulanceSource" type="url" />
          <AdminField label="Coverage area" name="coverageArea" />
          <AdminField label="City" name="ambulanceCity" />
          <AdminField label="State or region" name="ambulanceState" />
          <label className={field}>Listed availability
            <Select name="ambulanceAvailability">
              <option value="UNKNOWN">Unknown</option>
              <option value="AVAILABLE">Available (reported)</option>
              <option value="UNAVAILABLE">Unavailable (reported)</option>
            </Select>
          </label>
          <AdminField label="Availability updated at" name="ambulanceUpdatedAt" type="datetime-local" />
          <label className={field}>Verification
            <Select name="ambulanceVerification" defaultValue="UNVERIFIED">
              {verificationOptions.map((item) => <option key={item}>{item}</option>)}
            </Select>
          </label>
        </div>
        <Button type="submit" isLoading={ambulance.isPending}>Save ambulance listing</Button>
        {ambulance.error && <FormError error={ambulance.error} />}
        {ambulance.isSuccess && <SuccessMessage>Ambulance directory listing saved.</SuccessMessage>}
      </form>

      <section className="space-y-2 rounded-card border border-slate-200 bg-white p-5 shadow-sm">
        <h2 className="text-xl font-bold text-navy-900">Existing ambulance listings</h2>
        {(ambulances.data?.data ?? []).length === 0
          ? <p className="text-sm text-slate-600">No ambulance listings are configured.</p>
          : (ambulances.data?.data ?? []).map((item) => (
            <p key={item.id} className="text-sm text-slate-700">
              {item.providerName} · {item.serviceType} · {item.verificationStatus} · {item.activeStatus ? "Active" : "Inactive"}
            </p>
          ))}
      </section>

      <form onSubmit={createBank} className="space-y-4 rounded-card border border-slate-200 bg-white p-5 shadow-sm">
        <h2 className="text-xl font-bold text-navy-900">Add a blood bank listing</h2>
        <div className="grid gap-3 sm:grid-cols-2">
          <AdminField label="Blood bank name" name="bankName" required />
          <AdminField label="Address" name="bankAddress" />
          <AdminField label="City" name="bankCity" />
          <AdminField label="State or region" name="bankState" />
          <AdminField label="Phone" name="bankPhone" type="tel" />
          <AdminField label="Official source URL" name="bankSource" type="url" />
          <label className={field}>Verification
            <Select name="bankVerification" defaultValue="UNVERIFIED">
              {verificationOptions.map((item) => <option key={item}>{item}</option>)}
            </Select>
          </label>
        </div>
        <Button type="submit" isLoading={bloodBank.isPending}>Save blood bank</Button>
        {bloodBank.error && <FormError error={bloodBank.error} />}
        {bloodBank.isSuccess && <SuccessMessage>Blood bank saved. Select it below to add verified availability.</SuccessMessage>}
      </form>

      <form onSubmit={saveAvailability} className="space-y-4 rounded-card border border-slate-200 bg-white p-5 shadow-sm">
        <h2 className="text-xl font-bold text-navy-900">Update blood availability</h2>
        {(banks.data?.data ?? []).length === 0 ? (
          <p className="rounded-lg bg-amber-50 p-3 text-sm text-amber-950">
            Create a blood bank first. Availability is sourced data, not a reservation.
          </p>
        ) : (
          <>
            <div className="grid gap-3 sm:grid-cols-2">
              <label className={field}>Blood bank
                <Select name="bankId" required>
                  <option value="">Choose a bank</option>
                  {(banks.data?.data ?? []).map((bank) => <option key={bank.id} value={bank.id}>{bank.name}</option>)}
                </Select>
              </label>
              <label className={field}>Blood group
                <Select name="bloodGroup">
                  {groups.map((group) => <option key={group}>{group}</option>)}
                </Select>
              </label>
              <AdminField label="Component type (as tracked)" name="componentType" required />
              <label className={field}>Reported availability
                <Select name="availabilityStatus">
                  <option value="UNKNOWN">Unknown</option>
                  <option value="AVAILABLE">Available (reported)</option>
                  <option value="UNAVAILABLE">Unavailable (reported)</option>
                </Select>
              </label>
              <AdminField label="Updated at (blank uses current time)" name="availabilityUpdatedAt" type="datetime-local" />
              <label className={field}>Verification
                <Select name="inventoryVerification" defaultValue="UNVERIFIED">
                  {verificationOptions.map((item) => <option key={item}>{item}</option>)}
                </Select>
              </label>
            </div>
            <Button type="submit" isLoading={inventory.isPending}>Save availability information</Button>
            {inventory.error && <FormError error={inventory.error} />}
            {inventory.isSuccess && <SuccessMessage>Availability information recorded.</SuccessMessage>}
          </>
        )}
      </form>
    </div>
  );
}

function AdminField({
  label,
  name,
  type = "text",
  placeholder,
  required,
}: {
  label: string;
  name: string;
  type?: string;
  placeholder?: string;
  required?: boolean;
}) {
  return (
    <label className={field}>{label}
      <Input name={name} type={type} placeholder={placeholder} required={required} />
    </label>
  );
}

function FormError({ error }: { error: Error }) {
  return <p role="alert" className="text-sm text-red-700">{error.message}</p>;
}

function SuccessMessage({ children }: { children: React.ReactNode }) {
  return <p role="status" className="text-sm text-green-800">{children}</p>;
}

function optional(value: FormDataEntryValue | null) {
  const text = String(value ?? "").trim();
  return text || undefined;
}
