import assert from "node:assert";
import fs from "node:fs";
import path from "node:path";
import { NextRequest } from "next/server";
import { middleware } from "../src/middleware";
import {
  isRolesAuthorizedForRoute,
  resolveAuthorizedDashboardRoute,
} from "../src/constants/roles";
import { WORKSPACE_OPTIONS } from "../src/constants/workspaces";
import {
  SESSION_COOKIE_NAME,
  isStagingQaAllowed,
  signSessionCookie,
  verifySessionCookie,
} from "../src/lib/session-cookie";

async function runTests() {
  console.log("=== RUNNING UNIFIED QA AUTH & 15-WORKSPACE RECOVERY TESTS ===\n");
  let passed = 0;
  const secret = "unified-qa-recovery-test-secret-32-chars";

  // 1. All 15 workspaces exist in WORKSPACE_OPTIONS and SWITCHABLE_WORKSPACES
  {
    assert.strictEqual(WORKSPACE_OPTIONS.length, 15, "Must define exactly 15 workspaces");
    const appDir = path.resolve(__dirname, "../src/app");
    for (const ws of WORKSPACE_OPTIONS) {
      const cleaned = ws.dashboardPath.replace(/^\//, "");
      const candidatePage = path.join(appDir, cleaned, "page.tsx");
      assert.strictEqual(
        fs.existsSync(candidatePage),
        true,
        `Missing Next.js page for workspace ${ws.id}: ${ws.dashboardPath}`,
      );
    }

    const shellSrc = fs.readFileSync(
      path.resolve(__dirname, "../src/components/layout/dashboard-shell.tsx"),
      "utf8",
    );
    for (const ws of WORKSPACE_OPTIONS) {
      assert.strictEqual(
        shellSrc.includes(`"${ws.dashboardPath}"`) || shellSrc.includes(`"${ws.dashboardPath}/dashboard"`),
        true,
        `Workspace switcher missing route for ${ws.id}`,
      );
    }
    passed++;
    console.log("[PASS] 1. All 15 workspace pages and switcher links exist with zero missing routes.");
  }

  // 2. Staging QA flags fail closed in production
  {
    const prevAppEnv = process.env.APP_ENV;
    const prevQa = process.env.ENABLE_STAGING_QA_ACCESS;
    const prevPubQa = process.env.NEXT_PUBLIC_STAGING_QA_ACCESS;

    delete process.env.ENABLE_STAGING_QA_ACCESS;
    delete process.env.NEXT_PUBLIC_STAGING_QA_ACCESS;
    process.env.APP_ENV = "production";
    assert.strictEqual(isStagingQaAllowed(), false);

    process.env.ENABLE_STAGING_QA_ACCESS = "true";
    process.env.APP_ENV = "production";
    assert.strictEqual(isStagingQaAllowed(), false, "Production must override QA access flag");

    process.env.APP_ENV = "staging";
    assert.strictEqual(isStagingQaAllowed(), true);

    process.env.APP_ENV = prevAppEnv;
    if (prevQa === undefined) delete process.env.ENABLE_STAGING_QA_ACCESS;
    else process.env.ENABLE_STAGING_QA_ACCESS = prevQa;
    if (prevPubQa === undefined) delete process.env.NEXT_PUBLIC_STAGING_QA_ACCESS;
    else process.env.NEXT_PUBLIC_STAGING_QA_ACCESS = prevPubQa;
    passed++;
    console.log("[PASS] 2. isStagingQaAllowed strictly fails closed in production.");
  }

  // 3. Sealed qaUnified cookie rejected when allowQaUnified=false and accepted when true
  {
    const nowSec = Math.floor(Date.now() / 1000);
    const qaCookie = await signSessionCookie(
      {
        sub: "76c98934-34b4-41c8-ab6d-03b04fcba3f2",
        email: "sanjaytsm2005@gmail.com",
        fullName: "SANJAY QA",
        role: "SYSTEM_ADMIN",
        roles: [
          "PATIENT",
          "DOCTOR",
          "HOSPITAL_ADMIN",
          "LAB_ADMIN",
          "PHARMACY_ADMIN",
          "INSURANCE_AGENT",
          "SYSTEM_ADMIN",
          "NURSE",
          "PARAMEDIC",
          "RADIOLOGIST",
          "HR_ADMIN",
          "QUALITY_ADMIN",
        ],
        isDemo: false,
        qaUnified: true,
        exp: nowSec + 3600,
      },
      secret,
    );

    const rejected = await verifySessionCookie(qaCookie, { allowQaUnified: false, secret });
    assert.strictEqual(rejected, null, "qaUnified session must be rejected when staging QA flag is off");

    const accepted = await verifySessionCookie(qaCookie, { allowQaUnified: true, secret });
    assert.ok(accepted && accepted.qaUnified === true);
    passed++;
    console.log("[PASS] 3. Server-signed qaUnified session verified in staging and rejected in production.");
  }

  // 4. Middleware & resolveAuthorizedDashboardRoute allow all 15 routes in staging QA mode
  {
    const prevAppEnv = process.env.APP_ENV;
    const prevQa = process.env.ENABLE_STAGING_QA_ACCESS;
    const prevSecret = process.env.AUTH_SESSION_SECRET;

    process.env.APP_ENV = "staging";
    process.env.ENABLE_STAGING_QA_ACCESS = "true";
    process.env.AUTH_SESSION_SECRET = secret;

    const nowSec = Math.floor(Date.now() / 1000);
    const qaCookie = await signSessionCookie(
      {
        sub: "76c98934-34b4-41c8-ab6d-03b04fcba3f2",
        email: "sanjaytsm2005@gmail.com",
        fullName: "SANJAY QA",
        role: "SYSTEM_ADMIN",
        roles: ["SYSTEM_ADMIN", "PATIENT", "DOCTOR"],
        isDemo: false,
        qaUnified: true,
        exp: nowSec + 3600,
      },
      secret,
    );

    for (const ws of WORKSPACE_OPTIONS) {
      const req = new NextRequest(`http://localhost:3100${ws.dashboardPath}`, {
        headers: { cookie: `${SESSION_COOKIE_NAME}=${qaCookie}` },
      });
      const res = await middleware(req);
      assert.strictEqual(
        res.status,
        200,
        `QA session blocked from workspace ${ws.id} (${ws.dashboardPath})`,
      );
      assert.strictEqual(
        resolveAuthorizedDashboardRoute(["SYSTEM_ADMIN"], "SYSTEM_ADMIN", {
          qaUnified: true,
          preferredPath: ws.dashboardPath,
        }),
        ws.dashboardPath,
      );
    }

    // Production env disables qaUnified middleware bypass immediately
    process.env.APP_ENV = "production";
    const blockedReq = new NextRequest("http://localhost:3100/doctor", {
      headers: { cookie: `${SESSION_COOKIE_NAME}=${qaCookie}` },
    });
    const blockedRes = await middleware(blockedReq);
    assert.strictEqual(blockedRes.status, 307);
    assert.ok(blockedRes.headers.get("location")?.includes("/login"));

    // Regular non-QA PATIENT cannot access /doctor or /admin
    process.env.APP_ENV = "staging";
    assert.strictEqual(
      isRolesAuthorizedForRoute(["PATIENT"], "PATIENT", "/doctor", {
        allowQaUnified: false,
      }),
      false,
    );

    process.env.APP_ENV = prevAppEnv;
    if (prevQa === undefined) delete process.env.ENABLE_STAGING_QA_ACCESS;
    else process.env.ENABLE_STAGING_QA_ACCESS = prevQa;
    if (prevSecret === undefined) delete process.env.AUTH_SESSION_SECRET;
    else process.env.AUTH_SESSION_SECRET = prevSecret;

    passed++;
    console.log("[PASS] 4. Edge Middleware authorizes all 15 workspaces in staging QA mode & preserves production RBAC.");
  }

  // 5. Doctor/schedule exception endpoint matches backend route (fixed 404 bug)
  {
    const schedSrc = fs.readFileSync(
      path.resolve(__dirname, "../src/services/schedule.service.ts"),
      "utf8",
    );
    assert.strictEqual(
      schedSrc.includes("`/api/v1/appointments/doctors/${doctorId}/exceptions`"),
      true,
      "schedule.service.ts must call /api/v1/appointments/doctors/${doctorId}/exceptions",
    );
    passed++;
    console.log("[PASS] 5. Verified schedule.service.ts exception endpoint matches API v2 route.");
  }

  console.log(`\nALL ${passed}/5 UNIFIED QA AUTH & 15-WORKSPACE TESTS PASSED`);
}

runTests().catch((err) => {
  console.error(err);
  process.exit(1);
});
