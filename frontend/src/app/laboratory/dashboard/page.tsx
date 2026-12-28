"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Activity,
  BarChart3,
  BookOpen,
  CheckCircle2,
  Clock,
  Download,
  FileCheck,
  FlaskConical,
  Plus,
  RefreshCw,
  ShieldAlert,
  ShieldCheck,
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
  PurpleRoundedBarChart,
  VioletDonutGauge,
  VioletProgressRow,
} from "@/components/charts/dashboard-visuals";
import { isRolesAuthorizedForRoute } from "@/constants/roles";
import { isDevDemoAllowed, isStagingQaAllowed } from "@/lib/session-cookie";
import { useAuthStore } from "@/store/auth-store";
import { analyticsService } from "@/services/analytics.service";
import {
  laboratoryService,
  type LabOrder,
  type LabTest,
} from "@/services/laboratory.service";

type ResultFormValues = Record<
  string,
  { resultValue: string; unit: string; referenceRange: string; status: string }
>;

function LaboratoryDashboardContent() {
  const router = useRouter();
  const session = useAuthStore((state) => state.session);
  const queryClient = useQueryClient();

  const [statusFilter, setStatusFilter] = useState<string>("all");
  const [selectedOrder, setSelectedOrder] = useState<LabOrder | null>(null);
  const [resultForms, setResultForms] = useState<ResultFormValues>({});
  const [validationError, setValidationError] = useState<string | null>(null);
  const [actionSuccess, setActionSuccess] = useState<string | null>(null);
  const [isDownloadingPdf, setIsDownloadingPdf] = useState(false);

  // Test Catalogue form state
  const [showAddTest, setShowAddTest] = useState(false);
  const [newTestLabId, setNewTestLabId] = useState("");
  const [newTestName, setNewTestName] = useState("");
  const [newTestCode, setNewTestCode] = useState("");
  const [newTestPrice, setNewTestPrice] = useState("");
  const [newTestDesc, setNewTestDesc] = useState("");

  const isAuthorized = Boolean(
    session?.user &&
      isRolesAuthorizedForRoute(session.user.roles, session.user.role, "/laboratory", {
        allowFrontendOnlyRoles: Boolean(session.user.isDemo && isDevDemoAllowed()),
        allowQaUnified: Boolean(session.user.qaUnified && isStagingQaAllowed()),
      }),
  );

  useEffect(() => {
    if (!session) {
      router.replace("/login");
    }
  }, [session, router]);

  const ordersQuery = useQuery({
    queryKey: ["laboratory-orders", statusFilter],
    queryFn: () =>
      laboratoryService.listOrders(
        statusFilter === "all" ? undefined : { status: statusFilter },
      ),
    enabled: Boolean(isAuthorized),
    staleTime: 10_000,
  });

  const analyticsQuery = useQuery({
    queryKey: ["laboratory-analytics-summary"],
    queryFn: () => analyticsService.laboratoryAnalytics().catch(() => null),
    enabled: Boolean(isAuthorized),
    staleTime: 30_000,
  });

  const labsQuery = useQuery({
    queryKey: ["laboratory-facilities-directory"],
    queryFn: () => laboratoryService.list({ limit: 50 }).catch(() => []),
    enabled: Boolean(isAuthorized),
    staleTime: 60_000,
  });

  const catalogueQuery = useQuery({
    queryKey: ["laboratory-test-catalogue"],
    queryFn: () => laboratoryService.searchLabTests({ limit: 50 }).catch(() => []),
    enabled: Boolean(isAuthorized),
    staleTime: 60_000,
  });

  const reportMetadataQuery = useQuery({
    queryKey: ["laboratory-dashboard-order-report", selectedOrder?.id],
    queryFn: () => laboratoryService.getOrderReportMetadata(selectedOrder!.id).catch(() => null),
    enabled: Boolean(isAuthorized && selectedOrder && selectedOrder.status === "completed"),
    retry: false,
  });

  useEffect(() => {
    if (labsQuery.data && labsQuery.data.length > 0 && !newTestLabId) {
      setNewTestLabId(labsQuery.data[0].id);
    }
  }, [labsQuery.data, newTestLabId]);

  const statusMutation = useMutation({
    mutationFn: ({ orderId, status }: { orderId: string; status: string }) =>
      laboratoryService.updateOrderStatus(orderId, status),
    onSuccess: (updatedOrder) => {
      void queryClient.invalidateQueries({ queryKey: ["laboratory-orders"] });
      void queryClient.invalidateQueries({ queryKey: ["laboratory-analytics-summary"] });
      setSelectedOrder(updatedOrder);
      setActionSuccess(`Order status updated to '${updatedOrder.status}'.`);
      setValidationError(null);
    },
    onError: (err: Error) => {
      setValidationError(err.message || "Failed to update order status.");
    },
  });

  const resultsMutation = useMutation({
    mutationFn: ({
      orderId,
      results,
    }: {
      orderId: string;
      results: Array<{
        resultId: string;
        resultValue?: string;
        unit?: string;
        referenceRange?: string;
        status?: string;
      }>;
    }) => laboratoryService.enterResults(orderId, results),
    onSuccess: (updatedOrder) => {
      void queryClient.invalidateQueries({ queryKey: ["laboratory-orders"] });
      void queryClient.invalidateQueries({ queryKey: ["laboratory-analytics-summary"] });
      setSelectedOrder(updatedOrder);
      setActionSuccess("Lab test results recorded to diagnostic order.");
      setValidationError(null);
    },
    onError: (err: Error) => {
      setValidationError(err.message || "Failed to record lab test results.");
    },
  });

  const createTestMutation = useMutation({
    mutationFn: () =>
      laboratoryService.createLabTest(newTestLabId, {
        name: newTestName,
        code: newTestCode || undefined,
        description: newTestDesc || undefined,
        price: newTestPrice ? Number(newTestPrice) : undefined,
      }),
    onSuccess: (created) => {
      void queryClient.invalidateQueries({ queryKey: ["laboratory-test-catalogue"] });
      setActionSuccess(`Test '${created.name}' added to laboratory catalogue.`);
      setValidationError(null);
      setNewTestName("");
      setNewTestCode("");
      setNewTestPrice("");
      setNewTestDesc("");
      setShowAddTest(false);
    },
    onError: (err: Error) => {
      setValidationError(err.message || "Failed to add diagnostic test.");
    },
  });

  useEffect(() => {
    if (selectedOrder) {
      const initial: ResultFormValues = {};
      for (const res of selectedOrder.results) {
        initial[res.id] = {
          resultValue: res.resultValue || res.result_value || "",
          unit: res.unit || "",
          referenceRange: res.referenceRange || res.reference_range || "",
          status: res.status || "completed",
        };
      }
      setResultForms(initial);
      setValidationError(null);
      setActionSuccess(null);
    }
  }, [selectedOrder]);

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
            The Laboratory Staff Portal is restricted to authorized laboratory technicians and administrators.
          </p>
          <Button onClick={() => router.push("/unauthorized?from=/laboratory")} variant="primary">
            Return
          </Button>
        </div>
      </main>
    );
  }

  const orders = ordersQuery.data ?? [];
  const analytics = analyticsQuery.data;
  const laboratories = labsQuery.data ?? [];
  const catalogue = catalogueQuery.data ?? [];

  const totalCount = analytics?.orders_total ?? orders.length;
  const orderedCount =
    analytics?.orders_by_status?.ORDERED ??
    orders.filter((o) => o.status === "ordered").length;
  const inProgressCount =
    analytics?.orders_by_status?.IN_PROGRESS ??
    orders.filter((o) => o.status === "in_progress").length;
  const completedCount =
    analytics?.orders_by_status?.COMPLETED ??
    orders.filter((o) => o.status === "completed").length;
  const reportsPublishedCount = analytics?.reports_total ?? 0;

  const handleSaveResults = (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedOrder) return;

    const payload = selectedOrder.results.map((res) => {
      const f = resultForms[res.id];
      return {
        resultId: res.id,
        resultValue: f?.resultValue ?? "",
        unit: f?.unit || undefined,
        referenceRange: f?.referenceRange || undefined,
        status: f?.status || "completed",
      };
    });

    resultsMutation.mutate({ orderId: selectedOrder.id, results: payload });
  };

  const handleAdvanceStatus = (targetStatus: string) => {
    if (!selectedOrder) return;
    setValidationError(null);
    setActionSuccess(null);

    if (targetStatus === "completed") {
      const hasMissingValues = selectedOrder.results.some((r) => {
        const val = resultForms[r.id]?.resultValue || r.resultValue;
        return !val || val.trim().length === 0;
      });
      if (hasMissingValues) {
        setValidationError(
          "All test result values must be recorded before marking an order as completed.",
        );
        return;
      }
    }

    statusMutation.mutate({ orderId: selectedOrder.id, status: targetStatus });
  };

  const handleDownloadPdf = async (orderId: string) => {
    try {
      setIsDownloadingPdf(true);
      setValidationError(null);
      const { blob, filename } = await laboratoryService.downloadOrderReportPdf(orderId);
      laboratoryService.triggerPdfBrowserDownload(blob, filename);
    } catch (err: any) {
      setValidationError(
        err.message || "PDF report is not finalized yet. Complete verification in Results & Verification.",
      );
    } finally {
      setIsDownloadingPdf(false);
    }
  };

  const orderColumns: TableColumn<LabOrder>[] = [
    {
      key: "id",
      header: "Order / Facility",
      sortValue: (o) => o.laboratoryName || o.id,
      render: (order) => (
        <div>
          <p className="font-semibold text-slate-900">
            {order.laboratoryName || order.laboratory_name || "Laboratory Facility"}
          </p>
          <p className="text-xs font-mono text-slate-500">
            #{order.id.slice(0, 8)} · Pt {(order.patientId || order.patient_id || "").slice(0, 8)}
          </p>
        </div>
      ),
    },
    {
      key: "tests",
      header: "Panel Tests",
      sortValue: (o) => o.results.length,
      render: (order) => (
        <div>
          <span className="font-semibold text-slate-900">
            {order.results.length} test{order.results.length === 1 ? "" : "s"}
          </span>
          {order.results[0]?.testName && (
            <p className="text-xs text-slate-500 truncate max-w-[200px]">
              {order.results.map((r) => r.testName).filter(Boolean).join(", ")}
            </p>
          )}
        </div>
      ),
    },
    {
      key: "status",
      header: "Status",
      sortValue: (o) => o.status,
      render: (order) => {
        const tone =
          order.status === "completed"
            ? "ok"
            : order.status === "in_progress"
              ? "info"
              : order.status === "cancelled"
                ? "danger"
                : "warn";
        return <StatusPill tone={tone} status={order.status} />;
      },
    },
    {
      key: "date",
      header: "Logged",
      sortValue: (o) => o.createdAt || "",
      render: (order) => (
        <span className="text-xs text-slate-600 tabular-nums">
          {order.createdAt ? new Date(order.createdAt).toLocaleDateString() : "Recent"}
        </span>
      ),
    },
    {
      key: "action",
      header: "Inspect",
      align: "right",
      render: (order) => (
        <Button
          size="sm"
          variant={selectedOrder?.id === order.id ? "primary" : "secondary"}
          onClick={() => setSelectedOrder(order)}
        >
          {selectedOrder?.id === order.id ? "Active" : "Open"}
        </Button>
      ),
    },
  ];

  const catalogueColumns: TableColumn<LabTest>[] = [
    {
      key: "name",
      header: "Test / Panel Name",
      sortValue: (t) => t.name,
      render: (test) => (
        <div>
          <p className="font-semibold text-slate-900">{test.name}</p>
          {test.description && (
            <p className="text-xs text-slate-500 truncate max-w-xs">{test.description}</p>
          )}
        </div>
      ),
    },
    {
      key: "code",
      header: "Code",
      sortValue: (t) => t.code || "",
      render: (test) => (
        <span className="font-mono text-xs text-slate-700">{test.code || "—"}</span>
      ),
    },
    {
      key: "price",
      header: "Standard Fee",
      align: "right",
      sortValue: (t) => t.price ?? 0,
      render: (test) => (
        <span className="font-semibold text-slate-900 tabular-nums">
          {test.price != null ? `$${Number(test.price).toFixed(2)}` : "Configured per facility"}
        </span>
      ),
    },
  ];

  return (
    <div className="mx-auto max-w-7xl space-y-6 pb-16">
      <PageHeader
        eyebrow="Diagnostic Services · Staff Command"
        title="Laboratory Operations & Result Verification"
        subtitle={`Operator: ${session.user.fullName} (${session.user.role}). Manage diagnostic orders, record verified analyte findings, maintain the test catalogue, and release signed PDF EHR reports.`}
        breadcrumbs={[
          { label: "Workspace", href: "/laboratory" },
          { label: "Laboratory Dashboard" },
        ]}
        actions={
          <div className="flex flex-wrap items-center gap-2">
            <Link
              href="/laboratory/specimens"
              className="inline-flex items-center gap-1.5 rounded-xl border border-purple-200 bg-white/90 px-3.5 py-2 text-xs font-semibold text-[#2E1065] hover:bg-purple-50"
            >
              <Activity className="h-3.5 w-3.5 text-[#7000D8]" />
              Specimen Intake
            </Link>
            <Link
              href="/laboratory/results"
              className="inline-flex items-center gap-1.5 rounded-xl bg-gradient-to-r from-[#5B0BA3] via-[#7000D8] to-[#9400FF] px-3.5 py-2 text-xs font-semibold text-white shadow-[0_6px_16px_rgba(112,0,216,0.28)] hover:brightness-105"
            >
              <ShieldCheck className="h-3.5 w-3.5" />
              Results & Signed PDFs
            </Link>
            <Button
              variant="secondary"
              size="sm"
              onClick={() => {
                void ordersQuery.refetch();
                void analyticsQuery.refetch();
                void catalogueQuery.refetch();
              }}
              isLoading={ordersQuery.isFetching}
            >
              <RefreshCw className="mr-1.5 h-3.5 w-3.5" /> Refresh
            </Button>
          </div>
        }
      />

      {/* Metrics Row */}
      <section aria-label="Laboratory metrics" className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <KpiCard
          label="Total Diagnostic Orders"
          value={totalCount}
          detail="Persisted diagnostic orders"
          icon={FlaskConical}
          tone="info"
          loading={ordersQuery.isLoading}
          href="/laboratory/orders"
        />
        <KpiCard
          label="Ordered / Sample Pending"
          value={orderedCount}
          detail="Awaiting specimen intake"
          icon={Clock}
          tone={orderedCount > 0 ? "warn" : "neutral"}
          loading={ordersQuery.isLoading}
          href="/laboratory/specimens"
        />
        <KpiCard
          label="In Bench Analysis"
          value={inProgressCount}
          detail="Specimens in bench testing"
          icon={Activity}
          tone="info"
          loading={ordersQuery.isLoading}
        />
        <KpiCard
          label="Completed & Published Reports"
          value={completedCount}
          detail={`${reportsPublishedCount} verified in EHR`}
          icon={FileCheck}
          tone="ok"
          loading={ordersQuery.isLoading}
          href="/laboratory/results"
        />
      </section>

      {/* Main Split Workspace */}
      <div className="grid gap-6 xl:grid-cols-12">
        <div className="xl:col-span-7">
          <EnterpriseDataTable
            title="Diagnostic Orders Queue"
            subtitle="Open any order to update workflow status, record analytes, or download finalized reports."
            rows={orders}
            columns={orderColumns}
            rowKey={(o) => o.id}
            loading={ordersQuery.isLoading}
            error={ordersQuery.isError}
            onRetry={() => ordersQuery.refetch()}
            emptyTitle="No laboratory orders found"
            emptyBody={
              statusFilter === "all"
                ? "There are currently no laboratory orders in the database."
                : `No orders currently match status '${statusFilter}'.`
            }
            searchFilter={(o, q) =>
              o.id.toLowerCase().includes(q) ||
              (o.laboratoryName || "").toLowerCase().includes(q) ||
              (o.patientId || o.patient_id || "").toLowerCase().includes(q) ||
              o.results.some((r) => (r.testName || "").toLowerCase().includes(q))
            }
            searchPlaceholder="Search order ID, facility, patient, test name..."
            headerActions={
              <div className="flex items-center rounded-xl bg-purple-100/75 p-1 text-xs font-semibold">
                {["all", "ordered", "in_progress", "completed"].map((tab) => (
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
                    {tab === "all" ? "All" : tab.replace("_", " ").toUpperCase()}
                  </button>
                ))}
              </div>
            }
            pageSize={6}
          />
        </div>

        {/* Right Column: Order Workbench */}
        <div className="xl:col-span-5">
          <SectionCard
            title={selectedOrder ? `Order #${selectedOrder.id.slice(0, 8).toUpperCase()}` : "Order Workbench"}
            subtitle={
              selectedOrder
                ? selectedOrder.laboratoryName || "Diagnostic Analysis & Verification"
                : "Choose an order from the queue to inspect analytes, transition workflow state, or download verified PDFs."
            }
            actions={
              selectedOrder ? (
                <button
                  type="button"
                  onClick={() => setSelectedOrder(null)}
                  className="rounded-lg p-1 text-slate-400 hover:bg-slate-100 hover:text-slate-600"
                  aria-label="Close order workbench"
                >
                  <XCircle className="h-5 w-5" />
                </button>
              ) : undefined
            }
          >
            {!selectedOrder ? (
              <div className="py-12 text-center">
                <span className="mx-auto grid h-12 w-12 place-items-center rounded-full bg-slate-100 text-slate-400">
                  <FlaskConical className="h-6 w-6" />
                </span>
                <p className="mt-3 text-sm font-semibold text-slate-900">No Order Selected</p>
                <p className="mt-1 text-xs text-slate-500">
                  Click Open on any diagnostic order row to record findings or release a report.
                </p>
              </div>
            ) : (
              <div className="space-y-4">
                <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-slate-200 bg-slate-50/70 p-3 text-xs">
                  <StatusPill
                    tone={selectedOrder.status === "completed" ? "ok" : "info"}
                    status={selectedOrder.status}
                  />
                  <span className="font-mono text-slate-500">
                    Pt: {selectedOrder.patientId || selectedOrder.patient_id}
                  </span>
                </div>

                {validationError && (
                  <div className="rounded-xl border border-red-200 bg-red-50 p-3 text-xs text-red-700">
                    <strong>Validation Error:</strong> {validationError}
                  </div>
                )}
                {actionSuccess && (
                  <div className="rounded-xl border border-emerald-200 bg-emerald-50 p-3 text-xs text-emerald-700">
                    <strong>Success:</strong> {actionSuccess}
                  </div>
                )}

                <div className="rounded-xl bg-slate-50 p-3.5 border border-slate-200/80">
                  <p className="text-[11px] font-bold uppercase tracking-wider text-slate-500">
                    Workflow Transitions
                  </p>
                  <div className="mt-2 flex flex-wrap gap-2">
                    {selectedOrder.status === "ordered" && (
                      <Button
                        size="sm"
                        variant="primary"
                        onClick={() => handleAdvanceStatus("in_progress")}
                        isLoading={statusMutation.isPending}
                      >
                        Start Processing (In Progress)
                      </Button>
                    )}

                    {selectedOrder.status === "in_progress" && (
                      <Button
                        size="sm"
                        variant="primary"
                        onClick={() => handleAdvanceStatus("completed")}
                        isLoading={statusMutation.isPending}
                      >
                        <CheckCircle2 className="mr-1.5 h-4 w-4" /> Mark Order Completed
                      </Button>
                    )}

                    {["ordered", "in_progress"].includes(selectedOrder.status) && (
                      <Button
                        size="sm"
                        variant="ghost"
                        className="text-red-600 hover:bg-red-50"
                        onClick={() => handleAdvanceStatus("cancelled")}
                        isLoading={statusMutation.isPending}
                      >
                        Cancel Order
                      </Button>
                    )}

                    {selectedOrder.status === "completed" && (
                      <div className="flex flex-wrap items-center gap-2">
                        <Button
                          size="sm"
                          variant="primary"
                          onClick={() => handleDownloadPdf(selectedOrder.id)}
                          isLoading={isDownloadingPdf}
                        >
                          <Download className="mr-1.5 h-3.5 w-3.5" />
                          {reportMetadataQuery.data?.pdfAvailable
                            ? "Download Sealed PDF"
                            : "Download Report PDF"}
                        </Button>
                        <Link
                          href="/laboratory/results"
                          className="inline-flex items-center gap-1 rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-50"
                        >
                          Verify Seal & Finalize
                        </Link>
                      </div>
                    )}

                    {selectedOrder.status === "cancelled" && (
                      <p className="text-xs font-medium text-slate-500">
                        Cancelled order — further status transitions are locked.
                      </p>
                    )}
                  </div>
                </div>

                <form onSubmit={handleSaveResults} className="space-y-3">
                  <div className="flex items-center justify-between">
                    <h4 className="text-sm font-semibold text-slate-900">
                      Test Results ({selectedOrder.results.length})
                    </h4>
                    {selectedOrder.status !== "cancelled" && (
                      <Button
                        type="submit"
                        size="sm"
                        variant="secondary"
                        isLoading={resultsMutation.isPending}
                      >
                        Save Results
                      </Button>
                    )}
                  </div>

                  <div className="space-y-3 max-h-[380px] overflow-y-auto pr-1">
                    {selectedOrder.results.map((res) => {
                      const form = resultForms[res.id] || {
                        resultValue: "",
                        unit: "",
                        referenceRange: "",
                        status: "completed",
                      };

                      return (
                        <div
                          key={res.id}
                          className="rounded-xl border border-slate-200 bg-slate-50/50 p-3 space-y-2.5"
                        >
                          <div className="flex items-center justify-between gap-2">
                            <span className="text-xs font-bold text-slate-900">
                              {res.testName || "Laboratory Test"}
                            </span>
                            <StatusPill
                              tone={res.status === "completed" ? "ok" : "neutral"}
                              status={res.status}
                            />
                          </div>

                          <div className="grid gap-2 sm:grid-cols-3">
                            <div>
                              <label className="text-[11px] font-semibold text-slate-600">
                                Result Value *
                              </label>
                              <input
                                type="text"
                                disabled={selectedOrder.status === "cancelled"}
                                value={form.resultValue}
                                onChange={(e) =>
                                  setResultForms({
                                    ...resultForms,
                                    [res.id]: { ...form, resultValue: e.target.value },
                                  })
                                }
                                placeholder="e.g. 13.5"
                                className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs text-slate-900 focus:border-sky-500 focus:outline-none"
                              />
                            </div>
                            <div>
                              <label className="text-[11px] font-semibold text-slate-600">Unit</label>
                              <input
                                type="text"
                                disabled={selectedOrder.status === "cancelled"}
                                value={form.unit}
                                onChange={(e) =>
                                  setResultForms({
                                    ...resultForms,
                                    [res.id]: { ...form, unit: e.target.value },
                                  })
                                }
                                placeholder="e.g. g/dL"
                                className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs text-slate-900 focus:border-sky-500 focus:outline-none"
                              />
                            </div>
                            <div>
                              <label className="text-[11px] font-semibold text-slate-600">
                                Reference Range
                              </label>
                              <input
                                type="text"
                                disabled={selectedOrder.status === "cancelled"}
                                value={form.referenceRange}
                                onChange={(e) =>
                                  setResultForms({
                                    ...resultForms,
                                    [res.id]: { ...form, referenceRange: e.target.value },
                                  })
                                }
                                placeholder="e.g. 12.0 - 15.5"
                                className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs text-slate-900 focus:border-sky-500 focus:outline-none"
                              />
                            </div>
                          </div>
                        </div>
                      );
                    })}
                  </div>
                </form>
              </div>
            )}
          </SectionCard>
        </div>
      </div>

      {/* Diagnostic Test Catalogue & Facility Analytics */}
      <div className="grid gap-6 lg:grid-cols-12">
        <div className="lg:col-span-8 space-y-4">
          {showAddTest && (
            <SectionCard
              title="Add Diagnostic Test to Catalogue"
              subtitle="Persist a new panel entry to PostgreSQL via POST /api/v1/laboratories/{id}/tests."
            >
              <form
                onSubmit={(e) => {
                  e.preventDefault();
                  if (newTestLabId && newTestName.trim()) {
                    createTestMutation.mutate();
                  }
                }}
                className="space-y-3"
              >
                <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
                  <div>
                    <label className="text-[11px] font-semibold text-slate-700">Facility</label>
                    <select
                      value={newTestLabId}
                      onChange={(e) => setNewTestLabId(e.target.value)}
                      className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs"
                    >
                      {laboratories.map((lab) => (
                        <option key={lab.id} value={lab.id}>
                          {lab.name}
                        </option>
                      ))}
                    </select>
                  </div>
                  <div>
                    <label className="text-[11px] font-semibold text-slate-700">Test Name *</label>
                    <input
                      type="text"
                      required
                      minLength={2}
                      value={newTestName}
                      onChange={(e) => setNewTestName(e.target.value)}
                      placeholder="Complete Blood Count"
                      className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs"
                    />
                  </div>
                  <div>
                    <label className="text-[11px] font-semibold text-slate-700">LOINC / Code</label>
                    <input
                      type="text"
                      value={newTestCode}
                      onChange={(e) => setNewTestCode(e.target.value)}
                      placeholder="CBC-01"
                      className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs"
                    />
                  </div>
                  <div>
                    <label className="text-[11px] font-semibold text-slate-700">Standard Fee ($)</label>
                    <input
                      type="number"
                      min="0"
                      step="0.01"
                      value={newTestPrice}
                      onChange={(e) => setNewTestPrice(e.target.value)}
                      placeholder="35.00"
                      className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs"
                    />
                  </div>
                </div>
                <div className="flex flex-col sm:flex-row gap-2">
                  <input
                    type="text"
                    value={newTestDesc}
                    onChange={(e) => setNewTestDesc(e.target.value)}
                    placeholder="Preparation notes or diagnostic indications..."
                    className="flex-1 rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs"
                  />
                  <Button
                    type="submit"
                    size="sm"
                    variant="primary"
                    isLoading={createTestMutation.isPending}
                  >
                    Save Test
                  </Button>
                </div>
              </form>
            </SectionCard>
          )}

          <EnterpriseDataTable
            title="Diagnostic Test Catalogue & Formulary"
            subtitle="Live tests exposed by registered diagnostic laboratories (GET /api/v1/laboratories/tests)."
            rows={catalogue}
            columns={catalogueColumns}
            rowKey={(t) => t.id}
            loading={catalogueQuery.isLoading}
            searchFilter={(t, q) =>
              t.name.toLowerCase().includes(q) || (t.code || "").toLowerCase().includes(q)
            }
            searchPlaceholder="Filter test name or code..."
            emptyTitle="No catalogue tests registered"
            emptyBody="Registered laboratory panels will appear here once added."
            headerActions={
              laboratories.length > 0 ? (
                <Button
                  size="sm"
                  variant={showAddTest ? "ghost" : "secondary"}
                  onClick={() => setShowAddTest((v) => !v)}
                >
                  <Plus className="mr-1.5 h-3.5 w-3.5" />
                  {showAddTest ? "Cancel" : "Add Catalogue Test"}
                </Button>
              ) : undefined
            }
            pageSize={5}
          />
        </div>

        <div className="lg:col-span-4 space-y-6">
          <SectionCard
            title="Accredited Facilities & Analytics"
            subtitle="Persisted diagnostic workload breakdown from /api/v1/analytics/laboratory."
            actions={<BarChart3 className="h-4 w-4 text-[#7000D8]" />}
          >
            <div className="space-y-4 text-xs">
              <div className="flex items-center justify-between gap-4 rounded-xl border border-purple-100 bg-[#FAF7FF] p-3">
                <VioletDonutGauge
                  percentage={totalCount > 0 ? Math.round((completedCount / totalCount) * 100) : 0}
                  centerValue={totalCount}
                  centerLabel="Orders"
                  size={92}
                />
                <div className="flex-1 space-y-1.5">
                  <div className="flex items-center justify-between">
                    <span className="text-[#5F5282]">Laboratories</span>
                    <span className="font-bold text-[#17132B] tabular-nums">{laboratories.length}</span>
                  </div>
                  <div className="flex items-center justify-between">
                    <span className="text-[#5F5282]">Catalogue Panels</span>
                    <span className="font-bold text-[#17132B] tabular-nums">{catalogue.length}</span>
                  </div>
                  <div className="flex items-center justify-between">
                    <span className="text-[#5F5282]">Reports Issued</span>
                    <span className="font-bold text-[#17132B] tabular-nums">{reportsPublishedCount}</span>
                  </div>
                </div>
              </div>

              <PurpleRoundedBarChart
                heightClass="h-36"
                valueLabel="Orders"
                data={[
                  { name: "Ordered", value: orderedCount },
                  { name: "Testing", value: inProgressCount },
                  { name: "Done", value: completedCount },
                ]}
              />

              {analytics?.orders_by_status &&
                Object.entries(analytics.orders_by_status).map(([key, count]) => (
                  <VioletProgressRow
                    key={key}
                    label={key.replace("_", " ")}
                    valueLabel={count}
                    percentage={Math.round((count / Math.max(totalCount, 1)) * 100)}
                  />
                ))}
            </div>
          </SectionCard>

          <BoundaryNotice
            tone="warning"
            title="External LIS & Cryptographic Seal Boundaries"
            message="Automated HL7/ASTM bench analyzer interfaces are not connected (Integration Deferred) — specimen intake and analyte measurements are entered manually via API v2. Finalized PDF reports carry server-generated SHA-256 + HMAC-SHA256 integrity seals rather than external X.509 CA PKI hardware tokens, and reagent/consumable inventory tables are not present in PostgreSQL."
            action={
              <Link
                href="/laboratory/results"
                className="inline-flex items-center gap-1 text-xs font-semibold text-amber-950 underline"
              >
                <BookOpen className="h-3.5 w-3.5" />
                Inspect Signed PDF Verification
              </Link>
            }
          />
        </div>
      </div>
    </div>
  );
}

export default function LaboratoryDashboard() {
  return (
    <WorkspaceErrorBoundary fallbackTitle="Laboratory Operations encountered an unexpected error">
      <LaboratoryDashboardContent />
    </WorkspaceErrorBoundary>
  );
}
