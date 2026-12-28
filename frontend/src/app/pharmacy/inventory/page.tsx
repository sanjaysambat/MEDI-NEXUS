"use client";

import { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Boxes,
  Building2,
  Calendar,
  Package,
  RefreshCw,
  Search,
  AlertTriangle,
  Plus,
  SlidersHorizontal,
  History,
  X,
  CheckCircle2,
} from "lucide-react";
import { Button } from "@/components/ui/button";
import { EmptyState, ErrorState } from "@/components/ui/states";
import { Skeleton } from "@/components/ui/skeleton";
import {
  pharmacyService,
  type PharmacyInventory,
} from "@/services/pharmacy.service";

type AdjustTxType =
  | "RESTOCK"
  | "ADJUSTMENT"
  | "EXPIRY_REMOVAL"
  | "DAMAGE_WRITE_OFF"
  | "CORRECTION";

export default function PharmacyInventoryPage() {
  const queryClient = useQueryClient();
  const [selectedPharmacyId, setSelectedPharmacyId] = useState<string>("");
  const [searchFilter, setSearchFilter] = useState<string>("");
  const [showAddModal, setShowAddModal] = useState(false);
  const [adjustTarget, setAdjustTarget] = useState<PharmacyInventory | null>(null);
  const [showLedger, setShowLedger] = useState(false);
  const [feedback, setFeedback] = useState<{ type: "success" | "error"; text: string } | null>(null);

  // Add/Restock form state
  const [addForm, setAddForm] = useState({
    medicineId: "",
    quantity: "10",
    price: "",
    batchNumber: "",
    expiryDate: "",
    reason: "Initial SKU stock replenishment",
  });

  // Adjust form state
  const [adjustForm, setAdjustForm] = useState({
    transactionType: "RESTOCK" as AdjustTxType,
    mode: "delta" as "delta" | "absolute",
    quantityDelta: "10",
    stockQuantity: "",
    price: "",
    batchNumber: "",
    expiryDate: "",
    reason: "Cycle count stock adjustment",
  });

  // 1. Fetch Licensed Pharmacies
  const pharmaciesQuery = useQuery({
    queryKey: ["pharmacies-for-inventory"],
    queryFn: () => pharmacyService.list(),
    staleTime: 60_000,
  });

  // Auto-select first pharmacy
  useEffect(() => {
    if (pharmaciesQuery.data && pharmaciesQuery.data.length > 0 && !selectedPharmacyId) {
      setSelectedPharmacyId(pharmaciesQuery.data[0].id);
    }
  }, [pharmaciesQuery.data, selectedPharmacyId]);

  // 2. Fetch Inventory for Selected Pharmacy
  const inventoryQuery = useQuery({
    queryKey: ["pharmacy-inventory-view", selectedPharmacyId],
    queryFn: () => pharmacyService.getInventory(selectedPharmacyId),
    enabled: Boolean(selectedPharmacyId),
    staleTime: 15_000,
  });

  // 3. Fetch Formulary Medicines for Add Modal
  const medicinesQuery = useQuery({
    queryKey: ["pharmacy-formulary-medicines"],
    queryFn: () => pharmacyService.listMedicines({ limit: 100 }),
    staleTime: 60_000,
  });

  // 4. Fetch Immutable Transaction Ledger
  const ledgerQuery = useQuery({
    queryKey: ["pharmacy-inventory-ledger", selectedPharmacyId],
    queryFn: () => pharmacyService.listInventoryTransactions(selectedPharmacyId, 50),
    enabled: Boolean(selectedPharmacyId) && showLedger,
    staleTime: 10_000,
  });

  const addMutation = useMutation({
    mutationFn: async () => {
      if (!selectedPharmacyId) throw new Error("Select a pharmacy dispensary first.");
      if (!addForm.medicineId) throw new Error("Please select a formulary medicine.");
      const qty = Number(addForm.quantity);
      if (!Number.isInteger(qty) || qty < 1) {
        throw new Error("Quantity must be a positive whole number (>= 1).");
      }
      return pharmacyService.addInventory(selectedPharmacyId, {
        medicineId: addForm.medicineId,
        quantity: qty,
        price: addForm.price.trim() ? Number(addForm.price) : undefined,
        batchNumber: addForm.batchNumber.trim() || undefined,
        expiryDate: addForm.expiryDate.trim() || undefined,
        reason: addForm.reason.trim() || "Stock replenishment",
      });
    },
    onSuccess: async () => {
      setFeedback({ type: "success", text: "Stock added / replenished in pharmacy inventory." });
      setShowAddModal(false);
      setAddForm({
        medicineId: "",
        quantity: "10",
        price: "",
        batchNumber: "",
        expiryDate: "",
        reason: "Initial SKU stock replenishment",
      });
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ["pharmacy-inventory-view", selectedPharmacyId] }),
        queryClient.invalidateQueries({ queryKey: ["pharmacy-inventory-ledger", selectedPharmacyId] }),
      ]);
    },
    onError: (err: any) => {
      setFeedback({
        type: "error",
        text: err?.message || "Failed to add inventory item. Verify pharmacy ownership and input bounds.",
      });
    },
  });

  const adjustMutation = useMutation({
    mutationFn: async () => {
      if (!selectedPharmacyId || !adjustTarget) {
        throw new Error("Inventory item selection is missing.");
      }
      if (!adjustForm.reason.trim() || adjustForm.reason.trim().length < 2) {
        throw new Error("Audit reason (min 2 characters) is required.");
      }

      const payload: Parameters<typeof pharmacyService.adjustInventory>[2] = {
        transactionType: adjustForm.transactionType,
        reason: adjustForm.reason.trim(),
      };

      if (adjustForm.mode === "delta") {
        const delta = Number(adjustForm.quantityDelta);
        if (!Number.isInteger(delta) || delta === 0) {
          throw new Error("Quantity delta must be a non-zero integer.");
        }
        const currentQty = adjustTarget.stockQuantity ?? (adjustTarget as any).stock_quantity ?? 0;
        if (currentQty + delta < 0) {
          throw new Error("Negative stock is forbidden. Adjustment exceeds available stock.");
        }
        payload.quantityDelta = delta;
      } else {
        const abs = Number(adjustForm.stockQuantity);
        if (!Number.isInteger(abs) || abs < 0) {
          throw new Error("Target stock quantity must be a non-negative integer (>= 0).");
        }
        payload.stockQuantity = abs;
      }

      if (adjustForm.price.trim()) payload.price = Number(adjustForm.price);
      if (adjustForm.batchNumber.trim()) payload.batchNumber = adjustForm.batchNumber.trim();
      if (adjustForm.expiryDate.trim()) payload.expiryDate = adjustForm.expiryDate.trim();

      return pharmacyService.adjustInventory(selectedPharmacyId, adjustTarget.id, payload);
    },
    onSuccess: async () => {
      setFeedback({ type: "success", text: "Inventory stock level updated and recorded in audit ledger." });
      setAdjustTarget(null);
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ["pharmacy-inventory-view", selectedPharmacyId] }),
        queryClient.invalidateQueries({ queryKey: ["pharmacy-inventory-ledger", selectedPharmacyId] }),
      ]);
    },
    onError: (err: any) => {
      setFeedback({
        type: "error",
        text: err?.message || "Failed to adjust inventory stock. Negative stock or unauthorized mutation blocked.",
      });
    },
  });

  const openAdjustModal = (item: PharmacyInventory) => {
    setFeedback(null);
    setAdjustTarget(item);
    setAdjustForm({
      transactionType: "RESTOCK",
      mode: "delta",
      quantityDelta: "10",
      stockQuantity: String(item.stockQuantity ?? (item as any).stock_quantity ?? 0),
      price: item.price != null ? String(item.price) : "",
      batchNumber: item.batchNumber || (item as any).batch_number || "",
      expiryDate: item.expiryDate || (item as any).expiry_date || "",
      reason: "Stock replenishment / adjustment",
    });
  };

  const rawInventory = inventoryQuery.data ?? [];
  const filteredInventory = rawInventory.filter((inv) => {
    if (!searchFilter.trim()) return true;
    const q = searchFilter.toLowerCase();
    const name = (inv.medicineName || inv.medicine_name || "").toLowerCase();
    const gen = (inv.medicineGenericName || inv.medicine_generic_name || "").toLowerCase();
    const batch = (inv.batchNumber || inv.batch_number || "").toLowerCase();
    return name.includes(q) || gen.includes(q) || batch.includes(q);
  });

  const lowStockCount = rawInventory.filter(
    (inv) => (inv.stockQuantity ?? inv.stock_quantity ?? 0) <= 5,
  ).length;

  return (
    <div className="space-y-6">
      {/* Header */}
      <header className="rounded-2xl border border-slate-200/90 bg-white p-6 shadow-xs">
        <div className="flex flex-col gap-3 md:flex-row md:items-center md:justify-between">
          <div>
            <div className="inline-flex items-center gap-1.5 rounded-full bg-teal-50 px-3 py-1 text-xs font-semibold text-teal-800 border border-teal-200/80">
              <Boxes className="h-3.5 w-3.5 text-teal-700" />
              Dispensary Stock &amp; Inventory Workspace
            </div>
            <h1 className="mt-2 text-2xl font-extrabold text-slate-900 tracking-tight">
              Pharmacy Medicine Inventory
            </h1>
            <p className="mt-1 text-xs text-slate-500">
              Live stock levels, atomic replenishment, cycle-count adjustments, and immutable ledger history from PostgreSQL API v2.
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <Button
              variant="secondary"
              size="sm"
              onClick={() => setShowLedger((prev) => !prev)}
            >
              <History className="mr-1.5 h-3.5 w-3.5" />
              {showLedger ? "Hide Audit Ledger" : "View Stock Ledger"}
            </Button>
            <Button
              variant="secondary"
              size="sm"
              onClick={() => inventoryQuery.refetch()}
              isLoading={inventoryQuery.isFetching}
            >
              <RefreshCw className="mr-1.5 h-3.5 w-3.5" /> Refresh Stock
            </Button>
            <Button
              variant="primary"
              size="sm"
              disabled={!selectedPharmacyId}
              onClick={() => {
                setFeedback(null);
                setShowAddModal(true);
              }}
            >
              <Plus className="mr-1.5 h-3.5 w-3.5" /> Add / Restock SKU
            </Button>
          </div>
        </div>
      </header>

      {feedback && (
        <div
          role={feedback.type === "error" ? "alert" : "status"}
          className={`flex items-center justify-between rounded-xl border px-4 py-3 text-xs font-semibold ${
            feedback.type === "error"
              ? "border-rose-200 bg-rose-50 text-rose-800"
              : "border-emerald-200 bg-emerald-50 text-emerald-800"
          }`}
        >
          <span className="inline-flex items-center gap-2">
            {feedback.type === "error" ? (
              <AlertTriangle className="h-4 w-4 shrink-0 text-rose-600" />
            ) : (
              <CheckCircle2 className="h-4 w-4 shrink-0 text-emerald-600" />
            )}
            {feedback.text}
          </span>
          <button
            type="button"
            aria-label="Dismiss notification"
            onClick={() => setFeedback(null)}
            className="text-slate-500 hover:text-slate-800"
          >
            <X className="h-4 w-4" />
          </button>
        </div>
      )}

      {/* Pharmacy Facility Selector & Search Controls */}
      <div className="flex flex-col sm:flex-row items-stretch sm:items-center justify-between gap-3 bg-white p-4 rounded-2xl border border-slate-200 shadow-xs">
        <div className="flex items-center gap-2 flex-1 max-w-sm">
          <Building2 className="h-4 w-4 text-slate-400 shrink-0" />
          {pharmaciesQuery.isLoading ? (
            <Skeleton className="h-9 w-full rounded-xl" />
          ) : (
            <select
              aria-label="Select pharmacy dispensary for inventory view"
              value={selectedPharmacyId}
              onChange={(e) => setSelectedPharmacyId(e.target.value)}
              className="w-full rounded-xl border border-slate-200 bg-white px-3 py-1.5 text-xs text-slate-800 focus:outline-hidden focus:border-teal-500"
            >
              {pharmaciesQuery.data?.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.name} {p.city ? `(${p.city})` : ""}
                </option>
              ))}
            </select>
          )}
        </div>

        <div className="relative flex-1 max-w-sm">
          <Search className="absolute left-3 top-2.5 h-3.5 w-3.5 text-slate-400" />
          <input
            aria-label="Search pharmacy inventory by medicine name, generic, or batch"
            type="text"
            placeholder="Search medicine name, generic, or batch..."
            value={searchFilter}
            onChange={(e) => setSearchFilter(e.target.value)}
            className="w-full rounded-xl border border-slate-200 bg-white pl-9 pr-3 py-1.5 text-xs text-slate-800 placeholder:text-slate-400 focus:outline-hidden focus:border-teal-500"
          />
        </div>
      </div>

      {/* Metrics Snapshot */}
      <div className="grid gap-4 sm:grid-cols-3">
        <div className="rounded-2xl border border-slate-200 bg-white p-4 shadow-xs">
          <span className="text-xs font-semibold uppercase tracking-wider text-slate-400">
            Formulary Stock Entries
          </span>
          <p className="mt-2 text-2xl font-black text-slate-900">{rawInventory.length}</p>
          <span className="text-[11px] text-slate-400">Total lines registered</span>
        </div>

        <div className="rounded-2xl border border-slate-200 bg-white p-4 shadow-xs">
          <span className="text-xs font-semibold uppercase tracking-wider text-slate-400">
            Low-Stock Alert (&le; 5 units)
          </span>
          <p className={`mt-2 text-2xl font-black ${lowStockCount > 0 ? "text-amber-700" : "text-slate-900"}`}>
            {lowStockCount}
          </p>
          <span className="text-[11px] text-slate-400">Replenishment required</span>
        </div>

        <div className="rounded-2xl border border-slate-200 bg-white p-4 shadow-xs">
          <span className="text-xs font-semibold uppercase tracking-wider text-slate-400">
            Dispensary Facility
          </span>
          <p className="mt-2 text-sm font-bold text-slate-800 truncate">
            {pharmaciesQuery.data?.find((p) => p.id === selectedPharmacyId)?.name || "Facility"}
          </p>
          <span className="text-[11px] text-slate-400">Accredited licensed dispensary</span>
        </div>
      </div>

      {/* Immutable Stock Transaction Ledger Drawer */}
      {showLedger && (
        <section className="rounded-2xl border border-purple-200 bg-white p-5 shadow-xs space-y-4">
          <div className="flex items-center justify-between border-b border-slate-100 pb-3">
            <div>
              <h2 className="text-sm font-bold text-slate-900 flex items-center gap-2">
                <History className="h-4 w-4 text-purple-600" />
                Immutable Inventory Transaction Ledger
              </h2>
              <p className="text-[11px] text-slate-500">
                Audited restocks, adjustments, write-offs, and automated dispensing deductions.
              </p>
            </div>
            <Button
              variant="secondary"
              size="sm"
              onClick={() => ledgerQuery.refetch()}
              isLoading={ledgerQuery.isFetching}
            >
              Refresh Ledger
            </Button>
          </div>

          {ledgerQuery.isLoading ? (
            <p className="text-xs text-slate-400">Loading transaction ledger...</p>
          ) : ledgerQuery.isError ? (
            <ErrorState
              title="Transaction ledger unavailable"
              body={(ledgerQuery.error as Error)?.message || "Authorized pharmacy staff or admin ownership required."}
              onRetry={() => ledgerQuery.refetch()}
            />
          ) : (ledgerQuery.data?.items?.length ?? 0) === 0 ? (
            <p className="text-xs text-slate-400 py-4 text-center">No inventory mutations recorded yet for this dispensary.</p>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="border-b border-slate-100 bg-slate-50 text-[11px] font-bold uppercase text-slate-500">
                  <tr>
                    <th className="px-4 py-2.5">Timestamp</th>
                    <th className="px-4 py-2.5">Type</th>
                    <th className="px-4 py-2.5">Medicine</th>
                    <th className="px-4 py-2.5">Delta</th>
                    <th className="px-4 py-2.5">Balance</th>
                    <th className="px-4 py-2.5">Reason</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100 text-slate-700">
                  {ledgerQuery.data?.items.map((tx) => (
                    <tr key={tx.id}>
                      <td className="px-4 py-2.5 text-slate-500">
                        {new Date(tx.createdAt).toLocaleString()}
                      </td>
                      <td className="px-4 py-2.5">
                        <span className="rounded-md bg-slate-100 px-2 py-0.5 text-[10px] font-bold text-slate-700">
                          {tx.transactionType}
                        </span>
                      </td>
                      <td className="px-4 py-2.5 font-semibold text-slate-900">
                        {tx.medicineName || tx.medicineId || "SKU"}
                      </td>
                      <td
                        className={`px-4 py-2.5 font-bold ${
                          tx.deltaQuantity > 0 ? "text-emerald-700" : "text-rose-700"
                        }`}
                      >
                        {tx.deltaQuantity > 0 ? `+${tx.deltaQuantity}` : tx.deltaQuantity}
                      </td>
                      <td className="px-4 py-2.5 font-mono text-slate-600">
                        {tx.previousQuantity ?? "—"} &rarr; {tx.newQuantity ?? "—"}
                      </td>
                      <td className="px-4 py-2.5 text-slate-600">{tx.reason || "—"}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>
      )}

      {/* Inventory Table */}
      <div className="rounded-2xl border border-slate-200 bg-white shadow-xs overflow-hidden">
        {inventoryQuery.isLoading && (
          <div className="p-8 text-center text-xs text-slate-400">
            Loading pharmacy inventory stock levels...
          </div>
        )}

        {inventoryQuery.isError && (
          <div className="p-6">
            <ErrorState
              title="Unable to load inventory"
              body="Could not query inventory for the selected pharmacy facility."
              onRetry={() => inventoryQuery.refetch()}
            />
          </div>
        )}

        {!inventoryQuery.isLoading && !inventoryQuery.isError && filteredInventory.length === 0 && (
          <div className="p-8">
            <EmptyState
              title="No inventory records found"
              body="No stock items match your criteria for this pharmacy facility."
            />
          </div>
        )}

        {!inventoryQuery.isLoading && !inventoryQuery.isError && filteredInventory.length > 0 && (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-slate-100 bg-slate-50 text-[11px] font-bold uppercase tracking-wider text-slate-500">
                <tr>
                  <th className="px-5 py-3.5">Medicine Name</th>
                  <th className="px-4 py-3.5">Stock Level</th>
                  <th className="px-4 py-3.5">Unit Price</th>
                  <th className="px-4 py-3.5">Batch / Lot</th>
                  <th className="px-4 py-3.5">Expiry Date</th>
                  <th className="px-4 py-3.5 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 text-slate-700">
                {filteredInventory.map((item) => {
                  const qty = item.stockQuantity ?? (item as any).stock_quantity ?? 0;
                  const isLow = qty <= 5;
                  const isOut = qty === 0;

                  return (
                    <tr key={item.id} className="hover:bg-slate-50/60 transition">
                      <td className="px-5 py-3.5">
                        <strong className="text-slate-900 block font-semibold">
                          {item.medicineName || item.medicine_name || "Formulary Medication"}
                        </strong>
                        {item.medicineGenericName && (
                          <span className="text-[11px] text-slate-400">
                            Generic: {item.medicineGenericName}
                          </span>
                        )}
                      </td>
                      <td className="px-4 py-3.5">
                        <span
                          className={`inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[11px] font-bold ${
                            isOut
                              ? "bg-rose-100 text-rose-800"
                              : isLow
                              ? "bg-amber-100 text-amber-800"
                              : "bg-emerald-100 text-emerald-800"
                          }`}
                        >
                          {isOut ? "Out of Stock (0)" : isLow ? `Low Stock (${qty})` : `${qty} in stock`}
                        </span>
                      </td>
                      <td className="px-4 py-3.5 font-medium">
                        {item.price != null ? `₹${Number(item.price).toFixed(2)}` : "—"}
                      </td>
                      <td className="px-4 py-3.5 font-mono text-slate-500">
                        {item.batchNumber || item.batch_number || "—"}
                      </td>
                      <td className="px-4 py-3.5 text-slate-600">
                        {item.expiryDate || item.expiry_date
                          ? new Date(item.expiryDate || item.expiry_date!).toLocaleDateString()
                          : "—"}
                      </td>
                      <td className="px-4 py-3.5 text-right">
                        <button
                          type="button"
                          onClick={() => openAdjustModal(item)}
                          className="inline-flex items-center gap-1 rounded-lg border border-slate-200 bg-white px-2.5 py-1 text-[11px] font-semibold text-slate-700 hover:bg-slate-50"
                        >
                          <SlidersHorizontal className="h-3 w-3 text-purple-600" />
                          Adjust Stock
                        </button>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* Add / Restock SKU Modal */}
      {showAddModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 p-4 backdrop-blur-xs">
          <div className="w-full max-w-md rounded-2xl bg-white p-6 shadow-xl border border-slate-200 space-y-4">
            <div className="flex items-center justify-between border-b border-slate-100 pb-3">
              <h2 className="text-base font-bold text-slate-900 flex items-center gap-2">
                <Package className="h-4 w-4 text-purple-600" />
                Add / Replenish Pharmacy Stock
              </h2>
              <button
                type="button"
                aria-label="Close modal"
                onClick={() => setShowAddModal(false)}
                className="text-slate-400 hover:text-slate-700"
              >
                <X className="h-4 w-4" />
              </button>
            </div>

            <form
              onSubmit={(e) => {
                e.preventDefault();
                addMutation.mutate();
              }}
              className="space-y-3 text-xs"
            >
              <div>
                <label htmlFor="add-inv-medicine" className="block font-semibold text-slate-700 mb-1">
                  Formulary Medicine *
                </label>
                <select
                  id="add-inv-medicine"
                  required
                  value={addForm.medicineId}
                  onChange={(e) => setAddForm({ ...addForm, medicineId: e.target.value })}
                  className="w-full rounded-xl border border-slate-200 px-3 py-2 text-xs text-slate-900"
                >
                  <option value="">-- Select medicine --</option>
                  {(medicinesQuery.data ?? []).map((med) => (
                    <option key={med.id} value={med.id}>
                      {med.name} {med.strength ? `(${med.strength})` : ""}
                    </option>
                  ))}
                </select>
              </div>

              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label htmlFor="add-inv-qty" className="block font-semibold text-slate-700 mb-1">
                    Units to Add *
                  </label>
                  <input
                    id="add-inv-qty"
                    type="number"
                    min={1}
                    max={1000000}
                    required
                    value={addForm.quantity}
                    onChange={(e) => setAddForm({ ...addForm, quantity: e.target.value })}
                    className="w-full rounded-xl border border-slate-200 px-3 py-2 text-xs text-slate-900"
                  />
                </div>
                <div>
                  <label htmlFor="add-inv-price" className="block font-semibold text-slate-700 mb-1">
                    Unit Price (₹)
                  </label>
                  <input
                    id="add-inv-price"
                    type="number"
                    min={0}
                    step="0.01"
                    value={addForm.price}
                    onChange={(e) => setAddForm({ ...addForm, price: e.target.value })}
                    placeholder="e.g. 45.00"
                    className="w-full rounded-xl border border-slate-200 px-3 py-2 text-xs text-slate-900"
                  />
                </div>
              </div>

              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label htmlFor="add-inv-batch" className="block font-semibold text-slate-700 mb-1">
                    Batch / Lot #
                  </label>
                  <input
                    id="add-inv-batch"
                    type="text"
                    value={addForm.batchNumber}
                    onChange={(e) => setAddForm({ ...addForm, batchNumber: e.target.value })}
                    placeholder="BATCH-2026-01"
                    className="w-full rounded-xl border border-slate-200 px-3 py-2 text-xs text-slate-900"
                  />
                </div>
                <div>
                  <label htmlFor="add-inv-expiry" className="block font-semibold text-slate-700 mb-1">
                    Expiry Date
                  </label>
                  <input
                    id="add-inv-expiry"
                    type="date"
                    value={addForm.expiryDate}
                    onChange={(e) => setAddForm({ ...addForm, expiryDate: e.target.value })}
                    className="w-full rounded-xl border border-slate-200 px-3 py-2 text-xs text-slate-900"
                  />
                </div>
              </div>

              <div>
                <label htmlFor="add-inv-reason" className="block font-semibold text-slate-700 mb-1">
                  Audit Reason
                </label>
                <input
                  id="add-inv-reason"
                  type="text"
                  value={addForm.reason}
                  onChange={(e) => setAddForm({ ...addForm, reason: e.target.value })}
                  className="w-full rounded-xl border border-slate-200 px-3 py-2 text-xs text-slate-900"
                />
              </div>

              <div className="flex justify-end gap-2 pt-3 border-t border-slate-100">
                <Button type="button" variant="secondary" size="sm" onClick={() => setShowAddModal(false)}>
                  Cancel
                </Button>
                <Button type="submit" variant="primary" size="sm" isLoading={addMutation.isPending}>
                  Save Stock Entry
                </Button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* Adjust Existing Stock Modal */}
      {adjustTarget && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 p-4 backdrop-blur-xs">
          <div className="w-full max-w-md rounded-2xl bg-white p-6 shadow-xl border border-slate-200 space-y-4">
            <div className="flex items-center justify-between border-b border-slate-100 pb-3">
              <div>
                <h2 className="text-base font-bold text-slate-900">
                  Adjust Stock: {adjustTarget.medicineName || "SKU"}
                </h2>
                <p className="text-[11px] text-slate-500">
                  Current Stock: {adjustTarget.stockQuantity} units
                </p>
              </div>
              <button
                type="button"
                aria-label="Close modal"
                onClick={() => setAdjustTarget(null)}
                className="text-slate-400 hover:text-slate-700"
              >
                <X className="h-4 w-4" />
              </button>
            </div>

            <form
              onSubmit={(e) => {
                e.preventDefault();
                adjustMutation.mutate();
              }}
              className="space-y-3 text-xs"
            >
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label htmlFor="adj-tx-type" className="block font-semibold text-slate-700 mb-1">
                    Transaction Type
                  </label>
                  <select
                    id="adj-tx-type"
                    value={adjustForm.transactionType}
                    onChange={(e) =>
                      setAdjustForm({ ...adjustForm, transactionType: e.target.value as AdjustTxType })
                    }
                    className="w-full rounded-xl border border-slate-200 px-3 py-2 text-xs text-slate-900"
                  >
                    <option value="RESTOCK">RESTOCK</option>
                    <option value="ADJUSTMENT">ADJUSTMENT</option>
                    <option value="CORRECTION">CORRECTION</option>
                    <option value="EXPIRY_REMOVAL">EXPIRY_REMOVAL</option>
                    <option value="DAMAGE_WRITE_OFF">DAMAGE_WRITE_OFF</option>
                  </select>
                </div>
                <div>
                  <label htmlFor="adj-mode" className="block font-semibold text-slate-700 mb-1">
                    Adjustment Mode
                  </label>
                  <select
                    id="adj-mode"
                    value={adjustForm.mode}
                    onChange={(e) =>
                      setAdjustForm({ ...adjustForm, mode: e.target.value as "delta" | "absolute" })
                    }
                    className="w-full rounded-xl border border-slate-200 px-3 py-2 text-xs text-slate-900"
                  >
                    <option value="delta">Signed Delta (+/-)</option>
                    <option value="absolute">Exact Quantity</option>
                  </select>
                </div>
              </div>

              {adjustForm.mode === "delta" ? (
                <div>
                  <label htmlFor="adj-delta" className="block font-semibold text-slate-700 mb-1">
                    Quantity Delta (+/-) *
                  </label>
                  <input
                    id="adj-delta"
                    type="number"
                    required
                    value={adjustForm.quantityDelta}
                    onChange={(e) => setAdjustForm({ ...adjustForm, quantityDelta: e.target.value })}
                    className="w-full rounded-xl border border-slate-200 px-3 py-2 text-xs text-slate-900"
                  />
                </div>
              ) : (
                <div>
                  <label htmlFor="adj-abs" className="block font-semibold text-slate-700 mb-1">
                    New Exact Stock Quantity (&ge; 0) *
                  </label>
                  <input
                    id="adj-abs"
                    type="number"
                    min={0}
                    required
                    value={adjustForm.stockQuantity}
                    onChange={(e) => setAdjustForm({ ...adjustForm, stockQuantity: e.target.value })}
                    className="w-full rounded-xl border border-slate-200 px-3 py-2 text-xs text-slate-900"
                  />
                </div>
              )}

              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label htmlFor="adj-price" className="block font-semibold text-slate-700 mb-1">
                    Unit Price (₹)
                  </label>
                  <input
                    id="adj-price"
                    type="number"
                    min={0}
                    step="0.01"
                    value={adjustForm.price}
                    onChange={(e) => setAdjustForm({ ...adjustForm, price: e.target.value })}
                    className="w-full rounded-xl border border-slate-200 px-3 py-2 text-xs text-slate-900"
                  />
                </div>
                <div>
                  <label htmlFor="adj-batch" className="block font-semibold text-slate-700 mb-1">
                    Batch / Lot #
                  </label>
                  <input
                    id="adj-batch"
                    type="text"
                    value={adjustForm.batchNumber}
                    onChange={(e) => setAdjustForm({ ...adjustForm, batchNumber: e.target.value })}
                    className="w-full rounded-xl border border-slate-200 px-3 py-2 text-xs text-slate-900"
                  />
                </div>
              </div>

              <div>
                <label htmlFor="adj-reason" className="block font-semibold text-slate-700 mb-1">
                  Mandatory Audit Reason *
                </label>
                <input
                  id="adj-reason"
                  type="text"
                  minLength={2}
                  required
                  value={adjustForm.reason}
                  onChange={(e) => setAdjustForm({ ...adjustForm, reason: e.target.value })}
                  className="w-full rounded-xl border border-slate-200 px-3 py-2 text-xs text-slate-900"
                />
              </div>

              <div className="flex justify-end gap-2 pt-3 border-t border-slate-100">
                <Button type="button" variant="secondary" size="sm" onClick={() => setAdjustTarget(null)}>
                  Cancel
                </Button>
                <Button type="submit" variant="primary" size="sm" isLoading={adjustMutation.isPending}>
                  Apply Stock Adjustment
                </Button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
