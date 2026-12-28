/**
 * MediNexus AI — Purple-Violet Healthcare AI Design Tokens
 *
 * Single source of truth for clinical color palette, semantic states, typography,
 * spacing rhythm, elevation, radii, z-index layers, responsive breakpoints,
 * chart palette, and role-specific visual accents across all workspaces.
 */

export const COLORS = {
  brand: {
    navy950: "#120826",
    navy900: "#17132B",
    navy800: "#261A47",
    navy700: "#3B286B",
    deepPurple: "#4B0082",
    violet600: "#7000D8",
    violet500: "#9400FF",
    lavender: "#C8A2FF",
    lavenderSoft: "#EDE2FF",
    blue600: "#7000D8",
    blue500: "#9400FF",
    teal600: "#7000D8",
    teal700: "#5B0BA3",
  },
  surface: {
    page: "#F6F1FF",
    subtle: "#EDE2FF",
    card: "rgba(255, 255, 255, 0.86)",
    muted: "#FAF7FF",
    border: "rgba(200, 162, 255, 0.45)",
    borderStrong: "#C8A2FF",
  },
  text: {
    primary: "#17132B",
    secondary: "#3B286B",
    muted: "#5F5282",
    inverse: "#FFFFFF",
  },
  semantic: {
    successBg: "#ECFDF5",
    successText: "#047857",
    successBorder: "#A7F3D0",
    warningBg: "#FFFBEB",
    warningText: "#B45309",
    warningBorder: "#FDE68A",
    dangerBg: "#FEF2F2",
    dangerText: "#B91C1C",
    dangerBorder: "#FECACA",
    infoBg: "#F5EEFF",
    infoText: "#6B21A8",
    infoBorder: "#DDD6FE",
  },
} as const;

export const TYPOGRAPHY = {
  pageTitle: "text-xl sm:text-2xl font-bold tracking-tight text-[#17132B]",
  pageSubtitle: "text-sm text-[#5F5282] leading-relaxed",
  sectionTitle: "text-base font-semibold tracking-tight text-[#17132B]",
  sectionSubtitle: "text-xs text-[#6B5B8E]",
  kpiLabel: "text-[11px] font-semibold uppercase tracking-wider text-[#6B5B8E]",
  kpiValue: "text-2xl sm:text-3xl font-bold tracking-tight text-[#17132B] tabular-nums",
  tableHeader: "text-xs font-semibold uppercase tracking-wider text-[#5F5282]",
  tableCell: "text-sm text-[#2A1F4D]",
  microLabel: "text-[11px] font-semibold uppercase tracking-wider",
} as const;

export const SPACING = {
  pageGap: "space-y-6",
  sectionGap: "space-y-4",
  cardPadding: "p-5",
  compactCardPadding: "p-4",
  gridGap: "gap-4",
  shellPadding: "px-4 py-5 sm:px-6 lg:px-8",
} as const;

export const RADII = {
  card: "rounded-2xl",
  control: "rounded-xl",
  pill: "rounded-full",
  modal: "rounded-2xl",
} as const;

export const ELEVATION = {
  none: "shadow-none",
  subtle: "shadow-[0_2px_10px_rgba(112,0,216,0.05)]",
  card: "shadow-[0_8px_28px_rgba(112,0,216,0.06),0_1px_3px_rgba(75,0,130,0.04)]",
  popover: "shadow-[0_14px_34px_-4px_rgba(75,0,130,0.16)]",
  modal: "shadow-[0_22px_52px_-8px_rgba(75,0,130,0.24)]",
} as const;

export const Z_INDEX = {
  header: "z-30",
  backdrop: "z-40",
  drawer: "z-50",
  popover: "z-50",
  modal: "z-50",
} as const;

export const BREAKPOINTS = {
  mobile: 390,
  tablet: 768,
  laptop: 1280,
  desktop: 1440,
} as const;

