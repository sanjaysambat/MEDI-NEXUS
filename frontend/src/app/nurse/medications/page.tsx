"use client";

import { useEffect, useState, useMemo, useCallback } from "react";
import {
  Pill,
  Search,
  CheckCircle2,
  Clock,
  AlertTriangle,
  RefreshCw,
  ShieldCheck,
  User,
  ShieldAlert,
  Plus,
  Shield,
} from "lucide-react";
import { nurseService } from "@/services/nurse.service";
import {
  emarService,
  type EmarAdministration,
  type EmarSafetyCheckResult,
  type EmarStatus,
  type MedicationRoute,
} from "@/services/emar.service";
import type { Prescription } from "@/services/pharmacy.service";

const ROUTE_OPTIONS: MedicationRoute[] = [
  "ORAL",
  "IV",
  "IM",
  "SC",
  "TOPICAL",
  "INHALATION",
  "SUBLINGUAL",
  "OPHTHALMIC",
  "OTIC",
  "RECTAL",
  "TRANSDERMAL",
  "NASAL",
  "OTHER",
];

function normalizeRoute(raw?: string | null): MedicationRoute {
  const up = (raw || "ORAL").trim().toUpperCase();
  return (ROUTE_OPTIONS as string[]).includes(up) ? (up as MedicationRoute) : "ORAL";
}

