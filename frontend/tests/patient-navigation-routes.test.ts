import assert from "node:assert";
import fs from "node:fs";
import path from "node:path";

console.log("=== RUNNING PATIENT NAVIGATION & DEDICATED PAGE SEPARATION TESTS ===");

const APP_DIR = path.resolve(__dirname, "../src/app");
const PATIENT_DIR = path.join(APP_DIR, "patient");

// 1. Mandatory 13 Navigation Items specified by user prompt
const requiredNavItems = [
  { label: "Dashboard", href: "/patient/dashboard", relativePage: "dashboard/page.tsx" },
  { label: "My Health", href: "/patient/my-health", relativePage: "my-health/page.tsx" },
  { label: "Appointments", href: "/patient/appointments", relativePage: "appointments/page.tsx" },
  { label: "Medical Records", href: "/patient/medical-records", relativePage: "medical-records/page.tsx" },
  { label: "Prescriptions", href: "/patient/prescriptions", relativePage: "prescriptions/page.tsx" },
  { label: "Telemedicine", href: "/patient/telemedicine", relativePage: "telemedicine/page.tsx" },
  { label: "AI Assistant", href: "/patient/assistant", relativePage: "assistant/page.tsx" },
  { label: "Find Doctor", href: "/patient/doctors", relativePage: "doctors/page.tsx" },
  { label: "Hospitals", href: "/patient/hospitals", relativePage: "hospitals/page.tsx" },
  { label: "Insurance", href: "/patient/insurance", relativePage: "insurance/page.tsx" },
  { label: "Government Schemes", href: "/patient/government-schemes", relativePage: "government-schemes/page.tsx" },
  { label: "Emergency Support", href: "/patient/emergency", relativePage: "emergency/page.tsx" },
  { label: "Profile", href: "/patient/profile", relativePage: "profile/page.tsx" },
];

console.log("\n--- Checking disk existence for all 13 dedicated patient pages ---");
for (const item of requiredNavItems) {
  const filePath = path.join(PATIENT_DIR, item.relativePage);
  assert.ok(fs.existsSync(filePath), `Dedicated page missing on disk: ${filePath}`);
  const content = fs.readFileSync(filePath, "utf-8");
  assert.ok(content.length > 50, `Page content too short or empty: ${filePath}`);
  console.log(`[PASS] Dedicated route "${item.href}" exists on disk (${item.relativePage})`);
}

console.log("\n--- Checking PatientLayout sidebar configuration ---");
const layoutPath = path.join(PATIENT_DIR, "layout.tsx");
assert.ok(fs.existsSync(layoutPath), "PatientLayout layout.tsx does not exist");
const layoutContent = fs.readFileSync(layoutPath, "utf-8");

for (const item of requiredNavItems) {
  assert.ok(
    layoutContent.includes(item.href),
    `PatientLayout is missing navigation link to: ${item.href}`
  );
  assert.ok(
    layoutContent.includes(item.label),
    `PatientLayout is missing navigation label: "${item.label}"`
  );
  console.log(`[PASS] PatientLayout includes active link and label for "${item.label}" -> ${item.href}`);
}

console.log("\n--- Checking preserved public/global routes ---");
const preservedRoutes = [
  path.join(APP_DIR, "find-doctor/page.tsx"),
  path.join(APP_DIR, "hospitals/page.tsx"),
  path.join(APP_DIR, "emergency/page.tsx"),
  path.join(APP_DIR, "insurance/dashboard/page.tsx"),
  path.join(APP_DIR, "government/schemes/page.tsx"),
];

for (const p of preservedRoutes) {
  assert.ok(fs.existsSync(p), `Preserved route missing: ${p}`);
  console.log(`[PASS] Preserved public route exists: ${path.relative(APP_DIR, p)}`);
}

console.log("\n--- Checking DashboardShell component enhancements ---");
const shellPath = path.resolve(__dirname, "../src/components/layout/dashboard-shell.tsx");
const shellContent = fs.readFileSync(shellPath, "utf-8");
assert.ok(shellContent.includes("icon?:"), "DashboardShell NavItem must support optional icon");
assert.ok(shellContent.includes("variant = \"light\""), "DashboardShell must support light theme");
console.log("[PASS] DashboardShell icon support and light-theme enhancements verified");

console.log("\nAll 33 patient navigation and page separation assertions passed successfully!");
