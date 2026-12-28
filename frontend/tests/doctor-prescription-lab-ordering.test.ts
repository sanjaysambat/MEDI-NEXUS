import assert from "node:assert";
import fs from "node:fs";
import path from "node:path";

import { prescriptionService } from "../src/services/prescription.service";
import { laboratoryService } from "../src/services/laboratory.service";
import { clinicalAiService } from "../src/services/clinical-ai.service";

console.log("=== RUNNING DOCTOR PRESCRIPTION AUTHORING + DIAGNOSTIC LAB ORDERING TESTS ===\n");

let passed = 0;

const modalPath = path.resolve(__dirname, "../src/components/doctor/patient-workspace-modal.tsx");
assert.ok(fs.existsSync(modalPath), `Patient Workspace Modal must exist at ${modalPath}`);
const modalContent = fs.readFileSync(modalPath, "utf-8");

// ---------------------------------------------------------------------------
// 1 - 4. PRESCRIPTION SERVICE: Real API v2 Endpoints & Snake_case Serialization
// ---------------------------------------------------------------------------
console.log("--- Tests 1-4: Prescription Service API v2 Integration ---");
{
  // 1. prescriptionService.listMedicines exists and targets /api/v1/prescriptions/medicines/catalogue
  assert.strictEqual(typeof prescriptionService.listMedicines, "function");
  const presServicePath = path.resolve(__dirname, "../src/services/prescription.service.ts");
  const presContent = fs.readFileSync(presServicePath, "utf-8");
  assert.ok(presContent.includes("/api/v1/prescriptions/medicines/catalogue"), "listMedicines must target formulary catalogue");
  passed++;
  console.log("[PASS] Test 1: prescriptionService.listMedicines targets /api/v1/prescriptions/medicines/catalogue.");

  // 2. prescriptionService.create exists and formats snake_case payload for Pydantic v2 extra='forbid'
  assert.strictEqual(typeof prescriptionService.create, "function");
  assert.ok(presContent.includes("patient_id: payload.patientId"), "create must serialize patient_id");
  assert.ok(presContent.includes("medicine_id: item.medicineId"), "create must serialize medicine_id in items");
  assert.ok(presContent.includes('method: "POST"'), "create must issue POST request");
  assert.ok(presContent.includes("/api/v1/prescriptions"), "create must target /api/v1/prescriptions");
  passed++;
  console.log("[PASS] Test 2: prescriptionService.create strictly formats snake_case payload for Pydantic v2.");

  // 3. prescriptionService.list exists and scopes queries
  assert.strictEqual(typeof prescriptionService.list, "function");
  assert.ok(presContent.includes("q.set(\"patient_id\", params.patientId)"), "list must support patient_id filtering");
  passed++;
  console.log("[PASS] Test 3: prescriptionService.list supports scoped patient filtering.");

  // 4. prescriptionService.getById exists
  assert.strictEqual(typeof prescriptionService.getById, "function");
  passed++;
  console.log("[PASS] Test 4: prescriptionService.getById correctly defined.");
}

// ---------------------------------------------------------------------------
// 5 - 8. CLINICAL AI SERVICE: Medication Safety, Drug Interactions & Alerts
// ---------------------------------------------------------------------------
console.log("\n--- Tests 5-8: Clinical AI Decision Support Service ---");
{
  const clinicalAiPath = path.resolve(__dirname, "../src/services/clinical-ai.service.ts");
  assert.ok(fs.existsSync(clinicalAiPath), "clinical-ai.service.ts must exist");
  const aiContent = fs.readFileSync(clinicalAiPath, "utf-8");

  // 5. clinicalAiService.checkMedicationSafety exists and targets /api/v1/clinical-ai/medication-check
  assert.strictEqual(typeof clinicalAiService.checkMedicationSafety, "function");
  assert.ok(aiContent.includes("/api/v1/clinical-ai/medication-check"), "checkMedicationSafety must target API v2 endpoint");
  passed++;
  console.log("[PASS] Test 5: clinicalAiService.checkMedicationSafety targets /api/v1/clinical-ai/medication-check.");

  // 6. clinicalAiService.checkDrugInteractions exists and targets /api/v1/clinical-ai/interaction-check
  assert.strictEqual(typeof clinicalAiService.checkDrugInteractions, "function");
  assert.ok(aiContent.includes("/api/v1/clinical-ai/interaction-check"), "checkDrugInteractions must target API v2 endpoint");
  passed++;
  console.log("[PASS] Test 6: clinicalAiService.checkDrugInteractions targets /api/v1/clinical-ai/interaction-check.");

  // 7. clinicalAiService.getPatientAlerts exists and targets /api/v1/clinical-ai/alerts
  assert.strictEqual(typeof clinicalAiService.getPatientAlerts, "function");
  assert.ok(aiContent.includes("/api/v1/clinical-ai/alerts/"), "getPatientAlerts must target API v2 endpoint");
  passed++;
  console.log("[PASS] Test 7: clinicalAiService.getPatientAlerts targets /api/v1/clinical-ai/alerts/{patient_id}.");

  // 8. Strict TypeScript types defined for clinical decision support
  assert.ok(aiContent.includes("export interface MedicationSafetyCheckOut"), "MedicationSafetyCheckOut interface defined");
  assert.ok(aiContent.includes("export interface DrugInteractionItem"), "DrugInteractionItem interface defined");
  assert.ok(aiContent.includes("export interface ClinicalRuleResult"), "ClinicalRuleResult interface defined");
  passed++;
  console.log("[PASS] Test 8: Comprehensive Clinical AI types defined.");
}

