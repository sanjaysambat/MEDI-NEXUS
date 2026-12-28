"use client";

import { useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AlertTriangle,
  Boxes,
  CheckCircle2,
  Clock,
  PackageCheck,
  Pill,
  Plus,
  QrCode,
  RefreshCw,
  ShieldAlert,
  XCircle,
} from "lucide-react";
import { Button } from "@/components/ui/button";
import {
  BoundaryNotice,
  EnterpriseDataTable,
  KpiCard,
  PageHeader,
  SectionCard,
  StatusPill,
  WorkspaceErrorBoundary,
  type TableColumn,
} from "@/components/ui/enterprise";
import {
  PurpleAreaSplineChart,
  VioletDonutGauge,
} from "@/components/charts/dashboard-visuals";
import { isRolesAuthorizedForRoute } from "@/constants/roles";
import { isDevDemoAllowed, isStagingQaAllowed } from "@/lib/session-cookie";
import { useAuthStore } from "@/store/auth-store";
import { analyticsService } from "@/services/analytics.service";
import {
  pharmacyService,
  type Medicine,
  type PharmacyInventory,
  type Prescription,
} from "@/services/pharmacy.service";

function PharmacyDashboardContent() {
  const router = useRouter();
  const session = useAuthStore((state) => state.session);
  const queryClient = useQueryClient();

  const [statusFilter, setStatusFilter] = useState<string>("all");
  const [selectedPrescription, setSelectedPrescription] = useState<Prescription | null>(null);
  const [selectedPharmacyId, setSelectedPharmacyId] = useState<string>("");
  const [dispenseError, setDispenseError] = useState<string | null>(null);
  const [actionSuccess, setActionSuccess] = useState<string | null>(null);
  const [tokenInput, setTokenInput] = useState<string>("");
  const [isVerifyingToken, setIsVerifyingToken] = useState<boolean>(false);
  const [tokenError, setTokenError] = useState<string | null>(null);

  // Add Medicine Formulary Form State
  const [showAddMedicine, setShowAddMedicine] = useState(false);
  const [medName, setMedName] = useState("");
  const [medGeneric, setMedGeneric] = useState("");
  const [medStrength, setMedStrength] = useState("");
  const [medForm, setMedForm] = useState("");

  const isAuthorized = Boolean(
    session?.user &&
      isRolesAuthorizedForRoute(session.user.roles, session.user.role, "/pharmacy", {
        allowFrontendOnlyRoles: Boolean(session.user.isDemo && isDevDemoAllowed()),
        allowQaUnified: Boolean(session.user.qaUnified && isStagingQaAllowed()),
      }),
  );

  useEffect(() => {
    if (!session) {
      router.replace("/login");
    }
  }, [session, router]);

  const handleVerifyToken = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!tokenInput.trim()) return;
    setIsVerifyingToken(true);
    setTokenError(null);
    setDispenseError(null);
    setActionSuccess(null);
    try {
      const rx = await pharmacyService.verifyToken(tokenInput.trim());
      setSelectedPrescription(rx);
      setActionSuccess(
        `Prescription #${rx.id.slice(0, 8).toUpperCase()} verified successfully via secure digital token.`,
      );
      setTokenInput("");
    } catch (err: any) {
      setTokenError(err.message || "Invalid or unverified prescription token.");
    } finally {
      setIsVerifyingToken(false);
    }
  };

  const prescriptionsQuery = useQuery({
    queryKey: ["pharmacy-prescriptions", statusFilter],
    queryFn: () =>
      pharmacyService.listPrescriptions(
        statusFilter === "all" ? undefined : { status: statusFilter },
      ),
    enabled: Boolean(isAuthorized),
    staleTime: 10_000,
  });

  const analyticsQuery = useQuery({
    queryKey: ["pharmacy-prescription-analytics"],
    queryFn: () => analyticsService.prescriptionAnalytics().catch(() => null),
    enabled: Boolean(isAuthorized),
    staleTime: 30_000,
  });

  const pharmaciesQuery = useQuery({
    queryKey: ["registered-pharmacies"],
    queryFn: () => pharmacyService.list(),
    enabled: Boolean(isAuthorized),
    staleTime: 60_000,
  });

  const medicinesQuery = useQuery({
    queryKey: ["pharmacy-medicines-catalogue"],
    queryFn: () => pharmacyService.listMedicines({ limit: 50 }).catch(() => []),
    enabled: Boolean(isAuthorized),
    staleTime: 60_000,
  });

  useEffect(() => {
    if (pharmaciesQuery.data && pharmaciesQuery.data.length > 0 && !selectedPharmacyId) {
      setSelectedPharmacyId(pharmaciesQuery.data[0].id);
    }
  }, [pharmaciesQuery.data, selectedPharmacyId]);

  const inventoryQuery = useQuery({
    queryKey: ["pharmacy-inventory", selectedPharmacyId],
    queryFn: () => pharmacyService.getInventory(selectedPharmacyId),
    enabled: Boolean(isAuthorized && selectedPharmacyId),
    staleTime: 15_000,
  });

  const dispenseMutation = useMutation({
    mutationFn: ({
      prescriptionId,
      pharmacyId,
    }: {
      prescriptionId: string;
      pharmacyId?: string;
    }) => pharmacyService.dispensePrescription(prescriptionId, pharmacyId),
    onSuccess: (updated) => {
      void queryClient.invalidateQueries({ queryKey: ["pharmacy-prescriptions"] });
      void queryClient.invalidateQueries({ queryKey: ["pharmacy-prescription-analytics"] });
      void queryClient.invalidateQueries({ queryKey: ["pharmacy-inventory", selectedPharmacyId] });
      setSelectedPrescription(updated);
      setActionSuccess("Prescription dispensed successfully and stock decremented.");
      setDispenseError(null);
    },
    onError: (err: Error) => {
      setDispenseError(err.message || "Failed to dispense prescription.");
    },
  });

  const statusMutation = useMutation({
    mutationFn: ({
      prescriptionId,
      status,
    }: {
      prescriptionId: string;
      status: string;
    }) => pharmacyService.updatePrescriptionStatus(prescriptionId, status),
    onSuccess: (updated) => {
      void queryClient.invalidateQueries({ queryKey: ["pharmacy-prescriptions"] });
      void queryClient.invalidateQueries({ queryKey: ["pharmacy-prescription-analytics"] });
      setSelectedPrescription(updated);
      setActionSuccess(`Prescription status updated to '${updated.status}'.`);
      setDispenseError(null);
    },
    onError: (err: Error) => {
      setDispenseError(err.message || "Failed to update status.");
    },
  });

  const createMedMutation = useMutation({
    mutationFn: () =>
      pharmacyService.createMedicine({
        name: medName,
        genericName: medGeneric || undefined,
        strength: medStrength || undefined,
        dosageForm: medForm || undefined,
      }),
    onSuccess: (created) => {
      void queryClient.invalidateQueries({ queryKey: ["pharmacy-medicines-catalogue"] });
      setActionSuccess(`Medication '${created.name}' added to shared formulary.`);
      setDispenseError(null);
      setMedName("");
      setMedGeneric("");
      setMedStrength("");
      setMedForm("");
      setShowAddMedicine(false);
    },
    onError: (err: Error) => {
      setDispenseError(err.message || "Failed to add medication to formulary.");
    },
  });

  const inventory = useMemo(() => inventoryQuery.data ?? [], [inventoryQuery.data]);
  const inventoryMap = useMemo(() => {
    const map = new Map<string, PharmacyInventory>();
    for (const inv of inventory) {
      map.set(inv.medicineId, inv);
    }
    return map;
  }, [inventory]);

  const lowStockCount = useMemo(
    () => inventory.filter((inv) => (inv.stockQuantity ?? 0) <= 5).length,
    [inventory],
  );

  const expiringSoonCount = useMemo(() => {
    const now = Date.now();
    const thirtyDaysMs = 30 * 24 * 60 * 60 * 1000;
    return inventory.filter((inv) => {
      const expRaw = inv.expiryDate || inv.expiry_date;
      if (!expRaw) return false;
      const expTime = new Date(expRaw).getTime();
      return !Number.isNaN(expTime) && expTime >= now && expTime - now <= thirtyDaysMs;
    }).length;
  }, [inventory]);

  if (!session) return null;

  if (!isAuthorized) {
    return (
      <main className="mx-auto max-w-xl py-16">
        <div className="rounded-2xl border border-slate-200 bg-white flex flex-col items-center gap-4 p-8 text-center shadow-xs">
          <span className="grid h-16 w-16 place-items-center rounded-full bg-red-50 text-red-600">
            <ShieldAlert className="h-8 w-8" />
          </span>
          <h1 className="text-2xl font-bold text-slate-900">Access Restricted</h1>
          <p className="text-sm text-slate-600">
            The Pharmacy Staff Portal is restricted to authorized pharmacists and dispensary administrators.
          </p>
          <Button onClick={() => router.push("/unauthorized?from=/pharmacy")} variant="primary">
            Return
          </Button>
        </div>
      </main>
    );
  }

  const prescriptions = prescriptionsQuery.data ?? [];
  const pharmacies = pharmaciesQuery.data ?? [];
  const medicines = medicinesQuery.data ?? [];
  const analytics = analyticsQuery.data;

  const totalCount = analytics?.total_prescriptions ?? prescriptions.length;
  const activeCount =
    analytics?.active ?? prescriptions.filter((p) => p.status === "active").length;
  const dispensedCount =
    analytics?.dispensed ?? prescriptions.filter((p) => p.status === "dispensed").length;
  const cancelledCount =
    analytics?.cancelled ?? prescriptions.filter((p) => p.status === "cancelled").length;

  const handleDispense = () => {
    if (!selectedPrescription) return;
    setDispenseError(null);
    setActionSuccess(null);

    if (selectedPrescription.expiresAt) {
      const expDate = new Date(selectedPrescription.expiresAt);
      if (expDate.getTime() < Date.now()) {
        setDispenseError("This prescription has expired and cannot be dispensed.");
        return;
      }
    }

    dispenseMutation.mutate({
      prescriptionId: selectedPrescription.id,
      pharmacyId: selectedPharmacyId || undefined,
    });
  };

  const handleCancel = () => {
    if (!selectedPrescription) return;
    setDispenseError(null);
    setActionSuccess(null);
    statusMutation.mutate({
      prescriptionId: selectedPrescription.id,
      status: "cancelled",
    });
  };

  const rxColumns: TableColumn<Prescription>[] = [
    {
      key: "prescriber",
      header: "Prescriber / Ref",
      sortValue: (rx) => rx.doctorName || rx.id,
      render: (rx) => (
        <div>
          <p className="font-semibold text-slate-900">
            {rx.doctorName || rx.doctor_name || "Prescribing Clinician"}
          </p>
          <p className="text-xs font-mono text-slate-500">
            Rx #{rx.id.slice(0, 8)} · Pt {(rx.patientId || rx.patient_id || "").slice(0, 8)}
          </p>
        </div>
      ),
    },
    {
      key: "items",
      header: "Medications",
      sortValue: (rx) => rx.items.length,
      render: (rx) => (
        <div>
          <span className="font-semibold text-slate-900">
            {rx.items.length} item{rx.items.length === 1 ? "" : "s"}
          </span>
          {rx.items[0]?.medicineName && (
            <p className="text-xs text-slate-500 truncate max-w-[190px]">
              {rx.items.map((i) => i.medicineName).filter(Boolean).join(", ")}
            </p>
          )}
        </div>
      ),
    },
    {
      key: "status",
      header: "Status",
      sortValue: (rx) => rx.status,
      render: (rx) => {
        const isExpired = Boolean(
          rx.expiresAt && new Date(rx.expiresAt).getTime() < Date.now(),
        );
        const tone = isExpired
          ? "danger"
          : rx.status === "dispensed"
            ? "ok"
            : rx.status === "active"
              ? "info"
              : "danger";
        return (
          <StatusPill
            tone={tone}
            status={isExpired ? "EXPIRED" : rx.status}
          />
        );
      },
    },
    {
      key: "date",
      header: "Issued",
      sortValue: (rx) => rx.createdAt || "",
      render: (rx) => (
        <span className="text-xs text-slate-600 tabular-nums">
          {rx.createdAt ? new Date(rx.createdAt).toLocaleDateString() : "Recent"}
        </span>
      ),
    },
    {
      key: "action",
      header: "Inspect",
      align: "right",
      render: (rx) => (
        <Button
          size="sm"
          variant={selectedPrescription?.id === rx.id ? "primary" : "secondary"}
          onClick={() => {
            setSelectedPrescription(rx);
            setDispenseError(null);
            setActionSuccess(null);
          }}
        >
          {selectedPrescription?.id === rx.id ? "Selected" : "Inspect"}
        </Button>
      ),
    },
  ];

  const medicineColumns: TableColumn<Medicine>[] = [
    {
      key: "name",
      header: "Medication",
      sortValue: (m) => m.name,
      render: (m) => (
        <div>
          <p className="font-semibold text-slate-900">{m.name}</p>
          {(m.genericName || m.generic_name) && (
            <p className="text-xs text-slate-500">
              Generic: {m.genericName || m.generic_name}
            </p>
          )}
        </div>
      ),
    },
    {
      key: "strength",
      header: "Form & Strength",
      render: (m) => (
        <span className="text-xs text-slate-700">
          {[m.dosageForm || m.dosage_form, m.strength].filter(Boolean).join(" · ") || "Configured"}
        </span>
      ),
    },
    {
      key: "rxReq",
      header: "Control",
      align: "right",
      render: (m) => (
        <StatusPill
          tone={m.prescriptionRequired ?? m.prescription_required ? "warn" : "neutral"}
          status={m.prescriptionRequired ?? m.prescription_required ? "Rx Only" : "OTC"}
        />
      ),
    },
  ];

  return (
    <div className="mx-auto max-w-7xl space-y-6 pb-16">
      <PageHeader
        eyebrow="Dispensary & Pharmacy Services · Staff Portal"
        title="Prescription Dispensing & Inventory Hub"
        subtitle={`Pharmacist: ${session.user.fullName} (${session.user.role}). Verify prescription tokens, inspect real-time stock quantities, maintain formulary entries, and execute authoritative dispensing.`}
        breadcrumbs={[
          { label: "Workspace", href: "/pharmacy" },
          { label: "Pharmacy Dashboard" },
        ]}
        actions={
          <div className="flex flex-wrap items-center gap-2">
            <Link
              href="/pharmacy/dispensing"
              className="inline-flex items-center gap-1.5 rounded-xl bg-gradient-to-r from-[#5B0BA3] via-[#7000D8] to-[#9400FF] px-3.5 py-2 text-xs font-semibold text-white shadow-[0_6px_16px_rgba(112,0,216,0.28)] hover:brightness-105"
            >
              <PackageCheck className="h-3.5 w-3.5" />
              Dispense Station
            </Link>
            <Link
              href="/pharmacy/inventory"
              className="inline-flex items-center gap-1.5 rounded-xl border border-purple-200 bg-white/90 px-3.5 py-2 text-xs font-semibold text-[#2E1065] hover:bg-purple-50"
            >
              <Boxes className="h-3.5 w-3.5 text-[#7000D8]" />
              Inventory Ledger
            </Link>
            <Button
              variant="secondary"
              size="sm"
              onClick={() => {
                void prescriptionsQuery.refetch();
                void inventoryQuery.refetch();
                void analyticsQuery.refetch();
              }}
              isLoading={prescriptionsQuery.isFetching}
            >
              <RefreshCw className="mr-1.5 h-3.5 w-3.5" /> Refresh Hub
            </Button>
          </div>
        }
      />

      {/* Metrics Row */}
      <section aria-label="Pharmacy metrics" className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <KpiCard
          label="Total Prescriptions"
          value={totalCount}
          detail="Logged in EHR registry"
          icon={Pill}
          tone="info"
          loading={prescriptionsQuery.isLoading}
          href="/pharmacy/prescriptions"
        />
        <KpiCard
          label="Active / Pending"
          value={activeCount}
          detail="Ready for fulfillment"
          icon={Clock}
          tone={activeCount > 0 ? "warn" : "neutral"}
          loading={prescriptionsQuery.isLoading}
          href="/pharmacy/dispensing"
        />
        <KpiCard
          label="Dispensed & Deducted"
          value={dispensedCount}
          detail={`${cancelledCount} cancelled total`}
          icon={PackageCheck}
          tone="ok"
          loading={prescriptionsQuery.isLoading}
        />
        <KpiCard
          label="Low Stock / Expiring Soon"
          value={lowStockCount}
          detail={`${expiringSoonCount} expiring within 30d`}
          icon={AlertTriangle}
          tone={lowStockCount > 0 || expiringSoonCount > 0 ? "danger" : "neutral"}
          loading={inventoryQuery.isLoading}
          href="/pharmacy/inventory"
        />
      </section>

      {/* Main Split Workspace */}
      <div className="grid gap-6 xl:grid-cols-12">
        <div className="xl:col-span-7 space-y-6">
          {/* Token Verification Box */}
          <SectionCard
            title="Cryptographic Token / QR Verification"
            subtitle="Verify clinician prescription tokens via POST /api/v1/pharmacy/prescriptions/verify-token."
            actions={<QrCode className="h-4 w-4 text-indigo-700" />}
          >
            <form onSubmit={handleVerifyToken} className="flex flex-col sm:flex-row gap-2">
              <input
                type="text"
                aria-label="Digital prescription verification token"
                placeholder="Paste digital verification token string..."
                value={tokenInput}
                onChange={(e) => setTokenInput(e.target.value)}
                className="flex-1 rounded-xl border border-slate-300 bg-white px-3.5 py-2 text-xs text-slate-800 placeholder:text-slate-400 focus:outline-none focus:border-teal-600"
              />
              <Button
                type="submit"
                size="sm"
                variant="primary"
                isLoading={isVerifyingToken}
                disabled={!tokenInput.trim() || isVerifyingToken}
              >
                Verify Token
              </Button>
            </form>
            {tokenError && (
              <p className="mt-2 text-xs text-rose-600 font-medium">{tokenError}</p>
            )}
          </SectionCard>

          <EnterpriseDataTable
            title="Incoming Prescriptions Queue"
            subtitle="Click Inspect on any prescription to verify stock availability and execute authoritative dispensing."
            rows={prescriptions}
            columns={rxColumns}
            rowKey={(rx) => rx.id}
            loading={prescriptionsQuery.isLoading}
            error={prescriptionsQuery.isError}
            onRetry={() => prescriptionsQuery.refetch()}
            emptyTitle="No prescriptions found"
            emptyBody={
              statusFilter === "all"
                ? "There are currently no prescriptions in the database."
                : `No prescriptions currently match status '${statusFilter}'.`
            }
            searchFilter={(rx, q) =>
              rx.id.toLowerCase().includes(q) ||
              (rx.doctorName || "").toLowerCase().includes(q) ||
              (rx.patientId || rx.patient_id || "").toLowerCase().includes(q) ||
              rx.items.some((it) => (it.medicineName || "").toLowerCase().includes(q))
            }
            searchPlaceholder="Search Rx ID, clinician, patient, medicine..."
            headerActions={
              <div className="flex items-center rounded-xl bg-purple-100/75 p-1 text-xs font-semibold">
                {["all", "active", "dispensed", "cancelled"].map((tab) => (
                  <button
                    key={tab}
                    type="button"
                    onClick={() => setStatusFilter(tab)}
                    className={`rounded-lg px-2.5 py-1 transition-all ${
                      statusFilter === tab
                        ? "bg-gradient-to-r from-[#5B0BA3] to-[#9400FF] text-white shadow-xs"
                        : "text-[#4C3F72] hover:text-[#17132B]"
                    }`}
                  >
                    {tab === "all" ? "All" : tab.toUpperCase()}
                  </button>
                ))}
              </div>
            }
            pageSize={6}
          />
        </div>

        {/* Right Column: Dispense Station */}
        <div className="xl:col-span-5">
          <SectionCard
            title={
              selectedPrescription
                ? `Rx #${selectedPrescription.id.slice(0, 8).toUpperCase()}`
                : "Dispensing Workbench"
            }
            subtitle={
              selectedPrescription
                ? `Prescribed by ${selectedPrescription.doctorName || "Clinician"}`
                : "Select a prescription from the queue or verify a token to dispense."
            }
            actions={
              selectedPrescription ? (
                <button
                  type="button"
                  onClick={() => setSelectedPrescription(null)}
                  className="rounded-lg p-1 text-slate-400 hover:bg-slate-100 hover:text-slate-600"
                  aria-label="Close prescription workbench"
                >
                  <XCircle className="h-5 w-5" />
                </button>
              ) : undefined
            }
          >
            {/* Facility Selector */}
            <div className="mb-4">
              <label
                htmlFor="pharmacy-dispensary-select"
                className="text-[11px] font-bold uppercase tracking-wider text-slate-500"
              >
                Dispensary Facility (Real Stock Check)
              </label>
              <select
                id="pharmacy-dispensary-select"
                aria-label="Dispensary Facility"
                value={selectedPharmacyId}
                onChange={(e) => setSelectedPharmacyId(e.target.value)}
                className="mt-1.5 w-full rounded-xl border border-slate-300 bg-white px-3 py-2 text-xs text-slate-900 focus:border-teal-600 focus:outline-none"
              >
                {pharmacies.length === 0 && <option value="">No registered facilities found</option>}
                {pharmacies.map((pharm) => (
                  <option key={pharm.id} value={pharm.id}>
                    {pharm.name} ({pharm.city || "Primary"})
                  </option>
                ))}
              </select>
            </div>

            {dispenseError && (
              <div className="mb-4 rounded-xl border border-red-200 bg-red-50 p-3 text-xs text-red-700">
                <strong>Dispense Error:</strong> {dispenseError}
              </div>
            )}
            {actionSuccess && (
              <div className="mb-4 rounded-xl border border-emerald-200 bg-emerald-50 p-3 text-xs text-emerald-700">
                <strong>Success:</strong> {actionSuccess}
              </div>
            )}

            {!selectedPrescription ? (
              <div className="py-10 text-center">
                <span className="mx-auto grid h-12 w-12 place-items-center rounded-full bg-slate-100 text-slate-400">
                  <Pill className="h-6 w-6" />
                </span>
                <p className="mt-3 text-sm font-semibold text-slate-900">No Prescription Selected</p>
                <p className="mt-1 text-xs text-slate-500">
                  Choose an item from the queue to inspect stock and validate dispensing.
                </p>
              </div>
            ) : (
              <div className="space-y-4">
                <div className="flex items-center justify-between rounded-xl border border-slate-200 bg-slate-50/70 p-3 text-xs">
                  <StatusPill
                    tone={selectedPrescription.status === "dispensed" ? "ok" : "info"}
                    status={selectedPrescription.status}
                  />
                  <span className="font-mono text-slate-500">
                    Pt: {selectedPrescription.patientId || selectedPrescription.patient_id}
                  </span>
                </div>

                <div>
                  <h4 className="text-xs font-bold uppercase tracking-wider text-slate-500 mb-2">
                    Prescribed Medications ({selectedPrescription.items.length})
                  </h4>
                  <div className="space-y-2.5 max-h-[300px] overflow-y-auto pr-1">
                    {selectedPrescription.items.map((item) => {
                      const stockItem = item.medicineId
                        ? inventoryMap.get(item.medicineId)
                        : undefined;
                      const hasStock = stockItem ? stockItem.stockQuantity > 0 : false;
                      const stockCount = stockItem ? stockItem.stockQuantity : 0;

                      return (
                        <div
                          key={item.id}
                          className="rounded-xl border border-slate-200 bg-slate-50/50 p-3 text-xs space-y-1.5"
                        >
                          <div className="flex items-center justify-between gap-2">
                            <span className="font-bold text-slate-900">
                              {item.medicineName || "Prescribed Medicine"}
                            </span>
                            <StatusPill
                              tone={hasStock ? "ok" : "danger"}
                              status={hasStock ? `In Stock (${stockCount})` : "Out of Stock"}
                            />
                          </div>
                          <div className="grid grid-cols-2 gap-1.5 text-slate-600">
                            <div>
                              <span className="text-slate-400">Dosage:</span>{" "}
                              {item.dosage || "As advised"}
                            </div>
                            <div>
                              <span className="text-slate-400">Frequency:</span>{" "}
                              {item.frequency || "Daily"}
                            </div>
                            <div>
                              <span className="text-slate-400">Duration:</span>{" "}
                              {item.duration || "Standard"}
                            </div>
                            <div>
                              <span className="text-slate-400">Route:</span>{" "}
                              {item.route || "Oral"}
                            </div>
                          </div>
                          {item.instructions && (
                            <p className="text-slate-500 italic pt-1 border-t border-slate-200/60">
                              {item.instructions}
                            </p>
                          )}
                        </div>
                      );
                    })}
                  </div>
                </div>

                <div className="rounded-xl bg-slate-50 p-3.5 border border-slate-200">
                  <p className="text-[11px] font-bold uppercase tracking-wider text-slate-500 mb-2.5">
                    Dispensing Actions
                  </p>
                  <div className="flex flex-wrap gap-2">
                    {selectedPrescription.status === "active" ? (
                      <>
                        <Button
                          size="sm"
                          variant="primary"
                          onClick={handleDispense}
                          isLoading={dispenseMutation.isPending}
                        >
                          <CheckCircle2 className="mr-1.5 h-4 w-4" /> Validate & Dispense
                        </Button>
                        <Button
                          size="sm"
                          variant="ghost"
                          className="text-red-600 hover:bg-red-50"
                          onClick={handleCancel}
                          isLoading={statusMutation.isPending}
                        >
                          Cancel Prescription
                        </Button>
                      </>
                    ) : (
                      <div className="flex items-center gap-2 text-xs font-semibold text-slate-600">
                        <CheckCircle2 className="h-4 w-4 text-emerald-600 shrink-0" />
                        Prescription status is &apos;{selectedPrescription.status}&apos;. Duplicate dispensing prevented.
                      </div>
                    )}
                  </div>
                </div>
              </div>
            )}
          </SectionCard>
        </div>
      </div>

      {/* Formulary Catalogue & Honest Backend Boundaries */}
      <div className="grid gap-6 lg:grid-cols-12">
        <div className="lg:col-span-7 space-y-4">
          {showAddMedicine && (
            <SectionCard
              title="Add Medication to Formulary"
              subtitle="Persist a new drug definition via POST /api/v1/pharmacy/medicines."
            >
              <form
                onSubmit={(e) => {
                  e.preventDefault();
                  if (medName.trim()) createMedMutation.mutate();
                }}
                className="space-y-3"
              >
                <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
                  <div>
                    <label className="text-[11px] font-semibold text-slate-700">Medicine Name *</label>
                    <input
                      type="text"
                      required
                      minLength={2}
                      value={medName}
                      onChange={(e) => setMedName(e.target.value)}
                      placeholder="Amoxicillin"
                      className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs"
                    />
                  </div>
                  <div>
                    <label className="text-[11px] font-semibold text-slate-700">Generic Name</label>
                    <input
                      type="text"
                      value={medGeneric}
                      onChange={(e) => setMedGeneric(e.target.value)}
                      placeholder="Amoxicillin trihydrate"
                      className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs"
                    />
                  </div>
                  <div>
                    <label className="text-[11px] font-semibold text-slate-700">Strength</label>
                    <input
                      type="text"
                      value={medStrength}
                      onChange={(e) => setMedStrength(e.target.value)}
                      placeholder="500mg"
                      className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs"
                    />
                  </div>
                  <div>
                    <label className="text-[11px] font-semibold text-slate-700">Dosage Form</label>
                    <input
                      type="text"
                      value={medForm}
                      onChange={(e) => setMedForm(e.target.value)}
                      placeholder="Capsule"
                      className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs"
                    />
                  </div>
                </div>
                <div className="flex justify-end">
                  <Button
                    type="submit"
                    size="sm"
                    variant="primary"
                    isLoading={createMedMutation.isPending}
                  >
                    Save to Formulary
                  </Button>
                </div>
              </form>
            </SectionCard>
          )}

          <EnterpriseDataTable
            title="Shared Medicine Formulary Catalogue"
            subtitle="Persisted formulary records (GET /api/v1/pharmacy/medicines) used across prescribing and dispensing."
            rows={medicines}
            columns={medicineColumns}
            rowKey={(m) => m.id}
            loading={medicinesQuery.isLoading}
            searchFilter={(m, q) =>
              m.name.toLowerCase().includes(q) ||
              (m.genericName || m.generic_name || "").toLowerCase().includes(q)
            }
            searchPlaceholder="Search formulary medicine or generic..."
            emptyTitle="No medications in formulary"
            emptyBody="Formulary medications appear here once added."
            headerActions={
              <Button
                size="sm"
                variant={showAddMedicine ? "ghost" : "secondary"}
                onClick={() => setShowAddMedicine((v) => !v)}
              >
                <Plus className="mr-1.5 h-3.5 w-3.5" />
                {showAddMedicine ? "Cancel" : "Add Medication"}
              </Button>
            }
            pageSize={5}
          />
        </div>

        <div className="lg:col-span-5 space-y-4">
          <SectionCard
            title="Dispensing & Stock Health Overview"
            subtitle="Live prescription breakdown and inventory stock health"
          >
            <div className="flex items-center gap-4">
              <VioletDonutGauge
                percentage={
                  inventory.length > 0
                    ? Math.round(((inventory.length - lowStockCount) / inventory.length) * 100)
                    : totalCount > 0
                      ? Math.round((dispensedCount / totalCount) * 100)
                      : 0
                }
                centerValue={
                  inventory.length > 0
                    ? `${Math.round(((inventory.length - lowStockCount) / inventory.length) * 100)}%`
                    : `${totalCount}`
                }
                centerLabel={inventory.length > 0 ? "Healthy" : "Total Rx"}
                size={96}
              />
              <div className="flex-1">
                <PurpleAreaSplineChart
                  heightClass="h-32"
                  valueLabel="Prescriptions"
                  data={[
                    { name: "Active", value: activeCount },
                    { name: "Dispensed", value: dispensedCount },
                    { name: "Cancelled", value: cancelledCount },
                  ]}
                />
              </div>
            </div>
          </SectionCard>
          <BoundaryNotice
            tone="warning"
            title="Inventory Replenishment & Batch Adjustment Backend Boundary"
            message="Stock quantities decrement automatically when prescriptions are dispensed (POST /api/v1/pharmacy/prescriptions/{id}/dispense), but manual inventory restock, purchase-order receiving, and batch/expiry mutation endpoints do not currently exist in API v2 (inventory routes are read-only GET /{pharmacy_id}/inventory)."
          />
          <BoundaryNotice
            tone="info"
            title="External E-Prescribing & POS Adjudication Deferred"
            message="Integration Deferred: external pharmacy networks (Surescripts/NCPDP e-Rx) and retail point-of-sale billing / insurance copay settlement are not connected in this release."
          />
        </div>
      </div>
    </div>
  );
}

export default function PharmacyDashboard() {
  return (
    <WorkspaceErrorBoundary fallbackTitle="Pharmacy Operations encountered an unexpected error">
      <PharmacyDashboardContent />
    </WorkspaceErrorBoundary>
  );
}
