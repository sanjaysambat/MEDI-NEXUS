"use client";

import Link from "next/link";
import { useEffect, useState, useCallback } from "react";
import {
  BedDouble,
  Building2,
  Plus,
  Users,
  Activity,
  ArrowRightLeft,
  LogOut,
  AlertCircle,
  CheckCircle2,
  RefreshCw,
  Search,
  Filter,
  ShieldAlert,
  Clock,
  Layers,
  HeartPulse,
} from "lucide-react";
import {
  inpatientService,
  type WardData,
  type BedData,
  type InpatientAdmissionData,
  type HospitalOccupancyData,
} from "@/services/inpatient.service";
import { hospitalService } from "@/services/hospital.service";
import { patientService, type PatientProfileData } from "@/services/patient.service";
import { doctorService } from "@/services/doctor.service";
import type { Doctor, Hospital, HospitalDetail } from "@/types";

export default function HospitalInpatientPage() {
  const [activeTab, setActiveTab] = useState<"overview" | "wards" | "beds" | "admissions">(
    "overview"
  );
  const [hospital, setHospital] = useState<HospitalDetail | Hospital | null>(null);
  const [hospitalsList, setHospitalsList] = useState<any[]>([]);
  const [selectedHospitalId, setSelectedHospitalId] = useState<string>("");
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [successMsg, setSuccessMsg] = useState<string | null>(null);

  // Inpatient Data
  const [occupancy, setOccupancy] = useState<HospitalOccupancyData | null>(null);
  const [wards, setWards] = useState<WardData[]>([]);
  const [beds, setBeds] = useState<BedData[]>([]);
  const [admissions, setAdmissions] = useState<InpatientAdmissionData[]>([]);

  // Filtering
  const [selectedWardFilter, setSelectedWardFilter] = useState<string>("ALL");
  const [bedStatusFilter, setBedStatusFilter] = useState<string>("ALL");
  const [admissionStatusFilter, setAdmissionStatusFilter] = useState<string>("ALL");
  const [searchQuery, setSearchQuery] = useState<string>("");

  // Modals & Action States
  const [isCreateWardOpen, setIsCreateWardOpen] = useState(false);
  const [isCreateBedOpen, setIsCreateBedOpen] = useState(false);
  const [isAdmitOpen, setIsAdmitOpen] = useState(false);
  const [isTransferOpen, setIsTransferOpen] = useState(false);
  const [isDischargeOpen, setIsDischargeOpen] = useState(false);
  const [isAllocateOpen, setIsAllocateOpen] = useState(false);
  const [selectedAdmission, setSelectedAdmission] = useState<InpatientAdmissionData | null>(null);

  // Form States
  const [newWard, setNewWard] = useState({
    name: "",
    wardType: "GENERAL",
    floorLocation: "",
    capacity: 10,
  });
  const [newBed, setNewBed] = useState({
    wardId: "",
    bedNumber: "",
    bedType: "STANDARD",
  });
  const [newAdmission, setNewAdmission] = useState({
    patientId: "",
    admittingDoctorId: "",
    admissionReason: "",
    clinicalIndication: "",
    admissionType: "EMERGENCY",
    priority: "ROUTINE",
    bedId: "",
  });
  const [transferState, setTransferState] = useState({
    destinationBedId: "",
    transferReason: "",
  });
  const [dischargeState, setDischargeState] = useState({
    dischargeReason: "Clinical recovery / Treatment complete",
    dischargeNotes: "",
  });
  const [allocateBedId, setAllocateBedId] = useState("");

  // Reference lookups for modals
  const [patientsList, setPatientsList] = useState<PatientProfileData[]>([]);
  const [doctorsList, setDoctorsList] = useState<Doctor[]>([]);

  // 1. Initial Load: Hospital Profile & List
  useEffect(() => {
    async function initHospital() {
      try {
        setLoading(true);
        // Try to get hospital assigned to current admin
        const myHosp = await hospitalService.getMyHospital().catch(() => null);
        if (myHosp && myHosp.id) {
          setHospital(myHosp);
          setSelectedHospitalId(myHosp.id);
        } else {
          // Fallback to facility directory
          const list = await hospitalService.list({ limit: 20 });
          setHospitalsList(list || []);
          if (list && list.length > 0) {
            setSelectedHospitalId(list[0].id);
          }
        }
      } catch (err: any) {
        setError(err.message || "Failed to load hospital facility context");
      } finally {
        setLoading(false);
      }
    }
    initHospital();
  }, []);

  // 2. Load Inpatient Records for Selected Hospital
  const loadInpatientData = useCallback(async () => {
    if (!selectedHospitalId) return;
    try {
      setRefreshing(true);
      setError(null);
      const [occRes, wardsRes, bedsRes, admRes] = await Promise.allSettled([
        inpatientService.getOccupancy(selectedHospitalId),
        inpatientService.listWards({ hospitalId: selectedHospitalId }),
        inpatientService.listBeds({ hospitalId: selectedHospitalId }),
        inpatientService.listAdmissions({ hospitalId: selectedHospitalId }),
      ]);

      if (occRes.status === "fulfilled") setOccupancy(occRes.value);
      if (wardsRes.status === "fulfilled") setWards(wardsRes.value);
      if (bedsRes.status === "fulfilled") setBeds(bedsRes.value);
      if (admRes.status === "fulfilled") setAdmissions(admRes.value);

      const failedRequests = [occRes, wardsRes, bedsRes, admRes].filter((r) => r.status === "rejected");
      if (failedRequests.length > 0) {
        const firstErr = (failedRequests[0] as PromiseRejectedResult).reason;
        setError(firstErr?.message || `Unable to refresh ${failedRequests.length} inpatient dataset(s).`);
      }
    } catch (err: any) {
      setError(err.message || "Failed to load inpatient data");
    } finally {
      setRefreshing(false);
    }
  }, [selectedHospitalId]);

  useEffect(() => {
    if (selectedHospitalId) {
      loadInpatientData();
    }
  }, [selectedHospitalId, loadInpatientData]);

  // Load auxiliary doctors and patients for admission dialogs
  useEffect(() => {
    async function loadAux() {
      try {
        const [docs, pats] = await Promise.allSettled([
          doctorService.list({ page: 1 }),
          patientService.list(),
        ]);
        if (docs.status === "fulfilled") setDoctorsList(docs.value || []);
        if (pats.status === "fulfilled") setPatientsList(pats.value || []);
      } catch {}
    }
    loadAux();
  }, []);

  // Handlers
  async function handleCreateWard(e: React.FormEvent) {
    e.preventDefault();
    if (!selectedHospitalId || !newWard.name.trim()) return;
    try {
      await inpatientService.createWard({
        hospitalId: selectedHospitalId,
        name: newWard.name.trim(),
        wardType: newWard.wardType,
        floorLocation: newWard.floorLocation.trim() || undefined,
        capacity: Number(newWard.capacity) || 10,
      });
      setSuccessMsg(`Ward "${newWard.name}" created successfully.`);
      setIsCreateWardOpen(false);
      setNewWard({ name: "", wardType: "GENERAL", floorLocation: "", capacity: 10 });
      loadInpatientData();
    } catch (err: any) {
      setError(err.message || "Failed to create ward");
    }
  }

  async function handleCreateBed(e: React.FormEvent) {
    e.preventDefault();
    if (!newBed.wardId || !newBed.bedNumber.trim()) return;
    try {
      await inpatientService.createBed({
        wardId: newBed.wardId,
        bedNumber: newBed.bedNumber.trim(),
        bedType: newBed.bedType,
      });
      setSuccessMsg(`Bed "${newBed.bedNumber}" created successfully.`);
      setIsCreateBedOpen(false);
      setNewBed({ wardId: "", bedNumber: "", bedType: "STANDARD" });
      loadInpatientData();
    } catch (err: any) {
      setError(err.message || "Failed to create bed");
    }
  }

  async function handleCreateAdmission(e: React.FormEvent) {
    e.preventDefault();
    if (!selectedHospitalId || !newAdmission.patientId || !newAdmission.admissionReason.trim()) {
      setError("Please select a patient and provide an admission reason.");
      return;
    }
    try {
      const res = await inpatientService.createAdmission({
        hospitalId: selectedHospitalId,
        patientId: newAdmission.patientId,
        admittingDoctorId: newAdmission.admittingDoctorId || undefined,
        admissionReason: newAdmission.admissionReason.trim(),
        clinicalIndication: newAdmission.clinicalIndication.trim() || undefined,
        admissionType: newAdmission.admissionType,
        priority: newAdmission.priority,
        bedId: newAdmission.bedId || undefined,
      });
      setSuccessMsg(`Inpatient admission #${res.admissionNumber} created successfully.`);
      setIsAdmitOpen(false);
      setNewAdmission({
        patientId: "",
        admittingDoctorId: "",
        admissionReason: "",
        clinicalIndication: "",
        admissionType: "EMERGENCY",
        priority: "ROUTINE",
        bedId: "",
      });
      loadInpatientData();
    } catch (err: any) {
      setError(err.message || "Failed to admit patient");
    }
  }

  async function handleAllocateBed(e: React.FormEvent) {
    e.preventDefault();
    if (!selectedAdmission || !allocateBedId) return;
    try {
      await inpatientService.allocateBed(selectedAdmission.id, {
        bedId: allocateBedId,
        allocationReason: "Bed assigned by ward coordinator",
      });
      setSuccessMsg(`Bed allocated to admission #${selectedAdmission.admissionNumber}.`);
      setIsAllocateOpen(false);
      setSelectedAdmission(null);
      setAllocateBedId("");
      loadInpatientData();
    } catch (err: any) {
      setError(err.message || "Failed to allocate bed");
    }
  }

  async function handleTransfer(e: React.FormEvent) {
    e.preventDefault();
    if (!selectedAdmission || !transferState.destinationBedId || !transferState.transferReason.trim()) {
      setError("Please select a destination bed and provide transfer reason.");
      return;
    }
    try {
      await inpatientService.transferPatient(selectedAdmission.id, {
        destinationBedId: transferState.destinationBedId,
        transferReason: transferState.transferReason.trim(),
      });
      setSuccessMsg(`Patient transferred successfully.`);
      setIsTransferOpen(false);
      setSelectedAdmission(null);
      setTransferState({ destinationBedId: "", transferReason: "" });
      loadInpatientData();
    } catch (err: any) {
      setError(err.message || "Failed to transfer patient");
    }
  }

  async function handleDischarge(e: React.FormEvent) {
    e.preventDefault();
    if (!selectedAdmission || !dischargeState.dischargeReason.trim()) {
      setError("Please specify a discharge reason.");
      return;
    }
    try {
      const updated = await inpatientService.dischargePatient(selectedAdmission.id, {
        dischargeReason: dischargeState.dischargeReason.trim(),
        dischargeNotes: dischargeState.dischargeNotes.trim() || undefined,
      });
      const invSuffix = updated?.draftInvoiceNumber
        ? ` Draft invoice ${updated.draftInvoiceNumber} & discharge summary generated.`
        : " Discharge summary generated.";
      setSuccessMsg(`Inpatient #${selectedAdmission.admissionNumber} discharged. Bed released.${invSuffix}`);
      setIsDischargeOpen(false);
      setSelectedAdmission(null);
      setDischargeState({
        dischargeReason: "Clinical recovery / Treatment complete",
        dischargeNotes: "",
      });
      loadInpatientData();
    } catch (err: any) {
      setError(err.message || "Failed to discharge patient");
    }
  }

  // Filtered views
  const filteredBeds = beds.filter((b) => {
    const matchWard = selectedWardFilter === "ALL" || b.wardId === selectedWardFilter;
    const matchStatus = bedStatusFilter === "ALL" || b.status.toUpperCase() === bedStatusFilter;
    const matchQ =
      !searchQuery ||
      b.bedNumber.toLowerCase().includes(searchQuery.toLowerCase()) ||
      (b.wardName && b.wardName.toLowerCase().includes(searchQuery.toLowerCase())) ||
      (b.currentPatientName && b.currentPatientName.toLowerCase().includes(searchQuery.toLowerCase()));
    return matchWard && matchStatus && matchQ;
  });

  const filteredAdmissions = admissions.filter((a) => {
    const matchStatus = admissionStatusFilter === "ALL" || a.status.toUpperCase() === admissionStatusFilter;
    const matchQ =
      !searchQuery ||
      a.admissionNumber.toLowerCase().includes(searchQuery.toLowerCase()) ||
      (a.patientName && a.patientName.toLowerCase().includes(searchQuery.toLowerCase())) ||
      a.admissionReason.toLowerCase().includes(searchQuery.toLowerCase());
    return matchStatus && matchQ;
  });

  const availableBeds = beds.filter((b) => b.status === "AVAILABLE" && b.isActive);

  return (
    <div className="mx-auto max-w-7xl space-y-6 pb-12">
      {/* ── Top Header & Facility Context ── */}
      <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between rounded-2xl border border-slate-200 bg-white p-6 shadow-xs">
        <div>
          <div className="inline-flex items-center gap-1.5 rounded-full bg-blue-50 px-3 py-1 text-xs font-semibold text-blue-800 border border-blue-200/80 mb-2">
            <BedDouble className="h-3.5 w-3.5 text-blue-700" />
            Inpatient Care & Bed Management System
          </div>
          <h1 className="text-2xl font-black text-slate-900 tracking-tight">
            Inpatient Wards, Beds & Admissions
          </h1>
          <p className="text-xs text-slate-500 mt-1">
            Real-time ward capacity, atomic bed allocations, inter-ward transfers, and inpatient discharge workflows.
          </p>
        </div>

        {/* Facility Selector & Refresh */}
        <div className="flex items-center gap-3">
          {hospitalsList.length > 0 && (
            <select
              value={selectedHospitalId}
              onChange={(e) => setSelectedHospitalId(e.target.value)}
              className="rounded-xl border border-slate-300 bg-white px-3 py-2 text-xs font-semibold text-slate-700 shadow-xs focus:border-blue-500 focus:outline-hidden"
            >
              {hospitalsList.map((h) => (
                <option key={h.id} value={h.id}>
                  {h.name}
                </option>
              ))}
            </select>
          )}

          <button
            type="button"
            onClick={loadInpatientData}
            disabled={refreshing}
            className="flex items-center gap-1.5 rounded-xl border border-slate-200 bg-slate-50 px-3 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-100 transition-colors shadow-xs"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${refreshing ? "animate-spin" : ""}`} />
            Refresh
          </button>
        </div>
      </div>

      {/* ── Notifications / Alerts ── */}
      {error && (
        <div className="flex items-center gap-2 rounded-xl border border-red-200 bg-red-50 p-4 text-xs font-medium text-red-800">
          <AlertCircle className="h-4 w-4 shrink-0 text-red-600" />
          <span>{error}</span>
          <button
            type="button"
            onClick={() => setError(null)}
            className="ml-auto text-xs font-bold text-red-600 hover:underline"
          >
            Dismiss
          </button>
        </div>
      )}

      {successMsg && (
        <div className="flex items-center gap-2 rounded-xl border border-emerald-200 bg-emerald-50 p-4 text-xs font-medium text-emerald-800">
          <CheckCircle2 className="h-4 w-4 shrink-0 text-emerald-600" />
          <span>{successMsg}</span>
          <button
            type="button"
            onClick={() => setSuccessMsg(null)}
            className="ml-auto text-xs font-bold text-emerald-600 hover:underline"
          >
            Dismiss
          </button>
        </div>
      )}

      {/* ── Live Occupancy KPI Cards ── */}
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        {/* Total Beds */}
        <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs">
          <div className="flex items-center justify-between text-slate-500 text-xs font-medium">
            <span>Total Hospital Beds</span>
            <BedDouble className="h-4 w-4 text-blue-600" />
          </div>
          <div className="mt-2 text-2xl font-black text-slate-900">
            {occupancy?.totalBeds ?? 0}
          </div>
          <div className="mt-1 flex items-center justify-between text-2xs text-slate-500">
            <span>{occupancy?.totalWards ?? 0} Wards Configured</span>
            <span className="font-semibold text-blue-700">
              {occupancy?.activeWards ?? 0} Active
            </span>
          </div>
        </div>

        {/* Available Beds */}
        <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs">
          <div className="flex items-center justify-between text-slate-500 text-xs font-medium">
            <span>Available Beds</span>
            <div className="h-2.5 w-2.5 rounded-full bg-emerald-500" />
          </div>
          <div className="mt-2 text-2xl font-black text-emerald-600">
            {occupancy?.availableBeds ?? 0}
          </div>
          <div className="mt-1 text-2xs text-slate-500">
            Ready for immediate clinical allocation
          </div>
        </div>

        {/* Occupied Beds */}
        <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs">
          <div className="flex items-center justify-between text-slate-500 text-xs font-medium">
            <span>Occupied Beds</span>
            <Activity className="h-4 w-4 text-indigo-600" />
          </div>
          <div className="mt-2 text-2xl font-black text-indigo-700">
            {occupancy?.occupiedBeds ?? 0}
          </div>
          <div className="mt-1 flex items-center justify-between text-2xs text-slate-500">
            <span>Overall Occupancy</span>
            <span className="font-bold text-slate-800">
              {occupancy?.overallOccupancyPercentage ?? 0}%
            </span>
          </div>
        </div>

        {/* ICU Capacity */}
        <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs">
          <div className="flex items-center justify-between text-slate-500 text-xs font-medium">
            <span>Critical Care / ICU</span>
            <HeartPulse className="h-4 w-4 text-rose-600" />
          </div>
          <div className="mt-2 text-2xl font-black text-rose-600">
            {occupancy?.icuAvailableBeds ?? 0}{" "}
            <span className="text-sm font-normal text-slate-400">
              / {occupancy?.icuTotalBeds ?? 0} Free
            </span>
          </div>
          <div className="mt-1 flex items-center justify-between text-2xs text-slate-500">
            <span>ICU Occupancy</span>
            <span className="font-bold text-rose-700">
              {occupancy?.icuOccupancyPercentage ?? 0}%
            </span>
          </div>
        </div>
      </div>

      {/* ── Tab Controls & Action Triggers ── */}
      <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between border-b border-slate-200 pb-3">
        <div className="flex items-center gap-2">
          {(
            [
              { id: "overview", label: "Capacity & Wards" },
              { id: "beds", label: `Beds (${beds.length})` },
              { id: "admissions", label: `Admissions (${admissions.length})` },
            ] as const
          ).map((t) => (
            <button
              key={t.id}
              type="button"
              onClick={() => setActiveTab(t.id as any)}
              className={`rounded-xl px-4 py-2 text-xs font-bold transition-all ${
                activeTab === t.id
                  ? "bg-slate-900 text-white shadow-xs"
                  : "bg-white text-slate-600 border border-slate-200 hover:bg-slate-50"
              }`}
            >
              {t.label}
            </button>
          ))}
        </div>

        {/* Quick Action Buttons */}
        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={() => setIsCreateWardOpen(true)}
            className="flex items-center gap-1.5 rounded-xl border border-slate-300 bg-white px-3 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-50 transition-colors shadow-xs"
          >
            <Plus className="h-3.5 w-3.5 text-slate-600" />
            Add Ward
          </button>
          <button
            type="button"
            onClick={() => setIsCreateBedOpen(true)}
            className="flex items-center gap-1.5 rounded-xl border border-slate-300 bg-white px-3 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-50 transition-colors shadow-xs"
          >
            <Plus className="h-3.5 w-3.5 text-slate-600" />
            Add Bed
          </button>
          <button
            type="button"
            onClick={() => setIsAdmitOpen(true)}
            className="flex items-center gap-1.5 rounded-xl bg-blue-600 px-3.5 py-2 text-xs font-bold text-white hover:bg-blue-700 transition-colors shadow-xs"
          >
            <Plus className="h-3.5 w-3.5 text-white" />
            Admit Patient
          </button>
        </div>
      </div>

      {/* ── TAB 1: Capacity & Ward Breakdown ── */}
      {activeTab === "overview" && (
        <div className="space-y-6">
          <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-xs">
            <h2 className="text-base font-bold text-slate-900 mb-4">
              Clinical Ward Occupancy Breakdown
            </h2>

            {wards.length === 0 ? (
              <div className="text-center py-12 text-slate-500 space-y-3">
                <BedDouble className="h-10 w-10 text-slate-300 mx-auto" />
                <p className="text-sm font-semibold text-slate-700">No wards configured</p>
                <p className="text-xs text-slate-500 max-w-sm mx-auto">
                  This hospital facility does not have any clinical wards configured yet. Click &quot;Add Ward&quot; above to configure your first inpatient unit.
                </p>
              </div>
            ) : (
              <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
                {wards.map((ward) => (
                  <div
                    key={ward.id}
                    className="rounded-xl border border-slate-200 bg-slate-50/50 p-4 flex flex-col justify-between hover:border-slate-300 transition-colors"
                  >
                    <div>
                      <div className="flex items-center justify-between">
                        <span className="text-xs font-bold text-slate-900">{ward.name}</span>
                        <span className="text-2xs font-bold uppercase tracking-wider px-2 py-0.5 rounded-full bg-blue-100 text-blue-800">
                          {ward.wardType}
                        </span>
                      </div>
                      <p className="text-2xs text-slate-500 mt-1">
                        Location: {ward.floorLocation || "Main Building"} • Capacity: {ward.capacity} Beds
                      </p>

                      <div className="mt-4 grid grid-cols-3 gap-2 text-center text-2xs">
                        <div className="bg-white p-2 rounded-lg border border-slate-200">
                          <span className="block font-bold text-slate-900">{ward.totalBeds}</span>
                          <span className="text-slate-500">Total</span>
                        </div>
                        <div className="bg-emerald-50 p-2 rounded-lg border border-emerald-200">
                          <span className="block font-bold text-emerald-700">
                            {ward.availableBeds}
                          </span>
                          <span className="text-emerald-700">Available</span>
                        </div>
                        <div className="bg-indigo-50 p-2 rounded-lg border border-indigo-200">
                          <span className="block font-bold text-indigo-700">
                            {ward.occupiedBeds}
                          </span>
                          <span className="text-indigo-700">Occupied</span>
                        </div>
                      </div>
                    </div>

                    <div className="mt-4 pt-3 border-t border-slate-200 flex items-center justify-between text-2xs text-slate-600">
                      <span>Occupancy:</span>
                      <div className="flex items-center gap-2">
                        <div className="w-24 bg-slate-200 h-2 rounded-full overflow-hidden">
                          <div
                            className="bg-blue-600 h-full rounded-full"
                            style={{ width: `${Math.min(100, ward.occupancyPercentage)}%` }}
                          />
                        </div>
                        <span className="font-bold text-slate-800">
                          {ward.occupancyPercentage}%
                        </span>
                      </div>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      )}

      {/* ── TAB 2: Bed Management Grid ── */}
      {activeTab === "beds" && (
        <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-xs space-y-4">
          <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
            <h2 className="text-base font-bold text-slate-900">Hospital Bed Inventory</h2>

            <div className="flex flex-wrap items-center gap-2">
              {/* Ward Filter */}
              <select
                value={selectedWardFilter}
                onChange={(e) => setSelectedWardFilter(e.target.value)}
                className="rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs text-slate-700"
              >
                <option value="ALL">All Wards</option>
                {wards.map((w) => (
                  <option key={w.id} value={w.id}>
                    {w.name} ({w.wardType})
                  </option>
                ))}
              </select>

              {/* Status Filter */}
              <select
                value={bedStatusFilter}
                onChange={(e) => setBedStatusFilter(e.target.value)}
                className="rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs text-slate-700"
              >
                <option value="ALL">All Statuses</option>
                <option value="AVAILABLE">Available</option>
                <option value="OCCUPIED">Occupied</option>
                <option value="RESERVED">Reserved</option>
                <option value="CLEANING">Cleaning</option>
                <option value="MAINTENANCE">Maintenance</option>
              </select>

              {/* Search */}
              <input
                type="text"
                placeholder="Search bed, ward or patient..."
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                className="rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs text-slate-700 w-44"
              />
            </div>
          </div>

          {filteredBeds.length === 0 ? (
            <div className="text-center py-12 text-slate-500 space-y-2">
              <BedDouble className="h-8 w-8 text-slate-300 mx-auto" />
              <p className="text-sm font-semibold text-slate-700">No beds found</p>
              <p className="text-xs text-slate-400">
                {beds.length === 0
                  ? "No beds have been added to this hospital yet. Click 'Add Bed' to configure beds."
                  : "No beds match the selected filters."}
              </p>
            </div>
          ) : (
            <div className="grid gap-3 sm:grid-cols-2 md:grid-cols-3 lg:grid-cols-4">
              {filteredBeds.map((bed) => {
                const isAvail = bed.status === "AVAILABLE";
                const isOcc = bed.status === "OCCUPIED";
                return (
                  <div
                    key={bed.id}
                    className={`rounded-xl border p-4 transition-all ${
                      isAvail
                        ? "border-emerald-200 bg-emerald-50/40"
                        : isOcc
                        ? "border-blue-200 bg-blue-50/40"
                        : "border-slate-200 bg-slate-50"
                    }`}
                  >
                    <div className="flex items-center justify-between">
                      <span className="text-sm font-black text-slate-900">{bed.bedNumber}</span>
                      <span
                        className={`text-2xs font-bold uppercase px-2 py-0.5 rounded-full ${
                          isAvail
                            ? "bg-emerald-100 text-emerald-800"
                            : isOcc
                            ? "bg-blue-100 text-blue-800"
                            : "bg-slate-200 text-slate-700"
                        }`}
                      >
                        {bed.status}
                      </span>
                    </div>

                    <div className="mt-2 text-2xs text-slate-600 space-y-0.5">
                      <p>Ward: {bed.wardName || "Ward"}</p>
                      <p>Type: {bed.bedType}</p>
                      {isOcc && (
                        <p className="font-semibold text-blue-900 pt-1">
                          Patient: {bed.currentPatientName || "Admitted Patient"}
                        </p>
                      )}
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </div>
      )}

      {/* ── TAB 3: Inpatient Admissions ── */}
      {activeTab === "admissions" && (
        <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-xs space-y-4">
          <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
            <h2 className="text-base font-bold text-slate-900">Inpatient Admissions Queue</h2>

            <div className="flex items-center gap-2">
              <select
                value={admissionStatusFilter}
                onChange={(e) => setAdmissionStatusFilter(e.target.value)}
                className="rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs text-slate-700"
              >
                <option value="ALL">All Statuses</option>
                <option value="ADMITTED">Admitted (Active)</option>
                <option value="TRANSFERRED">Transferred</option>
                <option value="DISCHARGED">Discharged</option>
              </select>

              <input
                type="text"
                placeholder="Search admission or patient..."
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                className="rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs text-slate-700 w-44"
              />
            </div>
          </div>

          {filteredAdmissions.length === 0 ? (
            <div className="text-center py-12 text-slate-500 space-y-2">
              <Users className="h-8 w-8 text-slate-300 mx-auto" />
              <p className="text-sm font-semibold text-slate-700">No inpatient admissions</p>
              <p className="text-xs text-slate-400">
                {admissions.length === 0
                  ? "No active inpatient admissions. Click 'Admit Patient' above to record an admission."
                  : "No admissions match the selected filter."}
              </p>
            </div>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs text-slate-600">
                <thead className="bg-slate-50 text-2xs uppercase tracking-wider text-slate-500 border-b border-slate-200">
                  <tr>
                    <th className="px-4 py-3">Admission #</th>
                    <th className="px-4 py-3">Patient</th>
                    <th className="px-4 py-3">Ward / Bed</th>
                    <th className="px-4 py-3">Admit Date</th>
                    <th className="px-4 py-3">Reason</th>
                    <th className="px-4 py-3">Status</th>
                    <th className="px-4 py-3 text-right">Actions</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {filteredAdmissions.map((adm) => {
                    const isAdmitted = adm.status === "ADMITTED" || adm.status === "TRANSFERRED";
                    const hasBed = Boolean(adm.currentBedId);

                    return (
                      <tr key={adm.id} className="hover:bg-slate-50/60">
                        <td className="px-4 py-3 font-mono font-bold text-slate-900">
                          {adm.admissionNumber}
                        </td>
                        <td className="px-4 py-3 font-semibold text-slate-800">
                          {adm.patientName || `Patient #${adm.patientId.slice(0, 8)}`}
                        </td>
                        <td className="px-4 py-3">
                          {hasBed ? (
                            <span className="font-semibold text-blue-700">
                              {adm.currentWardName} • Bed {adm.currentBedNumber}
                            </span>
                          ) : (
                            <span className="text-amber-700 bg-amber-50 px-2 py-0.5 rounded-full text-2xs font-semibold">
                              Unallocated
                            </span>
                          )}
                        </td>
                        <td className="px-4 py-3 text-slate-500">
                          {new Date(adm.admissionDate).toLocaleDateString()}
                        </td>
                        <td className="px-4 py-3 max-w-xs truncate" title={adm.admissionReason}>
                          {adm.admissionReason}
                        </td>
                        <td className="px-4 py-3">
                          <span
                            className={`px-2 py-0.5 rounded-full text-2xs font-bold ${
                              isAdmitted
                                ? "bg-emerald-100 text-emerald-800"
                                : "bg-slate-100 text-slate-600"
                            }`}
                          >
                            {adm.status}
                          </span>
                        </td>
                        <td className="px-4 py-3 text-right space-x-1.5 whitespace-nowrap">
                          {isAdmitted && !hasBed && (
                            <button
                              type="button"
                              onClick={() => {
                                setSelectedAdmission(adm);
                                setIsAllocateOpen(true);
                              }}
                              className="rounded-lg bg-blue-50 px-2.5 py-1 text-2xs font-bold text-blue-700 hover:bg-blue-100"
                            >
                              Allocate Bed
                            </button>
                          )}
                          {isAdmitted && hasBed && (
                            <button
                              type="button"
                              onClick={() => {
                                setSelectedAdmission(adm);
                                setIsTransferOpen(true);
                              }}
                              className="rounded-lg bg-indigo-50 px-2.5 py-1 text-2xs font-bold text-indigo-700 hover:bg-indigo-100"
                            >
                              Transfer
                            </button>
                          )}
                          {isAdmitted && (
                            <button
                              type="button"
                              onClick={() => {
                                setSelectedAdmission(adm);
                                setIsDischargeOpen(true);
                              }}
                              className="rounded-lg bg-rose-50 px-2.5 py-1 text-2xs font-bold text-rose-700 hover:bg-rose-100"
                            >
                              Discharge
                            </button>
                          )}
                          {!isAdmitted && adm.draftInvoiceId && (
                            <Link
                              href={`/hospital/billing?invoiceId=${adm.draftInvoiceId}`}
                              className="inline-block rounded-lg bg-purple-50 px-2.5 py-1 text-2xs font-bold text-purple-700 hover:bg-purple-100"
                            >
                              Draft Bill {adm.draftInvoiceNumber || ""}
                            </Link>
                          )}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}
        </div>
      )}

      {/* ── MODAL: Add Ward ── */}
      {isCreateWardOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 p-4 backdrop-blur-xs">
          <div className="w-full max-w-md rounded-2xl bg-white p-6 shadow-xl space-y-4">
            <h3 className="text-base font-bold text-slate-900">Create New Clinical Ward</h3>
            <form onSubmit={handleCreateWard} className="space-y-3">
              <div>
                <label className="block text-2xs font-bold text-slate-700 mb-1">Ward Name</label>
                <input
                  type="text"
                  required
                  placeholder="e.g. Ward 3B, Surgical ICU"
                  value={newWard.name}
                  onChange={(e) => setNewWard({ ...newWard, name: e.target.value })}
                  className="w-full rounded-xl border border-slate-300 p-2.5 text-xs text-slate-900 focus:border-blue-500 focus:outline-hidden"
                />
              </div>

              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block text-2xs font-bold text-slate-700 mb-1">Ward Type</label>
                  <select
                    value={newWard.wardType}
                    onChange={(e) => setNewWard({ ...newWard, wardType: e.target.value })}
                    className="w-full rounded-xl border border-slate-300 p-2.5 text-xs text-slate-900"
                  >
                    <option value="GENERAL">General</option>
                    <option value="ICU">ICU (Intensive Care)</option>
                    <option value="HDU">HDU (High Dependency)</option>
                    <option value="MATERNITY">Maternity</option>
                    <option value="PEDIATRIC">Pediatric</option>
                    <option value="SURGICAL">Surgical</option>
                    <option value="ISOLATION">Isolation</option>
                    <option value="EMERGENCY">Emergency</option>
                  </select>
                </div>
                <div>
                  <label className="block text-2xs font-bold text-slate-700 mb-1">Capacity</label>
                  <input
                    type="number"
                    min="1"
                    max="200"
                    value={newWard.capacity}
                    onChange={(e) => setNewWard({ ...newWard, capacity: Number(e.target.value) })}
                    className="w-full rounded-xl border border-slate-300 p-2.5 text-xs text-slate-900"
                  />
                </div>
              </div>

              <div>
                <label className="block text-2xs font-bold text-slate-700 mb-1">Floor Location</label>
                <input
                  type="text"
                  placeholder="e.g. 3rd Floor, West Wing"
                  value={newWard.floorLocation}
                  onChange={(e) => setNewWard({ ...newWard, floorLocation: e.target.value })}
                  className="w-full rounded-xl border border-slate-300 p-2.5 text-xs text-slate-900"
                />
              </div>

              <div className="flex items-center justify-end gap-2 pt-3">
                <button
                  type="button"
                  onClick={() => setIsCreateWardOpen(false)}
                  className="rounded-xl border border-slate-200 px-4 py-2 text-xs font-semibold text-slate-600 hover:bg-slate-50"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  className="rounded-xl bg-blue-600 px-4 py-2 text-xs font-bold text-white hover:bg-blue-700"
                >
                  Create Ward
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* ── MODAL: Add Bed ── */}
      {isCreateBedOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 p-4 backdrop-blur-xs">
          <div className="w-full max-w-md rounded-2xl bg-white p-6 shadow-xl space-y-4">
            <h3 className="text-base font-bold text-slate-900">Add Bed to Ward</h3>
            <form onSubmit={handleCreateBed} className="space-y-3">
              <div>
                <label className="block text-2xs font-bold text-slate-700 mb-1">Target Ward</label>
                <select
                  required
                  value={newBed.wardId}
                  onChange={(e) => setNewBed({ ...newBed, wardId: e.target.value })}
                  className="w-full rounded-xl border border-slate-300 p-2.5 text-xs text-slate-900"
                >
                  <option value="">Select Ward...</option>
                  {wards.map((w) => (
                    <option key={w.id} value={w.id}>
                      {w.name} ({w.wardType}) - Floor: {w.floorLocation || "N/A"}
                    </option>
                  ))}
                </select>
              </div>

              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block text-2xs font-bold text-slate-700 mb-1">Bed Number/Code</label>
                  <input
                    type="text"
                    required
                    placeholder="e.g. B-101, ICU-04"
                    value={newBed.bedNumber}
                    onChange={(e) => setNewBed({ ...newBed, bedNumber: e.target.value })}
                    className="w-full rounded-xl border border-slate-300 p-2.5 text-xs text-slate-900"
                  />
                </div>
                <div>
                  <label className="block text-2xs font-bold text-slate-700 mb-1">Bed Type</label>
                  <select
                    value={newBed.bedType}
                    onChange={(e) => setNewBed({ ...newBed, bedType: e.target.value })}
                    className="w-full rounded-xl border border-slate-300 p-2.5 text-xs text-slate-900"
                  >
                    <option value="STANDARD">Standard</option>
                    <option value="ICU">ICU</option>
                    <option value="BARIATRIC">Bariatric</option>
                    <option value="PEDIATRIC">Pediatric</option>
                    <option value="ISOLATION">Isolation</option>
                  </select>
                </div>
              </div>

              <div className="flex items-center justify-end gap-2 pt-3">
                <button
                  type="button"
                  onClick={() => setIsCreateBedOpen(false)}
                  className="rounded-xl border border-slate-200 px-4 py-2 text-xs font-semibold text-slate-600 hover:bg-slate-50"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  className="rounded-xl bg-blue-600 px-4 py-2 text-xs font-bold text-white hover:bg-blue-700"
                >
                  Save Bed
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* ── MODAL: Admit Patient ── */}
      {isAdmitOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 p-4 backdrop-blur-xs">
          <div className="w-full max-w-lg rounded-2xl bg-white p-6 shadow-xl space-y-4">
            <h3 className="text-base font-bold text-slate-900">Inpatient Admission</h3>
            <form onSubmit={handleCreateAdmission} className="space-y-3">
              <div>
                <label className="block text-2xs font-bold text-slate-700 mb-1">Select Patient</label>
                {patientsList.length > 0 ? (
                  <select
                    required
                    value={newAdmission.patientId}
                    onChange={(e) => setNewAdmission({ ...newAdmission, patientId: e.target.value })}
                    className="w-full rounded-xl border border-slate-300 p-2.5 text-xs text-slate-900"
                  >
                    <option value="">Select Patient...</option>
                    {patientsList.map((p) => (
                      <option key={p.id} value={p.id}>
                        {p.fullName || p.id} - Blood: {p.bloodGroup || "Unknown"}
                      </option>
                    ))}
                  </select>
                ) : (
                  <input
                    type="text"
                    required
                    placeholder="Enter Patient UUID"
                    value={newAdmission.patientId}
                    onChange={(e) => setNewAdmission({ ...newAdmission, patientId: e.target.value })}
                    className="w-full rounded-xl border border-slate-300 p-2.5 text-xs text-slate-900 font-mono"
                  />
                )}
              </div>

              <div>
                <label className="block text-2xs font-bold text-slate-700 mb-1">Admission Reason</label>
                <textarea
                  required
                  rows={2}
                  placeholder="Primary reason for inpatient hospitalization..."
                  value={newAdmission.admissionReason}
                  onChange={(e) => setNewAdmission({ ...newAdmission, admissionReason: e.target.value })}
                  className="w-full rounded-xl border border-slate-300 p-2.5 text-xs text-slate-900"
                />
              </div>

              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block text-2xs font-bold text-slate-700 mb-1">Pathway</label>
                  <select
                    value={newAdmission.admissionType}
                    onChange={(e) => setNewAdmission({ ...newAdmission, admissionType: e.target.value })}
                    className="w-full rounded-xl border border-slate-300 p-2.5 text-xs text-slate-900"
                  >
                    <option value="EMERGENCY">Emergency</option>
                    <option value="ELECTIVE">Elective</option>
                    <option value="TRANSFER">Transfer</option>
                    <option value="OBSERVATION">Observation</option>
                  </select>
                </div>
                <div>
                  <label className="block text-2xs font-bold text-slate-700 mb-1">Priority</label>
                  <select
                    value={newAdmission.priority}
                    onChange={(e) => setNewAdmission({ ...newAdmission, priority: e.target.value })}
                    className="w-full rounded-xl border border-slate-300 p-2.5 text-xs text-slate-900"
                  >
                    <option value="ROUTINE">Routine</option>
                    <option value="URGENT">Urgent</option>
                    <option value="STAT">STAT / Critical</option>
                  </select>
                </div>
              </div>

              <div>
                <label className="block text-2xs font-bold text-slate-700 mb-1">
                  Allocate Bed Immediately (Optional)
                </label>
                <select
                  value={newAdmission.bedId}
                  onChange={(e) => setNewAdmission({ ...newAdmission, bedId: e.target.value })}
                  className="w-full rounded-xl border border-slate-300 p-2.5 text-xs text-slate-900"
                >
                  <option value="">Allocate later from admission queue...</option>
                  {availableBeds.map((b) => (
                    <option key={b.id} value={b.id}>
                      {b.wardName} • Bed {b.bedNumber} ({b.bedType})
                    </option>
                  ))}
                </select>
              </div>

              <div className="flex items-center justify-end gap-2 pt-3">
                <button
                  type="button"
                  onClick={() => setIsAdmitOpen(false)}
                  className="rounded-xl border border-slate-200 px-4 py-2 text-xs font-semibold text-slate-600 hover:bg-slate-50"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  className="rounded-xl bg-blue-600 px-4 py-2 text-xs font-bold text-white hover:bg-blue-700"
                >
                  Admit Patient
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* ── MODAL: Allocate Bed ── */}
      {isAllocateOpen && selectedAdmission && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 p-4 backdrop-blur-xs">
          <div className="w-full max-w-md rounded-2xl bg-white p-6 shadow-xl space-y-4">
            <h3 className="text-base font-bold text-slate-900">
              Allocate Bed for {selectedAdmission.patientName || selectedAdmission.admissionNumber}
            </h3>
            <form onSubmit={handleAllocateBed} className="space-y-3">
              <div>
                <label className="block text-2xs font-bold text-slate-700 mb-1">Available Beds</label>
                <select
                  required
                  value={allocateBedId}
                  onChange={(e) => setAllocateBedId(e.target.value)}
                  className="w-full rounded-xl border border-slate-300 p-2.5 text-xs text-slate-900"
                >
                  <option value="">Select available bed...</option>
                  {availableBeds.map((b) => (
                    <option key={b.id} value={b.id}>
                      {b.wardName} • Bed {b.bedNumber} ({b.bedType})
                    </option>
                  ))}
                </select>
              </div>

              <div className="flex items-center justify-end gap-2 pt-3">
                <button
                  type="button"
                  onClick={() => setIsAllocateOpen(false)}
                  className="rounded-xl border border-slate-200 px-4 py-2 text-xs font-semibold text-slate-600 hover:bg-slate-50"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  className="rounded-xl bg-blue-600 px-4 py-2 text-xs font-bold text-white hover:bg-blue-700"
                >
                  Confirm Bed Allocation
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* ── MODAL: Transfer Patient ── */}
      {isTransferOpen && selectedAdmission && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 p-4 backdrop-blur-xs">
          <div className="w-full max-w-md rounded-2xl bg-white p-6 shadow-xl space-y-4">
            <h3 className="text-base font-bold text-slate-900">
              Transfer Patient: {selectedAdmission.patientName || selectedAdmission.admissionNumber}
            </h3>
            <p className="text-2xs text-slate-500">
              Current Location: {selectedAdmission.currentWardName} • Bed {selectedAdmission.currentBedNumber}
            </p>
            <form onSubmit={handleTransfer} className="space-y-3">
              <div>
                <label className="block text-2xs font-bold text-slate-700 mb-1">Destination Bed</label>
                <select
                  required
                  value={transferState.destinationBedId}
                  onChange={(e) =>
                    setTransferState({ ...transferState, destinationBedId: e.target.value })
                  }
                  className="w-full rounded-xl border border-slate-300 p-2.5 text-xs text-slate-900"
                >
                  <option value="">Select available destination bed...</option>
                  {availableBeds.map((b) => (
                    <option key={b.id} value={b.id}>
                      {b.wardName} • Bed {b.bedNumber} ({b.bedType})
                    </option>
                  ))}
                </select>
              </div>

              <div>
                <label className="block text-2xs font-bold text-slate-700 mb-1">Transfer Reason</label>
                <textarea
                  required
                  rows={2}
                  placeholder="e.g. ICU step-down, post-operative ward transfer..."
                  value={transferState.transferReason}
                  onChange={(e) =>
                    setTransferState({ ...transferState, transferReason: e.target.value })
                  }
                  className="w-full rounded-xl border border-slate-300 p-2.5 text-xs text-slate-900"
                />
              </div>

              <div className="flex items-center justify-end gap-2 pt-3">
                <button
                  type="button"
                  onClick={() => setIsTransferOpen(false)}
                  className="rounded-xl border border-slate-200 px-4 py-2 text-xs font-semibold text-slate-600 hover:bg-slate-50"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  className="rounded-xl bg-indigo-600 px-4 py-2 text-xs font-bold text-white hover:bg-indigo-700"
                >
                  Execute Transfer
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* ── MODAL: Discharge Patient ── */}
      {isDischargeOpen && selectedAdmission && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 p-4 backdrop-blur-xs">
          <div className="w-full max-w-md rounded-2xl bg-white p-6 shadow-xl space-y-4">
            <h3 className="text-base font-bold text-slate-900">
              Discharge Patient: {selectedAdmission.patientName || selectedAdmission.admissionNumber}
            </h3>
            <p className="text-2xs text-slate-500">
              Discharging will mark admission as DISCHARGED and automatically release Bed {selectedAdmission.currentBedNumber || "N/A"} to AVAILABLE.
            </p>
            <form onSubmit={handleDischarge} className="space-y-3">
              <div>
                <label className="block text-2xs font-bold text-slate-700 mb-1">Discharge Reason</label>
                <input
                  type="text"
                  required
                  value={dischargeState.dischargeReason}
                  onChange={(e) =>
                    setDischargeState({ ...dischargeState, dischargeReason: e.target.value })
                  }
                  className="w-full rounded-xl border border-slate-300 p-2.5 text-xs text-slate-900"
                />
              </div>

              <div>
                <label className="block text-2xs font-bold text-slate-700 mb-1">Clinical Discharge Notes</label>
                <textarea
                  rows={2}
                  placeholder="Post-discharge instructions, follow-up schedule..."
                  value={dischargeState.dischargeNotes}
                  onChange={(e) =>
                    setDischargeState({ ...dischargeState, dischargeNotes: e.target.value })
                  }
                  className="w-full rounded-xl border border-slate-300 p-2.5 text-xs text-slate-900"
                />
              </div>

              <div className="flex items-center justify-end gap-2 pt-3">
                <button
                  type="button"
                  onClick={() => setIsDischargeOpen(false)}
                  className="rounded-xl border border-slate-200 px-4 py-2 text-xs font-semibold text-slate-600 hover:bg-slate-50"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  className="rounded-xl bg-rose-600 px-4 py-2 text-xs font-bold text-white hover:bg-rose-700"
                >
                  Confirm Discharge
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