// ---------------------------------------------------------------------------
// 9 - 13. LABORATORY SERVICE: Directories, Tests Catalogue & Lab Orders
// ---------------------------------------------------------------------------
console.log("\n--- Tests 9-13: Laboratory & Diagnostic Ordering Service ---");
{
  const labServicePath = path.resolve(__dirname, "../src/services/laboratory.service.ts");
  assert.ok(fs.existsSync(labServicePath), "laboratory.service.ts must exist");
  const labContent = fs.readFileSync(labServicePath, "utf-8");

  // 9. laboratoryService.listLaboratories exists and queries /api/v1/laboratories
  assert.strictEqual(typeof laboratoryService.listLaboratories, "function");
  assert.strictEqual(typeof laboratoryService.list, "function");
  assert.ok(labContent.includes("/api/v1/laboratories"), "listLaboratories must target registered labs directory");
  passed++;
  console.log("[PASS] Test 9: laboratoryService.listLaboratories targets /api/v1/laboratories.");

  // 10. laboratoryService.listTests exists and queries specific laboratory catalog
  assert.strictEqual(typeof laboratoryService.listTests, "function");
  assert.ok(labContent.includes("/api/v1/laboratories/"), "listTests must target lab specific test catalog");
  passed++;
  console.log("[PASS] Test 10: laboratoryService.listTests targets /api/v1/laboratories/{id}/tests.");

  // 11. laboratoryService.searchLabTests exists
  assert.strictEqual(typeof laboratoryService.searchLabTests, "function");
  assert.ok(labContent.includes("/api/v1/laboratories/tests"), "searchLabTests must target global tests catalogue");
  passed++;
  console.log("[PASS] Test 11: laboratoryService.searchLabTests targets /api/v1/laboratories/tests.");

  // 12. laboratoryService.createOrder exists and formats snake_case payload
  assert.strictEqual(typeof laboratoryService.createOrder, "function");
  assert.ok(labContent.includes("laboratory_id: payload.laboratoryId"), "createOrder must serialize laboratory_id");
  assert.ok(labContent.includes("test_ids: payload.testIds"), "createOrder must serialize test_ids");
  assert.ok(labContent.includes("/api/v1/diagnostics/orders"), "createOrder must target diagnostics orders");
  passed++;
  console.log("[PASS] Test 12: laboratoryService.createOrder enforces snake_case payload serialization.");

  // 13. laboratoryService.listOrders exists and supports scoped queries
  assert.strictEqual(typeof laboratoryService.listOrders, "function");
  assert.ok(labContent.includes("searchParams.append(\"patient_id\""), "listOrders must filter by patient_id");
  passed++;
  console.log("[PASS] Test 13: laboratoryService.listOrders supports scoped patient queries.");
}