export const STATUS_INDICATORS = {
  ok: "bg-emerald-50 text-emerald-700 ring-1 ring-inset ring-emerald-200",
  warn: "bg-amber-50 text-amber-800 ring-1 ring-inset ring-amber-200",
  danger: "bg-red-50 text-red-700 ring-1 ring-inset ring-red-200",
  info: "bg-purple-50 text-[#7000D8] ring-1 ring-inset ring-purple-200",
  neutral: "bg-[#F5EEFF] text-[#4C3F72] ring-1 ring-inset ring-purple-200/80",
} as const;

export const CHART_PALETTE = {
  primary: "#7000D8",
  secondary: "#9400FF",
  tertiary: "#C8A2FF",
  fuchsia: "#C026D3",
  warning: "#D97706",
  danger: "#DC2626",
  grid: "#EDE2FF",
  axisText: "#6E5E8F",
} as const;

export type WorkspaceAccentKey =
  | "PATIENT"
  | "DOCTOR"
  | "NURSE"
  | "PARAMEDIC"
  | "RADIOLOGIST"
  | "LAB_ADMIN"
  | "PHARMACY_ADMIN"
  | "HOSPITAL_ADMIN"
  | "HR_ADMIN"
  | "EMPLOYEE"
  | "INSURANCE_AGENT"
  | "GOVERNMENT"
  | "QUALITY_ADMIN"
  | "SYSTEM_ADMIN";

export interface RoleAccentToken {
  label: string;
  badgeClass: string;
  dotClass: string;
  activeNavClass: string;
  activeIconClass: string;
  borderAccentClass: string;
}

