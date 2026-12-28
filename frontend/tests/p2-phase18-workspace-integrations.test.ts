import assert from "node:assert";
import fs from "node:fs";
import path from "node:path";

import { insuranceService } from "../src/services/insurance.service";
import { radiologyService } from "../src/services/radiology.service";
import { adminService } from "../src/services/admin.service";
import { qualityService } from "../src/services/quality.service";

const frontendDir = path.resolve(__dirname, "..");

function readPage(relPath: string): string {
  return fs.readFileSync(path.join(frontendDir, relPath), "utf-8");
}

async function runTests() {
  console.log("=== RUNNING P2 PHASE 18 WORKSPACE INTEGRATION CONTRACT TESTS ===\n");
  let passed = 0;

  // 1. Pharmacy Inventory & Dispensing complete wiring + INR formatting
  {
    const inv = readPage("src/app/pharmacy/inventory/page.tsx");
    assert.ok(inv.includes("addInventory"), "Inventory page must wire addInventory");
    assert.ok(inv.includes("adjustInventory"), "Inventory page must wire adjustInventory");
    assert.ok(inv.includes("listInventoryTransactions"), "Inventory page must wire listInventoryTransactions");
    assert.ok(inv.includes("Negative stock is forbidden"), "Inventory page must guard negative stock");

    const disp = readPage("src/app/pharmacy/dispensing/page.tsx");
    assert.ok(disp.includes("verifiedPrescription"), "Dispensing must preserve non-active verified token rx");
    passed++;
  }

  // 2. Hospital Admin Departments, Services, Ambulances, Blood Bank & Inpatient errors
  {
    const depts = readPage("src/app/hospital/departments/page.tsx");
    assert.ok(depts.includes("updateDepartment") && depts.includes("deleteDepartment"));

    const svcs = readPage("src/app/hospital/services/page.tsx");
    assert.ok(svcs.includes("updateService") && svcs.includes("deleteService"));

    const bb = readPage("src/app/hospital/blood-bank/page.tsx");
    assert.ok(bb.includes("updateBloodAvailability"));

    const amb = readPage("src/app/hospital/ambulances/page.tsx");
    assert.ok(amb.includes("updateAmbulance") && amb.includes("SYSTEM_ADMIN"));

    const inp = readPage("src/app/hospital/inpatient/page.tsx");
    assert.ok(inp.includes("failedRequests"), "Inpatient page must surface rejected Promise.allSettled results");
    passed++;
  }

  // 3. Patient Workspace routes, uploads, insurance CRUD, emergency editor, Rx PDF
  {
    const dash = readPage("src/app/patient/dashboard/page.tsx");
    assert.ok(dash.includes('href="/patient/consents"'), "Consent quick action must route to /patient/consents");

    const mr = readPage("src/app/patient/medical-records/page.tsx");
    assert.ok(mr.includes("documentsService.upload"), "Medical records must support encrypted upload");
    assert.ok(mr.includes("recordsQuery.isError ||"), "isAnyError must use logical OR");

    const ins = readPage("src/app/patient/insurance/page.tsx");
    assert.ok(ins.includes("createPolicy") && ins.includes("createClaim") && ins.includes("createPreauthorization"));
    assert.ok(ins.includes("cancelDraftPreauthorization"));

    const emg = readPage("src/app/patient/emergency/page.tsx");
    assert.ok(emg.includes("updateOwnProfile"));

    const rx = readPage("src/app/patient/prescriptions/page.tsx");
    assert.ok(rx.includes("DISPENSED") && rx.includes("/api/v1/prescriptions/${rxId}/pdf"));
    passed++;
  }

  // 4. Insurance service snake_case payload contract + cancel preauth + Reports analytics
  {
    assert.strictEqual(typeof insuranceService.cancelDraftPreauthorization, "function");
    const insSvc = readPage("src/services/insurance.service.ts");
    assert.ok(insSvc.includes("provider_id:") && insSvc.includes("policy_number:"));
    assert.ok(insSvc.includes("/api/v1/insurance/preauthorizations/${requestId}/cancel"));

    const insRep = readPage("src/app/insurance/reports/page.tsx");
    assert.ok(insRep.includes("analyticsService.insuranceAnalytics"));

    const insPa = readPage("src/app/insurance/pre-authorizations/page.tsx");
    assert.ok(insPa.includes("cancelPreauthMutation"));
    passed++;
  }

  // 5. Government partial update preservation & Providers pagination
  {
    const govAdm = readPage("src/app/government/admin/page.tsx");
    assert.ok(govAdm.includes("Reload Latest Version"));
    const govProv = readPage("src/app/government/providers/page.tsx");
    assert.ok(govProv.includes("Previous") && govProv.includes("Next"));
    passed++;
  }

  // 6. HR Admin, Clinical Quality, Radiology & Super Admin (zero synthetic emails + full CRUD)
  {
    const hrStaff = readPage("src/app/hr/staff/page.tsx");
    assert.ok(hrStaff.includes("createPersistedStaff") && hrStaff.includes("deletePersistedStaff"));

    const hrDetail = readPage("src/app/hr/staff/[id]/page.tsx");
    assert.ok(hrDetail.includes("updatePersistedStaff") && hrDetail.includes("deletePersistedStaff"));

    const qInd = readPage("src/app/quality/quality-indicators/page.tsx");
    assert.ok(
      qInd.includes("createPersistedIndicator") &&
        qInd.includes("updatePersistedIndicator") &&
        qInd.includes("deletePersistedIndicator"),
    );
    assert.strictEqual(typeof qualityService.deletePersistedIndicator, "function");

    const qRep = readPage("src/app/quality/reports/page.tsx");
    assert.ok(qRep.includes("Export JSON Register") && qRep.includes("Export PDF (Not Implemented)"));

    assert.strictEqual(typeof radiologyService.getDocumentResult, "function");
    const radRep = readPage("src/app/radiology/reports/page.tsx");
    assert.ok(radRep.includes("getDocumentResult"));
    const radView = readPage("src/app/radiology/viewer/page.tsx");
    assert.ok(radView.includes("downloadDocument") && radView.includes("getDocumentResult"));

    const admUsers = readPage("src/app/admin/users/page.tsx");
    assert.ok(!admUsers.includes("@medinexus.org"), "Synthetic fallback email generator must be removed");
    assert.ok(admUsers.includes("assignUserFacilityOwnership") && admUsers.includes("deletePlatformUser"));
    assert.strictEqual(typeof adminService.assignUserFacilityOwnership, "function");
    assert.strictEqual(typeof adminService.getHealthMetrics, "function");

    const sysHealth = readPage("src/app/admin/system-health/page.tsx");
    assert.ok(sysHealth.includes("getHealthMetrics"));
    passed++;
  }

  console.log(`\nALL P2 PHASE 18 WORKSPACE INTEGRATION CONTRACT TESTS PASSED (${passed}/6)!`);
}

export default runTests;
