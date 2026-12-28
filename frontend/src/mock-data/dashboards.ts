import type { Metric, Point } from "@/types";

export type RoleKey = "doctor" | "hospital" | "laboratory" | "pharmacy" | "insurance" | "government" | "admin";
export type RoleConfig = {
  title: string; subtitle: string; metrics: Metric[]; chartTitle: string; chart: Point[];
  tableTitle: string; columns: string[]; rows: string[][]; nav: { label: string; href: string }[];
};

const wk = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat"];
const series = (v: number[], w: number[] = []): Point[] => wk.map((name, i) => ({ name, value: v[i], value2: w[i] }));

export const roleConfigs: Record<RoleKey, RoleConfig> = {
  doctor: {
    title: "Doctor workspace", subtitle: "Today's queue, reports and follow-ups",
    metrics: [{ label: "Today's appointments", value: "18", tone: "info" }, { label: "In queue", value: "5", tone: "warn" }, { label: "AI report summaries", value: "9", delta: "3 need review", tone: "info" }, { label: "Follow-ups due", value: "7", tone: "warn" }],
    chartTitle: "Consultations this week", chart: series([14, 18, 21, 16, 22, 9], [10, 12, 15, 13, 17, 7]),
    tableTitle: "Patient queue", columns: ["Patient", "Reason", "Time", "Status"],
    rows: [["A. Kumar", "Chest discomfort follow-up", "10:30", "Waiting"], ["S. Devi", "Lab report review", "10:50", "Waiting"], ["R. Pillai", "X-ray review", "11:15", "Scheduled"], ["M. Thomas", "Prescription renewal", "11:40", "Scheduled"]],
    nav: [{ label: "Dashboard", href: "/doctor/dashboard" }, { label: "Appointments", href: "/doctor/appointments" }, { label: "Schedule", href: "/doctor/schedule" }],
  },
  hospital: {
    title: "Hospital operations", subtitle: "Beds, departments and live capacity",
    metrics: [{ label: "Admitted patients", value: "412", tone: "info" }, { label: "ICU beds free", value: "6 / 40", tone: "warn" }, { label: "ER wait (avg)", value: "14 min", tone: "ok" }, { label: "Appointments today", value: "286", tone: "info" }],
    chartTitle: "Bed utilisation", chart: series([78, 81, 84, 79, 88, 72], [60, 64, 66, 61, 70, 55]),
    tableTitle: "Departments", columns: ["Department", "Doctors on duty", "Occupancy", "Status"],
    rows: [["Emergency", "8", "72%", "Normal"], ["Cardiology", "5", "81%", "Busy"], ["Orthopedics", "4", "64%", "Normal"], ["Pediatrics", "6", "58%", "Normal"]],
    nav: [{ label: "Dashboard", href: "/hospital/dashboard" }, { label: "Profile", href: "/hospital/profile" }, { label: "Departments", href: "/hospital/departments" }, { label: "Doctors", href: "/hospital/doctors" }, { label: "Services", href: "/hospital/services" }, { label: "Appointments", href: "/hospital/appointments" }],
  },
  laboratory: {
    title: "Laboratory", subtitle: "Orders, samples and result verification",
    metrics: [{ label: "New test orders", value: "64", tone: "info" }, { label: "Samples in process", value: "38", tone: "warn" }, { label: "Awaiting verification", value: "12", tone: "warn" }, { label: "Reports released", value: "141", tone: "ok" }],
    chartTitle: "Tests per day", chart: series([90, 104, 98, 120, 111, 68], [80, 92, 90, 105, 99, 60]),
    tableTitle: "Sample status", columns: ["Order", "Test", "Requested by", "Status"],
    rows: [["LB-2041", "CBC", "Dr. Rao", "Processing"], ["LB-2042", "HbA1c", "Dr. Sheikh", "Collected"], ["LB-2043", "Lipid profile", "Dr. Menon", "Verification"], ["LB-2044", "Thyroid panel", "Dr. Iyer", "Released"]],
    nav: [{ label: "Dashboard", href: "/laboratory/dashboard" }],
  },
  pharmacy: {
    title: "Pharmacy", subtitle: "Inventory, prescriptions and orders",
    metrics: [{ label: "Prescriptions today", value: "93", tone: "info" }, { label: "Low-stock items", value: "11", tone: "danger" }, { label: "Expiring in 30 days", value: "7", tone: "warn" }, { label: "Open orders", value: "26", tone: "info" }],
    chartTitle: "Orders per day", chart: series([48, 52, 61, 57, 66, 40], [40, 44, 50, 49, 55, 33]),
    tableTitle: "Low-stock alerts", columns: ["Medicine", "Form", "In stock", "Reorder level"],
    rows: [["Paracetamol 500 mg", "Tablet", "120", "300"], ["Amoxicillin 250 mg", "Capsule", "45", "150"], ["ORS sachets", "Powder", "60", "200"], ["Insulin glargine", "Pen", "9", "30"]],
    nav: [{ label: "Dashboard", href: "/pharmacy/dashboard" }],
  },
  insurance: {
    title: "Insurance desk", subtitle: "Policies, claims and pre-authorizations",
    metrics: [{ label: "Open claims", value: "238", tone: "info" }, { label: "Pre-auth pending", value: "41", tone: "warn" }, { label: "Approved this week", value: "109", tone: "ok" }, { label: "Rejected", value: "14", tone: "danger" }],
    chartTitle: "Claims processed", chart: series([32, 41, 38, 52, 47, 20], [26, 33, 31, 44, 39, 16]),
    tableTitle: "Pending requests", columns: ["Claim", "Hospital", "Amount", "Stage"],
    rows: [["CL-7712", "Meridian General", "₹84,000", "Document verification"], ["CL-7713", "Lakeview Heart", "₹2,10,000", "Pre-authorization"], ["CL-7714", "City Care", "₹12,500", "Bill review"], ["CL-7715", "Little Steps", "₹46,000", "Document verification"]],
    nav: [{ label: "Dashboard", href: "/insurance/dashboard" }],
  },
  government: {
    title: "Government healthcare", subtitle: "Scheme applications and public hospital coverage",
    metrics: [{ label: "Applications received", value: "1,284", tone: "info" }, { label: "Under verification", value: "312", tone: "warn" }, { label: "Public hospitals listed", value: "96", tone: "info" }, { label: "Scheme data source", value: "Not connected", tone: "warn" }],
    chartTitle: "Applications per day", chart: series([120, 140, 135, 160, 150, 70], [90, 110, 108, 130, 122, 52]),
    tableTitle: "Recent applications", columns: ["Reference", "Scheme", "Submitted", "Status"],
    rows: [["GA-1001", "Sample scheme A", "Today", "Under review"], ["GA-1002", "Sample scheme B", "Yesterday", "Documents requested"], ["GA-1003", "Sample scheme A", "2 days ago", "Verified"]],
    nav: [{ label: "Dashboard", href: "/government/dashboard" }],
  },
  admin: {
    title: "Platform administration", subtitle: "Users, AI usage, system health and audit",
    metrics: [{ label: "Active users", value: "18,420", tone: "info" }, { label: "AI requests (24h)", value: "9,310", tone: "info" }, { label: "System health", value: "All systems normal", tone: "ok" }, { label: "Audit events (24h)", value: "2,114", tone: "info" }],
    chartTitle: "AI usage", chart: series([6200, 7100, 7600, 8200, 9310, 4100], [5100, 5900, 6400, 7000, 7800, 3500]),
    tableTitle: "Audit log", columns: ["Time", "Actor", "Action", "Result"],
    rows: [["10:42", "admin.sara", "Approved doctor verification", "Success"], ["10:31", "system", "Token refresh job", "Success"], ["10:12", "lab.ops", "Exported report batch", "Success"], ["09:58", "unknown", "Failed sign-in (3 attempts)", "Blocked"]],
    nav: [{ label: "Dashboard", href: "/admin/dashboard" }],
  },
};