export default function NurseMedicationsPage() {
  const [prescriptions, setPrescriptions] = useState<Prescription[]>([]);
  const [emarRecords, setEmarRecords] = useState<EmarAdministration[]>([]);
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState("");
  const [selectedStatus, setSelectedStatus] = useState<string>("ALL");
  const [actionError, setActionError] = useState<string | null>(null);
  const [actionSuccess, setActionSuccess] = useState<string | null>(null);

  // Active administration / safety modal state
  const [activeMar, setActiveMar] = useState<EmarAdministration | null>(null);
  const [safetyReport, setSafetyReport] = useState<EmarSafetyCheckResult | null>(null);
  const [adminStatus, setAdminStatus] = useState<Exclude<EmarStatus, "SCHEDULED">>("ADMINISTERED");
  const [holdReason, setHoldReason] = useState("");
  const [clinicalNotes, setClinicalNotes] = useState("");
  const [overrideAlert, setOverrideAlert] = useState(false);
  const [overrideReason, setOverrideReason] = useState("");
  const [submitting, setSubmitting] = useState(false);

  const loadData = useCallback(async () => {
    setLoading(true);
    setActionError(null);
    try {
      const [rxList, marList] = await Promise.all([
        nurseService.getPrescriptions().catch(() => []),
        emarService.list({ limit: 100 }),
      ]);
      setPrescriptions(rxList);
      setEmarRecords(marList);
    } catch (err: any) {
      setActionError(err?.message || "Unable to load eMAR schedule and prescription records.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  const handleScheduleDose = async (rx: Prescription, item: any) => {
    const patientId = rx.patient_id || rx.patientId;
    const medicineId = item.medicine_id || item.medicineId;
    if (!patientId || !medicineId) {
      setActionError("Missing patient or medicine identifier on prescription line item.");
      return;
    }
    setActionError(null);
    setActionSuccess(null);
    try {
      await emarService.schedule({
        patientId,
        prescriptionId: rx.id,
        prescriptionItemId: item.id || null,
        medicineId,
        dose: item.dosage || "1 unit",
        route: normalizeRoute(item.route),
        scheduledFor: new Date().toISOString(),
        clinicalNotes: item.instructions || undefined,
      });
      setActionSuccess(
        `Scheduled eMAR administration dose for ${item.medicineName || item.medicine_name || "medication"}.`,
      );
      await loadData();
    } catch (err: any) {
      setActionError(err?.message || "Failed to schedule eMAR dose.");
    }
  };

  const handleOpenAdministration = async (mar: EmarAdministration) => {
    setActiveMar(mar);
    setSafetyReport(null);
    setAdminStatus("ADMINISTERED");
    setHoldReason("");
    setClinicalNotes("");
    setOverrideAlert(false);
    setOverrideReason("");
    setActionError(null);
    try {
      const check = await emarService.runSafetyCheck(mar.id);
      setSafetyReport(check);
    } catch (err: any) {
      setActionError(err?.message || "Could not complete automated allergy/interaction check.");
    }
  };

  const handleSubmitAdministration = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!activeMar) return;
    setSubmitting(true);
    setActionError(null);
    setActionSuccess(null);
    try {
      await emarService.recordAdministration(activeMar.id, {
        status: adminStatus,
        holdOrRefusalReason: adminStatus === "ADMINISTERED" ? undefined : holdReason.trim(),
        clinicalNotes: clinicalNotes.trim() || undefined,
        overrideAllergyOrInteractionAlert: overrideAlert,
        allergyOverrideReason: overrideAlert ? overrideReason.trim() : undefined,
        idempotencyKey: `emar-${activeMar.id}-${activeMar.version}-${adminStatus}`,
        expectedVersion: activeMar.version,
      });
      setActionSuccess(`Recorded eMAR status '${adminStatus}' and linked clinical record.`);
      setActiveMar(null);
      setSafetyReport(null);
      await loadData();
    } catch (err: any) {
      setActionError(err?.message || "Medication administration failed safety or validation checks.");
    } finally {
      setSubmitting(false);
    }
  };

  const filteredEmar = useMemo(() => {
    const q = search.toLowerCase().trim();
    return emarRecords.filter((m) => {
      const statusMatch = selectedStatus === "ALL" || m.status.toUpperCase() === selectedStatus;
      const medName = (m.medicineName || m.medicine_name || "").toLowerCase();
      const pid = (m.patientId || m.patient_id || "").toLowerCase();
      const qMatch = !q || medName.includes(q) || pid.includes(q) || m.dose.toLowerCase().includes(q);
      return statusMatch && qMatch;
    });
  }, [emarRecords, search, selectedStatus]);

  const filteredPrescriptions = useMemo(() => {
    return prescriptions.filter((p) => {
      const q = search.toLowerCase().trim();
      const matchSearch =
        !q ||
        (p.doctorName && p.doctorName.toLowerCase().includes(q)) ||
        (p.id && p.id.toLowerCase().includes(q)) ||
        (p.items &&
          p.items.some(
            (item) =>
              (item.medicineName && item.medicineName.toLowerCase().includes(q)) ||
              (item.dosage && item.dosage.toLowerCase().includes(q)),
          ));
      return matchSearch;
    });
  }, [prescriptions, search]);

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-900 sm:text-3xl">
            Electronic Medication Administration Record (eMAR)
          </h1>
          <p className="mt-1 text-sm text-slate-600">
            Schedule doses from verified prescriptions, run allergy & interaction checks, and record bedside administration outcomes.
          </p>
        </div>

        <button
          type="button"
          onClick={() => void loadData()}
          className="inline-flex items-center gap-2 rounded-xl border border-slate-200 bg-white px-4 py-2 text-sm font-semibold text-slate-700 shadow-sm hover:bg-slate-50 transition-colors"
        >
          <RefreshCw className="h-4 w-4" />
          Refresh eMAR &amp; Rx
        </button>
      </div>

      {actionError && (
        <div role="alert" className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-xs font-semibold text-rose-800">
          {actionError}
        </div>
      )}
      {actionSuccess && (
        <div className="rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-xs font-semibold text-emerald-800">
          {actionSuccess}
        </div>
      )}

      <div className="rounded-2xl border border-purple-200 bg-purple-50/70 p-4">
        <div className="flex items-start gap-3">
          <ShieldCheck className="h-5 w-5 text-purple-700 mt-0.5 shrink-0" />
          <div className="space-y-1">
            <h3 className="text-xs font-bold uppercase tracking-wider text-purple-900">
              Prescribing &amp; Administration Safety Policy
            </h3>
            <p className="text-xs text-purple-800 leading-relaxed">
              Physicians author prescriptions; pharmacies dispense medications. Nurses run mandatory allergy/interaction safety checks and record bedside administration outcomes (Administered, Withheld, Refused, Missed, Delayed) with immutable audit logging.
            </p>
          </div>
        </div>
      </div>

      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div className="relative flex-1 max-w-md">
          <Search className="absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
          <input
            aria-label="Search eMAR or prescriptions"
            type="text"
            placeholder="Search by drug name, dose, or ID..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            className="w-full rounded-xl border border-slate-200 bg-white pl-10 pr-4 py-2 text-sm text-slate-900 placeholder:text-slate-400 focus:border-purple-500 focus:outline-none focus:ring-1 focus:ring-purple-500"
          />
        </div>

        <div className="flex items-center gap-2 overflow-x-auto pb-1 sm:pb-0">
          {["ALL", "SCHEDULED", "ADMINISTERED", "WITHHELD", "REFUSED", "MISSED", "DELAYED"].map((st) => (
            <button
              key={st}
              type="button"
              onClick={() => setSelectedStatus(st)}
              className={`rounded-xl px-3 py-1.5 text-xs font-semibold transition-colors ${
                selectedStatus === st
                  ? "bg-purple-900 text-white shadow-sm"
                  : "bg-white border border-slate-200 text-slate-600 hover:bg-slate-50"
              }`}
            >
              {st}
            </button>
          ))}
        </div>
      </div>

      {/* Scheduled & Recorded eMAR Queue */}
      <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm space-y-4">
        <div className="flex items-center justify-between border-b border-slate-100 pb-3">
          <h2 className="text-sm font-bold text-slate-900">
            Active eMAR Administration Queue ({filteredEmar.length})
          </h2>
          <span className="text-xs text-slate-500">Allergy &amp; DDI checked</span>
        </div>

        {loading ? (
          <div className="py-8 text-center text-sm text-slate-500">Loading eMAR schedules...</div>
        ) : filteredEmar.length === 0 ? (
          <div className="py-8 text-center text-xs text-slate-500">
            No scheduled eMAR entries match this filter. Schedule a dose from an active prescription below.
          </div>
        ) : (
          <div className="space-y-3">
            {filteredEmar.map((mar) => {
              const isFinalized = ["ADMINISTERED", "WITHHELD", "REFUSED", "MISSED"].includes(
                mar.status.toUpperCase(),
              );
              return (
                <div
                  key={mar.id}
                  className="flex flex-col gap-3 rounded-xl border border-slate-200/80 bg-slate-50/70 p-4 sm:flex-row sm:items-center sm:justify-between"
                >
                  <div className="space-y-1">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="font-bold text-sm text-slate-900">
                        {mar.medicineName || mar.medicine_name || `Medicine #${(mar.medicineId || mar.medicine_id || "").slice(0, 8)}`}
                      </span>
                      <span className="rounded-full bg-purple-100 px-2.5 py-0.5 text-[11px] font-bold text-purple-800">
                        {mar.dose} • {mar.route}
                      </span>
                      <span
                        className={`rounded-full px-2.5 py-0.5 text-[11px] font-bold ${
                          mar.status === "ADMINISTERED"
                            ? "bg-emerald-100 text-emerald-800"
                            : mar.status === "SCHEDULED" || mar.status === "DELAYED"
                            ? "bg-amber-100 text-amber-800"
                            : "bg-rose-100 text-rose-800"
                        }`}
                      >
                        {mar.status}
                      </span>
                    </div>
                    <p className="text-xs text-slate-600">
                      Scheduled: {new Date(mar.scheduledFor || mar.scheduled_for || "").toLocaleString()} • Safety Check:{" "}
                      <span className="font-semibold">{mar.safetyCheckStatus || mar.safety_check_status}</span>
                    </p>
                  </div>

                  <div className="flex items-center gap-2">
                    {!isFinalized ? (
                      <button
                        type="button"
                        onClick={() => void handleOpenAdministration(mar)}
                        className="inline-flex items-center gap-1.5 rounded-xl bg-purple-700 px-3.5 py-2 text-xs font-semibold text-white hover:bg-purple-800 transition-colors"
                      >
                        <Shield className="h-3.5 w-3.5" />
                        Safety Check &amp; Record
                      </button>
                    ) : (
                      <span className="inline-flex items-center gap-1 text-xs font-semibold text-emerald-700">
                        <CheckCircle2 className="h-4 w-4" />
                        Finalized
                      </span>
                    )}
                  </div>
                </div>
              );
            })}
          </div>
        )}
      </div>

      {/* Bedside Administration & Safety Modal */}
      {activeMar && (
        <div className="rounded-2xl border-2 border-purple-300 bg-white p-6 shadow-md space-y-4">
          <div className="flex items-center justify-between border-b border-slate-100 pb-3">
            <div>
              <h3 className="text-base font-bold text-slate-900">
                Record Administration: {activeMar.medicineName || activeMar.medicine_name} ({activeMar.dose})
              </h3>
              <p className="text-xs text-slate-500">
                Route: {activeMar.route} • Version v{activeMar.version}
              </p>
            </div>
            <button
              type="button"
              onClick={() => setActiveMar(null)}
              className="rounded-lg border border-slate-200 px-3 py-1 text-xs font-semibold text-slate-600 hover:bg-slate-50"
            >
              Cancel
            </button>
          </div>

          {safetyReport && (
            <div
              className={`rounded-xl border p-4 space-y-2 ${
                safetyReport.warnings.length > 0
                  ? "border-rose-300 bg-rose-50/70"
                  : "border-emerald-200 bg-emerald-50/70"
              }`}
            >
              <div className="flex items-center gap-2 text-xs font-bold">
                {safetyReport.warnings.length > 0 ? (
                  <>
                    <AlertTriangle className="h-4 w-4 text-rose-600" />
                    <span className="text-rose-900">
                      Safety Alerts Detected ({safetyReport.warnings.length})
                    </span>
                  </>
                ) : (
                  <>
                    <CheckCircle2 className="h-4 w-4 text-emerald-600" />
                    <span className="text-emerald-900">
                      Pre-Administration Allergy &amp; Drug-Interaction Check Passed
                    </span>
                  </>
                )}
              </div>
              {safetyReport.warnings.map((w, idx) => (
                <div key={idx} className="rounded-lg bg-white/90 p-2.5 text-xs border border-rose-200">
                  <p className="font-bold text-rose-900">
                    [{w.severity}] {w.title}
                  </p>
                  <p className="text-slate-700 mt-0.5">{w.detail}</p>
                  <p className="text-slate-500 italic mt-0.5">{w.recommendation}</p>
                </div>
              ))}
              <p className="text-[11px] text-slate-500">{safetyReport.disclaimer}</p>
            </div>
          )}

          <form onSubmit={handleSubmitAdministration} className="space-y-4">
            <div className="grid gap-4 sm:grid-cols-2">
              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1">
                  Administration State
                </label>
                <select
                  value={adminStatus}
                  onChange={(e) => setAdminStatus(e.target.value as Exclude<EmarStatus, "SCHEDULED">)}
                  className="w-full rounded-xl border border-slate-200 px-3 py-2 text-xs text-slate-900"
                >
                  <option value="ADMINISTERED">ADMINISTERED</option>
                  <option value="WITHHELD">WITHHELD</option>
                  <option value="REFUSED">REFUSED</option>
                  <option value="MISSED">MISSED</option>
                  <option value="DELAYED">DELAYED</option>
                </select>
              </div>
              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1">
                  Clinical Notes (Optional)
                </label>
                <input
                  type="text"
                  value={clinicalNotes}
                  onChange={(e) => setClinicalNotes(e.target.value)}
                  placeholder="Patient tolerated dose well / observations..."
                  className="w-full rounded-xl border border-slate-200 px-3 py-2 text-xs text-slate-900"
                />
              </div>
            </div>

            {adminStatus !== "ADMINISTERED" && (
              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1">
                  Mandatory Reason for Hold / Refusal / Missed / Delay *
                </label>
                <input
                  type="text"
                  required
                  value={holdReason}
                  onChange={(e) => setHoldReason(e.target.value)}
                  placeholder="Document clinical or patient reason..."
                  className="w-full rounded-xl border border-slate-200 px-3 py-2 text-xs text-slate-900"
                />
              </div>
            )}

            {safetyReport && safetyReport.warnings.some((w) => ["CRITICAL", "HIGH"].includes(w.severity)) && adminStatus === "ADMINISTERED" && (
              <div className="rounded-xl border border-amber-300 bg-amber-50 p-3 space-y-2">
                <label className="flex items-center gap-2 text-xs font-bold text-amber-900">
                  <input
                    type="checkbox"
                    checked={overrideAlert}
                    onChange={(e) => setOverrideAlert(e.target.checked)}
                  />
                  Confirm Supervising Clinician Override Authorization
                </label>
                {overrideAlert && (
                  <input
                    type="text"
                    required
                    minLength={10}
                    value={overrideReason}
                    onChange={(e) => setOverrideReason(e.target.value)}
                    placeholder="Document physician verification and clinical justification (min 10 chars)..."
                    className="w-full rounded-xl border border-amber-300 bg-white px-3 py-2 text-xs text-slate-900"
                  />
                )}
              </div>
            )}

            <div className="flex justify-end gap-2">
              <button
                type="submit"
                disabled={submitting}
                className="rounded-xl bg-purple-700 px-4 py-2 text-xs font-semibold text-white hover:bg-purple-800 disabled:opacity-50"
              >
                {submitting ? "Saving..." : "Confirm & Persist eMAR Record"}
              </button>
            </div>
          </form>
        </div>
      )}

      {/* Prescriptions & Medication Orders List */}
      <div className="space-y-4">
        <h2 className="text-sm font-bold text-slate-900">
          Authorized Prescriptions Eligible for eMAR Scheduling ({filteredPrescriptions.length})
        </h2>
        {filteredPrescriptions.length === 0 ? (
          <div className="rounded-2xl border border-slate-200 bg-white p-10 text-center shadow-sm">
            <Pill className="mx-auto h-9 w-9 text-slate-400" />
            <h3 className="mt-3 text-sm font-semibold text-slate-900">No assigned clinical data available.</h3>
            <p className="mt-1 text-xs text-slate-500">
              There are no prescription records matching your current filter.
            </p>
          </div>
        ) : (
          filteredPrescriptions.map((rx) => (
            <div
              key={rx.id}
              className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm space-y-4"
            >
              <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between border-b border-slate-100 pb-3">
                <div className="flex items-center gap-2">
                  <div className="rounded-lg bg-purple-100 p-1.5 text-purple-700">
                    <Pill className="h-4 w-4" />
                  </div>
                  <div>
                    <span className="text-xs font-bold text-slate-900">Prescription #{rx.id.slice(0, 8)}</span>
                    <span className="text-xs text-slate-400 ml-2 font-mono">
                      Patient: {rx.patient_id || rx.patientId || "Assigned Patient"}
                    </span>
                  </div>
                </div>
                <span className="inline-flex items-center rounded-full bg-purple-50 px-2.5 py-0.5 text-xs font-bold text-purple-700 border border-purple-200">
                  {rx.status?.toUpperCase() || "RECORDED"}
                </span>
              </div>

              <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2 lg:grid-cols-3">
                {rx.items && rx.items.length > 0 ? (
                  rx.items.map((item, idx) => (
                    <div
                      key={item.id || idx}
                      className="rounded-xl border border-slate-100 bg-slate-50/80 p-3 space-y-2 flex flex-col justify-between"
                    >
                      <div>
                        <div className="font-bold text-sm text-slate-900">
                          {item.medicineName || item.medicine_name || `Medicine #${item.medicineId?.slice(0, 6)}`}
                        </div>
                        <div className="text-xs text-slate-600 mt-1">
                          <span className="font-semibold text-purple-700">{item.dosage || "Dose specified"}</span> •{" "}
                          <span>{item.frequency || "Daily"}</span>
                        </div>
                        <div className="text-[11px] text-slate-500 mt-0.5">
                          Route: {item.route || "Oral"} • Duration: {item.duration || "As directed"}
                        </div>
                      </div>
                      {["active", "dispensed"].includes((rx.status || "").toLowerCase()) && (
                        <button
                          type="button"
                          onClick={() => void handleScheduleDose(rx, item)}
                          className="inline-flex items-center justify-center gap-1.5 rounded-lg border border-purple-200 bg-white px-3 py-1.5 text-xs font-semibold text-purple-700 hover:bg-purple-50"
                        >
                          <Plus className="h-3.5 w-3.5" />
                          Schedule eMAR Dose
                        </button>
                      )}
                    </div>
                  ))
                ) : (
                  <div className="text-xs text-slate-400 py-2">No individual line items recorded.</div>
                )}
              </div>

              <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between pt-2 border-t border-slate-100 text-xs text-slate-500">
                <div className="flex items-center gap-1.5">
                  <User className="h-3.5 w-3.5 text-slate-400" />
                  Prescribing Physician: <span className="font-semibold text-slate-800">Dr. {rx.doctorName || "Licensed Clinician"}</span>
                </div>
                <span className="flex items-center gap-1">
                  <Clock className="h-3.5 w-3.5" />
                  Issued: {rx.created_at ? rx.created_at.split("T")[0] : "Recorded"}
                </span>
              </div>
            </div>
          ))
        )}
      </div>

      <div className="rounded-2xl border border-slate-200 bg-slate-50/70 p-5">
        <div className="flex items-start gap-3">
          <ShieldAlert className="h-5 w-5 text-slate-700 mt-0.5 shrink-0" />
          <div className="space-y-1 text-xs text-slate-600">
            <h4 className="font-semibold text-slate-900">{"Prescribing & Dispensing Boundary Policy"}</h4>
            <p>
              Prescriptions originate strictly from an authorized licensed physician. Dispensing is executed by licensed Pharmacy staff. Nurses record bedside administration compliance and adverse safety checks without authoring or dispensing drugs.
            </p>
          </div>
        </div>
      </div>
    </div>
  );
}
