import assert from "node:assert";
import fs from "node:fs";
import path from "node:path";
import { NextRequest } from "next/server";
import { middleware } from "../src/middleware";
import {
  LOGIN_ROUTE,
  UNAUTHORIZED_ROUTE,
  isProtectedDashboardRoute,
  isRolesAuthorizedForRoute,
  resolveAuthorizedDashboardRoute,
  resolveDashboardRoute,
  sanitizeRedirectPath,
} from "../src/constants/roles";
import {
  SESSION_COOKIE_NAME,
  isDevDemoAllowed,
  signSessionCookie,
  verifySessionCookie,
} from "../src/lib/session-cookie";

async function runTests() {
  console.log("=== RUNNING PHASE 1 AUTHENTICATION, MIDDLEWARE & ROLE ISOLATION TESTS ===\n");
  let passed = 0;
  const testSecret = "phase-1-test-hmac-secret-at-least-32-chars";

  // -------------------------------------------------------------------------
  // 1. Open Redirect Prevention
  // -------------------------------------------------------------------------
  {
    assert.strictEqual(sanitizeRedirectPath("//evil.example", "/patient"), "/patient");
    assert.strictEqual(sanitizeRedirectPath("///evil.example/login", "/patient"), "/patient");
    assert.strictEqual(sanitizeRedirectPath("/\\evil.example", "/patient"), "/patient");
    assert.strictEqual(sanitizeRedirectPath("https://evil.example/phish", "/patient"), "/patient");
    assert.strictEqual(sanitizeRedirectPath("javascript:alert(1)", "/patient"), "/patient");
    assert.strictEqual(
      sanitizeRedirectPath("/doctor/appointments?tab=today", "/doctor"),
      "/doctor/appointments?tab=today",
    );
    passed++;
    console.log("[PASS] 1. Open redirect vectors (//evil.example, protocol, backslash) blocked.");
  }

  // -------------------------------------------------------------------------
  // 2. Fail Closed for Unknown / Unsupported Roles
  // -------------------------------------------------------------------------
  {
    assert.strictEqual(resolveDashboardRoute(null), LOGIN_ROUTE);
    assert.strictEqual(resolveDashboardRoute(""), LOGIN_ROUTE);
    assert.strictEqual(resolveDashboardRoute("UNKNOWN_ROLE"), UNAUTHORIZED_ROUTE);
    assert.strictEqual(resolveDashboardRoute("SUPERUSER"), UNAUTHORIZED_ROUTE);
    // Real backend session claiming only unbacked/unsupported preview role fails closed
    assert.strictEqual(
      resolveAuthorizedDashboardRoute(["CLINICAL_STAFF"], "CLINICAL_STAFF", { isDemo: false }),
      UNAUTHORIZED_ROUTE,
    );
    // Real backend sessions claiming expanded backend roles (e.g. NURSE) route to their workspace
    assert.strictEqual(
      resolveAuthorizedDashboardRoute(["NURSE"], "NURSE", { isDemo: false }),
      "/nurse/dashboard",
    );
    // Real backend multi-role session routes cleanly to canonical backend dashboard
    assert.strictEqual(
      resolveAuthorizedDashboardRoute(["NURSE", "DOCTOR"], "DOCTOR", { isDemo: false }),
      "/doctor",
    );
    passed++;
    console.log("[PASS] 2. Unknown and unbacked preview roles fail closed; backend-supported roles route cleanly.");
  }

  // -------------------------------------------------------------------------
  // 3. Multi-Role & Protected Route Coverage
  // -------------------------------------------------------------------------
  {
    assert.strictEqual(isProtectedDashboardRoute("/emergency/admin"), true);
    assert.strictEqual(isProtectedDashboardRoute("/consultation/session-1"), true);
    assert.strictEqual(
      isRolesAuthorizedForRoute(["PATIENT", "DOCTOR"], "PATIENT", "/doctor", {
        allowFrontendOnlyRoles: false,
      }),
      true,
    );
    assert.strictEqual(
      isRolesAuthorizedForRoute(["PATIENT"], "PATIENT", "/doctor", {
        allowFrontendOnlyRoles: false,
      }),
      false,
    );
    assert.strictEqual(
      isRolesAuthorizedForRoute(["NURSE"], "NURSE", "/nurse/dashboard", {
        allowFrontendOnlyRoles: false,
      }),
      true,
    );
    assert.strictEqual(
      isRolesAuthorizedForRoute(["CLINICAL_STAFF"], "CLINICAL_STAFF", "/nurse/dashboard", {
        allowFrontendOnlyRoles: false,
      }),
      false,
    );
    assert.strictEqual(
      isRolesAuthorizedForRoute(["CLINICAL_STAFF"], "CLINICAL_STAFF", "/nurse/dashboard", {
        allowFrontendOnlyRoles: true,
      }),
      true,
    );
    passed++;
    console.log("[PASS] 3. Multi-role RBAC & /emergency/admin + /consultation route protection verified.");
  }

  // -------------------------------------------------------------------------
  // 4. Signed HttpOnly Session Verification, Tampering & Production Demo Lock
  // -------------------------------------------------------------------------
  {
    const nowSec = Math.floor(Date.now() / 1000);
    const validReal = await signSessionCookie(
      {
        sub: "user-123",
        email: "doc@medinexus.org",
        fullName: "Dr. Real",
        role: "DOCTOR",
        roles: ["DOCTOR"],
        isDemo: false,
        exp: nowSec + 3600,
      },
      testSecret,
    );
    const verifiedReal = await verifySessionCookie(validReal, {
      allowDemo: false,
      secret: testSecret,
    });
    assert.ok(verifiedReal && verifiedReal.role === "DOCTOR");

    // Tampered payload rejected
    const [p, sig] = validReal.split(".");
    const forgedPayload = Buffer.from(
      JSON.stringify({
        sub: "user-123",
        email: "doc@medinexus.org",
        fullName: "Hacker",
        role: "SYSTEM_ADMIN",
        roles: ["SYSTEM_ADMIN"],
        isDemo: false,
        exp: nowSec + 3600,
      }),
    )
      .toString("base64url");
    assert.strictEqual(
      await verifySessionCookie(`${forgedPayload}.${sig}`, { secret: testSecret }),
      null,
      "Tampered payload signature must be rejected",
    );

    // Expired session rejected
    const expired = await signSessionCookie(
      {
        sub: "user-123",
        email: "doc@medinexus.org",
        fullName: "Dr. Real",
        role: "DOCTOR",
        roles: ["DOCTOR"],
        isDemo: false,
        exp: nowSec - 60,
      },
      testSecret,
    );
    assert.strictEqual(await verifySessionCookie(expired, { secret: testSecret }), null);

    // Demo session blocked when allowDemo=false (production invariant)
    const demoCookie = await signSessionCookie(
      {
        sub: "demo-system_admin-user",
        email: "demo.system_admin@medinexus.org",
        fullName: "Demo Admin",
        role: "SYSTEM_ADMIN",
        roles: ["SYSTEM_ADMIN"],
        isDemo: true,
        exp: nowSec + 3600,
      },
      testSecret,
    );
    assert.strictEqual(
      await verifySessionCookie(demoCookie, { allowDemo: false, secret: testSecret }),
      null,
      "Demo cookie MUST be rejected when allowDemo=false",
    );
    assert.ok(
      await verifySessionCookie(demoCookie, { allowDemo: true, secret: testSecret }),
      "Demo cookie allowed only when allowDemo=true",
    );

    // Production env check for isDevDemoAllowed
    assert.strictEqual(isDevDemoAllowed("production"), false);
    passed++;
    console.log("[PASS] 4. Signed session HMAC verification, tamper/expiry rejection & demo isolation verified.");
  }

  // -------------------------------------------------------------------------
  // 5. Edge Middleware Ignores Forged Client `medinexus_role` / `medinexus_token` Cookies
  // -------------------------------------------------------------------------
  {
    const reqForged = new NextRequest("http://localhost:3000/admin/users", {
      headers: {
        cookie: "medinexus_token=forged-client-token; medinexus_role=SYSTEM_ADMIN",
      },
    });
    const resForged = await middleware(reqForged);
    assert.strictEqual(resForged.status, 307);
    assert.ok(
      resForged.headers.get("location")?.includes("/login?redirect=%2Fadmin%2Fusers"),
      `Forged client cookies must redirect to /login, got ${resForged.headers.get("location")}`,
    );

    // Valid signed session for PATIENT requesting /doctor -> /unauthorized
    const patientCookie = await signSessionCookie({
      sub: "p-1",
      email: "p@med.org",
      fullName: "Patient One",
      role: "PATIENT",
      roles: ["PATIENT"],
      isDemo: false,
      exp: Math.floor(Date.now() / 1000) + 3600,
    });
    const reqCrossRole = new NextRequest("http://localhost:3000/doctor/appointments", {
      headers: {
        cookie: `${SESSION_COOKIE_NAME}=${patientCookie}`,
      },
    });
    const resCrossRole = await middleware(reqCrossRole);
    assert.strictEqual(resCrossRole.status, 307);
    assert.ok(resCrossRole.headers.get("location")?.includes("/unauthorized"));

    // Valid signed session for DOCTOR requesting /doctor/appointments -> allowed (200 next)
    const doctorCookie = await signSessionCookie({
      sub: "d-1",
      email: "d@med.org",
      fullName: "Dr. One",
      role: "DOCTOR",
      roles: ["DOCTOR"],
      isDemo: false,
      exp: Math.floor(Date.now() / 1000) + 3600,
    });
    const reqAllowed = new NextRequest("http://localhost:3000/doctor/appointments", {
      headers: {
        cookie: `${SESSION_COOKIE_NAME}=${doctorCookie}`,
      },
    });
    const resAllowed = await middleware(reqAllowed);
    assert.strictEqual(resAllowed.status, 200);

    passed++;
    console.log("[PASS] 5. Edge Middleware rejects forged client cookies, blocks cross-role URLs, and allows verified roles.");
  }

  // -------------------------------------------------------------------------
  // 6. Verify HttpOnly Session Route Handlers Exist & Store Never Writes Role Cookie
  // -------------------------------------------------------------------------
  {
    const sessionRoute = path.resolve(__dirname, "../src/app/api/auth/session/route.ts");
    const demoRoute = path.resolve(__dirname, "../src/app/api/auth/demo-session/route.ts");
    const authStore = fs.readFileSync(path.resolve(__dirname, "../src/store/auth-store.ts"), "utf-8");

    assert.ok(fs.existsSync(sessionRoute), "/api/auth/session route must exist");
    assert.ok(fs.existsSync(demoRoute), "/api/auth/demo-session route must exist");
    assert.ok(
      !authStore.includes("medinexus_role=${encodeURIComponent"),
      "auth-store must never write mutable medinexus_role cookie from client JS",
    );
    passed++;
    console.log("[PASS] 6. Server HttpOnly auth routes verified and client-writable role cookie eliminated.");
  }

  // -------------------------------------------------------------------------
  // 7. All 15 Workspace Route Authorizations & Cross-Role Denial
  // -------------------------------------------------------------------------
  {
    const canonicalCases: Array<{ role: string; allowedPath: string; deniedPath: string }> = [
      { role: "PATIENT", allowedPath: "/patient", deniedPath: "/doctor" },
      { role: "DOCTOR", allowedPath: "/doctor", deniedPath: "/patient" },
      { role: "DOCTOR", allowedPath: "/emergency-clinician/dashboard", deniedPath: "/admin" },
      { role: "DOCTOR", allowedPath: "/employee/dashboard", deniedPath: "/pharmacy" },
      { role: "LAB_ADMIN", allowedPath: "/laboratory", deniedPath: "/doctor" },
      { role: "PHARMACY_ADMIN", allowedPath: "/pharmacy", deniedPath: "/laboratory" },
      { role: "HOSPITAL_ADMIN", allowedPath: "/hospital", deniedPath: "/doctor" },
      { role: "INSURANCE_AGENT", allowedPath: "/insurance", deniedPath: "/hospital" },
      { role: "SYSTEM_ADMIN", allowedPath: "/admin", deniedPath: "/doctor" },
      { role: "SYSTEM_ADMIN", allowedPath: "/government/dashboard", deniedPath: "/patient" },
    ];

    for (const c of canonicalCases) {
      const cookieVal = await signSessionCookie({
        sub: `u-${c.role.toLowerCase()}`,
        email: `${c.role.toLowerCase()}@med.org`,
        fullName: c.role,
        role: c.role,
        roles: [c.role],
        isDemo: false,
        exp: Math.floor(Date.now() / 1000) + 3600,
      });
      const okRes = await middleware(
        new NextRequest(`http://localhost:3000${c.allowedPath}`, {
          headers: { cookie: `${SESSION_COOKIE_NAME}=${cookieVal}` },
        }),
      );
      assert.strictEqual(okRes.status, 200, `${c.role} must be allowed on ${c.allowedPath}`);

      const denyRes = await middleware(
        new NextRequest(`http://localhost:3000${c.deniedPath}`, {
          headers: { cookie: `${SESSION_COOKIE_NAME}=${cookieVal}` },
        }),
      );
      assert.strictEqual(denyRes.status, 307, `${c.role} must be redirected from ${c.deniedPath}`);
      assert.ok(
        denyRes.headers.get("location")?.includes("/unauthorized"),
        `${c.role} must be denied to /unauthorized from ${c.deniedPath}`,
      );
    }

    const demoPreviewCases: Array<{ role: string; allowedPath: string }> = [
      { role: "NURSE", allowedPath: "/nurse/dashboard" },
      { role: "PARAMEDIC", allowedPath: "/paramedic/dashboard" },
      { role: "RADIOLOGIST", allowedPath: "/radiology/dashboard" },
      { role: "HR_ADMIN", allowedPath: "/hr/dashboard" },
      { role: "QUALITY_ADMIN", allowedPath: "/quality/dashboard" },
    ];

    for (const d of demoPreviewCases) {
      const demoCookie = await signSessionCookie({
        sub: `demo-${d.role.toLowerCase()}`,
        email: `${d.role.toLowerCase()}@med.org`,
        fullName: d.role,
        role: d.role,
        roles: [d.role],
        isDemo: true,
        exp: Math.floor(Date.now() / 1000) + 3600,
      });
      const allowRes = await middleware(
        new NextRequest(`http://localhost:3000${d.allowedPath}`, {
          headers: { cookie: `${SESSION_COOKIE_NAME}=${demoCookie}` },
        }),
      );
      assert.strictEqual(allowRes.status, 200, `Dev demo ${d.role} must access ${d.allowedPath}`);
    }

    passed++;
    console.log("[PASS] 7. All 15 workspace route authorizations & cross-role denials verified.");
  }

  // -------------------------------------------------------------------------
  // 8. Duplicate Submission Guard & Stale Error Clearing on Login UI
  // -------------------------------------------------------------------------
  {
    const loginPage = fs.readFileSync(
      path.resolve(__dirname, "../src/app/(auth)/login/page.tsx"),
      "utf-8",
    );
    const loginForm = fs.readFileSync(
      path.resolve(__dirname, "../src/components/auth/LoginForm.tsx"),
      "utf-8",
    );
    assert.ok(
      loginPage.includes("submittingRef.current"),
      "LoginContent must guard handleSubmitCredentials with a synchronous ref mutex",
    );
    assert.ok(
      loginForm.includes("if (isSubmitting)") && loginForm.includes("disabled={isSubmitting}"),
      "LoginForm must prevent duplicate submits while processing",
    );
    assert.ok(
      loginForm.includes("onClearError()") && loginPage.includes('setError("")'),
      "Login UI must clear stale errors when inputs or workspace change",
    );
    passed++;
    console.log("[PASS] 8. Duplicate submission mutex and stale error clearing verified.");
  }

  console.log(`\n=== PASSED ${passed}/8 PHASE 1 AUTH & SECURITY TEST SUITES ===`);
}

void runTests();
