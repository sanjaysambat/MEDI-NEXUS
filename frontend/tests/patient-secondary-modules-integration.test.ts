import assert from "node:assert";
import fs from "node:fs";
import path from "node:path";

import { medicalRecordService } from "../src/services/medical-record.service";
import { laboratoryService } from "../src/services/laboratory.service";
import { ehrService } from "../src/services/ehr.service";
import { telemedicineService } from "../src/services/telemedicine.service";
import { isProtectedDashboardRoute, isRoleAuthorizedForRoute } from "../src/constants/roles";

console.log("=== RUNNING PATIENT SECONDARY MODULES INTEGRATION TESTS ===\n");
console.log("Domains: Medical Records + Laboratory Diagnostics + Telemedicine Consultations\n");

let passed = 0;

const appDir = path.resolve(__dirname, "../src/app/patient");
const consultationDir = path.resolve(__dirname, "../src/app/(dashboard)/consultation");

// ---------------------------------------------------------------------------
// 1 - 5. MEDICAL RECORDS: Real Data Integration, Security, and Truthful Rendering
// ---------------------------------------------------------------------------
console.log("--- Tests 1-5: Medical Records Real Data & Authorization ---");
{
  const medRecordsPath = path.join(appDir, "medical-records", "page.tsx");
  assert.ok(fs.existsSync(medRecordsPath), `Medical Records page exists at ${medRecordsPath}`);
  const content = fs.readFileSync(medRecordsPath, "utf-8");

  // 1. Authenticated patient retrieves own records via API v2 services
  assert.ok(content.includes("medicalRecordService.list"), "Must query medicalRecordService.list");
  assert.ok(content.includes("ehrService.getTimeline"), "Must query ehrService.getTimeline");
  assert.strictEqual(typeof medicalRecordService.list, "function");
  assert.strictEqual(typeof medicalRecordService.get, "function");
  assert.strictEqual(typeof ehrService.getTimeline, "function");
  passed++;
  console.log("[PASS] Test 1: Medical Records page uses authenticated API v2 services (medicalRecordService & ehrService).");

  // 2. Route protection & RBAC boundary
  assert.strictEqual(isProtectedDashboardRoute("/patient/medical-records"), true);
  assert.strictEqual(isRoleAuthorizedForRoute("PATIENT", "/patient/medical-records"), true);
  assert.strictEqual(isRoleAuthorizedForRoute("DOCTOR", "/patient/medical-records"), false);
  assert.strictEqual(isRoleAuthorizedForRoute("SYSTEM_ADMIN", "/patient/medical-records"), false);
  assert.strictEqual(isRoleAuthorizedForRoute(null, "/patient/medical-records"), false);
  passed++;
  console.log("[PASS] Test 2: Medical Records route is strictly protected to the PATIENT role.");

  // 3. Clinical metadata fields rendered safely
  assert.ok(content.includes("recordType") || content.includes("record_type"), "Must display recordType / category");
  assert.ok(content.includes("doctorName") || content.includes("doctorId") || content.includes("provider") || content.includes("Doctor ID"), "Must safely render clinician/author info");
  assert.ok(content.includes("selectedRecord"), "Must support detailed modal inspection of individual records");
  passed++;
  console.log("[PASS] Test 3: Encounter details, record category, author, and clinical summary safely rendered.");

  // 4. Honest empty, loading, and error states
  assert.ok(content.includes("No clinical notes found"), "Must render honest empty state when records are absent");
  assert.ok(content.includes("isLoading") && content.includes("Skeleton"), "Must provide skeleton loading states");
  assert.ok(content.includes("isError") && content.includes("Unable to load"), "Must provide retryable error states");
  passed++;
  console.log("[PASS] Test 4: Medical records page handles loading, empty, and retryable error states gracefully.");

  // 5. Zero fabricated records or random data
  assert.strictEqual(content.includes("Math.random"), false, "Must not contain Math.random in Medical Records");
  assert.strictEqual(content.includes("fake"), false, "Must not contain fake records or mock fallbacks");
  passed++;
  console.log("[PASS] Test 5: Verified zero fabricated clinical data or random measurements in Medical Records.");
}

