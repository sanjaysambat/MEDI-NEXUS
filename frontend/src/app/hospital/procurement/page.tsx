"use client";

import { useCallback, useEffect, useState } from "react";
import {
  CheckCircle,
  Package,
  PlusCircle,
  RefreshCw,
  RotateCcw,
  ShieldAlert,
  Truck,
  XCircle,
} from "lucide-react";
import {
  procurementService,
  type GoodsReceivedNote,
  type HospitalStoreStock,
  type ProcurementVendor,
  type PurchaseOrder,
  type PurchaseRequisition,
  type PurchaseReturn,
} from "@/services/phase20-ops.service";
import {
  pharmacyService,
  type Medicine,
  type Pharmacy,
  type PharmacyInventory,
} from "@/services/pharmacy.service";
import {
  KpiCard,
  PageHeader,
  SectionCard,
  StatusPill,
  WorkspaceErrorBoundary,
} from "@/components/ui/enterprise";

const field = (obj: any, camel: string, snake: string) => obj?.[camel] ?? obj?.[snake];

export default function HospitalProcurementPage() {
  const [vendors, setVendors] = useState<ProcurementVendor[]>([]);
  const [reqs, setReqs] = useState<PurchaseRequisition[]>([]);
  const [orders, setOrders] = useState<PurchaseOrder[]>([]);
  const [storeStock, setStoreStock] = useState<HospitalStoreStock[]>([]);
  const [grns, setGrns] = useState<GoodsReceivedNote[]>([]);
  const [returns, setReturns] = useState<PurchaseReturn[]>([]);
  const [pharmacies, setPharmacies] = useState<Pharmacy[]>([]);
  const [medicines, setMedicines] = useState<Medicine[]>([]);
  const [selectedPharmacyView, setSelectedPharmacyView] = useState("");
  const [pharmacyInventory, setPharmacyInventory] = useState<PharmacyInventory[]>([]);

  const [loading, setLoading] = useState(true);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [successMsg, setSuccessMsg] = useState<string | null>(null);

  // Vendor form
  const [vendorName, setVendorName] = useState("");
  const [vendorCode, setVendorCode] = useState("");
  const [vendorEmail, setVendorEmail] = useState("");

  // Requisition form
  const [reqDept, setReqDept] = useState("Central Pharmacy");
  const [reqItemType, setReqItemType] = useState<"MEDICINE" | "CONSUMABLE" | "EQUIPMENT">("CONSUMABLE");
  const [reqMedicineId, setReqMedicineId] = useState("");
  const [reqItemName, setReqItemName] = useState("");
  const [reqQty, setReqQty] = useState("10");
  const [reqCost, setReqCost] = useState("250.00");

  // Requisition rejection inline state
  const [rejectingReqId, setRejectingReqId] = useState<string | null>(null);
  const [rejectReason, setRejectReason] = useState("");

  // Create PO form
  const [poVendorId, setPoVendorId] = useState("");
  const [poReqId, setPoReqId] = useState("");
  const [poItemType, setPoItemType] = useState<"MEDICINE" | "CONSUMABLE" | "EQUIPMENT">("CONSUMABLE");
  const [poMedicineId, setPoMedicineId] = useState("");
  const [poItemName, setPoItemName] = useState("");
  const [poQty, setPoQty] = useState("10");
  const [poUnitPrice, setPoUnitPrice] = useState("250.00");

  // GRN panel state
  const [activeGrnPoId, setActiveGrnPoId] = useState<string | null>(null);
  const [grnPharmacyId, setGrnPharmacyId] = useState("");
  const [grnNotes, setGrnNotes] = useState("");
  const [grnQtys, setGrnQtys] = useState<Record<string, { received: number; damaged: number; batch: string }>>({});

  // Purchase Return panel state
  const [activeReturnPoId, setActiveReturnPoId] = useState<string | null>(null);
  const [returnGrnId, setReturnGrnId] = useState("");
  const [returnItemId, setReturnItemId] = useState("");
  const [returnQty, setReturnQty] = useState("1");
  const [returnReason, setReturnReason] = useState("");

  const loadData = useCallback(async () => {
    setLoading(true);
    setErrorMsg(null);
    try {
      const [vRes, rRes, oRes, sRes, gRes, retRes, phRes, medRes] = await Promise.allSettled([
        procurementService.listVendors(),
        procurementService.listRequisitions(),
        procurementService.listOrders(),
        procurementService.listStoreStock(),
        procurementService.listGrns(),
        procurementService.listReturns(),
        pharmacyService.list({ limit: 50 }),
        pharmacyService.listMedicines({ limit: 100 }),
      ]);
      if (vRes.status === "fulfilled") setVendors(vRes.value);
      if (rRes.status === "fulfilled") setReqs(rRes.value);
      if (oRes.status === "fulfilled") setOrders(oRes.value);
      if (sRes.status === "fulfilled") setStoreStock(sRes.value);
      if (gRes.status === "fulfilled") setGrns(gRes.value);
      if (retRes.status === "fulfilled") setReturns(retRes.value);
      if (phRes.status === "fulfilled") setPharmacies(phRes.value);
      if (medRes.status === "fulfilled") setMedicines(medRes.value);
    } catch (err: any) {
      setErrorMsg(err?.message || "Failed to load Central Procurement records.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  useEffect(() => {
    if (!selectedPharmacyView) {
      setPharmacyInventory([]);
      return;
    }
    pharmacyService
      .getInventory(selectedPharmacyView)
      .then((rows) => setPharmacyInventory(rows))
      .catch(() => setPharmacyInventory([]));
  }, [selectedPharmacyView]);

  const handleCreateVendor = async (e: React.FormEvent) => {
    e.preventDefault();
    setErrorMsg(null);
    setSuccessMsg(null);
    try {
      await procurementService.createVendor({
        name: vendorName,
        vendorCode,
        contactEmail: vendorEmail || undefined,
      });
      setVendorName("");
      setVendorCode("");
      setVendorEmail("");
      setSuccessMsg("Procurement vendor registered.");
      await loadData();
    } catch (err: any) {
      setErrorMsg(err?.message || "Vendor creation failed.");
    }
  };

  const handleCreateReq = async (e: React.FormEvent) => {
    e.preventDefault();
    setErrorMsg(null);
    setSuccessMsg(null);
    try {
      const selectedMed = reqItemType === "MEDICINE" ? medicines.find((m) => m.id === reqMedicineId) : null;
      const itemName = reqItemName.trim() || selectedMed?.name || "";
      if (!itemName) {
        setErrorMsg("Item name is required.");
        return;
      }
      await procurementService.createRequisition({
        departmentName: reqDept,
        items: [
          {
            item_name: itemName,
            item_type: reqItemType,
            medicine_id: selectedMed?.id || null,
            quantity: Number(reqQty) || 1,
            estimated_unit_cost: reqCost || "0.00",
          },
        ],
      });
      setReqItemName("");
      setReqMedicineId("");
      setSuccessMsg("Purchase requisition submitted.");
      await loadData();
    } catch (err: any) {
      setErrorMsg(err?.message || "Requisition failed.");
    }
  };

  const handleApproveReq = async (id: string) => {
    setErrorMsg(null);
    setSuccessMsg(null);
    try {
      await procurementService.approveRequisition(id);
      setSuccessMsg("Requisition approved.");
      await loadData();
    } catch (err: any) {
      setErrorMsg(err?.message || "Approval failed.");
    }
  };

  const handleRejectReq = async (id: string) => {
    setErrorMsg(null);
    setSuccessMsg(null);
    if (rejectReason.trim().length < 5) {
      setErrorMsg("Rejection reason must be at least 5 characters.");
      return;
    }
    try {
      await procurementService.rejectRequisition(id, rejectReason.trim());
      setRejectingReqId(null);
      setRejectReason("");
      setSuccessMsg("Requisition rejected.");
      await loadData();
    } catch (err: any) {
      setErrorMsg(err?.message || "Rejection failed.");
    }
  };

  const handlePrefillPoFromReq = (req: PurchaseRequisition) => {
    const items = (field(req, "itemsJson", "items_json") || []) as any[];
    const first = items[0];
    setPoReqId(req.id);
    if (first) {
      const t = (first.item_type || "CONSUMABLE") as "MEDICINE" | "CONSUMABLE" | "EQUIPMENT";
      setPoItemType(t);
      setPoMedicineId(first.medicine_id || "");
      setPoItemName(first.item_name || "");
      setPoQty(String(first.quantity || 1));
      setPoUnitPrice(String(first.estimated_unit_cost || "0.00"));
    }
  };

  const handleCreatePo = async (e: React.FormEvent) => {
    e.preventDefault();
    setErrorMsg(null);
    setSuccessMsg(null);
    if (!poVendorId) {
      setErrorMsg("Select an active vendor before issuing a Purchase Order.");
      return;
    }
    try {
      const req = reqs.find((r) => r.id === poReqId);
      const reqItems = ((req ? field(req, "itemsJson", "items_json") : null) || []) as any[];
      const itemsPayload =
        reqItems.length > 0 && poReqId
          ? reqItems.map((it) => ({
              item_name: it.item_name,
              item_type: it.item_type || "CONSUMABLE",
              medicine_id: it.medicine_id || undefined,
              ordered_qty: Number(it.quantity) || 1,
              unit_price: String(it.estimated_unit_cost || poUnitPrice || "0.00"),
            }))
          : [
              {
                item_name: poItemName.trim(),
                item_type: poItemType,
                medicine_id: poItemType === "MEDICINE" && poMedicineId ? poMedicineId : undefined,
                ordered_qty: Number(poQty) || 1,
                unit_price: poUnitPrice || "0.00",
              },
            ];

      await procurementService.createOrder({
        vendorId: poVendorId,
        requisitionId: poReqId || undefined,
        items: itemsPayload,
      });
      setPoReqId("");
      setPoItemName("");
      setPoMedicineId("");
      setSuccessMsg("Purchase Order issued.");
      await loadData();
    } catch (err: any) {
      setErrorMsg(err?.message || "Purchase Order creation failed.");
    }
  };

  const openGrnPanel = (po: PurchaseOrder) => {
    const lineItems = (field(po, "lineItems", "line_items") || []) as any[];
    const init: Record<string, { received: number; damaged: number; batch: string }> = {};
    for (const li of lineItems) {
      const ordered = Number(field(li, "orderedQty", "ordered_qty") || 0);
      const received = Number(field(li, "receivedQty", "received_qty") || 0);
      init[li.id] = { received: Math.max(0, ordered - received), damaged: 0, batch: "" };
    }
    setGrnQtys(init);
    setGrnNotes("");
    setActiveGrnPoId(po.id);
    setActiveReturnPoId(null);
  };

  const handleSubmitGrn = async (po: PurchaseOrder) => {
    setErrorMsg(null);
    setSuccessMsg(null);
    try {
      const lineItems = (field(po, "lineItems", "line_items") || []) as any[];
      const items = lineItems
        .map((li) => {
          const entry = grnQtys[li.id] || { received: 0, damaged: 0, batch: "" };
          return {
            po_item_id: li.id,
            received_qty: Number(entry.received) || 0,
            damaged_or_short_qty: Number(entry.damaged) || 0,
            batch_number: entry.batch.trim() || undefined,
          };
        })
        .filter((l) => l.received_qty > 0 || l.damaged_or_short_qty > 0);
      if (items.length === 0) {
        setErrorMsg("Enter a received or damaged quantity greater than zero.");
        return;
      }
      const idempotencyKey = `grn-${po.id}-${items.map((i) => `${i.po_item_id}:${i.received_qty}`).join("-")}`;
      await procurementService.receiveGrn(po.id, {
        pharmacyId: grnPharmacyId || undefined,
        items,
        discrepancyNotes: grnNotes.trim() || undefined,
        idempotencyKey,
      });
      setActiveGrnPoId(null);
      setGrnNotes("");
      setSuccessMsg("Goods Received Note posted and stock updated atomically.");
      await loadData();
      if (selectedPharmacyView) {
        pharmacyService.getInventory(selectedPharmacyView).then(setPharmacyInventory).catch(() => {});
      }
    } catch (err: any) {
      setErrorMsg(err?.message || "GRN posting failed.");
    }
  };

  const handleReceiveFullOrder = async (po: PurchaseOrder) => {
    setErrorMsg(null);
    setSuccessMsg(null);
    try {
      const lineItems = (field(po, "lineItems", "line_items") || []) as any[];
      const items = lineItems
        .map((li) => {
          const ordered = Number(field(li, "orderedQty", "ordered_qty") || 0);
          const received = Number(field(li, "receivedQty", "received_qty") || 0);
          const remaining = Math.max(0, ordered - received);
          return {
            po_item_id: li.id,
            received_qty: remaining,
            damaged_or_short_qty: 0,
          };
        })
        .filter((l) => l.received_qty > 0);
      if (items.length === 0) {
        setErrorMsg("All line items on this PO are already received.");
        return;
      }
      await procurementService.receiveGrn(po.id, {
        pharmacyId: grnPharmacyId || undefined,
        items,
      });
      setSuccessMsg("Goods Received Note posted and stock updated atomically.");
      await loadData();
    } catch (err: any) {
      setErrorMsg(err?.message || "GRN posting failed.");
    }
  };

  const openReturnPanel = (po: PurchaseOrder) => {
    const lineItems = (field(po, "lineItems", "line_items") || []) as any[];
    const returnable = lineItems.find(
      (li) => Number(field(li, "receivedQty", "received_qty") || 0) > Number(field(li, "returnedQty", "returned_qty") || 0),
    );
    setReturnItemId(returnable?.id || lineItems[0]?.id || "");
    const matchingGrn = grns.find((g) => (g.purchaseOrderId || g.purchase_order_id) === po.id);
    setReturnGrnId(matchingGrn?.id || "");
    setReturnQty("1");
    setReturnReason("");
    setActiveReturnPoId(po.id);
    setActiveGrnPoId(null);
  };

  const handleSubmitReturn = async (po: PurchaseOrder) => {
    setErrorMsg(null);
    setSuccessMsg(null);
    if (!returnItemId || returnReason.trim().length < 5) {
      setErrorMsg("Select a received line item and enter a return reason (min 5 characters).");
      return;
    }
    try {
      await procurementService.createReturn({
        purchaseOrderId: po.id,
        grnId: returnGrnId || undefined,
        reason: returnReason.trim(),
        items: [{ po_item_id: returnItemId, return_qty: Number(returnQty) || 1 }],
      });
      setActiveReturnPoId(null);
      setReturnReason("");
      setSuccessMsg("Purchase return recorded and stock adjusted atomically.");
      await loadData();
    } catch (err: any) {
      setErrorMsg(err?.message || "Purchase return failed.");
    }
  };

  const approvedReqs = reqs.filter((r) => r.status === "APPROVED");

  return (
    <WorkspaceErrorBoundary fallbackTitle="Central Procurement module encountered an unexpected error">
      <div className="space-y-6">
        <PageHeader
          eyebrow="Phase 20 • Supply Chain & Inventory"
          title="Central Procurement, GRN & Hospital Stores"
          subtitle="Vendor registry, purchase requisitions & approvals, POs, Goods Received Notes, returns, and atomic store/pharmacy posting."
          breadcrumbs={[{ label: "Hospital", href: "/hospital/dashboard" }, { label: "Procurement" }]}
          actions={
            <button
              type="button"
              onClick={() => void loadData()}
              className="inline-flex items-center gap-2 rounded-xl border border-purple-200 bg-white px-4 py-2 text-sm font-semibold text-[#4B0082]"
            >
              <RefreshCw className="h-4 w-4" />
              Refresh
            </button>
          }
        />

        {errorMsg && (
          <div className="flex items-start gap-2 rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">
            <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0" />
            <span>{errorMsg}</span>
          </div>
        )}
        {successMsg && (
          <div className="rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-700">
            {successMsg}
          </div>
        )}

        <div className="grid grid-cols-1 gap-4 sm:grid-cols-4">
          <KpiCard label="Vendors" value={vendors.length} detail="Approved suppliers" icon={Truck} tone="info" />
          <KpiCard label="Requisitions" value={reqs.length} detail={`${approvedReqs.length} approved`} icon={Package} tone="neutral" />
          <KpiCard label="Purchase Orders" value={orders.length} detail={`${grns.length} GRNs • ${returns.length} returns`} icon={Package} tone="warn" />
          <KpiCard label="Store SKUs" value={storeStock.length} detail="Hospital store inventory" icon={CheckCircle} tone="ok" />
        </div>

        <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
          <SectionCard title="1. Register Vendor" subtitle="Supplier master record">
            <form onSubmit={handleCreateVendor} className="space-y-3">
              <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                <input
                  required
                  placeholder="Vendor Name"
                  value={vendorName}
                  onChange={(e) => setVendorName(e.target.value)}
                  className="rounded-xl border border-purple-200 px-3 py-2 text-sm"
                />
                <input
                  required
                  placeholder="Vendor Code (e.g. VND-MED1)"
                  value={vendorCode}
                  onChange={(e) => setVendorCode(e.target.value)}
                  className="rounded-xl border border-purple-200 px-3 py-2 text-sm"
                />
              </div>
              <input
                type="email"
                placeholder="Contact Email (optional)"
                value={vendorEmail}
                onChange={(e) => setVendorEmail(e.target.value)}
                className="w-full rounded-xl border border-purple-200 px-3 py-2 text-sm"
              />
              <button
                type="submit"
                className="inline-flex items-center gap-2 rounded-xl bg-[#7000D8] px-4 py-2 text-sm font-semibold text-white"
              >
                <PlusCircle className="h-4 w-4" />
                Save Vendor
              </button>
            </form>
          </SectionCard>

          <SectionCard title="2. Submit Purchase Requisition" subtitle="Supports Medicine, Consumable, and Equipment">
            <form onSubmit={handleCreateReq} className="space-y-3">
              <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                <input
                  required
                  placeholder="Department Name"
                  value={reqDept}
                  onChange={(e) => setReqDept(e.target.value)}
                  className="rounded-xl border border-purple-200 px-3 py-2 text-sm"
                />
                <select
                  aria-label="Requisition item type"
                  value={reqItemType}
                  onChange={(e) => setReqItemType(e.target.value as "MEDICINE" | "CONSUMABLE" | "EQUIPMENT")}
                  className="rounded-xl border border-purple-200 px-3 py-2 text-sm"
                >
                  <option value="CONSUMABLE">CONSUMABLE</option>
                  <option value="MEDICINE">MEDICINE</option>
                  <option value="EQUIPMENT">EQUIPMENT</option>
                </select>
              </div>
              {reqItemType === "MEDICINE" && (
                <select
                  aria-label="Select formulary medicine"
                  value={reqMedicineId}
                  onChange={(e) => {
                    const med = medicines.find((m) => m.id === e.target.value);
                    setReqMedicineId(e.target.value);
                    if (med && !reqItemName) setReqItemName(med.name);
                  }}
                  className="w-full rounded-xl border border-purple-200 px-3 py-2 text-sm"
                >
                  <option value="">-- Optional Formulary Medicine Link --</option>
                  {medicines.map((m) => (
                    <option key={m.id} value={m.id}>
                      {m.name} {m.strength ? `(${m.strength})` : ""}
                    </option>
                  ))}
                </select>
              )}
              <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
                <input
                  required
                  placeholder="Item Name"
                  value={reqItemName}
                  onChange={(e) => setReqItemName(e.target.value)}
                  className="rounded-xl border border-purple-200 px-3 py-2 text-sm"
                />
                <input
                  required
                  type="number"
                  min={1}
                  aria-label="Requisition quantity"
                  value={reqQty}
                  onChange={(e) => setReqQty(e.target.value)}
                  className="rounded-xl border border-purple-200 px-3 py-2 text-sm"
                />
                <input
                  required
                  placeholder="Est. Unit Cost"
                  value={reqCost}
                  onChange={(e) => setReqCost(e.target.value)}
                  className="rounded-xl border border-purple-200 px-3 py-2 text-sm"
                />
              </div>
              <button
                type="submit"
                className="inline-flex items-center gap-2 rounded-xl bg-[#7000D8] px-4 py-2 text-sm font-semibold text-white"
              >
                <PlusCircle className="h-4 w-4" />
                Submit Requisition
              </button>
            </form>
          </SectionCard>

          <SectionCard title="3. Issue Purchase Order" subtitle="From approved requisition or direct vendor PO">
            <form onSubmit={handleCreatePo} className="space-y-3">
              <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                <select
                  aria-label="PO Vendor"
                  required
                  value={poVendorId}
                  onChange={(e) => setPoVendorId(e.target.value)}
                  className="rounded-xl border border-purple-200 px-3 py-2 text-sm"
                >
                  <option value="">-- Select Vendor --</option>
                  {vendors.map((v) => (
                    <option key={v.id} value={v.id}>
                      {v.name} ({field(v, "vendorCode", "vendor_code")})
                    </option>
                  ))}
                </select>
                <select
                  aria-label="Link Approved Requisition"
                  value={poReqId}
                  onChange={(e) => {
                    const req = reqs.find((r) => r.id === e.target.value);
                    if (req) handlePrefillPoFromReq(req);
                    else setPoReqId("");
                  }}
                  className="rounded-xl border border-purple-200 px-3 py-2 text-sm"
                >
                  <option value="">-- Optional Approved Requisition --</option>
                  {approvedReqs.map((r) => (
                    <option key={r.id} value={r.id}>
                      {field(r, "requisitionNumber", "requisition_number")} ({field(r, "departmentName", "department_name")})
                    </option>
                  ))}
                </select>
              </div>
              {!poReqId && (
                <>
                  <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                    <select
                      aria-label="PO item type"
                      value={poItemType}
                      onChange={(e) => setPoItemType(e.target.value as "MEDICINE" | "CONSUMABLE" | "EQUIPMENT")}
                      className="rounded-xl border border-purple-200 px-3 py-2 text-sm"
                    >
                      <option value="CONSUMABLE">CONSUMABLE</option>
                      <option value="MEDICINE">MEDICINE</option>
                      <option value="EQUIPMENT">EQUIPMENT</option>
                    </select>
                    {poItemType === "MEDICINE" ? (
                      <select
                        aria-label="PO formulary medicine"
                        value={poMedicineId}
                        onChange={(e) => {
                          const med = medicines.find((m) => m.id === e.target.value);
                          setPoMedicineId(e.target.value);
                          if (med) setPoItemName(med.name);
                        }}
                        className="rounded-xl border border-purple-200 px-3 py-2 text-sm"
                      >
                        <option value="">-- Link Medicine --</option>
                        {medicines.map((m) => (
                          <option key={m.id} value={m.id}>
                            {m.name}
                          </option>
                        ))}
                      </select>
                    ) : (
                      <input
                        required
                        placeholder="Item Name"
                        value={poItemName}
                        onChange={(e) => setPoItemName(e.target.value)}
                        className="rounded-xl border border-purple-200 px-3 py-2 text-sm"
                      />
                    )}
                  </div>
                  <div className="grid grid-cols-2 gap-3">
                    <input
                      required
                      type="number"
                      min={1}
                      aria-label="PO ordered quantity"
                      value={poQty}
                      onChange={(e) => setPoQty(e.target.value)}
                      className="rounded-xl border border-purple-200 px-3 py-2 text-sm"
                    />
                    <input
                      required
                      placeholder="Unit Price"
                      value={poUnitPrice}
                      onChange={(e) => setPoUnitPrice(e.target.value)}
                      className="rounded-xl border border-purple-200 px-3 py-2 text-sm"
                    />
                  </div>
                </>
              )}
              <button
                type="submit"
                className="inline-flex items-center gap-2 rounded-xl bg-[#7000D8] px-4 py-2 text-sm font-semibold text-white"
              >
                <PlusCircle className="h-4 w-4" />
                Issue Purchase Order
              </button>
            </form>
          </SectionCard>
        </div>

        <SectionCard title="Requisitions & Purchase Orders" subtitle="Approve/reject SUBMITTED requisitions, receive partial/full GRNs, and record vendor returns">
          {loading ? (
            <p className="text-sm text-[#6B5B8E]">Loading procurement data...</p>
          ) : (
            <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
              <div className="space-y-2.5">
                <h3 className="text-sm font-semibold text-[#2E1065]">Purchase Requisitions</h3>
                {reqs.length === 0 ? (
                  <p className="text-xs text-[#6B5B8E]">No requisitions yet.</p>
                ) : (
                  reqs.map((r) => (
                    <div key={r.id} className="space-y-2 rounded-xl border border-purple-100 p-3">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <div>
                          <p className="text-sm font-semibold text-[#17132B]">
                            {field(r, "requisitionNumber", "requisition_number")} • {field(r, "departmentName", "department_name")}
                          </p>
                          <div className="mt-1 flex items-center gap-2">
                            <StatusPill status={r.status} />
                            <span className="text-xs text-[#6B5B8E]">
                              Est. INR {field(r, "estimatedTotal", "estimated_total")}
                            </span>
                          </div>
                        </div>
                        <div className="flex items-center gap-2">
                          {r.status === "SUBMITTED" && (
                            <>
                              <button
                                type="button"
                                onClick={() => void handleApproveReq(r.id)}
                                className="rounded-lg bg-emerald-600 px-3 py-1.5 text-xs font-semibold text-white"
                              >
                                Approve
                              </button>
                              <button
                                type="button"
                                onClick={() => {
                                  setRejectingReqId(rejectingReqId === r.id ? null : r.id);
                                  setRejectReason("");
                                }}
                                className="inline-flex items-center gap-1 rounded-lg bg-rose-600 px-3 py-1.5 text-xs font-semibold text-white"
                              >
                                <XCircle className="h-3.5 w-3.5" />
                                Reject
                              </button>
                            </>
                          )}
                          {r.status === "APPROVED" && (
                            <button
                              type="button"
                              onClick={() => handlePrefillPoFromReq(r)}
                              className="rounded-lg border border-purple-300 bg-purple-50 px-3 py-1.5 text-xs font-semibold text-[#4B0082]"
                            >
                              Use for PO
                            </button>
                          )}
                        </div>
                      </div>
                      {rejectingReqId === r.id && (
                        <div className="flex items-center gap-2 pt-1">
                          <input
                            type="text"
                            placeholder="Rejection reason (min 5 chars)"
                            value={rejectReason}
                            onChange={(e) => setRejectReason(e.target.value)}
                            className="flex-1 rounded-lg border border-rose-200 px-2.5 py-1 text-xs"
                          />
                          <button
                            type="button"
                            onClick={() => void handleRejectReq(r.id)}
                            className="rounded-lg bg-rose-700 px-3 py-1 text-xs font-semibold text-white"
                          >
                            Confirm Reject
                          </button>
                        </div>
                      )}
                    </div>
                  ))
                )}
              </div>

              <div className="space-y-2.5">
                <h3 className="text-sm font-semibold text-[#2E1065]">Purchase Orders (GRN & Returns)</h3>
                {orders.length === 0 ? (
                  <p className="text-xs text-[#6B5B8E]">No purchase orders issued yet.</p>
                ) : (
                  orders.map((po) => {
                    const lineItems = (field(po, "lineItems", "line_items") || []) as any[];
                    const hasReceivedItems = lineItems.some(
                      (li) => Number(field(li, "receivedQty", "received_qty") || 0) > Number(field(li, "returnedQty", "returned_qty") || 0),
                    );
                    return (
                      <div key={po.id} className="space-y-3 rounded-xl border border-purple-100 p-3">
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <div>
                            <p className="text-sm font-semibold text-[#17132B]">
                              {field(po, "poNumber", "po_number")} • {po.currency ?? "INR"} {field(po, "totalAmount", "total_amount")}
                            </p>
                            <StatusPill status={po.status} />
                          </div>
                          <div className="flex flex-wrap items-center gap-2">
                            {!["RECEIVED", "CANCELLED"].includes(po.status) && (
                              <>
                                <button
                                  type="button"
                                  onClick={() => openGrnPanel(po)}
                                  className="rounded-lg border border-purple-300 bg-purple-50 px-3 py-1.5 text-xs font-semibold text-[#4B0082]"
                                >
                                  Partial GRN
                                </button>
                                <button
                                  type="button"
                                  onClick={() => void handleReceiveFullOrder(po)}
                                  className="rounded-lg bg-[#7000D8] px-3 py-1.5 text-xs font-semibold text-white"
                                >
                                  Post Full GRN
                                </button>
                              </>
                            )}
                            {hasReceivedItems && (
                              <button
                                type="button"
                                onClick={() => openReturnPanel(po)}
                                className="inline-flex items-center gap-1 rounded-lg border border-amber-300 bg-amber-50 px-3 py-1.5 text-xs font-semibold text-amber-800"
                              >
                                <RotateCcw className="h-3.5 w-3.5" />
                                Return
                              </button>
                            )}
                          </div>
                        </div>

                        {lineItems.length > 0 && (
                          <div className="space-y-1 text-xs text-[#6B5B8E]">
                            {lineItems.map((li) => (
                              <div key={li.id} className="flex justify-between">
                                <span>{field(li, "itemName", "item_name")} ({field(li, "itemType", "item_type")})</span>
                                <span>
                                  Rec: {field(li, "receivedQty", "received_qty") ?? 0}/{field(li, "orderedQty", "ordered_qty") ?? 0}
                                  {Number(field(li, "returnedQty", "returned_qty") || 0) > 0 &&
                                    ` • Ret: ${field(li, "returnedQty", "returned_qty")}`}
                                </span>
                              </div>
                            ))}
                          </div>
                        )}

                        {activeGrnPoId === po.id && (
                          <div className="space-y-2 rounded-xl border border-purple-200 bg-purple-50/50 p-3 text-xs">
                            <p className="font-semibold text-[#2E1065]">Record Partial / Pharmacy GRN</p>
                            <select
                              aria-label="Target pharmacy dispensary"
                              value={grnPharmacyId}
                              onChange={(e) => setGrnPharmacyId(e.target.value)}
                              className="w-full rounded-lg border border-purple-200 bg-white px-2.5 py-1.5 text-xs"
                            >
                              <option value="">-- Hospital Stores (or select Owned Pharmacy) --</option>
                              {pharmacies.map((p) => (
                                <option key={p.id} value={p.id}>
                                  {p.name}
                                </option>
                              ))}
                            </select>
                            {lineItems.map((li) => (
                              <div key={li.id} className="grid grid-cols-4 items-center gap-2">
                                <span className="truncate font-medium">{field(li, "itemName", "item_name")}</span>
                                <input
                                  type="number"
                                  min={0}
                                  placeholder="Recv"
                                  value={grnQtys[li.id]?.received ?? 0}
                                  onChange={(e) =>
                                    setGrnQtys((prev) => ({
                                      ...prev,
                                      [li.id]: { ...prev[li.id], received: Number(e.target.value) },
                                    }))
                                  }
                                  className="rounded-lg border border-purple-200 bg-white px-2 py-1"
                                />
                                <input
                                  type="number"
                                  min={0}
                                  placeholder="Damaged"
                                  value={grnQtys[li.id]?.damaged ?? 0}
                                  onChange={(e) =>
                                    setGrnQtys((prev) => ({
                                      ...prev,
                                      [li.id]: { ...prev[li.id], damaged: Number(e.target.value) },
                                    }))
                                  }
                                  className="rounded-lg border border-purple-200 bg-white px-2 py-1"
                                />
                                <input
                                  type="text"
                                  placeholder="Batch #"
                                  value={grnQtys[li.id]?.batch ?? ""}
                                  onChange={(e) =>
                                    setGrnQtys((prev) => ({
                                      ...prev,
                                      [li.id]: { ...prev[li.id], batch: e.target.value },
                                    }))
                                  }
                                  className="rounded-lg border border-purple-200 bg-white px-2 py-1"
                                />
                              </div>
                            ))}
                            <input
                              type="text"
                              placeholder="Discrepancy notes (optional)"
                              value={grnNotes}
                              onChange={(e) => setGrnNotes(e.target.value)}
                              className="w-full rounded-lg border border-purple-200 bg-white px-2.5 py-1.5"
                            />
                            <div className="flex gap-2">
                              <button
                                type="button"
                                onClick={() => void handleSubmitGrn(po)}
                                className="rounded-lg bg-[#7000D8] px-3 py-1.5 font-semibold text-white"
                              >
                                Submit GRN
                              </button>
                              <button
                                type="button"
                                onClick={() => setActiveGrnPoId(null)}
                                className="rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-slate-600"
                              >
                                Cancel
                              </button>
                            </div>
                          </div>
                        )}

                        {activeReturnPoId === po.id && (
                          <div className="space-y-2 rounded-xl border border-amber-200 bg-amber-50/50 p-3 text-xs">
                            <p className="font-semibold text-amber-900">Record Vendor Purchase Return</p>
                            <div className="grid grid-cols-1 gap-2 sm:grid-cols-3">
                              <select
                                aria-label="PO Line Item to Return"
                                value={returnItemId}
                                onChange={(e) => setReturnItemId(e.target.value)}
                                className="rounded-lg border border-amber-200 bg-white px-2 py-1.5"
                              >
                                {lineItems.map((li) => (
                                  <option key={li.id} value={li.id}>
                                    {field(li, "itemName", "item_name")} (Rec {field(li, "receivedQty", "received_qty")})
                                  </option>
                                ))}
                              </select>
                              <input
                                type="number"
                                min={1}
                                value={returnQty}
                                onChange={(e) => setReturnQty(e.target.value)}
                                className="rounded-lg border border-amber-200 bg-white px-2 py-1.5"
                              />
                              <select
                                aria-label="Optional Linked GRN"
                                value={returnGrnId}
                                onChange={(e) => setReturnGrnId(e.target.value)}
                                className="rounded-lg border border-amber-200 bg-white px-2 py-1.5"
                              >
                                <option value="">-- Hospital Store / Any GRN --</option>
                                {grns
                                  .filter((g) => (g.purchaseOrderId || g.purchase_order_id) === po.id)
                                  .map((g) => (
                                    <option key={g.id} value={g.id}>
                                      {field(g, "grnNumber", "grn_number")}
                                    </option>
                                  ))}
                              </select>
                            </div>
                            <input
                              type="text"
                              placeholder="Return reason (e.g. Damaged sterile packaging, min 5 chars)"
                              value={returnReason}
                              onChange={(e) => setReturnReason(e.target.value)}
                              className="w-full rounded-lg border border-amber-200 bg-white px-2.5 py-1.5"
                            />
                            <div className="flex gap-2">
                              <button
                                type="button"
                                onClick={() => void handleSubmitReturn(po)}
                                className="rounded-lg bg-amber-600 px-3 py-1.5 font-semibold text-white"
                              >
                                Confirm Return
                              </button>
                              <button
                                type="button"
                                onClick={() => setActiveReturnPoId(null)}
                                className="rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-slate-600"
                              >
                                Cancel
                              </button>
                            </div>
                          </div>
                        )}
                      </div>
                    );
                  })
                )}
              </div>
            </div>
          )}
        </SectionCard>

        <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
          <SectionCard title="Hospital Store Stock Ledger" subtitle="Consumables & equipment inventory on hand">
            {storeStock.length === 0 ? (
              <p className="text-xs text-[#6B5B8E]">No hospital store stock items posted yet.</p>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead>
                    <tr className="border-b border-purple-100 text-[#6B5B8E]">
                      <th className="py-2 pr-3">Item</th>
                      <th className="py-2 pr-3">Type</th>
                      <th className="py-2 pr-3">On Hand</th>
                      <th className="py-2">Last Unit Cost</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-purple-50">
                    {storeStock.map((s) => (
                      <tr key={s.id}>
                        <td className="py-2 pr-3 font-medium text-[#17132B]">{field(s, "itemName", "item_name")}</td>
                        <td className="py-2 pr-3 text-[#6B5B8E]">{field(s, "itemType", "item_type")}</td>
                        <td className="py-2 pr-3 font-semibold text-[#4B0082]">{field(s, "quantityOnHand", "quantity_on_hand")}</td>
                        <td className="py-2">INR {field(s, "lastUnitCost", "last_unit_cost")}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </SectionCard>

          <SectionCard title="Dispensary Inventory & GRN/Return Log" subtitle="Inspect pharmacy stock or recent receipts/returns">
            <div className="space-y-4">
              <div className="space-y-2">
                <select
                  aria-label="Inspect Pharmacy Inventory"
                  value={selectedPharmacyView}
                  onChange={(e) => setSelectedPharmacyView(e.target.value)}
                  className="w-full rounded-xl border border-purple-200 px-3 py-2 text-xs"
                >
                  <option value="">-- Select Pharmacy Dispensary to Inspect Stock --</option>
                  {pharmacies.map((p) => (
                    <option key={p.id} value={p.id}>
                      {p.name}
                    </option>
                  ))}
                </select>
                {selectedPharmacyView && (
                  <div className="rounded-xl border border-purple-100 p-2.5 text-xs">
                    {pharmacyInventory.length === 0 ? (
                      <p className="text-[#6B5B8E]">No inventory items recorded in this pharmacy.</p>
                    ) : (
                      <ul className="space-y-1">
                        {pharmacyInventory.map((inv) => {
                          const medName = medicines.find((m) => m.id === inv.medicineId)?.name || inv.medicineId;
                          return (
                            <li key={inv.id} className="flex justify-between">
                              <span className="font-medium">{medName}</span>
                              <span className="font-semibold text-[#4B0082]">Qty: {inv.stockQuantity}</span>
                            </li>
                          );
                        })}
                      </ul>
                    )}
                  </div>
                )}
              </div>

              <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 text-xs">
                <div className="space-y-1.5">
                  <p className="font-semibold text-[#2E1065]">Recent GRNs ({grns.length})</p>
                  {grns.slice(0, 5).map((g) => (
                    <div key={g.id} className="rounded-lg border border-purple-100 p-2">
                      <p className="font-semibold">{field(g, "grnNumber", "grn_number")}</p>
                      <StatusPill status={field(g, "deliveryStatus", "delivery_status")} />
                    </div>
                  ))}
                </div>
                <div className="space-y-1.5">
                  <p className="font-semibold text-[#2E1065]">Recent Returns ({returns.length})</p>
                  {returns.slice(0, 5).map((ret) => (
                    <div key={ret.id} className="rounded-lg border border-amber-100 p-2">
                      <p className="font-semibold">{field(ret, "returnNumber", "return_number")}</p>
                      <p className="text-[#6B5B8E]">Credit: INR {field(ret, "creditExpectedAmount", "credit_expected_amount")}</p>
                    </div>
                  ))}
                </div>
              </div>
            </div>
          </SectionCard>
        </div>
      </div>
    </WorkspaceErrorBoundary>
  );
}