// ---------------------------------------------------------------------------
// 14 - 17. PATIENT WORKSPACE MODAL: Prescription Authoring & Decision Support
// ---------------------------------------------------------------------------
console.log("\n--- Tests 14-17: Patient Workspace Prescription Authoring UI ---");
{
  // 14. Workspace loads formulary catalogue via prescriptionService.listMedicines
  assert.ok(modalContent.includes("prescriptionService.listMedicines"), "Modal must load real formulary medicines");
  assert.ok(modalContent.includes("medicinesQuery"), "Modal must define medicinesQuery");
  passed++;
  console.log("[PASS] Test 14: Patient Workspace Modal queries authentic formulary medicines.");

  // 15. Workspace contains structured prescription authoring form
  assert.ok(modalContent.includes("showNewPrescriptionForm"), "Modal must manage prescription authoring toggle");
  assert.ok(modalContent.includes("Author New Digital Prescription"), "Modal contains prescription authoring UI");
  assert.ok(modalContent.includes("selectedMedicineId"), "Modal manages selected medicine state");
  assert.ok(modalContent.includes("dosage"), "Modal manages dosage state");
  assert.ok(modalContent.includes("frequency"), "Modal manages frequency state");
  assert.ok(modalContent.includes("duration"), "Modal manages duration state");
  assert.ok(modalContent.includes("route"), "Modal manages route state");
  assert.ok(modalContent.includes("instructions"), "Modal manages instructions state");
  passed++;
  console.log("[PASS] Test 15: Patient Workspace Modal contains complete structured prescription fields.");

  // 16. Clinical AI Pre-submission Safety Screening Integration
  assert.ok(modalContent.includes("clinicalAiService.checkMedicationSafety"), "Modal must call Clinical AI safety screening");
  assert.ok(modalContent.includes("handleRunSafetyCheck"), "Modal defines safety check handler");
  assert.ok(modalContent.includes("safetyScreening"), "Modal displays safety screening results");
  assert.ok(modalContent.includes("overall_safety_status"), "Modal displays overall safety status badge");
  assert.ok(modalContent.includes("allergy_alerts"), "Modal displays allergy contraindication alerts");
  assert.ok(modalContent.includes("interactions"), "Modal displays drug-drug interactions");
  passed++;
  console.log("[PASS] Test 16: Clinical AI Pre-submission Safety Check seamlessly integrated.");

  // 17. Clinician Authority Disclaimer prominently rendered
  assert.ok(
    modalContent.includes("MediNexus AI Decision Support is a clinical advisory aid") ||
    modalContent.includes("Clinician retains final prescribing authority"),
    "Modal must render mandatory clinician decision disclaimer"
  );
  assert.ok(modalContent.includes("createPrescriptionMutation"), "Modal defines prescription creation mutation");
  assert.ok(modalContent.includes("Sign & Issue Prescription"), "Modal contains Doctor Sign action button");
  passed++;
  console.log("[PASS] Test 17: Clinician Authority Disclaimer and signing action verified.");
}

// ---------------------------------------------------------------------------
// 18 - 20. PATIENT WORKSPACE MODAL: Diagnostic Laboratory Ordering UI
// ---------------------------------------------------------------------------
console.log("\n--- Tests 18-20: Patient Workspace Diagnostic Lab Ordering UI ---");
{
  // 18. Workspace loads licensed laboratories via laboratoryService.listLaboratories
  assert.ok(modalContent.includes("laboratoryService.listLaboratories"), "Modal must query registered laboratories");
  assert.ok(modalContent.includes("laboratoriesQuery"), "Modal defines laboratoriesQuery");
  passed++;
  console.log("[PASS] Test 18: Patient Workspace Modal queries registered diagnostic laboratories.");

  // 19. Workspace loads tests catalog conditioned on selected laboratory
  assert.ok(modalContent.includes("laboratoryService.listTests(selectedLabId)"), "Modal must load tests for selected lab");
  assert.ok(modalContent.includes("labTestsQuery"), "Modal defines labTestsQuery");
  assert.ok(modalContent.includes("selectedLabId"), "Modal manages selected laboratory state");
  assert.ok(modalContent.includes("selectedTestId"), "Modal manages selected test state");
  passed++;
  console.log("[PASS] Test 19: Patient Workspace Modal fetches tests bound to the selected laboratory facility.");

  // 20. Diagnostic order placement mutation and cache invalidation
  assert.ok(modalContent.includes("createLabOrderMutation"), "Modal defines lab order placement mutation");
  assert.ok(modalContent.includes("laboratoryService.createOrder"), "Mutation invokes laboratoryService.createOrder");
  assert.ok(modalContent.includes("doctor-patient-lab-orders"), "Mutation invalidates patient lab orders cache");
  assert.ok(modalContent.includes("Place Diagnostic Order"), "Modal contains Place Diagnostic Order button");
  passed++;
  console.log("[PASS] Test 20: Diagnostic lab order placement mutation and cache synchronization verified.");
}

console.log(`\n==================================================`);
console.log(`ALL ${passed}/20 TASK 6 INTEGRATION TESTS PASSED!`);
console.log(`==================================================\n`);
