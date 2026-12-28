"use client";

import { FormEvent, useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Button } from "@/components/ui/button";
import { Input, Select } from "@/components/ui/field";
import { EmptyState, ErrorState } from "@/components/ui/states";
import { Verification } from "@/components/government/info";
import { useAuthStore } from "@/store/auth-store";
import {
  governmentService,
  GovernmentResource,
  GovernmentScheme,
  SchemeInput,
  ResourceInput,
} from "@/services/government.service";

const formClass = "space-y-4 rounded-card border border-slate-200 bg-white p-5 shadow-sm";
const textAreaClass = "min-h-24 w-full rounded-control border border-slate-200 bg-white p-3 text-sm text-navy-900";

export default function GovernmentCatalogAdminPage() {
  const session = useAuthStore((state) => state.session);
  const router = useRouter();
  const [mounted, setMounted] = useState(false);
  const queryClient = useQueryClient();
  const [editing, setEditing] = useState<GovernmentScheme | null>(null);
  const [editingResource, setEditingResource] = useState<GovernmentResource | null>(null);
  const [message, setMessage] = useState("");
  const [schemeError, setSchemeError] = useState("");
  const [schemeJson, setSchemeJson] = useState({ rules: "", documents: "[]" });

  const schemes = useQuery({
    queryKey: ["government-schemes", "admin"],
    queryFn: () => governmentService.schemes({ limit: 100, includeInactive: true }),
    enabled: mounted && session?.user.role === "SYSTEM_ADMIN",
  });
  const resources = useQuery({
    queryKey: ["government-resources", "admin"],
    queryFn: () => governmentService.resources({ limit: 100, includeInactive: true }),
    enabled: mounted && session?.user.role === "SYSTEM_ADMIN",
  });
  const refresh = async () => {
    setMessage("Catalog information saved.");
    await Promise.all([
      queryClient.invalidateQueries({ queryKey: ["government-schemes"] }),
      queryClient.invalidateQueries({ queryKey: ["government-resources"] }),
    ]);
  };
  const saveScheme = useMutation({
    mutationFn: (data: SchemeInput) => editing
      ? governmentService.updateScheme(editing.id, data)
      : governmentService.createScheme(data),
    onSuccess: async () => {
      setEditing(null);
      setSchemeJson({ rules: "", documents: "[]" });
      await refresh();
    },
  });
  const verify = useMutation({
    mutationFn: ({ id, status }: { id: string; status: GovernmentScheme["verificationStatus"] }) =>
      governmentService.updateSchemeVerification(
        id,
        status,
        status === "VERIFIED" ? new Date().toISOString() : undefined,
      ),
    onSuccess: refresh,
  });
  const saveResource = useMutation({
    mutationFn: ({ id, data }: { id?: string; data: ResourceInput }) =>
      id
        ? governmentService.updateResource(id, data)
        : governmentService.createResource(data),
    onSuccess: async () => {
      setEditingResource(null);
      await refresh();
    },
  });

  useEffect(() => setMounted(true), []);

  useEffect(() => {
    if (mounted && !session) router.replace("/login");
    if (mounted && session && session.user.role !== "SYSTEM_ADMIN") {
      router.replace("/government");
    }
  }, [mounted, router, session]);

  if (!mounted || !session || session.user.role !== "SYSTEM_ADMIN") return null;

  if (schemes.error || resources.error) {
    const error = schemes.error ?? resources.error;
    return <ErrorState title="Catalog management is unavailable" body={error instanceof Error ? error.message : "Please retry."} />;
  }

  const submitScheme = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    try {
      setSchemeError("");
      const trimmedRules = schemeJson.rules.trim();
      const rules = trimmedRules
        ? JSON.parse(trimmedRules)
        : editing
        ? editing.eligibilityRules ?? undefined
        : undefined;
      const trimmedDocs = schemeJson.documents.trim();
      const documents = trimmedDocs
        ? JSON.parse(trimmedDocs)
        : editing
        ? editing.requiredDocuments
        : [];
      const data: SchemeInput = {
        name: String(form.get("name") || ""),
        description: optional(form.get("description")),
        eligibility: optional(form.get("eligibility")),
        benefits: optional(form.get("benefits")),
        category: optional(form.get("category")),
        targetGroup: optional(form.get("targetGroup")),
        stateOrRegion: optional(form.get("region")),
        officialReferenceUrl: optional(form.get("source")),
        verificationStatus: String(form.get("verificationStatus")) as SchemeInput["verificationStatus"],
        lastVerifiedAt: optional(form.get("lastVerifiedAt")),
        effectiveDate: optional(form.get("effectiveDate")),
        ...(rules !== undefined ? { eligibilityRules: rules } : {}),
        requiredDocuments: documents,
        applicationGuidance: optional(form.get("guidance")),
        schemeStatus: String(form.get("schemeStatus")) as SchemeInput["schemeStatus"],
        expectedVersion: editing?.version,
      };
      saveScheme.mutate(data);
    } catch {
      setSchemeError("Eligibility rules and document requirements must be valid JSON.");
    }
  };

  const submitResource = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const data: ResourceInput = {
      title: String(form.get("title") || ""),
      category: String(form.get("resourceCategory") || ""),
      description: optional(form.get("resourceDescription")),
      officialReferenceUrl: optional(form.get("resourceSource")),
      sourceName: optional(form.get("sourceName")),
      verificationStatus: String(form.get("resourceVerification")) as ResourceInput["verificationStatus"],
      lastVerifiedAt: optional(form.get("resourceVerifiedAt")),
      activeStatus: true,
    };
    saveResource.mutate({ id: editingResource?.id, data });
  };

  const schemeRows = schemes.data?.data ?? [];
  const resourceRows = resources.data?.data ?? [];
  return (
    <div className="mx-auto max-w-6xl space-y-7">
      <header>
        <p className="text-sm font-semibold uppercase tracking-wider text-medical-700">System administrator only</p>
        <h1 className="mt-1 text-3xl font-black text-navy-900">Government information catalog</h1>
        <p className="mt-2 text-slate-600">
          Record sourced information only. Changes create a retained scheme version and audit event.
        </p>
      </header>
      {message && <p role="status" className="rounded-xl bg-green-50 p-3 text-sm text-green-900">{message}</p>}

      <form key={editing?.id ?? "new-scheme"} className={formClass} onSubmit={submitScheme}>
        <h2 className="text-xl font-bold text-navy-900">{editing ? `Edit ${editing.name}` : "Add a scheme record"}</h2>
        <div className="grid gap-4 sm:grid-cols-2">
          <AdminField label="Scheme name" name="name" defaultValue={editing?.name ?? ""} required />
          <AdminField label="Category" name="category" defaultValue={editing?.category ?? ""} />
          <AdminField label="Target group" name="targetGroup" defaultValue={editing?.targetGroup ?? ""} />
          <AdminField label="State or region" name="region" defaultValue={editing?.stateOrRegion ?? ""} />
          <AdminField label="Official source URL" name="source" type="url" defaultValue={editing?.officialReferenceUrl ?? ""} />
          <AdminField label="Last verified (date and time)" name="lastVerifiedAt" type="datetime-local" defaultValue={datetimeLocal(editing?.lastVerifiedAt)} />
          <AdminField label="Effective date" name="effectiveDate" type="date" defaultValue={editing?.effectiveDate ?? ""} />
          <label className="space-y-1 text-sm font-medium text-navy-900">
            Verification status
            <Select name="verificationStatus" defaultValue={editing?.verificationStatus ?? "UNVERIFIED"}>
              {["UNVERIFIED", "NEEDS_REVIEW", "VERIFIED", "OUTDATED"].map((status) => <option key={status}>{status}</option>)}
            </Select>
          </label>
          <label className="space-y-1 text-sm font-medium text-navy-900">
            Catalog status
            <Select name="schemeStatus" defaultValue={editing?.schemeStatus ?? "ACTIVE"}>
              <option value="ACTIVE">ACTIVE</option>
              <option value="INACTIVE">INACTIVE</option>
            </Select>
          </label>
        </div>
        <AdminText label="Overview" name="description" defaultValue={editing?.description ?? ""} />
        <AdminText label="Eligibility information" name="eligibility" defaultValue={editing?.eligibility ?? ""} />
        <AdminText label="Benefits information" name="benefits" defaultValue={editing?.benefits ?? ""} />
        <AdminText label="Application guidance" name="guidance" defaultValue={editing?.applicationGuidance ?? ""} />
        <AdminText
          label="Structured eligibility criteria (JSON)"
          value={schemeJson.rules || (editing?.eligibilityRules ? JSON.stringify(editing.eligibilityRules, null, 2) : "")}
          onChange={(value) => setSchemeJson((current) => ({ ...current, rules: value }))}
          placeholder={'{"age":{"label":"Age","inputType":"number","minimum":18}}'}
        />
        <AdminText
          label="Document requirements (JSON)"
          value={schemeJson.documents === "[]" && editing?.requiredDocuments.length
            ? JSON.stringify(editing.requiredDocuments, null, 2)
            : schemeJson.documents}
          onChange={(value) => setSchemeJson((current) => ({ ...current, documents: value }))}
          placeholder={'[{"name":"Configured document","officiallyRequired":false}]'}
        />
        {schemeError && <p role="alert" className="text-sm text-red-700">{schemeError}</p>}
        {saveScheme.error && (
          <div role="alert" className="rounded-xl border border-red-200 bg-red-50 p-3 text-sm text-red-700 flex items-center justify-between gap-2">
            <span>{saveScheme.error instanceof Error ? saveScheme.error.message : "Could not save scheme."}</span>
            {editing && (
              <Button
                type="button"
                variant="secondary"
                size="sm"
                onClick={() => void schemes.refetch()}
              >
                Reload Latest Version
              </Button>
            )}
          </div>
        )}
        <div className="flex flex-wrap gap-2">
          <Button type="submit" isLoading={saveScheme.isPending}>{editing ? "Save new version" : "Create scheme record"}</Button>
          {editing && <Button type="button" variant="secondary" onClick={() => { setEditing(null); setSchemeJson({ rules: "", documents: "[]" }); }}>Cancel edit</Button>}
        </div>
      </form>

      <section className="space-y-3">
        <h2 className="text-xl font-bold text-navy-900">Scheme records</h2>
        {schemes.isLoading ? <p role="status">Loading catalog…</p> : schemeRows.length === 0 ? (
          <EmptyState title="No scheme records" body="Create an entry with its source and verification status." />
        ) : schemeRows.map((scheme) => (
          <article key={scheme.id} className="flex flex-wrap items-center justify-between gap-4 rounded-card border border-slate-200 bg-white p-4">
            <div>
              <h3 className="font-semibold text-navy-900">{scheme.name}</h3>
              <p className="mt-1 text-sm text-slate-600">Version {scheme.version} · {scheme.schemeStatus} · {scheme.officialReferenceUrl || "No source"}</p>
              <Verification status={scheme.verificationStatus} />
            </div>
            <div className="flex flex-wrap gap-2">
              <Button
                variant="secondary"
                size="sm"
                onClick={() => {
                  setEditing(scheme);
                  setSchemeJson({
                    rules: scheme.eligibilityRules ? JSON.stringify(scheme.eligibilityRules, null, 2) : "",
                    documents: scheme.requiredDocuments?.length ? JSON.stringify(scheme.requiredDocuments, null, 2) : "[]",
                  });
                  window.scrollTo({ top: 0, behavior: "smooth" });
                }}
              >
                Edit
              </Button>
              {scheme.verificationStatus !== "VERIFIED" && (
                <Button
                  size="sm"
                  disabled={!scheme.officialReferenceUrl}
                  title={!scheme.officialReferenceUrl ? "Add an official source first" : undefined}
                  isLoading={verify.isPending}
                  onClick={() => verify.mutate({ id: scheme.id, status: "VERIFIED" })}
                >
                  Mark verified
                </Button>
              )}
            </div>
          </article>
        ))}
        {verify.error && <p role="alert" className="text-sm text-red-700">{verify.error instanceof Error ? verify.error.message : "Verification update failed."}</p>}
      </section>

      <form key={editingResource?.id ?? "new-resource"} className={formClass} onSubmit={submitResource}>
        <h2 className="text-xl font-bold text-navy-900">{editingResource ? `Edit ${editingResource.title}` : "Add a healthcare resource"}</h2>
        <div className="grid gap-4 sm:grid-cols-2">
          <AdminField label="Title" name="title" defaultValue={editingResource?.title ?? ""} required />
          <AdminField label="Category" name="resourceCategory" defaultValue={editingResource?.category ?? ""} required />
          <AdminField label="Source name" name="sourceName" defaultValue={editingResource?.sourceName ?? ""} />
          <AdminField label="Official source URL" name="resourceSource" type="url" defaultValue={editingResource?.officialReferenceUrl ?? ""} />
          <AdminField label="Last verified (date and time)" name="resourceVerifiedAt" type="datetime-local" defaultValue={datetimeLocal(editingResource?.lastVerifiedAt)} />
          <label className="space-y-1 text-sm font-medium text-navy-900">
            Verification status
            <Select name="resourceVerification" defaultValue={editingResource?.verificationStatus ?? "UNVERIFIED"}>
              {["UNVERIFIED", "NEEDS_REVIEW", "VERIFIED", "OUTDATED"].map((status) => <option key={status}>{status}</option>)}
            </Select>
          </label>
        </div>
        <AdminText label="Description" name="resourceDescription" defaultValue={editingResource?.description ?? ""} />
        <div className="flex flex-wrap gap-2">
          <Button type="submit" isLoading={saveResource.isPending}>{editingResource ? "Update resource" : "Save resource"}</Button>
          {editingResource && <Button type="button" variant="secondary" onClick={() => setEditingResource(null)}>Cancel edit</Button>}
        </div>
        {saveResource.error && <p role="alert" className="text-sm text-red-700">{saveResource.error instanceof Error ? saveResource.error.message : "Could not save resource."}</p>}
      </form>

      <section>
        <h2 className="mb-3 text-xl font-bold text-navy-900">Configured resources</h2>
        <div className="grid gap-3 sm:grid-cols-2">
          {resourceRows.map((resource) => (
            <article key={resource.id} className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-slate-200 bg-white p-4">
              <div>
                <h3 className="font-semibold text-navy-900">{resource.title}</h3>
                <p className="text-sm text-slate-600">{resource.category} · {resource.sourceName || "Source name not configured"} · {resource.activeStatus ? "Active" : "Inactive"}</p>
                <Verification status={resource.verificationStatus} />
              </div>
              <Button variant="secondary" size="sm" onClick={() => { setEditingResource(resource); window.scrollTo({ top: 100, behavior: "smooth" }); }}>Edit</Button>
            </article>
          ))}
        </div>
      </section>
    </div>
  );
}

