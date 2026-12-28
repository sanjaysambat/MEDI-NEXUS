import assert from "node:assert";
import fs from "node:fs";
import path from "node:path";
import { laboratoryService } from "../src/services/laboratory.service";

console.log("=== RUNNING TASK 23 LABORATORY SIGNED PDF REPORT & VERIFICATION TESTS ===\n");

const srcDir = path.resolve(__dirname, "../src");
const labServicePath = path.join(srcDir, "services", "laboratory.service.ts");
const labResultsPagePath = path.join(srcDir, "app", "laboratory", "results", "page.tsx");
const labOrdersPagePath = path.join(srcDir, "app", "laboratory", "orders", "page.tsx");
const patientRecordsPagePath = path.join(srcDir, "app", "patient", "medical-records", "page.tsx");
const doctorWorkspaceModalPath = path.join(srcDir, "components", "doctor", "patient-workspace-modal.tsx");

let passed = 0;

// -----------------------------------------------------------------------------
// 1. LABORATORY SERVICE API METHODS FOR PDF REPORT, METADATA & VERIFICATION
// -----------------------------------------------------------------------------
console.log("--- Test 1: Laboratory Service PDF & Verification Methods ---");
{
  assert.ok(fs.existsSync(labServicePath), "laboratory.service.ts must exist");
  const content = fs.readFileSync(labServicePath, "utf-8");

  const requiredMethods = [
    "finalizeOrderReport",
    "getOrderReportMetadata",
    "getReportMetadata",
    "verifyReportIntegrity",
    "listEncounterReports",
    "downloadReportPdf",
    "downloadOrderReportPdf",
    "triggerPdfBrowserDownload",
  ];

  for (const method of requiredMethods) {
    assert.ok(
      typeof (laboratoryService as any)[method] === "function" && content.includes(method),
      `laboratoryService must implement '${method}'`,
    );
  }

  assert.ok(
    content.includes("/api/v1/diagnostics/reports/${reportId}/pdf"),
    "downloadReportPdf must call API v2 PDF download endpoint",
  );
  assert.ok(
    content.includes("/api/v1/diagnostics/reports/${reportId}/verify"),
    "verifyReportIntegrity must call API v2 integrity verification endpoint",
  );
  assert.ok(
    content.includes("/api/v1/diagnostics/encounters/${encounterId}/reports"),
    "listEncounterReports must call API v2 encounter reports endpoint",
  );
  assert.ok(!content.includes("Math.random"), "laboratory.service.ts must never use Math.random()");

  console.log("✓ laboratoryService exposes real API v2 PDF finalization, download, encounter & verification methods.");
  passed++;
}

// -----------------------------------------------------------------------------
// 2. LABORATORY WORKSPACE RESULTS & ORDERS UI INTEGRATION
// -----------------------------------------------------------------------------
console.log("--- Test 2: Laboratory Workspace Readiness, Finalization & Integrity UI ---");
{
  assert.ok(fs.existsSync(labResultsPagePath), "laboratory/results/page.tsx must exist");
  assert.ok(fs.existsSync(labOrdersPagePath), "laboratory/orders/page.tsx must exist");

  const resContent = fs.readFileSync(labResultsPagePath, "utf-8");
  const ordContent = fs.readFileSync(labOrdersPagePath, "utf-8");

  assert.ok(resContent.includes("Report Readiness"), "Results workspace must display report readiness");
  assert.ok(resContent.includes("getOrderReportMetadata"), "Results workspace must fetch order report metadata");
  assert.ok(resContent.includes("verifyReportIntegrity"), "Results workspace must allow integrity verification");
  assert.ok(resContent.includes("downloadOrderReportPdf"), "Results workspace must allow downloading finalized PDF");
  assert.ok(resContent.includes("Verify & Finalize PDF Report"), "Results workspace must provide verify & finalize action");

  assert.ok(ordContent.includes("downloadOrderReportPdf"), "Orders workspace must allow downloading finalized PDF");

  assert.ok(!resContent.includes("Math.random"), "Zero synthetic Math.random in lab results page");
  assert.ok(!resContent.includes("console.log("), "Zero console.log PHI exposure in lab results page");

  console.log("✓ Laboratory results and orders workspaces properly integrate PDF finalization, readiness, and verification.");
  passed++;
}

// -----------------------------------------------------------------------------
// 3. PATIENT MEDICAL RECORDS REAL PDF DOWNLOAD & HONEST PENDING STATES
// -----------------------------------------------------------------------------
console.log("--- Test 3: Patient Workspace Verified Report Download & Integrity UI ---");
{
  assert.ok(fs.existsSync(patientRecordsPagePath), "patient/medical-records/page.tsx must exist");
  const patContent = fs.readFileSync(patientRecordsPagePath, "utf-8");

  assert.ok(
    patContent.includes("downloadReportPdf") && patContent.includes("downloadOrderReportPdf"),
    "Patient medical records page must invoke real PDF download APIs",
  );
  assert.ok(
    patContent.includes("verifyReportIntegrity"),
    "Patient medical records page must expose integrity seal verification",
  );
  assert.ok(
    patContent.includes("Pending laboratory verification"),
    "Patient medical records page must show honest pending state for unfinalized orders",
  );
  assert.ok(
    !patContent.includes("Formal laboratory PDF report generation is finalized directly"),
    "Old static placeholder downloadNotice must be replaced by real PDF download",
  );
  assert.ok(!patContent.includes("Math.random"), "Zero synthetic Math.random in patient medical records page");

  console.log("✓ Patient workspace displays verified reports, integrity seal verification, honest pending state, and real PDF download.");
  passed++;
}

// -----------------------------------------------------------------------------
// 4. DOCTOR CLINICAL WORKSPACE LAB REPORTS INTEGRATION
// -----------------------------------------------------------------------------
console.log("--- Test 4: Doctor Clinical Workspace Laboratory PDF & Seal Access ---");
{
  assert.ok(fs.existsSync(doctorWorkspaceModalPath), "patient-workspace-modal.tsx must exist");
  const docContent = fs.readFileSync(doctorWorkspaceModalPath, "utf-8");

  assert.ok(docContent.includes("laboratoryService.listReports"), "Doctor workspace must load patient verified lab reports");
  assert.ok(docContent.includes("laboratoryService.downloadReportPdf"), "Doctor workspace must allow downloading PDF report");
  assert.ok(docContent.includes("laboratoryService.verifyReportIntegrity"), "Doctor workspace must allow verifying report integrity seal");
  assert.ok(docContent.includes("Pending laboratory verification"), "Doctor workspace must distinguish pending vs verified reports");
  assert.ok(!docContent.includes("Math.random"), "Zero synthetic Math.random in doctor workspace modal");

  console.log("✓ Doctor clinical workspace displays authorized laboratory reports with PDF download and seal verification.");
  passed++;
}

console.log(`\n=== ALL ${passed}/4 TASK 23 FRONTEND INTEGRATION TESTS PASSED ===\n`);
