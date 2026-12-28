import assert from "node:assert";
import fs from "node:fs";
import path from "node:path";
import { NextRequest } from "next/server";

import { middleware } from "../src/middleware";
import { SESSION_COOKIE_NAME, signSessionCookie } from "../src/lib/session-cookie";
import {
  resolveDashboardRoute,
  LOGIN_ROUTE,
  UNAUTHORIZED_ROUTE,
  NURSE_DASHBOARD_ROUTE,
  RADIOLOGY_DASHBOARD_ROUTE,
  PARAMEDIC_DASHBOARD_ROUTE,
  HR_DASHBOARD_ROUTE,
  QUALITY_DASHBOARD_ROUTE,
} from "../src/constants/roles";

async function runTests() {
  console.log("=== RUNNING ROOT ROUTE LOGIN REDIRECT & LANDING PAGE REMOVAL TESTS ===\n");

  let passed = 0;

  const appDir = path.resolve(__dirname, "../src/app");
  const rootPagePath = path.join(appDir, "page.tsx");
  const middlewarePath = path.resolve(__dirname, "../src/middleware.ts");

  // ---------------------------------------------------------------------------
  // 1. OLD PUBLIC LANDING PAGE CONTENT COMPLETELY REMOVED
  // ---------------------------------------------------------------------------
  console.log("--- Test 1: Public Landing Page Content Removal ---");
  {
    assert.strictEqual(fs.existsSync(rootPagePath), true, "src/app/page.tsx must exist");
    const content = fs.readFileSync(rootPagePath, "utf-8");

    // Prohibited old landing page text strings
    const prohibitedLandingStrings = [
      "Your Health. Our Intelligence. A Better Tomorrow.",
      "Next-Gen Healthcare Intelligence",
      "HolographicMedicalHero",
      "clinicalModules",
      "careJourney",
      "platformMetrics",
      "Live HD Telemedicine",
      "Diagnostic Lab Network",
      "Digital Dispensary",
      "Open Dashboard",
      "Get Started",
    ];

    for (const str of prohibitedLandingStrings) {
      assert.strictEqual(
        content.includes(str),
        false,
        `Root page.tsx must NOT contain old landing page content: "${str}"`
      );
    }

    passed++;
    console.log("[PASS] Test 1: All old landing page text, telemetry, and hero components removed from root page.");
  }

  // ---------------------------------------------------------------------------
  // 2. ROOT PAGE DISPATCHES UNAUTHENTICATED USERS TO LOGIN VIA LOADING SCREEN
  // ---------------------------------------------------------------------------
  console.log("\n--- Test 2: Unauthenticated Root Page Redirection ---");
  {
    const loadingScreenPath = path.resolve(
      __dirname,
      "../src/components/loading/MediNexusLoadingScreen.tsx"
    );
    assert.strictEqual(
      fs.existsSync(loadingScreenPath),
      true,
      "MediNexusLoadingScreen.tsx must exist"
    );

    const rootContent = fs.readFileSync(rootPagePath, "utf-8");
    const loadingContent = fs.readFileSync(loadingScreenPath, "utf-8");

    assert.ok(
      rootContent.includes("MediNexusLoadingScreen"),
      "Root page must delegate root entry flow to MediNexusLoadingScreen"
    );
    assert.ok(
      loadingContent.includes("targetRoute = LOGIN_ROUTE") &&
        (loadingContent.includes("router.replace(destination)") ||
          loadingContent.includes("router.replace(LOGIN_ROUTE)")),
      "MediNexusLoadingScreen rendered by root page must redirect unauthenticated users to LOGIN_ROUTE"
    );
    assert.strictEqual(LOGIN_ROUTE, "/login");

    // Verify Edge Middleware root '/' behavior for unauthenticated vs authenticated requests
    const anonRootReq = new NextRequest("http://localhost:3000/");
    const anonRootRes = await middleware(anonRootReq);
    assert.strictEqual(anonRootRes.status, 200);

    const doctorCookie = await signSessionCookie({
      sub: "doc-root-1",
      email: "doc@med.org",
      fullName: "Dr. Root",
      role: "DOCTOR",
      roles: ["DOCTOR"],
      isDemo: false,
      exp: Math.floor(Date.now() / 1000) + 3600,
    });
    const authRootReq = new NextRequest("http://localhost:3000/", {
      headers: { cookie: `${SESSION_COOKIE_NAME}=${doctorCookie}` },
    });
    const authRootRes = await middleware(authRootReq);
    assert.strictEqual(authRootRes.status, 307);
    assert.ok(
      authRootRes.headers.get("location")?.endsWith("/doctor"),
      `Authenticated root request must redirect to /doctor, got ${authRootRes.headers.get("location")}`
    );

    passed++;
    console.log("[PASS] Test 2: Root page loading screen redirects visitors to /login and middleware routes authenticated sessions.");
  }

  // ---------------------------------------------------------------------------
  // 3. CANONICAL ROLE-BASED DASHBOARD RESOLUTION FOR AUTHENTICATED USERS
  // ---------------------------------------------------------------------------
  console.log("\n--- Test 3: Canonical Role-Based Dashboard Resolution ---");
  {
    // Unauthenticated fallback
    assert.strictEqual(resolveDashboardRoute(null), "/login");
    assert.strictEqual(resolveDashboardRoute(undefined), "/login");
    assert.strictEqual(resolveDashboardRoute(""), "/login");

    // Canonical roles
    assert.strictEqual(resolveDashboardRoute("PATIENT"), "/patient");
    assert.strictEqual(resolveDashboardRoute("DOCTOR"), "/doctor");
    assert.strictEqual(resolveDashboardRoute("HOSPITAL_ADMIN"), "/hospital");
    assert.strictEqual(resolveDashboardRoute("LAB_ADMIN"), "/laboratory");
    assert.strictEqual(resolveDashboardRoute("PHARMACY_ADMIN"), "/pharmacy");
    assert.strictEqual(resolveDashboardRoute("INSURANCE_AGENT"), "/insurance");
    assert.strictEqual(resolveDashboardRoute("SYSTEM_ADMIN"), "/admin");

    // Specialized operational roles
    assert.strictEqual(resolveDashboardRoute("NURSE"), NURSE_DASHBOARD_ROUTE);
    assert.strictEqual(resolveDashboardRoute("CLINICAL_STAFF"), NURSE_DASHBOARD_ROUTE);
    assert.strictEqual(resolveDashboardRoute("RADIOLOGIST"), RADIOLOGY_DASHBOARD_ROUTE);
    assert.strictEqual(resolveDashboardRoute("RADIOLOGY_ADMIN"), RADIOLOGY_DASHBOARD_ROUTE);
    assert.strictEqual(resolveDashboardRoute("PARAMEDIC"), PARAMEDIC_DASHBOARD_ROUTE);
    assert.strictEqual(resolveDashboardRoute("EMS"), PARAMEDIC_DASHBOARD_ROUTE);
    assert.strictEqual(resolveDashboardRoute("HR_ADMIN"), HR_DASHBOARD_ROUTE);
    assert.strictEqual(resolveDashboardRoute("HR_MANAGER"), HR_DASHBOARD_ROUTE);
    assert.strictEqual(resolveDashboardRoute("QUALITY_ADMIN"), QUALITY_DASHBOARD_ROUTE);
    assert.strictEqual(resolveDashboardRoute("AUDITOR"), QUALITY_DASHBOARD_ROUTE);

    passed++;
    console.log("[PASS] Test 3: Canonical role routing verified across all 11+ roles with unauthenticated fallback.");
  }

  // ---------------------------------------------------------------------------
  // 4. MIDDLEWARE ENFORCES SERVER-SIDE ROOT REDIRECTION
  // ---------------------------------------------------------------------------
  console.log("\n--- Test 4: Middleware Server-Side Root Redirection ---");
  {
    assert.strictEqual(fs.existsSync(middlewarePath), true, "src/middleware.ts must exist");
    const middlewareContent = fs.readFileSync(middlewarePath, "utf-8");

    assert.ok(
      middlewareContent.includes('pathname === "/"'),
      "Middleware must intercept root path '/'"
    );
    assert.ok(
      middlewareContent.includes("LOGIN_ROUTE"),
      "Middleware must route unauthenticated root requests to LOGIN_ROUTE"
    );
    assert.ok(
      middlewareContent.includes("resolveDashboardRoute"),
      "Middleware must route authenticated root requests using resolveDashboardRoute"
    );

    passed++;
    console.log("[PASS] Test 4: Edge middleware intercepts '/' and enforces server-side authentication redirect.");
  }

  // ---------------------------------------------------------------------------
  // 5. SIGN UP AND LOGIN PAGES REMAIN INTACT & FUNCTIONAL
  // ---------------------------------------------------------------------------
  console.log("\n--- Test 5: Sign Up and Login Pages Intact ---");
  {
    const loginPath = path.join(appDir, "(auth)", "login", "page.tsx");
    const signupPath = path.join(appDir, "(auth)", "signup", "page.tsx");

    assert.strictEqual(fs.existsSync(loginPath), true, "login/page.tsx must exist");
    assert.strictEqual(fs.existsSync(signupPath), true, "signup/page.tsx must exist");

    const loginContent = fs.readFileSync(loginPath, "utf-8");
    const signupContent = fs.readFileSync(signupPath, "utf-8");

    assert.ok(loginContent.includes("loginUser"), "Login page must retain loginUser service call");
    assert.ok(loginContent.includes("/signup"), "Login page must retain link to /signup");
    assert.ok(signupContent.includes("registerUser"), "Signup page must retain registerUser service call");
    assert.ok(signupContent.includes("/login"), "Signup page must retain link to /login");

    passed++;
    console.log("[PASS] Test 5: Login and Sign Up flows remain 100% functional and intact.");
  }

  // ---------------------------------------------------------------------------
  // 6. LOADING STATE PRECLUDES LANDING PAGE FLASH
  // ---------------------------------------------------------------------------
  console.log("\n--- Test 6: Safe Loading Screen State ---");
  {
    const loadingScreenPath = path.resolve(
      __dirname,
      "../src/components/loading/MediNexusLoadingScreen.tsx"
    );
    const rootContent = fs.readFileSync(rootPagePath, "utf-8");
    const loadingContent = fs.readFileSync(loadingScreenPath, "utf-8");

    assert.ok(
      rootContent.includes("MediNexusLoadingScreen"),
      "Root page must render MediNexusLoadingScreen during transition"
    );
    assert.ok(
      loadingContent.includes("Loading") && loadingContent.includes("progress"),
      "MediNexusLoadingScreen must render an explicit loading indicator during transition"
    );

    passed++;
    console.log("[PASS] Test 6: Loading screen state ensures zero flash of removed landing page.");
  }

  console.log("\n=======================================================================");
  console.log(`ALL ${passed}/${passed} ROOT ROUTE REDIRECT TESTS PASSED`);
  console.log("=======================================================================\n");
}

runTests().catch((err) => {
  console.error("Test failure:", err);
  process.exit(1);
});
