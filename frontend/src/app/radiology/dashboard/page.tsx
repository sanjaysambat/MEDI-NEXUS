"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import {
  CheckCircle2,
  ClipboardCheck,
  Clock,
  Eye,
  Film,
  Layers,
  RefreshCw,
  Scan,
} from "lucide-react";
import {
  radiologyService,
  type ImagingStudy,
  type PacsBridgeStatus,
  type RadiologyMetrics,
} from "@/services/radiology.service";
import {
  PurpleRoundedBarChart,
  VioletDonutGauge,
  VioletProgressRow,
} from "@/components/charts/dashboard-visuals";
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

export default function RadiologyDashboardPage() {
  const [metrics, setMetrics] = useState<RadiologyMetrics>({
    totalStudies: 0,
    pendingInterpretation: 0,
    completedStudies: 0,
    awaitingVerification: 0,
    urgentRequests: 0,
    modalityBreakdown: { X_RAY: 0, CT: 0, MRI: 0, ULTRASOUND: 0, MAMMOGRAPHY: 0 },
    turnaroundTimeHours: null,
  });
  const [recentStudies, setRecentStudies] = useState<ImagingStudy[]>([]);
  const [pacsStatus, setPacsStatus] = useState<PacsBridgeStatus | null>(null);
  const [loading, setLoading] = useState(true);

  const loadData = useCallback(async () => {
    setLoading(true);
    try {
      const [m, studies] = await Promise.all([
        radiologyService.getDashboardMetrics(),
        radiologyService.listStudies({ limit: 15 }),
      ]);
      setMetrics(m);
      setRecentStudies(studies);
      setPacsStatus(radiologyService.getPacsIntegrationStatus());
    } catch {
      setRecentStudies([]);
      setPacsStatus(radiologyService.getPacsIntegrationStatus());
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  const studyColumns: TableColumn<ImagingStudy>[] = [
    {
      key: "fileName",
      header: "Imaging Study",
      sortValue: (s) => s.fileName || "",
      render: (s) => (
        <div>
          <p className="font-semibold text-slate-900">{s.fileName || `Study #${s.id.slice(0, 8)}`}</p>
          <p className="text-xs text-slate-500">{s.bodySite || "Body site unspecified"}</p>
        </div>
      ),
    },
    {
      key: "modality",
      header: "Modality",
      sortValue: (s) => s.modality,
      render: (s) => <StatusPill status={s.modality} tone="info" />,
    },
    {
      key: "status",
      header: "Workflow Status",
      sortValue: (s) => s.status,
      render: (s) => <StatusPill status={s.status} />,
    },
    {
      key: "action",
      header: "Viewer / Report",
      align: "right",
      render: (s) => (
        <div className="flex items-center justify-end gap-2">
          <Link
            href={`/radiology/reports?studyId=${s.id}`}
            className="rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-50 transition-all"
          >
            Report
          </Link>
          <Link
            href={`/radiology/viewer?studyId=${s.id}`}
            className="rounded-lg bg-gradient-to-r from-[#4B0082] to-[#7000D8] px-3 py-1.5 text-xs font-semibold text-white shadow-xs hover:brightness-110 transition-all"
          >
            Open Study
          </Link>
        </div>
      ),
    },
  ];

  const modalityEntries = Object.entries(metrics.modalityBreakdown);

  return (
    <WorkspaceErrorBoundary fallbackTitle="Diagnostic imaging workstation failed to load">
      <div className="space-y-6">
        <PageHeader
          eyebrow="Diagnostic Imaging & Interpretation"
          title="Diagnostic Imaging Command Center"
          subtitle="Modality reading worklist, encrypted imaging archive inspection, and structured clinician reporting."
          breadcrumbs={[
            { label: "Radiology Portal", href: "/radiology/dashboard" },
            { label: "Imaging Overview" },
          ]}
          actions={
            <>
              <button
                type="button"
                onClick={() => void loadData()}
                className="btn-secondary gap-1.5 text-xs"
              >
                <RefreshCw className="h-3.5 w-3.5" />
                Refresh Workload
              </button>
              <Link href="/radiology/worklist" className="btn-primary gap-1.5 text-xs">
                <Layers className="h-3.5 w-3.5" />
                Open Modality Worklist
              </Link>
            </>
          }
        />

        {/* PACS & Role RBAC Boundaries */}
        <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
          <BoundaryNotice
            tone="info"
            title="PACS / DICOMweb Telemetry Boundary Notice"
            message={
              pacsStatus?.disclaimer ||
              "External PACS / DICOM viewer not connected. Storage vault supports encrypted image payloads (PNG, JPEG, TIFF, DICOM .dcm), while live WADO-RS streaming and MPR remain unconfigured."
            }
          />
          <BoundaryNotice
            tone="warning"
            title="Diagnostic Sign-Off & DB Role Notice"
            message="PostgreSQL revision 0011 omits RADIOLOGIST from Role; backend imaging.py restricts study sign-off (POST /imaging/studies/{id}/review) to verified DOCTOR and SYSTEM_ADMIN credentials, and automated imaging AI remains disabled. Decision support only. Final interpretation remains the responsibility of the qualified clinician/radiologist."
          />
        </div>

        {/* Imaging Metrics Strip */}
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
          <KpiCard
            label="Total Studies"
            value={metrics.totalStudies}
            detail="Registered in encrypted archive"
            icon={Film}
            tone="info"
            href="/radiology/studies"
            loading={loading}
          />
          <KpiCard
            label="Pending Interpretation"
            value={metrics.pendingInterpretation}
            detail={`${metrics.awaitingVerification} awaiting clinician verification`}
            icon={Clock}
            tone={metrics.pendingInterpretation > 0 ? "warn" : "neutral"}
            href="/radiology/worklist"
            loading={loading}
          />
          <KpiCard
            label="Verified Reports"
            value={metrics.completedStudies}
            detail="Clinician-reviewed studies"
            icon={CheckCircle2}
            tone="ok"
            href="/radiology/reports"
            loading={loading}
          />
          <KpiCard
            label="Turnaround Time"
            value={metrics.turnaroundTimeHours != null ? `${metrics.turnaroundTimeHours}h` : "Unavailable"}
            detail="Calculated only from timestamped verified reviews"
            icon={Scan}
            tone="neutral"
            loading={loading}
          />
        </div>

        <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
          <div className="lg:col-span-8">
            <EnterpriseDataTable
              title="Diagnostic Imaging Worklist"
              subtitle="Live studies loaded from /api/v1/imaging/studies"
              rows={recentStudies}
              columns={studyColumns}
              rowKey={(s) => s.id}
              searchPlaceholder="Search studies by file, modality, or body site..."
              searchFilter={(s, q) =>
                (s.fileName || "").toLowerCase().includes(q) ||
                s.modality.toLowerCase().includes(q) ||
                (s.bodySite || "").toLowerCase().includes(q)
              }
              filterOptions={[
                { label: "X-Ray", value: "X_RAY" },
                { label: "CT", value: "CT" },
                { label: "MRI", value: "MRI" },
              ]}
              filterPredicate={(s, f) => s.modality === f}
              pageSize={6}
              loading={loading}
              emptyTitle="No imaging studies available."
              emptyBody="No imaging studies available. Upload studies through the imaging vault or review authorized patient requests."
            />
          </div>

          <div className="space-y-6 lg:col-span-4">
            <SectionCard title="Modality Distribution" subtitle="Encrypted imaging archive split">
              <div className="mb-4 flex items-center gap-4">
                <VioletDonutGauge
                  percentage={
                    metrics.totalStudies > 0
                      ? (metrics.completedStudies / metrics.totalStudies) * 100
                      : 0
                  }
                  centerValue={metrics.totalStudies}
                  centerLabel="Studies"
                  size={104}
                />
                <div className="flex-1 space-y-1.5 text-xs">
                  <p className="font-semibold text-[#17132B]">Archive Completion</p>
                  <p className="text-[#6B5F8D]">
                    {metrics.completedStudies} verified / {metrics.pendingInterpretation} pending review
                  </p>
                </div>
              </div>
              <div className="space-y-2.5 text-xs">
                {modalityEntries.map(([mod, count]) => (
                  <VioletProgressRow
                    key={mod}
                    label={mod.replaceAll("_", " ")}
                    valueLabel={count}
                    percentage={
                      metrics.totalStudies > 0 ? (count / metrics.totalStudies) * 100 : 0
                    }
                  />
                ))}
              </div>
            </SectionCard>

            <SectionCard title="Modality Volume Breakdown" subtitle="Live study count per modality">
              <PurpleRoundedBarChart
                data={modalityEntries.map(([mod, count]) => ({
                  name: mod.replaceAll("_", " ").slice(0, 6),
                  value: count,
                }))}
                valueLabel="Studies"
                heightClass="h-44"
              />
            </SectionCard>

            <SectionCard title="Radiology Workstation Actions">
              <div className="grid grid-cols-1 gap-2 text-xs">
                <Link
                  href="/radiology/viewer"
                  className="flex items-center justify-between rounded-xl border border-[#C8A2FF] bg-[#F4ECFF] px-3 py-2.5 font-semibold text-[#4B0082] hover:bg-[#EDE2FF] transition-colors"
                >
                  <span className="flex items-center gap-2">
                    <Eye className="h-4 w-4 text-[#7000D8]" />
                    Study Archive Viewer
                  </span>
                </Link>
                <Link
                  href="/radiology/reports"
                  className="flex items-center justify-between rounded-xl border border-[#EDE2FF] bg-white/85 px-3 py-2.5 font-medium text-[#17132B] hover:bg-[#FAF6FF] transition-colors"
                >
                  <span className="flex items-center gap-2">
                    <ClipboardCheck className="h-4 w-4 text-[#7000D8]" />
                    Structured Reporting
                  </span>
                </Link>
                <Link
                  href="/radiology/quality"
                  className="flex items-center justify-between rounded-xl border border-[#EDE2FF] bg-white/85 px-3 py-2.5 font-medium text-[#17132B] hover:bg-[#FAF6FF] transition-colors"
                >
                  <span className="flex items-center gap-2">
                    <Scan className="h-4 w-4 text-[#9400FF]" />
                    AI Safety &amp; QA Disclosure
                  </span>
                </Link>
              </div>
            </SectionCard>
          </div>
        </div>
      </div>
    </WorkspaceErrorBoundary>
  );
}
