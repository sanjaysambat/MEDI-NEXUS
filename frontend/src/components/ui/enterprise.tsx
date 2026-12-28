"use client";

import React, { useMemo, useState } from "react";
import Link from "next/link";
import {
  AlertTriangle,
  ArrowDownUp,
  ChevronLeft,
  ChevronRight,
  Info,
  Search,
  ShieldAlert,
} from "lucide-react";
import { cn } from "@/lib/utils";
import { ELEVATION, RADII, TYPOGRAPHY } from "@/styles/design-tokens";
import { EmptyState, ErrorState } from "@/components/ui/states";
import { StatusBadge, toneFor, type Tone } from "@/components/ui/badge";

export interface BreadcrumbItem {
  label: string;
  href?: string;
}

export function PageHeader({
  title,
  subtitle,
  eyebrow,
  breadcrumbs,
  actions,
  className,
}: {
  title: string;
  subtitle?: string;
  eyebrow?: string;
  breadcrumbs?: BreadcrumbItem[];
  actions?: React.ReactNode;
  className?: string;
}) {
  return (
    <header
      className={cn(
        "flex flex-col gap-3 rounded-2xl border border-purple-200/80 bg-white/85 px-5 py-5 backdrop-blur-md shadow-[0_8px_28px_rgba(112,0,216,0.06)] sm:flex-row sm:items-center sm:justify-between",
        className,
      )}
    >
      <div className="min-w-0 space-y-1.5">
        {breadcrumbs && breadcrumbs.length > 0 && (
          <nav
            aria-label="Breadcrumb"
            className="flex flex-wrap items-center gap-1.5 text-xs text-[#6B5B8E]"
          >
            {breadcrumbs.map((crumb, idx) => (
              <React.Fragment key={`${crumb.label}-${idx}`}>
                {idx > 0 && <ChevronRight className="h-3.5 w-3.5 text-purple-300" aria-hidden />}
                {crumb.href ? (
                  <Link href={crumb.href} className="hover:text-[#4B0082] transition-colors">
                    {crumb.label}
                  </Link>
                ) : (
                  <span className="font-semibold text-[#2E1065]">{crumb.label}</span>
                )}
              </React.Fragment>
            ))}
          </nav>
        )}
        {eyebrow && (
          <p className="inline-flex items-center rounded-full bg-purple-100/80 px-2.5 py-0.5 text-[11px] font-bold uppercase tracking-wider text-[#6B21A8]">
            {eyebrow}
          </p>
        )}
        <h1 className={TYPOGRAPHY.pageTitle}>{title}</h1>
        {subtitle && <p className={TYPOGRAPHY.pageSubtitle}>{subtitle}</p>}
      </div>
      {actions && (
        <div className="flex flex-wrap items-center gap-2 shrink-0">{actions}</div>
      )}
    </header>
  );
}

const kpiToneStyles: Record<Tone, string> = {
  ok: "bg-emerald-50 text-emerald-700 border-emerald-200",
  warn: "bg-amber-50 text-amber-700 border-amber-200",
  danger: "bg-red-50 text-red-700 border-red-200",
  info: "bg-purple-100/80 text-[#7000D8] border-purple-200",
  neutral: "bg-[#F5EEFF] text-[#4B0082] border-purple-200/80",
};

export function KpiCard({
  label,
  value,
  detail,
  icon: Icon,
  tone = "neutral",
  badgeText,
  href,
  loading = false,
}: {
  label: string;
  value: string | number;
  detail?: string;
  icon?: React.ComponentType<{ className?: string }>;
  tone?: Tone;
  badgeText?: string;
  href?: string;
  loading?: boolean;
}) {
  const inner = (
    <div
      className={cn(
        "h-full border border-purple-200/75 bg-white/85 backdrop-blur-md p-4 transition-all duration-150",
        RADII.card,
        ELEVATION.card,
        href && "hover:-translate-y-0.5 hover:border-purple-300 hover:shadow-[0_14px_34px_rgba(112,0,216,0.12)]",
      )}
    >
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0 flex-1">
          <p className={TYPOGRAPHY.kpiLabel}>{label}</p>
          {loading ? (
            <div className="mt-2.5 h-8 w-16 animate-pulse rounded-lg bg-purple-100" />
          ) : (
            <p
              className="mt-1.5 truncate text-xl xl:text-2xl font-bold tracking-tight text-[#17132B] tabular-nums"
              title={String(value)}
            >
              {value}
            </p>
          )}
        </div>
        {Icon && (
          <span
            className={cn(
              "grid h-10 w-10 shrink-0 place-items-center rounded-xl border",
              kpiToneStyles[tone],
            )}
          >
            <Icon className="h-4 w-4" aria-hidden />
          </span>
        )}
      </div>
      {(detail || badgeText) && (
        <div className="mt-3 flex items-center justify-between gap-2 border-t border-purple-100/90 pt-2.5">
          <span className="truncate text-xs text-[#5F5282]">{detail}</span>
          {badgeText && <StatusBadge tone={tone}>{badgeText}</StatusBadge>}
        </div>
      )}
    </div>
  );

  if (href) {
    return (
      <Link href={href} className="block focus-visible:rounded-2xl">
        {inner}
      </Link>
    );
  }
  return inner;
}