function AdminField({
  label,
  name,
  type = "text",
  defaultValue,
  required,
}: {
  label: string;
  name: string;
  type?: string;
  defaultValue?: string;
  required?: boolean;
}) {
  return (
    <label className="space-y-1 text-sm font-medium text-navy-900">
      {label}
      <Input name={name} type={type} defaultValue={defaultValue} required={required} />
    </label>
  );
}

function AdminText({
  label,
  name,
  value,
  onChange,
  defaultValue,
  placeholder,
}: {
  label: string;
  name?: string;
  value?: string;
  onChange?: (value: string) => void;
  defaultValue?: string;
  placeholder?: string;
}) {
  return (
    <label className="block space-y-1 text-sm font-medium text-navy-900">
      {label}
      <textarea
        name={name}
        className={textAreaClass}
        {...(value !== undefined
          ? { value, onChange: (event) => onChange?.(event.target.value) }
          : { defaultValue })}
        placeholder={placeholder}
      />
    </label>
  );
}

function optional(value: FormDataEntryValue | null) {
  const text = String(value ?? "").trim();
  return text || undefined;
}

function datetimeLocal(value: string | null | undefined) {
  if (!value) return "";
  const date = new Date(value);
  return new Date(date.getTime() - date.getTimezoneOffset() * 60000)
    .toISOString()
    .slice(0, 16);
}