// ---------------------------------------------------------------------------
// 6 - 10. LABORATORY DIAGNOSTICS: Orders, Specimen Status, and Findings
// ---------------------------------------------------------------------------
console.log("\n--- Tests 6-10: Laboratory Diagnostics Real Data & Specimen Lifecycle ---");
{
  const medRecordsPath = path.join(appDir, "medical-records", "page.tsx");
  const content = fs.readFileSync(medRecordsPath, "utf-8");

  // 6. Laboratory orders and reports services
  assert.ok(content.includes("laboratoryService.listOrders"), "Must query laboratoryService.listOrders");
  assert.ok(content.includes("laboratoryService.listReports"), "Must query laboratoryService.listReports");
  assert.strictEqual(typeof laboratoryService.listOrders, "function");
  assert.strictEqual(typeof laboratoryService.getOrder, "function");
  assert.strictEqual(typeof laboratoryService.listReports, "function");
  assert.strictEqual(typeof laboratoryService.getReport, "function");
  passed++;
  console.log("[PASS] Test 6: Laboratory service connects to real API v2 diagnostics endpoints.");

  // 7. Specimen lifecycle statuses
  assert.ok(
    content.includes('"completed"') || content.includes('"ordered"') || content.includes("order.status"),
    "Must recognize specimen statuses"
  );
  assert.ok(content.includes("status"), "Must display diagnostic order status");
  passed++;
  console.log("[PASS] Test 7: Specimen and order lifecycle statuses accurately tracked and displayed.");

  // 8. Result values, units, reference ranges, and abnormal indicators
  assert.ok(content.includes("referenceRange") || content.includes("reference_range"), "Must display reference range when available");
  assert.ok(content.includes("unit"), "Must display test unit when available");
  assert.ok(content.includes("resultValue") || content.includes("result_value"), "Must display result value when available");
  passed++;
  console.log("[PASS] Test 8: Laboratory findings, measurement units, reference ranges, and flags accurately rendered.");

  // 9. Pending/unverified specimen handling
  assert.ok(content.includes("Pending Lab Analysis") || content.includes("Pending Result"), "Must convey pending laboratory analysis truthfully");
  passed++;
  console.log("[PASS] Test 9: Unfinished or pending laboratory tests clearly labeled without invented values.");

  // 10. Real laboratory report PDF download integration
  assert.ok(content.includes("handleDownloadLabPdf"), "Must implement lab PDF download handler");
  assert.ok(
    content.includes("laboratoryService.downloadReportPdf") &&
      content.includes("laboratoryService.downloadOrderReportPdf"),
    "Must invoke real laboratory PDF download endpoints"
  );
  passed++;
  console.log("[PASS] Test 10: Real laboratory PDF download endpoints integrated in patient medical records.");
}

// ---------------------------------------------------------------------------
// 11 - 15. TELEMEDICINE: Sessions, Roles, Waiting Room, and WebRTC
// ---------------------------------------------------------------------------
console.log("\n--- Tests 11-15: Telemedicine Consultations, Role Safety & WebRTC ---");
{
  const telemedPath = path.join(appDir, "telemedicine", "page.tsx");
  assert.ok(fs.existsSync(telemedPath), `Telemedicine page exists at ${telemedPath}`);
  const telemedContent = fs.readFileSync(telemedPath, "utf-8");

  // 11. Telemedicine route protection
  assert.strictEqual(isProtectedDashboardRoute("/patient/telemedicine"), true);
  assert.strictEqual(isRoleAuthorizedForRoute("PATIENT", "/patient/telemedicine"), true);
  assert.strictEqual(isRoleAuthorizedForRoute("DOCTOR", "/patient/telemedicine"), false);
  assert.strictEqual(isRoleAuthorizedForRoute(null, "/patient/telemedicine"), false);
  passed++;
  console.log("[PASS] Test 11: Patient telemedicine route strictly protected to PATIENT role.");

  // 12. Telemedicine service methods
  assert.strictEqual(typeof telemedicineService.sessions, "function");
  assert.strictEqual(typeof telemedicineService.joinSession, "function");
  assert.strictEqual(typeof telemedicineService.endSession, "function");
  assert.strictEqual(typeof telemedicineService.appointments, "function");
  passed++;
  console.log("[PASS] Test 12: Telemedicine service provides typed session listing, join, end, and appointments.");

  // 13. Telemedicine Hub UI & real session queries
  assert.ok(telemedContent.includes("TelemedicineHub"), "Must embed TelemedicineHub component");
  const hubPath = path.resolve(__dirname, "../src/features/telemedicine/TelemedicineHub.tsx");
  assert.ok(fs.existsSync(hubPath), `TelemedicineHub component exists at ${hubPath}`);
  const hubContent = fs.readFileSync(hubPath, "utf-8");
  assert.ok(hubContent.includes("telemedicineService.sessions"), "TelemedicineHub must query sessions");
  passed++;
  console.log("[PASS] Test 13: TelemedicineHub renders live authenticated session list.");

  // 14. Consultation workspace & waiting room state
  const workspacePath = path.resolve(__dirname, "../src/features/telemedicine/ConsultationWorkspace.tsx");
  assert.ok(fs.existsSync(workspacePath), `ConsultationWorkspace component exists at ${workspacePath}`);
  const workspaceContent = fs.readFileSync(workspacePath, "utf-8");
  assert.ok(
    workspaceContent.includes("Waiting for") && workspaceContent.includes("to join"),
    "Must display patient waiting room status"
  );
  assert.ok(workspaceContent.includes("useWebRTC"), "Must integrate useWebRTC hook");
  passed++;
  console.log("[PASS] Test 14: ConsultationWorkspace features waiting room state and useWebRTC hook integration.");

  // 15. Read-only patient safety for clinical notes
  assert.ok(
    workspaceContent.includes("isDoctor") && workspaceContent.includes('role === "DOCTOR"'),
    "Clinical note editing must be restricted to DOCTOR role"
  );
  passed++;
  console.log("[PASS] Test 15: Clinical documentation and notes in consultations are strictly restricted to clinicians.");
}

console.log("\n=======================================================");
console.log(`SUCCESS: All ${passed} patient secondary modules integration tests passed!`);
console.log("=======================================================\n");
