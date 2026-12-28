"use client";

import { useEffect, useState, useMemo, useCallback } from "react";
import { useSearchParams } from "next/navigation";
import {
  Activity,
  Heart,
  Thermometer,
  Wind,
  AlertTriangle,
  CheckCircle2,
  Clock,
  ShieldAlert,
  Info,
  RefreshCw,
  Scale,
  Droplet,
  Radio,
  History,
  Database,
} from "lucide-react";
import { nurseService, type VitalsMeasurement, type VitalsInput } from "@/services/nurse.service";
import { vitalsService, type VitalsData } from "@/services/vitals.service";
import type { AppointmentDetail } from "@/types";

export default function NurseVitalsPage() {
  const searchParams = useSearchParams();
  const initialPatientId = searchParams.get("patientId") || "";

  const [appointments, setAppointments] = useState<AppointmentDetail[]>([]);
  const [selectedPatientId, setSelectedPatientId] = useState<string>(initialPatientId);
  const [loading, setLoading] = useState(true);
  const [submitting, setSubmitting] = useState(false);

  // Vitals Form State
  const [systolic, setSystolic] = useState<string>("120");
  const [diastolic, setDiastolic] = useState<string>("80");
  const [heartRate, setHeartRate] = useState<string>("72");
  const [temperature, setTemperature] = useState<string>("37.0");
  const [tempUnit, setTempUnit] = useState<"C" | "F">("C");
  const [respiratoryRate, setRespiratoryRate] = useState<string>("16");
  const [oxygenSaturation, setOxygenSaturation] = useState<string>("98");
  const [weightKg, setWeightKg] = useState<string>("70");
  const [heightCm, setHeightCm] = useState<string>("175");
  const [bloodGlucose, setBloodGlucose] = useState<string>("");
  const [clinicalNotes, setClinicalNotes] = useState<string>("");

  const [submittedMessage, setSubmittedMessage] = useState<string | null>(null);
  const [submitError, setSubmitError] = useState<string | null>(null);
  const [recentRecords, setRecentRecords] = useState<VitalsMeasurement[]>([]);
  const [persistedHistory, setPersistedHistory] = useState<VitalsData[]>([]);
  const [loadingHistory, setLoadingHistory] = useState(false);

  const loadData = useCallback(async () => {
    try {
      const records = await nurseService.getShiftAppointments();
      setAppointments(records);
      if (!selectedPatientId && records.length > 0 && records[0].patientId) {
        setSelectedPatientId(records[0].patientId);
      }
    } catch {
      setAppointments([]);
    } finally {
      setLoading(false);
    }
  }, [selectedPatientId]);

  const loadPatientVitals = useCallback(async (patientId: string) => {
    if (!patientId) return;
    setLoadingHistory(true);
    try {
      const res = await vitalsService.getPatientVitalsHistory(patientId, { limit: 20 });
      setPersistedHistory(res.items || []);
    } catch {
      setPersistedHistory([]);
    } finally {
      setLoadingHistory(false);
    }
  }, []);

  useEffect(() => {
    loadData();
  }, [loadData]);

  useEffect(() => {
    if (selectedPatientId) {
      loadPatientVitals(selectedPatientId);
    }
  }, [selectedPatientId, loadPatientVitals]);

  // Real-time physiological range screening
  const currentEvaluation = useMemo(() => {
    const s = parseInt(systolic, 10);
    const d = parseInt(diastolic, 10);
    const hr = parseInt(heartRate, 10);
    const t = parseFloat(temperature);
    const rr = parseInt(respiratoryRate, 10);
    const spo2 = parseInt(oxygenSaturation, 10);

    return nurseService.evaluateVitalsRanges({
      systolicBp: isNaN(s) ? undefined : s,
      diastolicBp: isNaN(d) ? undefined : d,
      heartRate: isNaN(hr) ? undefined : hr,
      temperature: isNaN(t) ? undefined : t,
      temperatureUnit: tempUnit,
      respiratoryRate: isNaN(rr) ? undefined : rr,
      oxygenSaturation: isNaN(spo2) ? undefined : spo2,
    });
  }, [systolic, diastolic, heartRate, temperature, tempUnit, respiratoryRate, oxygenSaturation]);

  const handleSubmitVitals = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedPatientId) return;
    setSubmitting(true);
    setSubmittedMessage(null);
    setSubmitError(null);

    try {
      let tempC: number | undefined = undefined;
      const parsedTemp = parseFloat(temperature);
      if (!isNaN(parsedTemp)) {
        tempC = tempUnit === "F" ? (parsedTemp - 32) * (5 / 9) : parsedTemp;
        tempC = Math.round(tempC * 10) / 10;
      }

      const sBp = parseInt(systolic, 10);
      const dBp = parseInt(diastolic, 10);
      const hr = parseInt(heartRate, 10);
      const rr = parseInt(respiratoryRate, 10);
      const spo2 = parseInt(oxygenSaturation, 10);
      const wKg = parseFloat(weightKg);
      const hCm = parseFloat(heightCm);
      const bg = parseFloat(bloodGlucose);

      const payload: VitalsInput = {
        patientId: selectedPatientId,
        systolicBp: isNaN(sBp) ? undefined : sBp,
        diastolicBp: isNaN(dBp) ? undefined : dBp,
        heartRate: isNaN(hr) ? undefined : hr,
        temperature: tempC,
        temperatureUnit: "C",
        respiratoryRate: isNaN(rr) ? undefined : rr,
        oxygenSaturation: isNaN(spo2) ? undefined : spo2,
        weightKg: isNaN(wKg) ? undefined : wKg,
        heightCm: isNaN(hCm) ? undefined : hCm,
        bloodGlucoseMgDl: isNaN(bg) ? undefined : bg,
        notes: clinicalNotes,
      };

      const res = await nurseService.recordVitalsSafe(payload);
      if (!res.success || !res.persistedVitals) {
        setSubmitError(
          res.errorStatus
            ? `Failed to save vitals (HTTP ${res.errorStatus}): ${res.capabilityNotice}`
            : res.capabilityNotice
        );
        return;
      }

      setSubmittedMessage(res.capabilityNotice);

      // Add confirmed save to shift observation cache
      const newRecord: VitalsMeasurement = {
        id: res.persistedVitals.id || `vit-${Date.now()}`,
        patientId: selectedPatientId,
        systolicBp: isNaN(sBp) ? 120 : sBp,
        diastolicBp: isNaN(dBp) ? 80 : dBp,
        heartRate: isNaN(hr) ? 72 : hr,
        temperature: tempC ?? 37.0,
        temperatureUnit: "C",
        respiratoryRate: isNaN(rr) ? 16 : rr,
        oxygenSaturation: isNaN(spo2) ? 98 : spo2,
        recordedAt: new Date().toLocaleTimeString(),
        notes: clinicalNotes,
        isAbnormal: res.evaluation.isAbnormal,
        abnormalFlags: res.evaluation.flags,
      };

      setRecentRecords((prev) => [newRecord, ...prev]);
      await loadPatientVitals(selectedPatientId);
    } catch (err: any) {
      setSubmitError(err?.message || "Failed to save vital signs observation.");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="space-y-6">
      {/* ── Page Header ── */}
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-900 sm:text-3xl">
            Vital Signs Intake & Observation Station
          </h1>
          <p className="mt-1 text-sm text-slate-600">
            Measure, evaluate physiological thresholds, and record persistent time-series clinical observations.
          </p>
        </div>

        {/* Device Integration Status Pill */}
        <div className="inline-flex items-center gap-2 rounded-xl border border-slate-200 bg-white px-3 py-1.5 text-xs shadow-sm self-start sm:self-auto">
          <Radio className="h-3.5 w-3.5 text-slate-400 animate-pulse" />
          <span className="font-semibold text-slate-700">Device Integration:</span>
          <span className="rounded-full bg-slate-100 px-2 py-0.5 font-bold text-slate-600">
            Not Connected
          </span>
        </div>
      </div>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
        {/* ── Left Form (2 Columns): Vitals Entry ── */}
        <div className="lg:col-span-2 space-y-6">
          <form
            onSubmit={handleSubmitVitals}
            className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm space-y-6"
          >
            <div className="flex items-center justify-between border-b border-slate-100 pb-4">
              <div className="flex items-center gap-2">
                <Activity className="h-5 w-5 text-sky-600" />
                <h2 className="text-lg font-bold text-slate-900">Patient Observation Form</h2>
              </div>
              <div className="flex items-center gap-1.5 text-xs font-semibold text-emerald-600">
                <Database className="h-3.5 w-3.5" />
                <span>PostgreSQL API v2 Ready</span>
              </div>
            </div>

            {/* Target Patient Selector */}
            <div>
              <label className="block text-xs font-bold uppercase tracking-wider text-slate-600 mb-1.5">
                Select Patient from Active Schedule
              </label>
              {loading ? (
                <div className="text-xs text-slate-500">Loading scheduled patients...</div>
              ) : appointments.length === 0 ? (
                <div className="rounded-xl border border-dashed border-slate-200 p-3 text-xs text-slate-500">
                  No scheduled patients available for current shift.
                </div>
              ) : (
                <select
                  aria-label="Select patient for vital signs entry"
                  value={selectedPatientId}
                  onChange={(e) => setSelectedPatientId(e.target.value)}
                  className="w-full rounded-xl border border-slate-200 bg-white px-3.5 py-2.5 text-sm text-slate-900 focus:border-sky-500 focus:outline-none focus:ring-1 focus:ring-sky-500"
                >
                  {appointments.map((a) => (
                    <option key={a.id} value={a.patientId}>
                      {a.patientName || `Patient #${a.patientId?.slice(0, 8)}`} • {a.time?.slice(0, 5)} (Dr. {a.doctorName || "Staff"})
                    </option>
                  ))}
                </select>
              )}
            </div>

            {/* Physiological Grid */}
            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
              {/* Blood Pressure */}
              <div className="rounded-xl border border-slate-100 bg-slate-50/70 p-4 space-y-2">
                <div className="flex items-center justify-between">
                  <span className="text-xs font-bold text-slate-700">Blood Pressure (mmHg)</span>
                  <span className="text-[10px] text-slate-400 font-medium">Target: &lt;120/80</span>
                </div>
                <div className="grid grid-cols-2 gap-2">
                  <div>
                    <span className="text-[10px] uppercase font-semibold text-slate-400">Systolic</span>
                    <input
                      aria-label="Systolic blood pressure (mmHg)"
                      type="number"
                      value={systolic}
                      onChange={(e) => setSystolic(e.target.value)}
                      placeholder="120"
                      className="mt-0.5 w-full rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-sm font-semibold text-slate-900 focus:border-sky-500 focus:outline-none"
                    />
                  </div>
                  <div>
                    <span className="text-[10px] uppercase font-semibold text-slate-400">Diastolic</span>
                    <input
                      aria-label="Diastolic blood pressure (mmHg)"
                      type="number"
                      value={diastolic}
                      onChange={(e) => setDiastolic(e.target.value)}
                      placeholder="80"
                      className="mt-0.5 w-full rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-sm font-semibold text-slate-900 focus:border-sky-500 focus:outline-none"
                    />
                  </div>
                </div>
              </div>

              {/* Heart Rate */}
              <div className="rounded-xl border border-slate-100 bg-slate-50/70 p-4 space-y-2">
                <div className="flex items-center justify-between">
                  <span className="text-xs font-bold text-slate-700 flex items-center gap-1.5">
                    <Heart className="h-3.5 w-3.5 text-rose-500" /> Pulse / Heart Rate
                  </span>
                  <span className="text-[10px] text-slate-400 font-medium">Target: 60 - 100 bpm</span>
                </div>
                <div>
                  <span className="text-[10px] uppercase font-semibold text-slate-400">Rate (BPM)</span>
                  <input
                    aria-label="Pulse or heart rate (BPM)"
                    type="number"
                    value={heartRate}
                    onChange={(e) => setHeartRate(e.target.value)}
                    placeholder="72"
                    className="mt-0.5 w-full rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-sm font-semibold text-slate-900 focus:border-sky-500 focus:outline-none"
                  />
                </div>
              </div>

              {/* Temperature */}
              <div className="rounded-xl border border-slate-100 bg-slate-50/70 p-4 space-y-2">
                <div className="flex items-center justify-between">
                  <span className="text-xs font-bold text-slate-700 flex items-center gap-1.5">
                    <Thermometer className="h-3.5 w-3.5 text-amber-500" /> Body Temperature
                  </span>
                  <div className="inline-flex rounded-lg border border-slate-200 bg-white p-0.5 text-xs font-bold">
                    <button
                      type="button"
                      onClick={() => setTempUnit("C")}
                      className={`px-2 py-0.5 rounded ${tempUnit === "C" ? "bg-slate-900 text-white" : "text-slate-500"}`}
                    >
                      °C
                    </button>
                    <button
                      type="button"
                      onClick={() => setTempUnit("F")}
                      className={`px-2 py-0.5 rounded ${tempUnit === "F" ? "bg-slate-900 text-white" : "text-slate-500"}`}
                    >
                      °F
                    </button>
                  </div>
                </div>
                <div>
                  <span className="text-[10px] uppercase font-semibold text-slate-400">Temperature</span>
                  <input
                    aria-label="Body temperature"
                    type="number"
                    step="0.1"
                    value={temperature}
                    onChange={(e) => setTemperature(e.target.value)}
                    placeholder="37.0"
                    className="mt-0.5 w-full rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-sm font-semibold text-slate-900 focus:border-sky-500 focus:outline-none"
                  />
                </div>
              </div>

              {/* Oxygen Saturation SpO2 */}
              <div className="rounded-xl border border-slate-100 bg-slate-50/70 p-4 space-y-2">
                <div className="flex items-center justify-between">
                  <span className="text-xs font-bold text-slate-700 flex items-center gap-1.5">
                    <Wind className="h-3.5 w-3.5 text-sky-500" /> Oxygen Saturation (SpO2)
                  </span>
                  <span className="text-[10px] text-slate-400 font-medium">Target: &ge;95%</span>
                </div>
                <div>
                  <span className="text-[10px] uppercase font-semibold text-slate-400">Saturation (%)</span>
                  <input
                    aria-label="Oxygen saturation (SpO2 percentage)"
                    type="number"
                    value={oxygenSaturation}
                    onChange={(e) => setOxygenSaturation(e.target.value)}
                    placeholder="98"
                    className="mt-0.5 w-full rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-sm font-semibold text-slate-900 focus:border-sky-500 focus:outline-none"
                  />
                </div>
              </div>
            </div>

            {/* Extended Biometrics: Weight, Height, Glucose, RR */}
            <div className="grid grid-cols-1 gap-4 sm:grid-cols-4 pt-2 border-t border-slate-100">
              <div>
                <label className="block text-xs font-bold text-slate-700 mb-1 flex items-center gap-1">
                  <Wind className="h-3 w-3 text-slate-400" /> Resp. Rate
                </label>
                <input
                  aria-label="Respiratory rate (breaths per minute)"
                  type="number"
                  value={respiratoryRate}
                  onChange={(e) => setRespiratoryRate(e.target.value)}
                  placeholder="16"
                  className="w-full rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-sm font-semibold text-slate-900 focus:border-sky-500 focus:outline-none"
                />
              </div>

              <div>
                <label className="block text-xs font-bold text-slate-700 mb-1 flex items-center gap-1">
                  <Scale className="h-3 w-3 text-slate-400" /> Weight (kg)
                </label>
                <input
                  aria-label="Patient weight (kilograms)"
                  type="number"
                  step="0.1"
                  value={weightKg}
                  onChange={(e) => setWeightKg(e.target.value)}
                  placeholder="70"
                  className="w-full rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-sm font-semibold text-slate-900 focus:border-sky-500 focus:outline-none"
                />
              </div>

              <div>
                <label className="block text-xs font-bold text-slate-700 mb-1">
                  Height (cm)
                </label>
                <input
                  aria-label="Patient height (centimeters)"
                  type="number"
                  step="0.5"
                  value={heightCm}
                  onChange={(e) => setHeightCm(e.target.value)}
                  placeholder="175"
                  className="w-full rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-sm font-semibold text-slate-900 focus:border-sky-500 focus:outline-none"
                />
              </div>

              <div>
                <label className="block text-xs font-bold text-slate-700 mb-1 flex items-center gap-1">
                  <Droplet className="h-3 w-3 text-rose-400" /> Glucose (mg/dL)
                </label>
                <input
                  aria-label="Blood glucose (mg/dL)"
                  type="number"
                  step="1"
                  value={bloodGlucose}
                  onChange={(e) => setBloodGlucose(e.target.value)}
                  placeholder="100"
                  className="w-full rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-sm font-semibold text-slate-900 focus:border-sky-500 focus:outline-none"
                />
              </div>
            </div>

            {/* Clinical Observations Notes */}
            <div>
              <label className="block text-xs font-bold uppercase tracking-wider text-slate-600 mb-1">
                Nurse Clinical Observations & Triage Notes
              </label>
              <textarea
                aria-label="Nurse clinical observations and triage notes"
                rows={3}
                value={clinicalNotes}
                onChange={(e) => setClinicalNotes(e.target.value)}
                placeholder="Patient alert, oriented x3. Ambulates without assistance. Reports mild headache..."
                className="w-full rounded-xl border border-slate-200 bg-white p-3 text-sm text-slate-900 placeholder:text-slate-400 focus:border-sky-500 focus:outline-none"
              />
            </div>

            {/* Action Bar */}
            <div className="flex items-center justify-between pt-2 border-t border-slate-100">
              <span className="text-xs text-slate-400 font-medium">
                Author: Authenticated Clinical Staff
              </span>

              <button
                type="submit"
                disabled={!selectedPatientId || submitting}
                className="inline-flex items-center gap-2 rounded-xl bg-sky-600 px-5 py-2.5 text-sm font-semibold text-white shadow-sm hover:bg-sky-500 transition-colors disabled:opacity-50"
              >
                {submitting ? (
                  <RefreshCw className="h-4 w-4 animate-spin" />
                ) : (
                  <CheckCircle2 className="h-4 w-4" />
                )}
                Validate & Record Vitals
              </button>
            </div>
          </form>

          {/* Submission Error Notice */}
          {submitError && (
            <div role="alert" className="rounded-2xl border border-rose-200 bg-rose-50/80 p-4">
              <div className="flex items-start gap-3">
                <AlertTriangle className="h-5 w-5 text-rose-600 mt-0.5 shrink-0" />
                <div className="space-y-1">
                  <div className="text-xs font-bold text-rose-900">
                    Unable to Persist Vitals Observation
                  </div>
                  <p className="text-xs text-rose-700 leading-relaxed">
                    {submitError}
                  </p>
                </div>
              </div>
            </div>
          )}

          {/* Submission Feedback Notice */}
          {submittedMessage && (
            <div className="rounded-2xl border border-emerald-200 bg-emerald-50/70 p-4">
              <div className="flex items-start gap-3">
                <CheckCircle2 className="h-5 w-5 text-emerald-600 mt-0.5 shrink-0" />
                <div className="space-y-1">
                  <div className="text-xs font-bold text-emerald-900">
                    Observation Evaluated & Persisted
                  </div>
                  <p className="text-xs text-emerald-700 leading-relaxed">
                    {submittedMessage}
                  </p>
                </div>
              </div>
            </div>
          )}

          {/* Persistent Time-Series Vitals History Table */}
          <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm space-y-4">
            <div className="flex items-center justify-between border-b border-slate-100 pb-3">
              <div className="flex items-center gap-2">
                <History className="h-5 w-5 text-sky-600" />
                <h3 className="text-base font-bold text-slate-900">
                  Patient Vitals Time-Series History
                </h3>
              </div>
              <button
                onClick={() => selectedPatientId && loadPatientVitals(selectedPatientId)}
                className="text-xs font-semibold text-sky-600 hover:text-sky-700 flex items-center gap-1"
              >
                <RefreshCw className={`h-3.5 w-3.5 ${loadingHistory ? "animate-spin" : ""}`} />
                Refresh
              </button>
            </div>

            {loadingHistory ? (
              <div className="text-center py-6 text-xs text-slate-400">Loading historical vitals...</div>
            ) : persistedHistory.length === 0 ? (
              <div className="rounded-xl border border-dashed border-slate-200 p-8 text-center text-xs text-slate-400">
                No persistent vitals history found for this patient. Record observations above to build history.
              </div>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead>
                    <tr className="border-b border-slate-200 text-slate-400 font-semibold uppercase">
                      <th className="pb-2">Timestamp</th>
                      <th className="pb-2">BP (mmHg)</th>
                      <th className="pb-2">Heart Rate</th>
                      <th className="pb-2">Temp</th>
                      <th className="pb-2">SpO2</th>
                      <th className="pb-2">BMI</th>
                      <th className="pb-2">Source</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {persistedHistory.map((row) => (
                      <tr key={row.id} className="hover:bg-slate-50/60">
                        <td className="py-2.5 font-medium text-slate-900">
                          {new Date(row.recordedAt).toLocaleString()}
                        </td>
                        <td className="py-2.5 font-semibold text-slate-800">
                          {row.bloodPressureDisplay || (row.systolicBpMmhg ? `${row.systolicBpMmhg}/${row.diastolicBpMmhg}` : "-")}
                        </td>
                        <td className="py-2.5 text-slate-600">
                          {row.heartRateBpm ? `${row.heartRateBpm} bpm` : "-"}
                        </td>
                        <td className="py-2.5 text-slate-600">
                          {row.temperatureC !== null && row.temperatureC !== undefined ? `${row.temperatureC}°C` : "-"}
                        </td>
                        <td className="py-2.5 text-slate-600">
                          {row.spo2Percent ? `${row.spo2Percent}%` : "-"}
                        </td>
                        <td className="py-2.5 text-slate-600">
                          {row.bmi ? row.bmi : "-"}
                        </td>
                        <td className="py-2.5">
                          <span className="rounded bg-slate-100 px-2 py-0.5 text-[10px] font-bold text-slate-700">
                            {row.source}
                          </span>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        </div>

        {/* ── Right Column (1 Column): Real-time Clinical Warning & History ── */}
        <div className="space-y-6">
          {/* Real-time Physiological Warning Box */}
          <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm space-y-3">
            <div className="flex items-center gap-2">
              <AlertTriangle className={`h-5 w-5 ${currentEvaluation.isAbnormal ? "text-amber-500" : "text-emerald-500"}`} />
              <h3 className="text-sm font-bold text-slate-900">Physiological Threshold Screening</h3>
            </div>

            {currentEvaluation.isAbnormal ? (
              <div className="rounded-xl border border-amber-200 bg-amber-50 p-3.5 space-y-2">
                <div className="text-xs font-bold text-amber-900">
                  Abnormal Physiological Findings Detected:
                </div>
                <ul className="list-disc pl-4 text-xs text-amber-800 space-y-1">
                  {currentEvaluation.flags.map((f, i) => (
                    <li key={i}>{f}</li>
                  ))}
                </ul>
              </div>
            ) : (
              <div className="rounded-xl border border-emerald-200 bg-emerald-50 p-3.5 text-xs font-medium text-emerald-800">
                All vital sign measurements are within expected adult physiological ranges.
              </div>
            )}
          </div>

          {/* Recent Shift Observations */}
          <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm space-y-3">
            <div className="flex items-center justify-between">
              <h3 className="text-sm font-bold text-slate-900">Shift Observation Log</h3>
              <span className="text-[11px] font-semibold text-slate-400">
                {recentRecords.length} Recorded
              </span>
            </div>

            {recentRecords.length === 0 ? (
              <div className="rounded-xl border border-dashed border-slate-200 p-6 text-center text-xs text-slate-400">
                No vitals recorded in current session. Enter observations above to populate log.
              </div>
            ) : (
              <div className="space-y-2">
                {recentRecords.map((rec) => (
                  <div key={rec.id} className="rounded-xl border border-slate-100 bg-slate-50/80 p-3 text-xs">
                    <div className="flex items-center justify-between font-bold text-slate-900">
                      <span>BP: {rec.systolicBp}/{rec.diastolicBp} mmHg</span>
                      <span className="text-slate-400 font-normal">{rec.recordedAt}</span>
                    </div>
                    <div className="mt-1 flex items-center gap-3 text-slate-600">
                      <span>HR: {rec.heartRate} bpm</span>
                      <span>SpO2: {rec.oxygenSaturation}%</span>
                      <span>Temp: {rec.temperature}°{rec.temperatureUnit}</span>
                    </div>
                    {rec.isAbnormal && rec.abnormalFlags && (
                      <div className="mt-1.5 flex flex-wrap gap-1">
                        {rec.abnormalFlags.map((flag, idx) => (
                          <span key={idx} className="rounded bg-rose-100 px-1.5 py-0.5 text-[10px] font-semibold text-rose-700">
                            {flag}
                          </span>
                        ))}
                      </div>
                    )}
                  </div>
                ))}
              </div>
            )}
          </div>

          {/* Architecture & Persistence Card */}
          <div className="rounded-2xl border border-slate-200 bg-white p-4 shadow-sm text-xs text-slate-500 space-y-2">
            <div className="flex items-center gap-1.5 font-bold text-slate-700">
              <Database className="h-4 w-4 text-sky-600" />
              PERSISTENT CLINICAL VITALS INGESTION
            </div>
            <p className="leading-relaxed">
              Authenticated nurse and doctor vitals entries are securely persisted directly to PostgreSQL via API v2 (<code className="bg-slate-100 px-1 py-0.5 rounded text-slate-700 font-mono text-[11px]">/api/v1/vitals</code>). Physiological screening operates with full time-series history and patient IDOR protection.
            </p>
          </div>
        </div>
      </div>
    </div>
  );
}