export function SectionCard({
  title,
  subtitle,
  actions,
  footer,
  children,
  className,
  contentClassName,
}: {
  title: string;
  subtitle?: string;
  actions?: React.ReactNode;
  footer?: React.ReactNode;
  children: React.ReactNode;
  className?: string;
  contentClassName?: string;
}) {
  return (
    <section
      className={cn(
        "border border-purple-200/75 bg-white/85 backdrop-blur-md overflow-hidden",
        RADII.card,
        ELEVATION.card,
        className,
      )}
    >
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-purple-100/90 px-5 py-4">
        <div className="min-w-0">
          <h2 className={TYPOGRAPHY.sectionTitle}>{title}</h2>
          {subtitle && <p className={cn("mt-0.5", TYPOGRAPHY.sectionSubtitle)}>{subtitle}</p>}
        </div>
        {actions && <div className="flex flex-wrap items-center gap-2 shrink-0">{actions}</div>}
      </div>
      <div className={cn("p-5", contentClassName)}>{children}</div>
      {footer && (
        <div className="border-t border-purple-100 bg-purple-50/50 px-5 py-3 text-xs text-[#5F5282]">
          {footer}
        </div>
      )}
    </section>
  );
}

export function BoundaryNotice({
  title,
  message,
  tone = "info",
  action,
  className,
}: {
  title: string;
  message: string;
  tone?: "info" | "warning" | "danger" | "neutral";
  action?: React.ReactNode;
  className?: string;
}) {
  const styles = {
    info: "border-purple-200/90 bg-[#F5EEFF]/80 text-[#2E1065]",
    warning: "border-amber-200 bg-amber-50/80 text-amber-950",
    danger: "border-red-200 bg-red-50/80 text-red-950",
    neutral: "border-purple-200/70 bg-white/80 text-[#3B286B]",
  }[tone];

  const Icon = tone === "danger" ? ShieldAlert : tone === "warning" ? AlertTriangle : Info;
  const iconColor =
    tone === "danger"
      ? "text-red-600"
      : tone === "warning"
        ? "text-amber-600"
        : tone === "info"
          ? "text-[#7000D8]"
          : "text-[#5B0BA3]";

  return (
    <div
      role="note"
      className={cn(
        "flex flex-col gap-2 border px-4 py-3 text-xs backdrop-blur-sm",
        RADII.card,
        styles,
        className,
      )}
    >
      <div className="flex items-start gap-2.5 min-w-0">
        <Icon className={cn("mt-0.5 h-4 w-4 shrink-0", iconColor)} aria-hidden />
        <div className="min-w-0 flex-1">
          <p className="font-semibold">{title}</p>
          <p className="mt-0.5 leading-relaxed opacity-90">{message}</p>
          {action && <div className="mt-2">{action}</div>}
        </div>
      </div>
    </div>
  );
}

export interface TableColumn<T> {
  key: string;
  header: string;
  sortValue?: (row: T) => string | number;
  render: (row: T) => React.ReactNode;
  mobileLabel?: string;
  align?: "left" | "right";
}

