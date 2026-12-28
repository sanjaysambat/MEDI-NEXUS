"use client";

import { useCallback, useEffect, useState } from "react";
import { BookOpen, Link2, RefreshCw, ShieldAlert, Trash2 } from "lucide-react";
import {
  clinicalCodingService,
  type ClinicalCodeLink,
  type CodedEntityType,
  type TerminologyCodeSystem,
  type TerminologyConcept,
  type TerminologySystemKey,
} from "@/services/clinical-coding.service";
import {
  PageHeader,
  SectionCard,
  StatusPill,
  WorkspaceErrorBoundary,
} from "@/components/ui/enterprise";

export default function DoctorClinicalCodingPage() {
  const [systems, setSystems] = useState<TerminologyCodeSystem[]>([]);
  const [concepts, setConcepts] = useState<TerminologyConcept[]>([]);
  const [links, setLinks] = useState<ClinicalCodeLink[]>([]);
  const [loading, setLoading] = useState(true);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [successMsg, setSuccessMsg] = useState<string | null>(null);

  // Filter & link form state
  const [patientFilter, setPatientFilter] = useState("");
  const [searchTerm, setSearchTerm] = useState("");
  const [entityType, setEntityType] = useState<CodedEntityType>("DIAGNOSIS");
  const [entityId, setEntityId] = useState("");
  const [systemKey, setSystemKey] = useState<TerminologySystemKey>("ICD10");
  const [code, setCode] = useState("");
  const [display, setDisplay] = useState("");
  const [codeVersion, setCodeVersion] = useState("");

  const loadSystemsAndCatalog = useCallback(async () => {
    setLoading(true);
    setErrorMsg(null);
    try {
      const [sysList, catalog] = await Promise.all([
        clinicalCodingService.listSystems(),
        clinicalCodingService.searchConcepts({ query: searchTerm || undefined, limit: 50 }),
      ]);
      setSystems(sysList);
      setConcepts(catalog.items);
      if (patientFilter.trim()) {
        const fetchedLinks = await clinicalCodingService.listLinks({
          patientId: patientFilter.trim(),
        });
        setLinks(fetchedLinks);
      }
    } catch (err: any) {
      setErrorMsg(err?.message || "Unable to query terminology systems and structured codes.");
    } finally {
      setLoading(false);
    }
  }, [patientFilter, searchTerm]);

  useEffect(() => {
    void loadSystemsAndCatalog();
  }, [loadSystemsAndCatalog]);

  const handleLinkCode = async (e: React.FormEvent) => {
    e.preventDefault();
    setErrorMsg(null);
    setSuccessMsg(null);
    try {
      const created = await clinicalCodingService.linkCode({
        entityType,
        entityId: entityId.trim(),
        systemKey,
        code: code.trim(),
        codeVersion: codeVersion.trim() || undefined,
        display: display.trim(),
      });
      setCode("");
      setDisplay("");
      setSuccessMsg(
        `Linked ${created.systemKey || created.system_key} code ${created.code} (${created.verificationStatus || created.verification_status}).`,
      );
      if (patientFilter.trim()) {
        await loadSystemsAndCatalog();
      } else {
        setLinks((prev) => [created, ...prev]);
      }
    } catch (err: any) {
      setErrorMsg(err?.message || "Failed to validate or link clinical terminology code.");
    }
  };

  const handleDeleteLink = async (linkId: string) => {
    setErrorMsg(null);
    try {
      await clinicalCodingService.deleteLink(linkId);
      setLinks((prev) => prev.filter((l) => l.id !== linkId));
    } catch (err: any) {
      setErrorMsg(err?.message || "Failed to remove clinical code link.");
    }
  };

  return (
    <WorkspaceErrorBoundary fallbackTitle="Structured Clinical Coding workspace failed to load">
      <div className="space-y-6">
        <PageHeader
          eyebrow="Interoperable Standards & Licensing"
          title="Structured Clinical Coding (ICD-10 / SNOMED CT / LOINC)"
          subtitle="Attach versioned, format-validated clinical terminology identifiers to diagnoses, procedures, observations, and laboratory tests."
          breadcrumbs={[
            { label: "Doctor Portal", href: "/doctor/dashboard" },
            { label: "Clinical Coding" },
          ]}
          actions={
            <button type="button" onClick={() => void loadSystemsAndCatalog()} className="btn-secondary gap-1.5 text-xs">
              <RefreshCw className="h-3.5 w-3.5" />
              Refresh Registry
            </button>
          }
        />

        {errorMsg && (
          <div role="alert" className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-xs font-semibold text-rose-800">
            {errorMsg}
          </div>
        )}
        {successMsg && (
          <div className="rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-xs font-semibold text-emerald-800">
            {successMsg}
          </div>
        )}

        {/* Code System Licensing & Status Disclosure */}
        <div className="grid gap-4 md:grid-cols-3">
          {systems.map((sys) => (
            <div key={sys.id} className="rounded-2xl border border-purple-200 bg-white p-4 shadow-sm space-y-2">
              <div className="flex items-center justify-between">
                <span className="text-xs font-bold text-purple-900">
                  {sys.systemKey || sys.system_key}
                </span>
                <StatusPill status={sys.datasetStatus || sys.dataset_status || "LICENSED_DATASET_REQUIRED"} />
              </div>
              <p className="text-xs font-semibold text-slate-800">{sys.name}</p>
              <p className="text-[11px] font-mono text-slate-500">
                URI: {sys.systemUri || sys.system_uri} • v{sys.version}
              </p>
              <p className="text-[11px] text-slate-600 leading-relaxed">
                {sys.licenseNotice || sys.license_notice}
              </p>
              <p className="text-[11px] font-semibold text-purple-700">
                Imported Verified Concepts: {sys.importedConceptCount ?? sys.imported_concept_count ?? 0}
              </p>
            </div>
          ))}
        </div>

        <SectionCard title="Link Structured Code to Clinical Record">
          <form onSubmit={handleLinkCode} className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Entity Type *</label>
              <select
                value={entityType}
                onChange={(e) => setEntityType(e.target.value as CodedEntityType)}
                className="w-full rounded-xl border border-slate-200 px-3 py-2 text-xs text-slate-900"
              >
                <option value="DIAGNOSIS">DIAGNOSIS (Medical Record)</option>
                <option value="PROCEDURE">PROCEDURE (Record / Appointment)</option>
                <option value="OBSERVATION">OBSERVATION (Vital Signs)</option>
                <option value="LAB_TEST">LAB_TEST (Lab Formulary)</option>
                <option value="LAB_RESULT">LAB_RESULT (Lab Finding)</option>
              </select>
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Target Entity UUID *</label>
              <input
                type="text"
                required
                value={entityId}
                onChange={(e) => setEntityId(e.target.value)}
                placeholder="UUID of medical record / vital / lab test"
                className="w-full rounded-xl border border-slate-200 px-3 py-2 text-xs text-slate-900"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Terminology System *</label>
              <select
                value={systemKey}
                onChange={(e) => setSystemKey(e.target.value as TerminologySystemKey)}
                className="w-full rounded-xl border border-slate-200 px-3 py-2 text-xs text-slate-900"
              >
                <option value="ICD10">ICD-10 (WHO)</option>
                <option value="SNOMED_CT">SNOMED CT (SCTID)</option>
                <option value="LOINC">LOINC (Mod-10 Checked)</option>
              </select>
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Validated Code *</label>
              <input
                type="text"
                required
                value={code}
                onChange={(e) => setCode(e.target.value)}
                placeholder="Official syntax code"
                className="w-full rounded-xl border border-slate-200 px-3 py-2 text-xs text-slate-900"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Clinical Display Label *</label>
              <input
                type="text"
                required
                value={display}
                onChange={(e) => setDisplay(e.target.value)}
                placeholder="Authorized description from official catalog"
                className="w-full rounded-xl border border-slate-200 px-3 py-2 text-xs text-slate-900"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Version Reference</label>
              <input
                type="text"
                value={codeVersion}
                onChange={(e) => setCodeVersion(e.target.value)}
                placeholder="Defaults to registered system version"
                className="w-full rounded-xl border border-slate-200 px-3 py-2 text-xs text-slate-900"
              />
            </div>
            <div className="sm:col-span-2 lg:col-span-3 flex justify-end">
              <button type="submit" className="btn-primary gap-1.5 text-xs">
                <Link2 className="h-3.5 w-3.5" />
                Validate &amp; Link Structured Code
              </button>
            </div>
          </form>
        </SectionCard>

        <SectionCard title="Imported Local Terminology Concepts">
          <div className="space-y-3 text-xs">
            <div className="flex gap-2">
              <input
                type="text"
                value={searchTerm}
                onChange={(e) => setSearchTerm(e.target.value)}
                placeholder="Search imported codes or labels..."
                className="flex-1 rounded-xl border border-slate-200 px-3 py-2 text-xs"
              />
            </div>
            {loading ? (
              <p className="text-slate-500">Searching imported terminology catalog...</p>
            ) : concepts.length === 0 ? (
              <div className="rounded-xl border border-amber-200 bg-amber-50 p-3 text-amber-900 flex items-start gap-2">
                <ShieldAlert className="h-4 w-4 shrink-0 mt-0.5" />
                <span>
                  No licensed local concepts have been imported yet. Codes linked manually undergo syntax &amp; check-digit validation and are tagged <code>FORMAT_VALIDATED_UNLICENSED</code> until an official licensed dataset is imported.
                </span>
              </div>
            ) : (
              <div className="grid gap-2 sm:grid-cols-2">
                {concepts.map((c) => (
                  <div key={c.id} className="rounded-xl border border-slate-200 p-3">
                    <div className="flex items-center justify-between">
                      <span className="font-mono font-bold text-purple-800">
                        {c.systemKey || c.system_key}: {c.code}
                      </span>
                      <span className="text-[11px] text-slate-500">v{c.version}</span>
                    </div>
                    <p className="text-slate-800 mt-1">{c.display}</p>
                  </div>
                ))}
              </div>
            )}
          </div>
        </SectionCard>

        <SectionCard title="Patient / Linked Structured Codes">
          <div className="space-y-3 text-xs">
            <div className="flex gap-2">
              <input
                type="text"
                value={patientFilter}
                onChange={(e) => setPatientFilter(e.target.value)}
                placeholder="Enter authorized Patient Profile UUID to load coded records..."
                className="flex-1 rounded-xl border border-slate-200 px-3 py-2 text-xs"
              />
              <button
                type="button"
                onClick={() => void loadSystemsAndCatalog()}
                className="btn-secondary gap-1.5 text-xs"
              >
                <BookOpen className="h-3.5 w-3.5" />
                Load Patient Codes
              </button>
            </div>
            {links.length === 0 ? (
              <p className="text-slate-500">No coded entity links loaded for the current filter.</p>
            ) : (
              <div className="space-y-2">
                {links.map((l) => (
                  <div key={l.id} className="flex items-center justify-between rounded-xl border border-slate-200 p-3">
                    <div>
                      <span className="font-mono font-bold text-purple-900">
                        [{l.systemKey || l.system_key}] {l.code}
                      </span>
                      <span className="mx-2 text-slate-400">•</span>
                      <span className="font-medium text-slate-900">{l.display}</span>
                      <span className="ml-2 text-[11px] text-slate-500">
                        ({l.entityType || l.entity_type} • {l.verificationStatus || l.verification_status})
                      </span>
                    </div>
                    <button
                      type="button"
                      onClick={() => void handleDeleteLink(l.id)}
                      className="rounded-lg border border-rose-200 p-1.5 text-rose-600 hover:bg-rose-50"
                      aria-label="Remove code link"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  </div>
                ))}
              </div>
            )}
          </div>
        </SectionCard>
      </div>
    </WorkspaceErrorBoundary>
  );
}
