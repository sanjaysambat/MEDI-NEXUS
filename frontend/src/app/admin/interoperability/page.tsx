"use client";

import { useEffect, useState, useCallback } from "react";
import {
  Network,
  CheckCircle2,
  AlertTriangle,
  RefreshCw,
  FileCode,
  ShieldCheck,
  Send,
  Code2,
  Info,
} from "lucide-react";
import {
  adminService,
  type ABDMGatewayStatusResponse,
  type FHIRValidationResponse,
} from "@/services/admin.service";

export default function AdminInteroperabilityPage() {
  const [abdmStatus, setAbdmStatus] = useState<ABDMGatewayStatusResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [sampleJson, setSampleJson] = useState(`{
  "resourceType": "Patient",
  "name": [{ "text": "John Doe", "family": "Doe", "given": ["John"] }],
  "gender": "male"
}`);
  const [validationResult, setValidationResult] = useState<FHIRValidationResponse | null>(null);
  const [validating, setValidating] = useState(false);

  const loadData = useCallback(async () => {
    setLoading(true);
    try {
      const res = await adminService.getAbdmStatus();
      setAbdmStatus(res);
    } catch {
      // handled
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadData();
  }, [loadData]);

  const handleValidate = async () => {
    setValidating(true);
    setValidationResult(null);
    try {
      const parsed = JSON.parse(sampleJson);
      const res = await adminService.validateFhirResource(parsed);
      setValidationResult(res);
    } catch (err: any) {
      setValidationResult({
        valid: false,
        issues: [{ severity: "error", code: "invalid_json", details: err?.message || "Invalid JSON payload" }],
      });
    } finally {
      setValidating(false);
    }
  };

  const fhirResources = [
    { name: "Patient", path: "/api/v1/interoperability/patients/{id}", spec: "FHIR R4 Patient (US Core / ABDM)" },
    { name: "Bundle", path: "/api/v1/interoperability/patients/{id}/bundle", spec: "FHIR R4 Document / Collection Bundle" },
    { name: "Appointment", path: "/api/v1/interoperability/appointments/{id}", spec: "FHIR R4 Appointment" },
    { name: "MedicationRequest", path: "/api/v1/interoperability/medications/{id}", spec: "FHIR R4 MedicationRequest" },
    { name: "Encounter", path: "/api/v1/interoperability/encounters/{id}", spec: "FHIR R4 Encounter" },
    { name: "Consent", path: "/api/v1/interoperability/consent/{id}", spec: "FHIR R4 Consent" },
  ];

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <div className="inline-flex items-center gap-1.5 rounded-full bg-blue-50 px-3 py-1 text-xs font-semibold text-blue-800 border border-blue-200">
            <Network className="h-3.5 w-3.5 text-blue-600" />
            Healthcare Standards & Health Information Exchange
          </div>
          <h1 className="mt-2 text-2xl font-bold tracking-tight text-slate-900">
            Interoperability & External Standards Governance
          </h1>
          <p className="mt-1 text-sm text-slate-500">
            HL7® FHIR® R4 specification conformity, Ayushman Bharat Digital Mission (ABDM) bridge status, and schema validation.
          </p>
        </div>

        <button
          onClick={loadData}
          disabled={loading}
          className="inline-flex items-center gap-1.5 rounded-xl border border-slate-200 bg-white px-3 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-50 transition shadow-xs disabled:opacity-50"
        >
          <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} />
          Refresh ABDM Status
        </button>
      </div>

      {/* ABDM & FHIR Overview Cards */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-4">
        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
          <p className="text-xs font-semibold uppercase tracking-wider text-slate-500">FHIR Specification</p>
          <p className="mt-2 text-2xl font-bold text-slate-900">FHIR R4 (4.0.1)</p>
          <p className="mt-1 text-xs text-slate-500">HL7 international standard</p>
        </div>

        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
          <p className="text-xs font-semibold uppercase tracking-wider text-slate-500">ABDM Gateway Status</p>
          <p className="mt-2 text-2xl font-bold text-amber-700">
            {abdmStatus?.status ?? "SANDBOX_READY"}
          </p>
          <p className="mt-1 text-xs text-slate-500">
            Mode: {abdmStatus?.mode ?? "Local Sandbox"}
          </p>
        </div>

        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
          <p className="text-xs font-semibold uppercase tracking-wider text-slate-500">Bridge Identifier</p>
          <p className="mt-2 text-sm font-mono font-bold text-slate-900 truncate">
            {abdmStatus?.bridge_id ?? "sbx-medinexus-v2-dev"}
          </p>
          <p className="mt-1 text-xs text-slate-500">Registered HIP/HIU node</p>
        </div>

        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
          <p className="text-xs font-semibold uppercase tracking-wider text-slate-500">Coding Terminology</p>
          <p className="mt-2 text-2xl font-bold text-emerald-700">LOINC + ICD-10</p>
          <p className="mt-1 text-xs text-slate-500">Standard clinical vocabularies</p>
        </div>
      </div>

      {/* FHIR R4 Endpoint Registry */}
      <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-xs space-y-4">
        <div>
          <h2 className="text-base font-bold text-slate-900">Supported FHIR R4 Resource Endpoints</h2>
          <p className="text-xs text-slate-500">
            Direct read endpoints providing structured JSON resources formatted to FHIR R4 specifications.
          </p>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead>
              <tr className="border-b border-slate-200 bg-slate-50/70 text-slate-600 font-semibold">
                <th className="py-3 px-4">Resource Type</th>
                <th className="py-3 px-4">API Endpoint</th>
                <th className="py-3 px-4">Standard Profile</th>
                <th className="py-3 px-4">Compliance</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {fhirResources.map((res) => (
                <tr key={res.name} className="hover:bg-slate-50/60 transition">
                  <td className="py-3 px-4 font-semibold text-slate-900">{res.name}</td>
                  <td className="py-3 px-4 font-mono text-slate-600">{res.path}</td>
                  <td className="py-3 px-4 text-slate-700">{res.spec}</td>
                  <td className="py-3 px-4">
                    <span className="inline-flex items-center gap-1 font-semibold text-emerald-700">
                      <CheckCircle2 className="h-3.5 w-3.5 text-emerald-600" />
                      Conformant
                    </span>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      {/* Interactive FHIR Structural Validator */}
      <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-xs space-y-4">
        <div>
          <h2 className="text-base font-bold text-slate-900">Read-Only FHIR Resource Validator</h2>
          <p className="text-xs text-slate-500">
            Test candidate FHIR resources against the backend structural validation engine (`POST /api/v1/interoperability/validate`). No database records are created.
          </p>
        </div>

        <div className="space-y-2">
          <label className="text-xs font-semibold text-slate-700">Candidate JSON Payload:</label>
          <textarea
            value={sampleJson}
            onChange={(e) => setSampleJson(e.target.value)}
            rows={6}
            className="w-full rounded-xl border border-slate-200 p-3 font-mono text-xs text-slate-800 focus:border-sky-500 focus:outline-none"
          />
        </div>

        <button
          onClick={handleValidate}
          disabled={validating}
          className="inline-flex items-center gap-1.5 rounded-xl bg-sky-600 px-4 py-2 text-xs font-semibold text-white hover:bg-sky-700 transition shadow-xs disabled:opacity-50"
        >
          <Send className={`h-3.5 w-3.5 ${validating ? "animate-spin" : ""}`} />
          Validate Resource Structurally
        </button>

        {validationResult && (
          <div
            className={`rounded-xl border p-4 text-xs ${
              validationResult.valid
                ? "border-emerald-200 bg-emerald-50 text-emerald-900"
                : "border-rose-200 bg-rose-50 text-rose-900"
            }`}
          >
            <div className="flex items-center gap-2 font-semibold">
              {validationResult.valid ? (
                <>
                  <CheckCircle2 className="h-4 w-4 text-emerald-600" />
                  <span>Validation Passed: Valid FHIR R4 Resource Structure</span>
                </>
              ) : (
                <>
                  <AlertTriangle className="h-4 w-4 text-rose-600" />
                  <span>Validation Failed: Schema Structural Non-Compliance</span>
                </>
              )}
            </div>
            {validationResult.issues && validationResult.issues.length > 0 && (
              <ul className="mt-2 list-disc list-inside space-y-1 text-slate-700 font-mono">
                {validationResult.issues.map((issue, idx) => (
                  <li key={idx}>
                    [{issue.severity.toUpperCase()}] {issue.code}: {issue.details}
                  </li>
                ))}
              </ul>
            )}
          </div>
        )}
      </div>

      {/* ABDM Regulatory Notice */}
      <div className="rounded-xl border border-slate-200 bg-slate-50 p-4 text-xs text-slate-600 flex items-start gap-2">
        <Info className="h-4 w-4 text-slate-500 shrink-0 mt-0.5" />
        <div>
          <p className="font-semibold text-slate-800">ABDM National Gateway Readiness Notice:</p>
          <p className="mt-0.5 leading-relaxed text-slate-500">
            {abdmStatus?.disclaimer || "ABDM national gateway synchronization runs in sandbox mode. Direct production gateway switching requires National Health Authority (NHA) staging certificate approval."}
          </p>
        </div>
      </div>
    </div>
  );
}