export function EnterpriseDataTable<T>({
  title,
  subtitle,
  rows,
  columns,
  rowKey,
  searchPlaceholder = "Search records...",
  searchFilter,
  filterOptions,
  filterPredicate,
  pageSize = 10,
  loading = false,
  error = false,
  onRetry,
  emptyTitle = "No records found",
  emptyBody = "No persisted records match the current filter criteria.",
  headerActions,
}: {
  title: string;
  subtitle?: string;
  rows: T[];
  columns: TableColumn<T>[];
  rowKey: (row: T, index: number) => string;
  searchPlaceholder?: string;
  searchFilter?: (row: T, query: string) => boolean;
  filterOptions?: { label: string; value: string }[];
  filterPredicate?: (row: T, activeFilter: string) => boolean;
  pageSize?: number;
  loading?: boolean;
  error?: boolean;
  onRetry?: () => void;
  emptyTitle?: string;
  emptyBody?: string;
  headerActions?: React.ReactNode;
}) {
  const [query, setQuery] = useState("");
  const [activeFilter, setActiveFilter] = useState("ALL");
  const [sortCol, setSortCol] = useState<string | null>(null);
  const [sortDir, setSortDir] = useState<"asc" | "desc">("asc");
  const [page, setPage] = useState(1);

  const processed = useMemo(() => {
    let list = [...rows];
    if (filterOptions && filterPredicate && activeFilter !== "ALL") {
      list = list.filter((r) => filterPredicate(r, activeFilter));
    }
    if (searchFilter && query.trim()) {
      const q = query.trim().toLowerCase();
      list = list.filter((r) => searchFilter(r, q));
    }
    if (sortCol) {
      const col = columns.find((c) => c.key === sortCol);
      if (col?.sortValue) {
        const extractor = col.sortValue;
        list.sort((a, b) => {
          const av = extractor(a);
          const bv = extractor(b);
          const cmp =
            typeof av === "number" && typeof bv === "number"
              ? av - bv
              : String(av).localeCompare(String(bv));
          return sortDir === "asc" ? cmp : -cmp;
        });
      }
    }
    return list;
  }, [rows, filterOptions, filterPredicate, activeFilter, searchFilter, query, sortCol, sortDir, columns]);

  const totalPages = Math.max(1, Math.ceil(processed.length / pageSize));
  const safePage = Math.min(page, totalPages);
  const pagedRows = useMemo(
    () => processed.slice((safePage - 1) * pageSize, safePage * pageSize),
    [processed, safePage, pageSize],
  );

  function toggleSort(key: string) {
    setPage(1);
    if (sortCol === key) {
      setSortDir((d) => (d === "asc" ? "desc" : "asc"));
    } else {
      setSortCol(key);
      setSortDir("asc");
    }
  }

  return (
    <SectionCard
      title={title}
      subtitle={subtitle}
      actions={headerActions}
      contentClassName="p-0"
    >
      {(searchFilter || filterOptions) && (
        <div className="flex flex-col gap-3 border-b border-purple-100 bg-[#FAF7FF]/80 px-5 py-3 sm:flex-row sm:items-center sm:justify-between">
          {searchFilter && (
            <div className="relative w-full sm:max-w-xs">
              <Search
                className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-[#8472AD]"
                aria-hidden
              />
              <input
                type="search"
                value={query}
                onChange={(e) => {
                  setQuery(e.target.value);
                  setPage(1);
                }}
                placeholder={searchPlaceholder}
                aria-label={searchPlaceholder}
                className="w-full rounded-xl border border-purple-200/90 bg-white py-1.5 pl-9 pr-3 text-xs text-[#17132B] placeholder:text-[#8472AD] focus:border-[#7000D8] focus:outline-none focus:ring-2 focus:ring-purple-500/20"
              />
            </div>
          )}
          {filterOptions && (
            <div className="flex flex-wrap items-center gap-1.5">
              {[{ label: "All", value: "ALL" }, ...filterOptions].map((opt) => (
                <button
                  key={opt.value}
                  type="button"
                  onClick={() => {
                    setActiveFilter(opt.value);
                    setPage(1);
                  }}
                  className={cn(
                    "rounded-full px-3 py-1 text-xs font-semibold transition-all",
                    activeFilter === opt.value
                      ? "bg-gradient-to-r from-[#5B0BA3] via-[#7000D8] to-[#9400FF] text-white shadow-xs"
                      : "bg-white text-[#4C3F72] border border-purple-200/80 hover:bg-purple-50",
                  )}
                >
                  {opt.label}
                </button>
              ))}
            </div>
          )}
        </div>
      )}

      {loading ? (
        <div className="space-y-3 p-5">
          {[0, 1, 2, 3].map((i) => (
            <div key={i} className="h-11 w-full animate-pulse rounded-xl bg-purple-100/70" />
          ))}
        </div>
      ) : error ? (
        <div className="p-5">
          <ErrorState onRetry={onRetry} />
        </div>
      ) : processed.length === 0 ? (
        <div className="p-5">
          <EmptyState title={emptyTitle} body={emptyBody} />
        </div>
      ) : (
        <>
          <div className="hidden overflow-x-auto md:block">
            <table className="w-full border-collapse text-left text-sm">
              <thead>
                <tr className="border-b border-purple-100 bg-[#F5EEFF]/75">
                  {columns.map((col) => (
                    <th
                      key={col.key}
                      scope="col"
                      className={cn(
                        "px-5 py-3 font-semibold text-xs uppercase tracking-wider text-[#5F5282]",
                        col.align === "right" && "text-right",
                      )}
                    >
                      {col.sortValue ? (
                        <button
                          type="button"
                          onClick={() => toggleSort(col.key)}
                          className="inline-flex items-center gap-1 hover:text-[#4B0082]"
                        >
                          <span>{col.header}</span>
                          <ArrowDownUp className="h-3 w-3 opacity-60" aria-hidden />
                        </button>
                      ) : (
                        col.header
                      )}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody className="divide-y divide-purple-100/75">
                {pagedRows.map((row, idx) => (
                  <tr key={rowKey(row, idx)} className="hover:bg-purple-50/45 transition-colors">
                    {columns.map((col) => (
                      <td
                        key={col.key}
                        className={cn(
                          "px-5 py-3.5 text-sm text-[#2A1F4D] align-middle",
                          col.align === "right" && "text-right",
                        )}
                      >
                        {col.render(row)}
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <ul className="divide-y divide-purple-100 md:hidden">
            {pagedRows.map((row, idx) => (
              <li key={rowKey(row, idx)} className="space-y-2 p-4 text-sm">
                {columns.map((col) => (
                  <div key={col.key} className="flex items-start justify-between gap-3">
                    <span className="text-xs font-medium text-[#6B5B8E] shrink-0">
                      {col.mobileLabel ?? col.header}
                    </span>
                    <div className="text-right text-[#17132B]">{col.render(row)}</div>
                  </div>
                ))}
              </li>
            ))}
          </ul>

          {totalPages > 1 && (
            <div className="flex items-center justify-between border-t border-purple-100 bg-[#FAF7FF]/80 px-5 py-3 text-xs text-[#5F5282]">
              <span>
                Showing {(safePage - 1) * pageSize + 1}–{Math.min(safePage * pageSize, processed.length)} of{" "}
                {processed.length}
              </span>
              <div className="flex items-center gap-1.5">
                <button
                  type="button"
                  disabled={safePage <= 1}
                  onClick={() => setPage((p) => Math.max(1, p - 1))}
                  className="inline-flex items-center gap-1 rounded-lg border border-purple-200 bg-white px-2.5 py-1 font-medium text-[#3B286B] hover:bg-purple-50 disabled:opacity-40"
                >
                  <ChevronLeft className="h-3.5 w-3.5" />
                  Prev
                </button>
                <span className="px-2 font-semibold text-[#17132B]">
                  {safePage} / {totalPages}
                </span>
                <button
                  type="button"
                  disabled={safePage >= totalPages}
                  onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
                  className="inline-flex items-center gap-1 rounded-lg border border-purple-200 bg-white px-2.5 py-1 font-medium text-[#3B286B] hover:bg-purple-50 disabled:opacity-40"
                >
                  Next
                  <ChevronRight className="h-3.5 w-3.5" />
                </button>
              </div>
            </div>
          )}
        </>
      )}
    </SectionCard>
  );
}

export class WorkspaceErrorBoundary extends React.Component<
  { children: React.ReactNode; fallbackTitle?: string },
  { hasError: boolean; message?: string }
> {
  constructor(props: { children: React.ReactNode; fallbackTitle?: string }) {
    super(props);
    this.state = { hasError: false };
  }

  static getDerivedStateFromError(error: Error) {
    return { hasError: true, message: error.message };
  }

  render() {
    if (this.state.hasError) {
      return (
        <ErrorState
          title={this.props.fallbackTitle ?? "Workspace view encountered an unexpected error"}
          body={this.state.message || "Reload this clinical panel to continue."}
          onRetry={() => this.setState({ hasError: false, message: undefined })}
        />
      );
    }
    return this.props.children;
  }
}

export function StatusPill({ status, tone }: { status: string; tone?: Tone }) {
  return <StatusBadge tone={tone ?? toneFor(status)}>{status.replaceAll("_", " ")}</StatusBadge>;
}
