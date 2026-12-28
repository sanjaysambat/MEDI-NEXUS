import assert from "node:assert";
import fs from "node:fs";
import path from "node:path";

import { emarService } from "../src/services/emar.service";
import { clinicalCodingService } from "../src/services/clinical-coding.service";
import { carePlanService } from "../src/services/care-plan.service";
import { billingService } from "../src/services/billing.service";
import { criticalValueService } from "../src/services/critical-value.service";

const frontendDir = path.resolve(__dirname, "..");

function readFile(relPath: string): string {
  return fs.readFileSync(path.join(frontendDir, relPath), "utf-8");
}

async function runTests() {
  console.log("=== RUNNING P2 PHASE 19 CORE CLINICAL HMS CONTRACT TESTS ===\n");
  let passed = 0;

  // 1. eMAR Service & Nurse Medications UI
  {
    assert.strictEqual(typeof emarService.schedule, "function");
    assert.strictEqual(typeof emarService.runSafetyCheck, "function");
    assert.strictEqual(typeof emarService.recordAdministration, "function");

    const svcSrc = readFile("src/services/emar.service.ts");
    assert.ok(svcSrc.includes("/api/v1/emar/schedules"));
    assert.ok(svcSrc.includes("/api/v1/emar/${emarId}/safety-check"));
    assert.ok(svcSrc.includes("/api/v1/emar/${emarId}/administer"));

    const pageSrc = readFile("src/app/nurse/medications/page.tsx");
    assert.ok(pageSrc.includes("emarService.schedule"));
    assert.ok(pageSrc.includes("emarService.runSafetyCheck"));
    assert.ok(pageSrc.includes("emarService.recordAdministration"));
    assert.ok(pageSrc.includes("WITHHELD") && pageSrc.includes("REFUSED") && pageSrc.includes("MISSED") && pageSrc.includes("DELAYED"));
    passed++;
  }

  // 2. Structured Clinical Coding Service & Doctor Clinical Coding UI
  {
    assert.strictEqual(typeof clinicalCodingService.listSystems, "function");
    assert.strictEqual(typeof clinicalCodingService.linkCode, "function");

    const svcSrc = readFile("src/services/clinical-coding.service.ts");
    assert.ok(svcSrc.includes("/api/v1/clinical-coding/systems"));
    assert.ok(svcSrc.includes("/api/v1/clinical-coding/links"));

    const pageSrc = readFile("src/app/doctor/clinical-coding/page.tsx");
    assert.ok(pageSrc.includes("ICD10") && pageSrc.includes("SNOMED_CT") && pageSrc.includes("LOINC"));
    assert.ok(pageSrc.includes("FORMAT_VALIDATED_UNLICENSED"));

    const docLayout = readFile("src/app/doctor/layout.tsx");
    assert.ok(docLayout.includes("/doctor/clinical-coding"));
    passed++;
  }

  // 3. Clinical Care Plans Service & Doctor Care Plans UI
  {
    assert.strictEqual(typeof carePlanService.create, "function");
    assert.strictEqual(typeof carePlanService.close, "function");

    const svcSrc = readFile("src/services/care-plan.service.ts");
    assert.ok(svcSrc.includes("/api/v1/care-plans/${planId}/close"));
    assert.ok(svcSrc.includes("/api/v1/care-plans/${planId}/items"));

    const pageSrc = readFile("src/app/doctor/care-plans/page.tsx");
    assert.ok(pageSrc.includes("carePlanService.create") && pageSrc.includes("carePlanService.close"));

    const docLayout = readFile("src/app/doctor/layout.tsx");
    assert.ok(docLayout.includes("/doctor/care-plans"));
    passed++;
  }

  // 4. Billing & RCM Service, Hospital Billing UI & Patient Billing UI
  {
    assert.strictEqual(typeof billingService.createInvoice, "function");
    assert.strictEqual(typeof billingService.recordPayment, "function");
    assert.strictEqual(typeof billingService.applyAdjustment, "function");

    const svcSrc = readFile("src/services/billing.service.ts");
    assert.ok(svcSrc.includes("/api/v1/billing/invoices/${invoiceId}/payments"));
    assert.ok(svcSrc.includes("/api/v1/billing/invoices/${invoiceId}/adjustments"));
    assert.ok(svcSrc.includes("idempotency_key:"));

    const hospPage = readFile("src/app/hospital/billing/page.tsx");
    assert.ok(hospPage.includes("billingService.createInvoice") && hospPage.includes("billingService.recordPayment"));
    assert.ok(hospPage.includes("billingService.applyAdjustment"));

    const patPage = readFile("src/app/patient/billing/page.tsx");
    assert.ok(patPage.includes("billingService.listInvoices") && patPage.includes("billingService.listTransactions"));

    const hospLayout = readFile("src/app/hospital/layout.tsx");
    assert.ok(hospLayout.includes("/hospital/billing"));
    const patLayout = readFile("src/app/patient/layout.tsx");
    assert.ok(patLayout.includes("/patient/billing"));
    passed++;
  }

  // 5. Critical Value Escalation Service & Laboratory / Doctor / Nurse UIs
  {
    assert.strictEqual(typeof criticalValueService.createThreshold, "function");
    assert.strictEqual(typeof criticalValueService.acknowledgeAlert, "function");
    assert.strictEqual(typeof criticalValueService.resolveAlert, "function");
    assert.strictEqual(typeof criticalValueService.retryNotification, "function");

    const labPage = readFile("src/app/laboratory/critical-values/page.tsx");
    assert.ok(labPage.includes("criticalValueService.createThreshold"));
    assert.ok(labPage.includes("criticalValueService.retryNotification"));
    assert.ok(labPage.includes("criticalValueService.escalateAlert"));

    const worklistPage = readFile("src/app/doctor/worklist/page.tsx");
    assert.ok(worklistPage.includes("criticalValueService.acknowledgeAlert"));
    assert.ok(worklistPage.includes("criticalValueService.resolveAlert"));

    const nurseAlerts = readFile("src/app/nurse/alerts/page.tsx");
    assert.ok(nurseAlerts.includes("criticalValueService.acknowledgeAlert"));

    const labLayout = readFile("src/app/laboratory/layout.tsx");
    assert.ok(labLayout.includes("/laboratory/critical-values"));
    passed++;
  }

  console.log(`\n=== ALL ${passed} PHASE 19 FRONTEND CONTRACT TEST GROUPS PASSED ===`);
}

runTests().catch((err) => {
  console.error("Phase 19 frontend contract test failed:", err);
  process.exit(1);
});
