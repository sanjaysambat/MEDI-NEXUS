import assert from "node:assert";
import fs from "node:fs";
import path from "node:path";

import { emergencyService } from "../src/services/emergency.service";
import { adminService } from "../src/services/admin.service";
import { nurseService } from "../src/services/nurse.service";
import { vitalsService } from "../src/services/vitals.service";
import { hrService } from "../src/services/hr.service";
import { doctorService } from "../src/services/doctor.service";
import { qualityService } from "../src/services/quality.service";

const frontendDir = path.resolve(__dirname, "..");

async function runTests() {
  console.log("=== RUNNING P2 PHASE 17 P0 REMEDIATION CONTRACT TESTS ===\n");
  let passed = 0;

  // 1. Nurse recordVitalsSafe MUST fail loudly when API rejects (never fake success: true)
  {
    const origRecord = vitalsService.recordVitals;
    vitalsService.recordVitals = async () => {
      const err: any = new Error("Forbidden: patient relationship required");
      err.status = 403;
      throw err;
    };
    try {
      const res = await nurseService.recordVitalsSafe({
        patientId: "00000000-0000-0000-0000-000000000001",
        systolicBp: 120,
        diastolicBp: 80,
      });
      assert.strictEqual(res.success, false, "recordVitalsSafe must return success: false on API failure");
      assert.strictEqual(res.errorStatus, 403);
      assert.ok(res.capabilityNotice.includes("Forbidden"));
      assert.strictEqual(res.persistedVitals, undefined);
    } finally {
      vitalsService.recordVitals = origRecord;
    }

    const vitalsPage = fs.readFileSync(path.join(frontendDir, "src/app/nurse/vitals/page.tsx"), "utf-8");
    assert.ok(vitalsPage.includes("submitError"), "Nurse vitals page must surface submitError alert");
    assert.ok(vitalsPage.includes("!res.success"), "Nurse vitals page must branch on failed save");
    passed++;
  }

  // 2. Emergency updateAmbulance uses PATCH matching backend /admin/ambulances/{resource_id}
  {
    const src = fs.readFileSync(path.join(frontendDir, "src/services/emergency.service.ts"), "utf-8");
    assert.ok(
      src.includes("`/api/v1/emergency/admin/ambulances/${id}`") && src.includes('method: "PATCH"'),
      "updateAmbulance must use PATCH"
    );
    assert.strictEqual(typeof emergencyService.updateAmbulance, "function");
    passed++;
  }

  // 3. Hospital Analytics maps AppointmentAnalyticsOut.total/by_status and EmergencyAnalyticsOut.active_access_grants
  {
    const src = fs.readFileSync(path.join(frontendDir, "src/app/hospital/analytics/page.tsx"), "utf-8");
    assert.ok(src.includes("apptAnalytics?.total"), "Must read apptAnalytics.total");
    assert.ok(src.includes("apptAnalytics?.by_status"), "Must read apptAnalytics.by_status");
    assert.ok(src.includes("emergAnalytics?.active_access_grants"), "Must read emergAnalytics.active_access_grants");
    assert.ok(!src.includes("status_distribution"), "Stale status_distribution key must not remain");
    assert.ok(!src.includes("total_appointments"), "Stale total_appointments key must not remain");
    passed++;
  }

  // 4. Insurance Dashboard camelCase field alignment & DRAFT claim/preauth action controls
  {
    const dash = fs.readFileSync(path.join(frontendDir, "src/app/insurance/dashboard/page.tsx"), "utf-8");
    assert.ok(dash.includes("p.requestReference"), "PreAuth row must map requestReference");
    assert.ok(dash.includes("p.description"), "PreAuth row must map description");
    assert.ok(dash.includes("c.claimReference"), "Claim row must map claimReference");

    const claimDetail = fs.readFileSync(path.join(frontendDir, "src/app/insurance/claims/[claimId]/page.tsx"), "utf-8");
    assert.ok(claimDetail.includes("Cancel Draft"), "Claim detail page must expose Cancel Draft for DRAFT claims");
    assert.ok(claimDetail.includes("cancelDraftMutation"), "Claim detail page must wire cancelDraftMutation");

    const preauthPage = fs.readFileSync(path.join(frontendDir, "src/app/insurance/pre-authorizations/page.tsx"), "utf-8");
    assert.ok(preauthPage.includes("Submit Prior Authorization"), "Pre-auth page must allow submitting DRAFT pre-auths");
    passed++;
  }

  // 5. Paramedic & Radiology truthful error display (no false success styling/fallback)
  {
    const paramedicHistory = fs.readFileSync(path.join(frontendDir, "src/app/paramedic/history/page.tsx"), "utf-8");
    assert.ok(paramedicHistory.includes('type: "error"'), "Paramedic revoke error must render error variant");

    const radReports = fs.readFileSync(path.join(frontendDir, "src/app/radiology/reports/page.tsx"), "utf-8");
    assert.ok(radReports.includes('type: "error"'), "Radiology reports must distinguish error feedback");
    assert.ok(
      !radReports.includes("Report verification submitted. Direct signing requires"),
      "Must not fall back to fake submission success text on review error"
    );
    passed++;
  }

  // 6. Government Admin preserves rules/documents on edit & passes expectedVersion
  {
    const govAdmin = fs.readFileSync(path.join(frontendDir, "src/app/government/admin/page.tsx"), "utf-8");
    assert.ok(govAdmin.includes("expectedVersion: editing?.version"), "Must pass expectedVersion on scheme update");
    assert.ok(
      govAdmin.includes("rules: scheme.eligibilityRules ? JSON.stringify(scheme.eligibilityRules"),
      "Edit button must preload existing eligibilityRules JSON"
    );
    assert.ok(
      govAdmin.includes("documents: scheme.requiredDocuments?.length ? JSON.stringify(scheme.requiredDocuments"),
      "Edit button must preload existing requiredDocuments JSON"
    );
    passed++;
  }

  // 7. HR Admin uses /api/v1/hr/staff & contains zero fabricated defaults/certifications
  {
    const origGetById = doctorService.getById;
    doctorService.getById = async () =>
      ({
        id: "doc-1",
        fullName: "Dr. Real Test",
        specialty: "Cardiology",
        verification: "VERIFIED",
      }) as any;
    try {
      const staff = await hrService.getStaffById("doc-1");
      assert.ok(staff !== null);
      assert.strictEqual(staff!.certifications.length, 0, "Must never inject fake BLS/ACLS certifications");
      assert.strictEqual(staff!.licenseExpiry, undefined, "Must never inject fake 2028-12-31 expiry");
    } finally {
      doctorService.getById = origGetById;
    }

    const hrSrc = fs.readFileSync(path.join(frontendDir, "src/services/hr.service.ts"), "utf-8");
    assert.ok(!hrSrc.includes("REG-NMC-2024-8841"), "Fake NMC number must be removed");
    assert.ok(!hrSrc.includes("CERT-BLS-01"), "Fake BLS cert must be removed");
    const hrCerts = fs.readFileSync(path.join(frontendDir, "src/app/hr/certifications/page.tsx"), "utf-8");
    assert.ok(!hrCerts.includes("Basic Life Support (BLS)"), "Hardcoded BLS verification badge must be removed");
    passed++;
  }

  // 8. Clinical Quality connects to /api/v1/quality/* & removes stale hardcoded audit arrays
  {
    const qSrc = fs.readFileSync(path.join(frontendDir, "src/services/quality.service.ts"), "utf-8");
    assert.ok(!qSrc.includes("AUD-2026-MED-01"), "Hardcoded audit array must be removed");
    assert.ok(qSrc.includes("/api/v1/quality/audits"), "Must query persisted audits API");
    assert.ok(qSrc.includes("/api/v1/quality/indicators"), "Must expose persisted indicators API");
    assert.ok(typeof qualityService.listPersistedIndicators === "function");
    passed++;
  }

  // 9. Super Admin health routes & truthful UNKNOWN/Argon2id/non-fake settings
  {
    const adminSvc = fs.readFileSync(path.join(frontendDir, "src/services/admin.service.ts"), "utf-8");
    assert.ok(adminSvc.includes('"/api/v1/health/live"'), "Liveness probe must target /api/v1/health/live");
    assert.ok(adminSvc.includes('"/api/v1/health/ready"'), "Readiness probe must target /api/v1/health/ready");
    assert.ok(adminSvc.includes('"/api/v1/health"'), "Health report must target /api/v1/health");
    assert.strictEqual(typeof adminService.getLivenessProbe, "function");

    const sysHealth = fs.readFileSync(path.join(frontendDir, "src/app/admin/system-health/page.tsx"), "utf-8");
    assert.ok(!sysHealth.includes("839/839 Pytest"), "Must not display stale hardcoded pytest count");
    assert.ok(!sysHealth.includes('? "Connected" : "Connected"'), "Must not mask DB disconnected state");
    assert.ok(sysHealth.includes('"UNAVAILABLE"'), "Must render UNAVAILABLE when probes fail");

    const settings = fs.readFileSync(path.join(frontendDir, "src/app/admin/settings/page.tsx"), "utf-8");
    assert.ok(settings.includes("Argon2id"), "Password hashing policy must report Argon2id accurately");
    assert.ok(!settings.includes("bcrypt (Passlib 12 rounds)"), "Stale bcrypt label must be removed");
    assert.ok(!settings.includes("updated in active runtime cache"), "Fake save banner must be removed");
    passed++;
  }

  console.log(`\nALL P2 PHASE 17 CONTRACT TESTS PASSED (${passed}/9)!`);
}

export default runTests;
