# MediNexus AI — Phase 3 Design System Documentation

**Authoritative Token File:** [frontend/src/styles/design-tokens.ts](file:///C:/Users/sanju/Documents/medinexus-ai(2)/medinexus-ai(1)/medinexus-ai/medinexus-ai/frontend/src/styles/design-tokens.ts)  
**Shared Primitives:** [frontend/src/components/ui/enterprise.tsx](file:///C:/Users/sanju/Documents/medinexus-ai(2)/medinexus-ai(1)/medinexus-ai/medinexus-ai/frontend/src/components/ui/enterprise.tsx) & [frontend/src/components/layout/dashboard-shell.tsx](file:///C:/Users/sanju/Documents/medinexus-ai(2)/medinexus-ai(1)/medinexus-ai/medinexus-ai/frontend/src/components/layout/dashboard-shell.tsx)

---

## 1. Visual Foundation & Palette
- **Primary Brand & Navigation:** Deep Clinical Navy (`#06101F`, `#0A1A33`, `#0F2747`) and Corporate Blue (`#0E54B3`, `#1366D6`).
- **Secondary Clinical Accent:** Medical Teal (`#0D9488`, `#0F766E`).
- **Surfaces & Borders:** Neutral page ground (`#F8FAFC`), crisp card surfaces (`#FFFFFF`), `1px` borders (`#E2E8F0` subtle / `#CBD5E1` strong).
- **Restrained Semantic States:** Success green (`#ECFDF5` / `#047857`), Warning amber (`#FFFBEB` / `#B45309`), Critical danger red (`#FEF2F2` / `#B91C1C`), Info clinical blue (`#EFF6FF` / `#1D4ED8`).
- **Role-Specific Visual Accents (`ROLE_ACCENTS`):** Explicit restrained badge, dot indicator, and active navigation styling defined for all 14 workspace keys (`PATIENT`, `DOCTOR`, `NURSE`, `PARAMEDIC`, `RADIOLOGIST`, `LAB_ADMIN`, `PHARMACY_ADMIN`, `HOSPITAL_ADMIN`, `HR_ADMIN`, `EMPLOYEE`, `INSURANCE_AGENT`, `GOVERNMENT`, `QUALITY_ADMIN`, `SYSTEM_ADMIN`).

---

## 2. Typography, Spacing, Radii, Elevation & Z-Index
- **Font Family:** `Inter` (`var(--font-sans)`) loaded in root layout.
- **Typography Scale (`TYPOGRAPHY`):** `pageTitle` (`text-xl sm:text-2xl font-bold`), `sectionTitle` (`text-base font-semibold`), `kpiLabel` (`text-[11px] uppercase tracking-wider`), `kpiValue` (`text-2xl sm:text-3xl font-bold tabular-nums`), `tableHeader` (`text-xs uppercase`).
- **Spacing & Radii (`SPACING`, `RADII`):** Consistent `space-y-6` section cadence, `p-5` card interiors, `p-4` compact KPI cards, `rounded-xl` cards (`0.75rem`), `rounded-lg` interactive controls, `rounded-full` status pills.
- **Elevation (`ELEVATION`) & Z-Index (`Z_INDEX`):** Restrained 1px borders + micro shadows (`card`), sticky header `z-30`, mobile backdrop `z-40`, slide-over drawer/popovers/modals `z-50`.
- **Responsive Breakpoints (`BREAKPOINTS`):** Verified target dimensions at Mobile `390px`, Tablet `768px`, Laptop `1280px`, and Desktop `1440px`.

---

## 3. Shared Application Shell (`DashboardShell`)
1. **Grouped Sidebar Navigation (`navGroups` / `nav`):** Supports categorized clinical sections with active `aria-current="page"` state and role-specific accent highlights; collapses into an accessible mobile drawer (`role="dialog"`, `aria-modal="true"`) below `1024px`.
2. **Contextual Top Header (`h-16`):** Displays role title, auto-derived URL breadcrumbs, live jump-to-module search filter, verified portal status pill, RBAC-gated multi-role workspace switcher (`authorizedWorkspaces.length > 1`), interactive Notification Center popover (`notificationService`), and user account menu with real `logoutAndClearSession`.

---

## 4. Enterprise UI Primitives (`enterprise.tsx`)
- **`PageHeader`:** Standardized breadcrumbs, clinical eyebrow context, title, subtitle, and primary action toolbar.
- **`KpiCard`:** Compact 4-column-ready card with `tabular-nums`, loading skeleton, real unit/subtext, semantic icon container, status pill, and optional destination link.
- **`SectionCard`:** Uniform white surface container with header slot, action slot, and optional summary footer.
- **`EnterpriseDataTable<T>`:** Generic typed data table supporting real-time text search, pill category filters, column sorting (`ArrowDownUp`), deterministic pagination, loading skeletons, error retry, honest `EmptyState`, and **automatic stacked card view below `md` (`768px`)** for zero horizontal clipping on `390px` mobile screens.
- **`BoundaryNotice`:** Clean, non-cluttered clinical safety, AI decision-support, hardware boundary, and RBAC permission disclosure banner.
- **`WorkspaceErrorBoundary`:** React ErrorBoundary preventing single-widget render faults from crashing clinical workspaces.
