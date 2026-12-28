"use client";

import React, { useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import {
  ArrowLeftRight,
  Bell,
  CheckCheck,
  ChevronDown,
  ChevronRight,
  LogOut,
  Menu,
  Moon,
  PanelLeftClose,
  PanelLeftOpen,
  Search,
  Sparkles,
  Sun,
  User,
  X,
} from "lucide-react";
import { AnimatePresence, motion, useReducedMotion } from "framer-motion";
import { Logo, LogoMark } from "@/components/brand/logo";
import { SidebarHospitalVisual } from "@/components/layout/sidebar-hospital-visual";
import { useUIStore } from "@/store/ui-store";
import { useAuthStore, type AuthUser } from "@/store/auth-store";
import { isRolesAuthorizedForRoute } from "@/constants/roles";
import { isDevDemoAllowed, isStagingQaAllowed } from "@/lib/session-cookie";
import { notificationService } from "@/services/notification.service";
import { logoutAndClearSession, recordQaWorkspaceAccess } from "@/services/auth.service";
import { ROLE_ACCENTS, type WorkspaceAccentKey } from "@/styles/design-tokens";
import { cn } from "@/lib/utils";
import type { AppNotification } from "@/types";

export type NavItem = {
  label: string;
  href: string;
  icon?: React.ComponentType<{ className?: string }>;
  badge?: string | number;
};

export type NavGroup = {
  heading?: string;
  items: NavItem[];
};

const SWITCHABLE_WORKSPACES: {
  id: string;
  key: WorkspaceAccentKey;
  label: string;
  href: string;
}[] = [
  { id: "patient", key: "PATIENT", label: "Patient Portal", href: "/patient/dashboard" },
  { id: "doctor", key: "DOCTOR", label: "Doctor Clinical Cockpit", href: "/doctor/dashboard" },
  { id: "emergency_clinician", key: "DOCTOR", label: "Emergency Clinician", href: "/emergency-clinician/dashboard" },
  { id: "hospital_admin", key: "HOSPITAL_ADMIN", label: "Hospital Operations", href: "/hospital/dashboard" },
  { id: "lab", key: "LAB_ADMIN", label: "Laboratory Operations", href: "/laboratory/dashboard" },
  { id: "pharmacist", key: "PHARMACY_ADMIN", label: "Pharmacy Dispensary", href: "/pharmacy/dashboard" },
  { id: "insurance_officer", key: "INSURANCE_AGENT", label: "Insurance Adjudication", href: "/insurance/dashboard" },
  { id: "super_admin", key: "SYSTEM_ADMIN", label: "System Governance", href: "/admin/dashboard" },
  { id: "nurse", key: "NURSE", label: "Nursing Station", href: "/nurse/dashboard" },
  { id: "paramedic", key: "PARAMEDIC", label: "Paramedic EMS", href: "/paramedic/dashboard" },
  { id: "radiologist", key: "RADIOLOGIST", label: "Radiology & PACS", href: "/radiology/dashboard" },
  { id: "hr", key: "HR_ADMIN", label: "HR & Credentials", href: "/hr/dashboard" },
  { id: "clinical_quality", key: "QUALITY_ADMIN", label: "Clinical Quality", href: "/quality/dashboard" },
  { id: "government_officer", key: "GOVERNMENT", label: "Government Healthcare", href: "/government/dashboard" },
  { id: "employee", key: "EMPLOYEE", label: "Employee Portal", href: "/employee/dashboard" },
];

function getInitials(name?: string | null, email?: string | null): string {
  const source = (name || "").trim();
  if (source) {
    const parts = source.split(/\s+/).filter(Boolean);
    if (parts.length >= 2) {
      return `${parts[0][0]}${parts[parts.length - 1][0]}`.toUpperCase();
    }
    return source.slice(0, 2).toUpperCase();
  }
  const emailPart = (email || "").trim();
  if (emailPart) return emailPart.slice(0, 2).toUpperCase();
  return "MN";
}

function getUserDesignation(roleLabel: string, user?: AuthUser | null): string {
  if (!user) return roleLabel;
  if (user.qaUnified) return roleLabel;
  if (roleLabel && !roleLabel.toLowerCase().includes("undefined")) {
    return roleLabel;
  }
  return user.role ? user.role.replaceAll("_", " ") : "Healthcare User";
}

function SidebarProfileCard({
  user,
  roleLabel,
  isOnline,
  collapsed = false,
}: {
  user?: AuthUser | null;
  roleLabel: string;
  isOnline: boolean;
  collapsed?: boolean;
}) {
  const displayName =
    user?.fullName?.trim() ||
    user?.email?.split("@")[0] ||
    "Authenticated User";
  const designation = getUserDesignation(roleLabel, user);
  const initials = getInitials(user?.fullName, user?.email);

  if (collapsed) {
    return (
      <div
        title={`${displayName} • ${designation} (${isOnline ? "Online" : "Offline"})`}
        className="mx-auto grid h-11 w-11 place-items-center rounded-2xl bg-gradient-to-br from-[#4B0082] via-[#7000D8] to-[#9400FF] p-0.5 shadow-[0_8px_18px_rgba(112,0,216,0.28)] ring-1 ring-white/25"
      >
        <div className="relative grid h-9 w-9 place-items-center rounded-full border-2 border-white/85 bg-gradient-to-br from-[#2E0659] via-[#5B0BA3] to-[#C026D3] text-xs font-bold text-white">
          {initials}
          <span
            aria-label={isOnline ? "Online" : "Offline"}
            className={cn(
              "absolute -bottom-0.5 -right-0.5 h-2.5 w-2.5 rounded-full ring-2 ring-[#7000D8]",
              isOnline ? "bg-emerald-400" : "bg-amber-400",
            )}
          />
        </div>
      </div>
    );
  }

  return (
    <div className="relative overflow-hidden rounded-2xl bg-gradient-to-br from-[#4B0082] via-[#7000D8] to-[#9400FF] p-3 text-white shadow-[0_10px_24px_rgba(112,0,216,0.28)] ring-1 ring-white/25">
      <div
        aria-hidden="true"
        className="pointer-events-none -right-4 -top-4 absolute h-16 w-16 rounded-full bg-white/15 blur-xl"
      />
      <div className="relative flex items-center gap-3">
        <div className="relative grid h-11 w-11 shrink-0 place-items-center rounded-full border-2 border-white/85 bg-gradient-to-br from-[#2E0659] via-[#5B0BA3] to-[#C026D3] text-sm font-bold text-white shadow-sm">
          {initials}
        </div>
        <div className="min-w-0 flex-1">
          <p className="truncate text-sm font-bold tracking-tight text-white">
            {displayName}
          </p>
          <p className="truncate text-[11px] font-medium text-purple-100/90">
            {designation}
          </p>
          <div className="mt-1 inline-flex items-center gap-1.5 text-[11px] font-semibold text-white/95">
            <span
              className={cn(
                "h-2 w-2 rounded-full",
                isOnline
                  ? "bg-emerald-400 shadow-[0_0_8px_rgba(52,211,153,0.9)]"
                  : "bg-amber-400",
              )}
            />
            <span>{isOnline ? "Online" : "Offline"}</span>
          </div>
        </div>
      </div>
    </div>
  );
}

function NavList({
  groups,
  onNavigate,
  collapsed = false,
  isDark = false,
  unreadCount = 0,
}: {
  groups: NavGroup[];
  onNavigate?: () => void;
  collapsed?: boolean;
  isDark?: boolean;
  unreadCount?: number;
}) {
  const path = usePathname();

  return (
    <nav aria-label="Dashboard" className="flex flex-col gap-3.5 py-1">
      {groups.map((group, gIdx) => (
        <div key={group.heading ?? gIdx} className="space-y-1">
          {group.heading && !collapsed && (
            <p
              className={cn(
                "px-3 pb-0.5 text-[10px] font-bold uppercase tracking-wider",
                isDark ? "text-purple-200/65" : "text-[#6B5B8E]",
              )}
            >
              {group.heading}
            </p>
          )}
          {group.items.map((item) => {
            const active =
              path === item.href ||
              (item.href.split("/").length > 3 && path.startsWith(`${item.href}/`));
            const Icon = item.icon;
            const isNotifRoute =
              item.href.includes("/notifications") || item.href.includes("/messages");
            const displayBadge =
              item.badge != null
                ? item.badge
                : isNotifRoute && unreadCount > 0
                  ? unreadCount
                  : null;

            return (
              <Link
                key={item.href}
                href={item.href}
                onClick={onNavigate}
                title={collapsed ? item.label : undefined}
                aria-current={active ? "page" : undefined}
                className={cn(
                  "group relative flex items-center rounded-xl text-[13.5px] font-medium transition-all duration-150 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#7000D8]",
                  collapsed ? "justify-center px-2.5 py-2.5" : "gap-3 px-3.5 py-2.5",
                  active
                    ? "bg-gradient-to-r from-[#5B0BA3] via-[#7000D8] to-[#9400FF] text-white font-semibold shadow-[0_8px_20px_rgba(112,0,216,0.3)]"
                    : isDark
                      ? "text-purple-100/85 hover:bg-white/10 hover:text-white"
                      : "text-[#17132B] hover:bg-[#EDE2FF]/80 hover:text-[#4B0082]",
                )}
              >
                {Icon && (
                  <Icon
                    className={cn(
                      "h-[17px] w-[17px] shrink-0 transition-colors",
                      active
                        ? "text-white"
                        : isDark
                          ? "text-purple-200/80 group-hover:text-white"
                          : "text-[#3B286B] group-hover:text-[#7000D8]",
                    )}
                  />
                )}
                {!collapsed && <span className="truncate flex-1">{item.label}</span>}
                {!collapsed && displayBadge != null && (
                  <span
                    className={cn(
                      "rounded-full px-2 py-0.5 text-[11px] font-bold shrink-0 leading-none",
                      active
                        ? "bg-white/25 text-white ring-1 ring-white/30"
                        : "bg-gradient-to-r from-[#7000D8] to-[#9400FF] text-white shadow-xs",
                    )}
                  >
                    {displayBadge}
                  </span>
                )}
              </Link>
            );
          })}
        </div>
      ))}
    </nav>
  );
}

export function DashboardShell({
  roleLabel,
  roleKey = "PATIENT",
  nav,
  navGroups,
  children,
  variant = "light",
}: {
  roleLabel: string;
  roleKey?: WorkspaceAccentKey;
  nav?: NavItem[];
  navGroups?: NavGroup[];
  children: React.ReactNode;
  variant?: "light" | "dark";
}) {
  const router = useRouter();
  const pathname = usePathname();
  const prefersReducedMotion = useReducedMotion();
  const { sidebarOpen, toggleSidebar, closeSidebar, theme, toggleTheme } = useUIStore();
  const session = useAuthStore((state) => state.session);
  const accent = ROLE_ACCENTS[roleKey] ?? ROLE_ACCENTS.PATIENT;
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false);
  const [isOnline, setIsOnline] = useState(true);

  const effectiveVariant: "light" | "dark" =
    variant === "dark" || theme === "dark" ? "dark" : "light";
  const isDark = effectiveVariant === "dark";

  useEffect(() => {
    if (typeof window === "undefined") return;
    setIsOnline(window.navigator.onLine);
    const goOnline = () => setIsOnline(true);
    const goOffline = () => setIsOnline(false);
    window.addEventListener("online", goOnline);
    window.addEventListener("offline", goOffline);
    return () => {
      window.removeEventListener("online", goOnline);
      window.removeEventListener("offline", goOffline);
    };
  }, []);

  useEffect(() => {
    if (!sidebarOpen || typeof window === "undefined") return;
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") closeSidebar();
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [sidebarOpen, closeSidebar]);

  const groups: NavGroup[] = useMemo(() => {
    if (navGroups && navGroups.length > 0) return navGroups;
    return [{ items: nav ?? [] }];
  }, [nav, navGroups]);

  const flatNav = useMemo(() => groups.flatMap((g) => g.items), [groups]);

  // Global sidebar/module quick search
  const [searchQuery, setSearchQuery] = useState("");
  const [searchFocused, setSearchFocused] = useState(false);

  const matchingNavItems = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    if (!q) return [];
    return flatNav.filter((item) => item.label.toLowerCase().includes(q)).slice(0, 6);
  }, [flatNav, searchQuery]);

  // Authorized multi-role switcher (strictly gated via centralized RBAC)
  const [switcherOpen, setSwitcherOpen] = useState(false);
  const authorizedWorkspaces = useMemo(() => {
    if (!session?.user) return [];
    const allowDemo = Boolean(session.user.isDemo && isDevDemoAllowed());
    const allowQa = Boolean(session.user.qaUnified && isStagingQaAllowed());
    return SWITCHABLE_WORKSPACES.filter((ws) =>
      isRolesAuthorizedForRoute(session.user?.roles, session.user?.role, ws.href, {
        allowFrontendOnlyRoles: allowDemo,
        allowQaUnified: allowQa,
      }),
    );
  }, [session]);

  // Notifications popover backed by real API v2 notifications
  const [notifOpen, setNotifOpen] = useState(false);
  const [notifications, setNotifications] = useState<AppNotification[]>([]);
  const [notifLoaded, setNotifLoaded] = useState(false);
  const [userMenuOpen, setUserMenuOpen] = useState(false);

  const hasSessionUser = Boolean(session?.user);
  const sessionUserId = session?.user?.id;
  const sessionIsDemo = session?.user?.isDemo;

  useEffect(() => {
    let active = true;
    async function loadNotifs() {
      if (!hasSessionUser || sessionIsDemo) return;
      try {
        const res = await notificationService.list();
        if (active) {
          setNotifications(Array.isArray(res) ? res.slice(0, 8) : []);
        }
      } catch {
        // Silent graceful degradation if backend unreachable
      } finally {
        if (active) setNotifLoaded(true);
      }
    }
    loadNotifs();
    return () => {
      active = false;
    };
  }, [hasSessionUser, sessionUserId, sessionIsDemo]);

  const unreadCount = useMemo(
    () => notifications.filter((n) => !n.isRead).length,
    [notifications],
  );

  async function handleMarkRead(id: string) {
    try {
      await notificationService.markAsRead(id);
      setNotifications((prev) => prev.map((n) => (n.id === id ? { ...n, isRead: true } : n)));
    } catch {}
  }

  async function handleMarkAllRead() {
    try {
      await notificationService.markAllAsRead();
      setNotifications((prev) => prev.map((n) => ({ ...n, isRead: true })));
    } catch {}
  }

  const breadcrumbs = useMemo(() => {
    const segs = pathname.split("/").filter(Boolean);
    return segs.map((seg, i) => ({
      label: seg.replace(/-/g, " "),
      href: i < segs.length - 1 ? `/${segs.slice(0, i + 1).join("/")}` : undefined,
    }));
  }, [pathname]);

  const userInitial = getInitials(session?.user?.fullName, session?.user?.email);

  return (
    <div
      data-shell-variant={effectiveVariant}
      className={cn(
        "min-h-screen transition-[grid-template-columns,background-color] duration-200 lg:grid",
        sidebarCollapsed ? "lg:grid-cols-[80px_1fr]" : "lg:grid-cols-[268px_1fr]",
        isDark
          ? "bg-gradient-to-br from-[#120628] via-[#1C0A3D] to-[#2B1059]"
          : "bg-transparent",
      )}
    >
      {/* Desktop Fixed / Collapsible Left Sidebar */}
      <aside
        className={cn(
          "sticky top-0 hidden h-screen flex-col overflow-hidden lg:flex transition-colors duration-200",
          isDark
            ? "border-r border-purple-400/20 bg-gradient-to-b from-[#160830] via-[#230C4B] to-[#311066] text-purple-100 shadow-[6px_0_28px_rgba(12,4,30,0.45)]"
            : "border-r border-[#E4D4FF] bg-gradient-to-b from-white via-[#FAF7FF] to-[#EDE2FF] text-[#17132B] shadow-[6px_0_28px_rgba(112,0,216,0.06)]",
        )}
      >
        {/* 1. Brand Logo + Platform Subtitle */}
        <div
          className={cn(
            "shrink-0 px-4 pt-4 pb-3",
            sidebarCollapsed && "px-2.5",
          )}
        >
          <div className="flex items-start justify-between gap-2">
            <Link
              href="/"
              aria-label="MediNexus AI home"
              className={cn("inline-flex flex-col", sidebarCollapsed && "mx-auto items-center")}
            >
              {sidebarCollapsed ? (
                <LogoMark className="h-8 w-8" />
              ) : (
                <>
                  <Logo onDark={isDark} />
                  <span
                    className={cn(
                      "mt-0.5 pl-9 text-[10.5px] font-medium tracking-tight",
                      isDark ? "text-purple-200/80" : "text-[#5F5282]",
                    )}
                  >
                    Integrated Hospital Platform
                  </span>
                </>
              )}
            </Link>
            {!sidebarCollapsed && (
              <button
                type="button"
                onClick={() => setSidebarCollapsed(true)}
                aria-label="Collapse sidebar"
                title="Collapse sidebar"
                className={cn(
                  "rounded-lg p-1.5 transition-colors",
                  isDark
                    ? "text-purple-200/80 hover:bg-white/10 hover:text-white"
                    : "text-[#6B5B8E] hover:bg-[#EDE2FF] hover:text-[#4B0082]",
                )}
              >
                <PanelLeftClose className="h-4 w-4" />
              </button>
            )}
          </div>

          {sidebarCollapsed && (
            <button
              type="button"
              onClick={() => setSidebarCollapsed(false)}
              aria-label="Expand sidebar"
              title="Expand sidebar"
              className={cn(
                "mx-auto mt-2.5 flex rounded-lg p-1.5 transition-colors",
                isDark
                  ? "text-purple-200/80 hover:bg-white/10 hover:text-white"
                  : "text-[#6B5B8E] hover:bg-[#EDE2FF] hover:text-[#4B0082]",
              )}
            >
              <PanelLeftOpen className="h-4 w-4" />
            </button>
          )}

          {/* 2. Purple Gradient User Profile Card */}
          <div className="mt-3">
            <SidebarProfileCard
              user={session?.user}
              roleLabel={roleLabel}
              isOnline={isOnline}
              collapsed={sidebarCollapsed}
            />
          </div>
        </div>

        {/* 3. Role-Specific Scrollable Navigation Menu */}
        <div
          className={cn(
            "min-h-0 flex-1 overflow-y-auto py-1.5",
            sidebarCollapsed ? "px-2.5" : "px-3.5",
          )}
        >
          <NavList
            groups={groups}
            collapsed={sidebarCollapsed}
            isDark={isDark}
            unreadCount={unreadCount}
          />
        </div>

        {/* 4. Subtle MediNexus Hospital Illustration at Bottom */}
        {!sidebarCollapsed && <SidebarHospitalVisual dark={isDark} />}
      </aside>

      {/* Mobile & Tablet Drawer */}
      <AnimatePresence>
        {sidebarOpen && (
          <>
            <motion.div
              className="fixed inset-0 z-40 bg-[#120826]/55 backdrop-blur-xs lg:hidden"
              initial={{ opacity: 0 }}
              animate={{ opacity: 1 }}
              exit={{ opacity: 0 }}
              onClick={closeSidebar}
            />
            <motion.aside
              role="dialog"
              aria-modal="true"
              aria-label={`${roleLabel} navigation`}
              className={cn(
                "fixed inset-y-0 left-0 z-50 flex w-72 flex-col overflow-hidden shadow-2xl lg:hidden",
                isDark
                  ? "bg-gradient-to-b from-[#160830] via-[#230C4B] to-[#311066] text-white"
                  : "bg-gradient-to-b from-white via-[#FAF7FF] to-[#EDE2FF] text-[#17132B]",
              )}
              initial={prefersReducedMotion ? { x: 0 } : { x: -300 }}
              animate={{ x: 0 }}
              exit={prefersReducedMotion ? { x: 0 } : { x: -300 }}
              transition={{ duration: prefersReducedMotion ? 0 : 0.2 }}
            >
              <div className="shrink-0 px-4 pt-4 pb-3">
                <div className="flex items-start justify-between gap-2">
                  <div className="inline-flex flex-col">
                    <Logo onDark={isDark} />
                    <span
                      className={cn(
                        "mt-0.5 pl-9 text-[10.5px] font-medium tracking-tight",
                        isDark ? "text-purple-200/80" : "text-[#5F5282]",
                      )}
                    >
                      Integrated Hospital Platform
                    </span>
                  </div>
                  <button
                    aria-label="Close menu"
                    onClick={closeSidebar}
                    className={cn(
                      "rounded-lg p-1.5 transition-colors",
                      isDark
                        ? "text-purple-200 hover:bg-white/10 hover:text-white"
                        : "text-[#5F5282] hover:bg-[#EDE2FF] hover:text-[#4B0082]",
                    )}
                  >
                    <X className="h-5 w-5" aria-hidden />
                  </button>
                </div>

                <div className="mt-3">
                  <SidebarProfileCard
                    user={session?.user}
                    roleLabel={roleLabel}
                    isOnline={isOnline}
                  />
                </div>
              </div>

              <div className="min-h-0 flex-1 overflow-y-auto px-4 py-1.5">
                <NavList
                  groups={groups}
                  onNavigate={closeSidebar}
                  isDark={isDark}
                  unreadCount={unreadCount}
                />
              </div>

              <SidebarHospitalVisual dark={isDark} />
            </motion.aside>
          </>
        )}
      </AnimatePresence>

      {/* Main Content Area */}
      <div className="min-w-0 flex flex-col">
        <header
          className={cn(
            "sticky top-0 z-30 flex h-16 items-center justify-between gap-3 border-b px-4 backdrop-blur-xl sm:px-6 transition-colors",
            isDark
              ? "border-purple-400/20 bg-[#160830]/85 text-purple-100 shadow-[0_4px_20px_rgba(12,4,30,0.35)]"
              : "border-purple-200/75 bg-white/80 text-[#17132B] shadow-[0_4px_20px_rgba(112,0,216,0.05)]",
          )}
        >
          {/* Left: Mobile menu + Royal Purple Workspace Banner Pill + Breadcrumbs */}
          <div className="flex min-w-0 flex-1 items-center gap-2.5 overflow-hidden">
            <button
              className={cn(
                "grid h-9 w-9 shrink-0 place-items-center rounded-xl border lg:hidden transition-colors",
                isDark
                  ? "border-purple-400/30 bg-[#250D50] text-purple-100 hover:bg-purple-800/60"
                  : "border-purple-200 bg-white/90 text-[#3B286B] hover:bg-purple-50",
              )}
              aria-label="Open menu"
              onClick={toggleSidebar}
            >
              <Menu className="h-5 w-5" aria-hidden />
            </button>

            <div className="flex min-w-0 flex-1 items-center gap-2.5 overflow-hidden">
              <div className="inline-flex max-w-[155px] sm:max-w-[220px] shrink-0 items-center gap-1.5 rounded-full bg-gradient-to-r from-[#58089E] via-[#7000D8] to-[#9400FF] px-3 py-1 text-xs font-bold text-white shadow-[0_4px_14px_rgba(112,0,216,0.28)]">
                <Sparkles className="h-3.5 w-3.5 shrink-0 text-[#EDE2FF]" aria-hidden />
                <span className="truncate whitespace-nowrap">{roleLabel}</span>
              </div>

              <nav
                aria-label="Path"
                className={cn(
                  "hidden min-w-0 items-center gap-1 overflow-hidden whitespace-nowrap text-[11px] 2xl:flex",
                  isDark ? "text-purple-200/75" : "text-[#6B5B8E]",
                )}
              >
                {breadcrumbs.map((b, i) => (
                  <React.Fragment key={`${b.label}-${i}`}>
                    {i > 0 && <ChevronRight className="h-3 w-3 shrink-0 text-purple-300" aria-hidden />}
                    {b.href ? (
                      <Link
                        href={b.href}
                        className={cn(
                          "inline-flex min-h-[24px] items-center truncate capitalize",
                          isDark ? "hover:text-white" : "hover:text-[#4B0082]",
                        )}
                      >
                        {b.label}
                      </Link>
                    ) : (
                      <span
                        className={cn(
                          "truncate capitalize font-semibold",
                          isDark ? "text-white" : "text-[#2E1065]",
                        )}
                      >
                        {b.label}
                      </span>
                    )}
                  </React.Fragment>
                ))}
              </nav>
            </div>
          </div>

          {/* Right: Quick Search + Verified Pill + Theme Toggle + Switcher + Notifications + User Menu */}
          <div className="flex shrink-0 items-center gap-2 sm:gap-2.5">
            {/* Global Module Search */}
            <div className="relative hidden md:block">
              <Search
                className={cn(
                  "pointer-events-none absolute left-3 top-1/2 h-3.5 w-3.5 -translate-y-1/2",
                  isDark ? "text-purple-200/75" : "text-[#7B69A3]",
                )}
                aria-hidden
              />
              <input
                type="search"
                value={searchQuery}
                onFocus={() => setSearchFocused(true)}
                onBlur={() => setTimeout(() => setSearchFocused(false), 150)}
                onChange={(e) => setSearchQuery(e.target.value)}
                placeholder="Jump to module..."
                aria-label="Jump to workspace module"
                className={cn(
                  "w-36 lg:w-44 xl:w-48 rounded-full border py-1.5 pl-8 pr-3 text-xs focus:outline-none focus:ring-2 focus:ring-purple-500/20 transition-colors",
                  isDark
                    ? "border-purple-400/30 bg-[#250D50]/85 text-white placeholder:text-purple-200/60 focus:border-purple-300"
                    : "border-purple-200/90 bg-purple-50/55 text-[#17132B] placeholder:text-[#8472AD] focus:border-[#7000D8] focus:bg-white",
                )}
              />
              {searchFocused && matchingNavItems.length > 0 && (
                <div className="absolute right-0 mt-1.5 w-64 rounded-2xl border border-purple-200 bg-white/95 p-1.5 shadow-[0_14px_34px_rgba(75,0,130,0.16)] backdrop-blur-xl z-50">
                  {matchingNavItems.map((item) => (
                    <button
                      key={item.href}
                      type="button"
                      onMouseDown={() => {
                        setSearchQuery("");
                        router.push(item.href);
                      }}
                      className="flex w-full items-center justify-between rounded-xl px-3 py-2 text-left text-xs font-medium text-[#2E1065] hover:bg-purple-50"
                    >
                      <span>{item.label}</span>
                      <ChevronRight className="h-3.5 w-3.5 text-purple-400" />
                    </button>
                  ))}
                </div>
              )}
            </div>

            {/* Verified Portal Indicator */}
            <div
              className={cn(
                "hidden xl:flex max-w-[210px] items-center gap-1.5 whitespace-nowrap rounded-full border px-3 py-1 text-[11px] font-semibold",
                accent.badgeClass,
              )}
            >
              <span className={cn("h-1.5 w-1.5 shrink-0 rounded-full", accent.dotClass)} />
              <span className="truncate">
                {roleLabel.toLowerCase().includes("portal")
                  ? `Verified ${roleLabel}`
                  : `Verified ${roleLabel} Portal`}
              </span>
            </div>

            {/* Light / Dark Shell Theme Toggle */}
            <button
              type="button"
              onClick={toggleTheme}
              aria-label={isDark ? "Switch to light theme" : "Switch to dark theme"}
              title={isDark ? "Switch to light theme" : "Switch to dark theme"}
              className={cn(
                "grid h-9 w-9 place-items-center rounded-xl border transition-colors",
                isDark
                  ? "border-purple-400/30 bg-[#250D50] text-amber-300 hover:bg-purple-800/60"
                  : "border-purple-200 bg-white/90 text-[#4B3B73] hover:bg-purple-50",
              )}
            >
              {isDark ? <Sun className="h-4 w-4" aria-hidden /> : <Moon className="h-4 w-4" aria-hidden />}
            </button>

            {/* Authorized Multi-Role Workspace Switcher (Strict RBAC Gated) */}
            {authorizedWorkspaces.length > 1 && (
              <div className="relative">
                <button
                  type="button"
                  onClick={() => {
                    setSwitcherOpen((v) => !v);
                    setNotifOpen(false);
                    setUserMenuOpen(false);
                  }}
                  aria-label="Switch authorized workspace"
                  className={cn(
                    "inline-flex items-center gap-1.5 rounded-xl border px-2.5 py-1.5 text-xs font-semibold transition-colors",
                    isDark
                      ? "border-purple-400/30 bg-[#250D50] text-purple-100 hover:bg-purple-800/60"
                      : "border-purple-200 bg-white/90 text-[#3B286B] hover:bg-purple-50",
                  )}
                >
                  <ArrowLeftRight className={cn("h-3.5 w-3.5", isDark ? "text-purple-300" : "text-[#7000D8]")} />
                  <span className="hidden sm:inline">Workspace</span>
                  <ChevronDown className="h-3 w-3 text-purple-400" />
                </button>
                {switcherOpen && (
                  <div className="absolute right-0 mt-2 max-h-96 overflow-y-auto w-64 rounded-2xl border border-purple-200 bg-white/95 p-1.5 shadow-[0_16px_38px_rgba(75,0,130,0.18)] backdrop-blur-xl z-50">
                    <p className="px-3 py-1.5 text-[10px] font-bold uppercase tracking-wider text-[#7B69A3]">
                      Authorized Workspaces ({authorizedWorkspaces.length})
                    </p>
                    {authorizedWorkspaces.map((ws) => (
                      <Link
                        key={ws.id}
                        href={ws.href}
                        onClick={() => {
                          setSwitcherOpen(false);
                          void recordQaWorkspaceAccess(ws.id, ws.href);
                        }}
                        className="flex items-center justify-between rounded-xl px-3 py-2 text-xs font-medium text-[#2E1065] hover:bg-purple-50"
                      >
                        <span>{ws.label}</span>
                        <span className={cn("h-2 w-2 rounded-full", ROLE_ACCENTS[ws.key].dotClass)} />
                      </Link>
                    ))}
                  </div>
                )}
              </div>
            )}

            {/* Live Notification Center */}
            <div className="relative">
              <button
                type="button"
                aria-label="Notifications"
                onClick={() => {
                  setNotifOpen((v) => !v);
                  setUserMenuOpen(false);
                  setSwitcherOpen(false);
                }}
                className={cn(
                  "relative grid h-9 w-9 place-items-center rounded-xl border transition-colors",
                  isDark
                    ? "border-purple-400/30 bg-[#250D50] text-purple-100 hover:bg-purple-800/60"
                    : "border-purple-200 bg-white/90 text-[#4B3B73] hover:bg-purple-50",
                )}
              >
                <Bell aria-hidden className="h-4 w-4" />
                {unreadCount > 0 && (
                  <span className="absolute -right-1 -top-1 grid h-4 min-w-[16px] place-items-center rounded-full bg-gradient-to-r from-[#7000D8] to-[#C026D3] px-1 text-[10px] font-bold text-white shadow-xs">
                    {unreadCount}
                  </span>
                )}
              </button>

              {notifOpen && (
                <div className="absolute right-0 mt-2 w-80 rounded-2xl border border-purple-200 bg-white/95 shadow-[0_16px_38px_rgba(75,0,130,0.18)] backdrop-blur-xl z-50 overflow-hidden">
                  <div className="flex items-center justify-between border-b border-purple-100 px-4 py-3">
                    <span className="text-xs font-bold text-[#17132B]">Notifications</span>
                    {unreadCount > 0 && (
                      <button
                        type="button"
                        onClick={handleMarkAllRead}
                        className="inline-flex items-center gap-1 text-[11px] font-semibold text-[#7000D8] hover:underline"
                      >
                        <CheckCheck className="h-3.5 w-3.5" />
                        Mark all read
                      </button>
                    )}
                  </div>
                  <div className="max-h-72 overflow-y-auto divide-y divide-purple-100">
                    {!notifLoaded ? (
                      <p className="p-4 text-xs text-[#6B5B8E]">Checking notifications...</p>
                    ) : notifications.length === 0 ? (
                      <p className="p-4 text-xs text-[#6B5B8E]">No recent notifications on file.</p>
                    ) : (
                      notifications.map((n) => (
                        <button
                          key={n.id}
                          type="button"
                          onClick={() => {
                            if (!n.isRead) void handleMarkRead(n.id);
                          }}
                          className={cn(
                            "w-full px-4 py-3 text-left transition-colors hover:bg-purple-50/70",
                            !n.isRead && "bg-purple-50/50",
                          )}
                        >
                          <p className="text-xs font-semibold text-[#17132B]">{n.title}</p>
                          <p className="mt-0.5 text-[11px] text-[#5F5282] line-clamp-2">{n.message}</p>
                        </button>
                      ))
                    )}
                  </div>
                </div>
              )}
            </div>

            {/* User Profile & Sign Out Menu */}
            <div className="relative">
              <button
                type="button"
                aria-label="Account menu"
                onClick={() => {
                  setUserMenuOpen((v) => !v);
                  setNotifOpen(false);
                  setSwitcherOpen(false);
                }}
                className={cn(
                  "flex items-center gap-2 rounded-xl border px-2 py-1 transition-colors",
                  isDark
                    ? "border-purple-400/30 bg-[#250D50] hover:bg-purple-800/60"
                    : "border-purple-200 bg-white/90 hover:bg-purple-50",
                )}
              >
                <span className="grid h-7 w-7 place-items-center rounded-full bg-gradient-to-br from-[#5B0BA3] via-[#7000D8] to-[#9400FF] text-xs font-bold text-white shadow-xs">
                  {userInitial}
                </span>
                <ChevronDown className="hidden h-3.5 w-3.5 text-purple-400 sm:block" />
              </button>

              {userMenuOpen && (
                <div className="absolute right-0 mt-2 w-60 rounded-2xl border border-purple-200 bg-white/95 p-2 shadow-[0_16px_38px_rgba(75,0,130,0.18)] backdrop-blur-xl z-50">
                  {session?.user && (
                    <div className="border-b border-purple-100 px-3 py-2">
                      <p className="truncate text-xs font-semibold text-[#17132B]">
                        {session.user.fullName}
                      </p>
                      <p className="truncate text-[11px] text-[#6B5B8E]">{session.user.email}</p>
                      <span className="mt-1.5 inline-block rounded-full bg-purple-100/80 px-2.5 py-0.5 text-[10px] font-semibold text-[#5B0BA3]">
                        {session.user.role}
                      </span>
                    </div>
                  )}
                  <Link
                    href={roleKey === "PATIENT" ? "/patient/profile" : "/employee/profile"}
                    onClick={() => setUserMenuOpen(false)}
                    className="mt-1 flex items-center gap-2 rounded-xl px-3 py-2 text-xs font-medium text-[#2E1065] hover:bg-purple-50"
                  >
                    <User className="h-3.5 w-3.5 text-[#7000D8]" />
                    Profile & Account
                  </Link>
                  <button
                    type="button"
                    onClick={() => {
                      setUserMenuOpen(false);
                      void logoutAndClearSession().then(() => {
                        router.push("/login");
                      });
                    }}
                    className="flex w-full items-center gap-2 rounded-xl px-3 py-2 text-xs font-semibold text-red-700 hover:bg-red-50"
                  >
                    <LogOut className="h-3.5 w-3.5" />
                    Sign Out
                  </button>
                </div>
              )}
            </div>
          </div>
        </header>

        <motion.main
          key={pathname}
          initial={prefersReducedMotion ? false : { opacity: 0, y: 6 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: prefersReducedMotion ? 0 : 0.22, ease: "easeOut" }}
          className="mx-auto w-full max-w-[1440px] flex-1 p-4 sm:p-6 lg:p-8"
        >
          {children}
        </motion.main>
      </div>
    </div>
  );
}