export const ROLE_ACCENTS: Record<WorkspaceAccentKey, RoleAccentToken> = {
  PATIENT: {
    label: "Patient Care",
    badgeClass: "bg-purple-50 text-[#5B0BA3] border-purple-200",
    dotClass: "bg-[#7000D8]",
    activeNavClass: "bg-gradient-to-r from-[#7000D8] to-[#9400FF] text-white font-semibold shadow-sm",
    activeIconClass: "text-white",
    borderAccentClass: "border-t-[#7000D8]",
  },
  DOCTOR: {
    label: "Physician Cockpit",
    badgeClass: "bg-violet-50 text-[#4B0082] border-violet-200",
    dotClass: "bg-[#7000D8]",
    activeNavClass: "bg-gradient-to-r from-[#5B0BA3] to-[#9400FF] text-white font-semibold shadow-sm",
    activeIconClass: "text-white",
    borderAccentClass: "border-t-[#5B0BA3]",
  },
  NURSE: {
    label: "Inpatient Nursing",
    badgeClass: "bg-purple-50 text-[#6B21A8] border-purple-200",
    dotClass: "bg-purple-600",
    activeNavClass: "bg-gradient-to-r from-[#6B21A8] to-[#9400FF] text-white font-semibold shadow-sm",
    activeIconClass: "text-white",
    borderAccentClass: "border-t-purple-600",
  },
  PARAMEDIC: {
    label: "EMS Field Response",
    badgeClass: "bg-fuchsia-50 text-fuchsia-900 border-fuchsia-200",
    dotClass: "bg-fuchsia-600",
    activeNavClass: "bg-gradient-to-r from-[#7000D8] to-[#C026D3] text-white font-semibold shadow-sm",
    activeIconClass: "text-white",
    borderAccentClass: "border-t-fuchsia-600",
  },
  RADIOLOGIST: {
    label: "Diagnostic Imaging",
    badgeClass: "bg-indigo-50 text-indigo-900 border-indigo-200",
    dotClass: "bg-violet-600",
    activeNavClass: "bg-gradient-to-r from-[#4B0082] to-[#8B5CF6] text-white font-semibold shadow-sm",
    activeIconClass: "text-white",
    borderAccentClass: "border-t-violet-600",
  },
  LAB_ADMIN: {
    label: "Laboratory Operations",
    badgeClass: "bg-purple-50 text-[#5B0BA3] border-purple-200",
    dotClass: "bg-[#9400FF]",
    activeNavClass: "bg-gradient-to-r from-[#5B0BA3] to-[#9400FF] text-white font-semibold shadow-sm",
    activeIconClass: "text-white",
    borderAccentClass: "border-t-[#9400FF]",
  },
  PHARMACY_ADMIN: {
    label: "Clinical Pharmacy",
    badgeClass: "bg-violet-50 text-[#6B21A8] border-violet-200",
    dotClass: "bg-violet-700",
    activeNavClass: "bg-gradient-to-r from-[#6D28D9] to-[#A855F7] text-white font-semibold shadow-sm",
    activeIconClass: "text-white",
    borderAccentClass: "border-t-violet-700",
  },
  HOSPITAL_ADMIN: {
    label: "Hospital Operations",
    badgeClass: "bg-purple-100/80 text-[#3B0764] border-purple-300",
    dotClass: "bg-[#4B0082]",
    activeNavClass: "bg-gradient-to-r from-[#4B0082] to-[#7000D8] text-white font-semibold shadow-sm",
    activeIconClass: "text-white",
    borderAccentClass: "border-t-[#4B0082]",
  },
  HR_ADMIN: {
    label: "Workforce & HR",
    badgeClass: "bg-indigo-50 text-indigo-900 border-indigo-200",
    dotClass: "bg-indigo-700",
    activeNavClass: "bg-gradient-to-r from-indigo-700 to-[#9400FF] text-white font-semibold shadow-sm",
    activeIconClass: "text-white",
    borderAccentClass: "border-t-indigo-700",
  },
  EMPLOYEE: {
    label: "Employee Portal",
    badgeClass: "bg-[#F5EEFF] text-[#3B286B] border-purple-200",
    dotClass: "bg-purple-600",
    activeNavClass: "bg-gradient-to-r from-[#5B0BA3] to-[#7C3AED] text-white font-semibold shadow-sm",
    activeIconClass: "text-white",
    borderAccentClass: "border-t-purple-600",
  },
  INSURANCE_AGENT: {
    label: "Insurance & Claims",
    badgeClass: "bg-violet-50 text-[#5B0BA3] border-violet-200",
    dotClass: "bg-[#7000D8]",
    activeNavClass: "bg-gradient-to-r from-[#5B0BA3] to-[#9400FF] text-white font-semibold shadow-sm",
    activeIconClass: "text-white",
    borderAccentClass: "border-t-[#7000D8]",
  },
  GOVERNMENT: {
    label: "Public Health Oversight",
    badgeClass: "bg-purple-50 text-[#4B0082] border-purple-200",
    dotClass: "bg-[#7000D8]",
    activeNavClass: "bg-gradient-to-r from-[#4B0082] to-[#7C3AED] text-white font-semibold shadow-sm",
    activeIconClass: "text-white",
    borderAccentClass: "border-t-[#4B0082]",
  },
  QUALITY_ADMIN: {
    label: "Quality & Accreditation",
    badgeClass: "bg-fuchsia-50 text-[#6B21A8] border-purple-200",
    dotClass: "bg-[#9400FF]",
    activeNavClass: "bg-gradient-to-r from-[#6B21A8] to-[#A855F7] text-white font-semibold shadow-sm",
    activeIconClass: "text-white",
    borderAccentClass: "border-t-[#9400FF]",
  },
  SYSTEM_ADMIN: {
    label: "System Governance",
    badgeClass: "bg-[#2E0659] text-white border-purple-700",
    dotClass: "bg-[#C8A2FF]",
    activeNavClass: "bg-gradient-to-r from-[#4B0082] to-[#9400FF] text-white font-semibold shadow-sm",
    activeIconClass: "text-white",
    borderAccentClass: "border-t-[#4B0082]",
  },
};
