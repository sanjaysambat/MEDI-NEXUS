import assert from "node:assert";
import fs from "node:fs";
import path from "node:path";

import { integrationsService } from "../src/services/integrations.service";
import { isRolesAuthorizedForRoute } from "../src/constants/roles";

const frontendDir = path.resolve(__dirname, "..");

function readFile(relPath: string): string {
  return fs.readFileSync(path.join(frontendDir, relPath), "utf-8");
}

async function runTests() {
  console.log("=== RUNNING P2 PHASE 21 ENTERPRISE INTEGRATION CONTRACT TESTS ===\n");
  let passed = 0;

  // 1. Integrations Service API Alignment
  {
    assert.strictEqual(typeof integrationsService.getObservabilityHealth, "function");
    assert.strictEqual(typeof integrationsService.enqueueJob, "function");
    assert.strictEqual(typeof integrationsService.processDueJobs, "function");
    assert.strictEqual(typeof integrationsService.retryDeadLetterJob, "function");
    assert.strictEqual(typeof integrationsService.ingestHl7, "function");
    assert.strictEqual(typeof integrationsService.getDicomWebStatus, "function");
    assert.strictEqual(typeof integrationsService.getFhirCarePlans, "function");

    const svcSrc = readFile("src/services/integrations.service.ts");
    assert.ok(svcSrc.includes("/api/v1/integrations/health"));
    assert.ok(svcSrc.includes("/api/v1/integrations/jobs"));
    assert.ok(svcSrc.includes("/api/v1/integrations/hl7/ingest"));
    assert.ok(svcSrc.includes("/api/v1/integrations/dicomweb/status"));
    assert.ok(svcSrc.includes("/api/v1/interoperability/care-plans/"));
    passed++;
  }

  // 2. Enterprise Integrations UI & Navigation Link + RBAC Boundary
  {
    const pageSrc = readFile("src/app/admin/integrations/page.tsx");
    assert.ok(pageSrc.includes("integrationsService.getObservabilityHealth"));
    assert.ok(pageSrc.includes("integrationsService.processDueJobs"));
    assert.ok(pageSrc.includes("integrationsService.ingestHl7"));
    assert.ok(pageSrc.includes("No Fabricated HEALTHY States"));

    const adminLayout = readFile("src/app/admin/layout.tsx");
    assert.ok(adminLayout.includes("/admin/integrations"));

    assert.strictEqual(
      isRolesAuthorizedForRoute(["SYSTEM_ADMIN"], "SYSTEM_ADMIN", "/admin/integrations"),
      true,
    );
    assert.strictEqual(
      isRolesAuthorizedForRoute(["PATIENT"], "PATIENT", "/admin/integrations"),
      false,
    );
    assert.strictEqual(
      isRolesAuthorizedForRoute(["DOCTOR"], "DOCTOR", "/admin/integrations"),
      false,
    );
    passed++;
  }

  console.log(`\nALL ${passed}/${passed} P2 PHASE 21 ENTERPRISE INTEGRATION CONTRACT TESTS PASSED`);
}

runTests().catch((err) => {
  console.error("Phase 21 contract test failed:", err);
  process.exit(1);
});
