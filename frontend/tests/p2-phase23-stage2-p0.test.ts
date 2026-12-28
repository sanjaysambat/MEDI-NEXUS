import assert from "node:assert";
import fs from "node:fs";
import path from "node:path";
import { NextRequest } from "next/server";
import {
  ALL_BACKEND_ROLES,
  AUTH_ROLES,
  isProtectedDashboardRoute,
  isRolesAuthorizedForRoute,
  isSupportedBackendRole,
  resolveAuthorizedDashboardRoute,
} from "../src/constants/roles";
import {
  coalesceRefreshSession,
  isValidSameOriginCsrf,
  verifyAndBuildSession,
} from "../src/lib/bff-auth";
import {
  REFRESH_TOKEN_COOKIE_NAME,
  SESSION_COOKIE_NAME,
  signSessionCookie,
  verifySessionCookie,
} from "../src/lib/session-cookie";
import { middleware } from "../src/middleware";
import { POST as demoSessionPost } from "../src/app/api/auth/demo-session/route";
import { GET as proxyGet } from "../src/app/api/v1/[...path]/route";
import { useAuthStore, roleToDashboardPath } from "../src/store/auth-store";
import { appointmentService } from "../src/services/appointment.service";
import { nurseService } from "../src/services/nurse.service";
import { inferQaWorkspaceRoleFromPath } from "../src/lib/api";

export default async function runStage2P0Tests() {
  console.log("=== RUNNING PHASE 23 STAGE 2 P0 FRONTEND, BFF & NURSE/EMPLOYEE TESTS ===\n");
  let passed = 0;

  const origFetch = globalThis.fetch;
  const origWindow = (globalThis as any).window;
  const prevNodeEnv = process.env.NODE_ENV;

  try {
    // -----------------------------------------------------------------------
    // 1. Role Classification & Non-Demo Login Routing for Expanded 5 Roles
    // -----------------------------------------------------------------------
    {
      assert.strictEqual(AUTH_ROLES.length, 7, "Baseline AUTH_ROLES invariant preserved");
      assert.strictEqual(ALL_BACKEND_ROLES.length, 12, "ALL_BACKEND_ROLES includes all 12 roles");
      assert.strictEqual(roleToDashboardPath("NURSE"), "/patient", "Legacy fallback preserved");

      const expandedExpectations: Array<{ role: string; expectedDashboard: string; deniedRoute: string }> = [
        { role: "NURSE", expectedDashboard: "/nurse/dashboard", deniedRoute: "/doctor/dashboard" },
        { role: "PARAMEDIC", expectedDashboard: "/paramedic/dashboard", deniedRoute: "/hr/dashboard" },
        { role: "RADIOLOGIST", expectedDashboard: "/radiology/dashboard", deniedRoute: "/pharmacy/dashboard" },
        { role: "HR_ADMIN", expectedDashboard: "/hr/dashboard", deniedRoute: "/quality/dashboard" },
        { role: "QUALITY_ADMIN", expectedDashboard: "/quality/dashboard", deniedRoute: "/admin/users" },
      ];

      const nowSec = Math.floor(Date.now() / 1000);
      for (const item of expandedExpectations) {
        assert.strictEqual(isSupportedBackendRole(item.role), true);
        assert.strictEqual(
          resolveAuthorizedDashboardRoute([item.role], item.role, { isDemo: false }),
          item.expectedDashboard,
        );
        assert.strictEqual(
          isRolesAuthorizedForRoute([item.role], item.role, item.expectedDashboard, {
            allowFrontendOnlyRoles: false,
          }),
          true,
        );
        assert.strictEqual(
          isRolesAuthorizedForRoute([item.role], item.role, item.deniedRoute, {
            allowFrontendOnlyRoles: false,
          }),
          false,
        );

        // Non-demo verifyAndBuildSession via mocked /api/v1/auth/me
        globalThis.fetch = (async () =>
          new Response(
            JSON.stringify({
              id: `user-${item.role.toLowerCase()}`,
              email: `${item.role.toLowerCase()}@medinexus.org`,
              full_name: `Real ${item.role}`,
              role: item.role,
              roles: [item.role],
              is_active: true,
              email_verified: true,
              qa_unified: false,
            }),
            { status: 200, headers: { "Content-Type": "application/json" } },
          )) as typeof fetch;

        const built = await verifyAndBuildSession("access-tok-1", "refresh-tok-1");
        assert.strictEqual(built.status, 200, `verifyAndBuildSession failed for ${item.role}`);
        assert.ok(built.session);
        assert.strictEqual(built.session.user.role, item.role);

        // Signed HttpOnly session accepted even with allowDemo=false and allowQaUnified=false
        const signed = await signSessionCookie(
          {
            sub: `u-${item.role}`,
            email: `${item.role.toLowerCase()}@medinexus.org`,
            fullName: item.role,
            role: item.role,
            roles: [item.role],
            isDemo: false,
            exp: nowSec + 3600,
          },
        );
        const verified = await verifySessionCookie(signed, {
          allowDemo: false,
          allowQaUnified: false,
        });
        assert.ok(verified && verified.role === item.role);

        // Middleware allows authorized workspace and blocks unauthorized workspace
        const okRes = await middleware(
          new NextRequest(`http://localhost:3000${item.expectedDashboard}`, {
            headers: { cookie: `${SESSION_COOKIE_NAME}=${signed}` },
          }),
        );
        assert.strictEqual(okRes.status, 200, `Middleware denied authorized ${item.role}`);

        const deniedRes = await middleware(
          new NextRequest(`http://localhost:3000${item.deniedRoute}`, {
            headers: { cookie: `${SESSION_COOKIE_NAME}=${signed}` },
          }),
        );
        assert.strictEqual(deniedRes.status, 307);
        assert.ok(deniedRes.headers.get("location")?.includes("/unauthorized"));
      }

      // Admin Users Governance UI exposes all 12 backend roles
      const adminUsersSrc = fs.readFileSync(
        path.resolve(__dirname, "../src/app/admin/users/page.tsx"),
        "utf-8",
      );
      assert.ok(adminUsersSrc.includes("ALL_BACKEND_ROLES"), "IAM UI must expose ALL_BACKEND_ROLES");

      passed++;
      console.log("[PASS] 1. Non-demo login, session verification & routing passed for all 5 expanded roles.");
    }

    // -----------------------------------------------------------------------
    // 2. BFF Security: demo-session CSRF + Refresh Cookie Clear
    // -----------------------------------------------------------------------
    {
      (process.env as Record<string, string | undefined>).NODE_ENV = "development";

      const crossOriginReq = new NextRequest("http://localhost:3000/api/auth/demo-session", {
        method: "POST",
        headers: {
          host: "localhost:3000",
          origin: "https://evil.example",
          "content-type": "application/json",
        },
        body: JSON.stringify({ role: "DOCTOR" }),
      });
      assert.strictEqual(isValidSameOriginCsrf(crossOriginReq), false);
      const csrfFailRes = await demoSessionPost(crossOriginReq);
      assert.strictEqual(csrfFailRes.status, 403);

      const crossSiteFetchReq = new NextRequest("http://localhost:3000/api/auth/demo-session", {
        method: "POST",
        headers: {
          host: "localhost:3000",
          "sec-fetch-site": "cross-site",
          "content-type": "application/json",
        },
        body: JSON.stringify({ role: "DOCTOR" }),
      });
      assert.strictEqual(isValidSameOriginCsrf(crossSiteFetchReq), false);
      assert.strictEqual((await demoSessionPost(crossSiteFetchReq)).status, 403);

      const validDemoReq = new NextRequest("http://localhost:3000/api/auth/demo-session", {
        method: "POST",
        headers: {
          host: "localhost:3000",
          origin: "http://localhost:3000",
          "content-type": "application/json",
        },
        body: JSON.stringify({ role: "NURSE" }),
      });
      const validDemoRes = await demoSessionPost(validDemoReq);
      assert.strictEqual(validDemoRes.status, 200);
      const setCookies = validDemoRes.headers.getSetCookie();
      assert.ok(
        setCookies.some((c) => c.startsWith(`${SESSION_COOKIE_NAME}=`) && c.includes("HttpOnly") && c.toLowerCase().includes("samesite=lax")),
        "Demo session cookie must preserve HttpOnly + SameSite=Lax",
      );
      assert.ok(
        setCookies.some((c) => c.startsWith(`${REFRESH_TOKEN_COOKIE_NAME}=;`) && c.includes("Max-Age=0")),
        "demo-session must invalidate stale refresh token cookie",
      );

      passed++;
      console.log("[PASS] 2. demo-session CSRF protection & refresh-token cookie clearing verified.");
    }

    // -----------------------------------------------------------------------
    // 3. BFF Concurrent 401 Refresh Coalescing & Single-Use Token Compatibility
    // -----------------------------------------------------------------------
    {
      let refreshCalls = 0;
      let accessSeq = 0;

      globalThis.fetch = (async (input: RequestInfo | URL, init?: RequestInit) => {
        const url = String(input);
        if (url.endsWith("/api/v1/auth/refresh")) {
          refreshCalls += 1;
          // Simulate async network delay so concurrent requests coalesce in flight
          await new Promise((r) => setTimeout(r, 25));
          return new Response(
            JSON.stringify({
              access_token: `rotated-access-${++accessSeq}`,
              refresh_token: "rotated-refresh-2",
              token_type: "bearer",
            }),
            { status: 200, headers: { "Content-Type": "application/json" } },
          );
        }
        if (url.endsWith("/api/v1/auth/me")) {
          return new Response(
            JSON.stringify({
              id: "nurse-1",
              email: "nurse@medinexus.org",
              full_name: "Nurse Coalesce",
              role: "NURSE",
              roles: ["NURSE"],
              is_active: true,
              email_verified: true,
            }),
            { status: 200, headers: { "Content-Type": "application/json" } },
          );
        }
        const authHdr = new Headers(init?.headers).get("Authorization");
        if (authHdr === "Bearer expired-access-0") {
          return new Response(JSON.stringify({ detail: "Token expired" }), {
            status: 401,
            headers: { "Content-Type": "application/json" },
          });
        }
        if (authHdr === "Bearer rotated-access-1") {
          return new Response(JSON.stringify({ ok: true }), {
            status: 200,
            headers: { "Content-Type": "application/json" },
          });
        }
        return new Response(JSON.stringify({ detail: "Unexpected token" }), { status: 401 });
      }) as typeof fetch;

      const makeProxyReq = (sub: string) =>
        new NextRequest(`http://localhost:3000/api/v1/${sub}`, {
          method: "GET",
          headers: {
            host: "localhost:3000",
            cookie: `medinexus_access_token=expired-access-0; ${REFRESH_TOKEN_COOKIE_NAME}=single-use-rt-1`,
          },
        });

      const [r1, r2, r3] = await Promise.all([
        proxyGet(makeProxyReq("appointments/nurse/shift"), { params: Promise.resolve({ path: ["appointments", "nurse", "shift"] }) }),
        proxyGet(makeProxyReq("patients"), { params: Promise.resolve({ path: ["patients"] }) }),
        proxyGet(makeProxyReq("prescriptions"), { params: Promise.resolve({ path: ["prescriptions"] }) }),
      ]);

      assert.strictEqual(r1.status, 200);
      assert.strictEqual(r2.status, 200);
      assert.strictEqual(r3.status, 200);
      assert.strictEqual(refreshCalls, 1, `Expected exactly 1 upstream refresh for 3 concurrent 401s, got ${refreshCalls}`);

      // Verify refresh failure (401 -> clearCookies=true; network error 503 -> clearCookies=false)
      globalThis.fetch = (async () =>
        new Response(JSON.stringify({ detail: "Revoked" }), { status: 401 })) as typeof fetch;
      const failRevoked = await coalesceRefreshSession("revoked-rt");
      assert.strictEqual(failRevoked.status, 401);
      assert.strictEqual(failRevoked.clearCookies, true);

      globalThis.fetch = (async () => {
        throw new Error("ECONNREFUSED");
      }) as typeof fetch;
      const failOffline = await coalesceRefreshSession("offline-rt");
      assert.strictEqual(failOffline.status, 503);
      assert.strictEqual(failOffline.clearCookies, false);

      passed++;
      console.log("[PASS] 3. Concurrent 401 single-flight refresh coalescing & failure semantics verified.");
    }

    // -----------------------------------------------------------------------
    // 4. Employee Workspace Inference & RBAC
    // -----------------------------------------------------------------------
    {
      (globalThis as any).window = { location: { pathname: "/employee/requests" } };
      assert.strictEqual(inferQaWorkspaceRoleFromPath(), null, "Must never substitute DOCTOR on /employee paths");
      (globalThis as any).window = { location: { pathname: "/employee" } };
      assert.strictEqual(inferQaWorkspaceRoleFromPath(), null, "Must verify /employee using authenticated backend identity");

      assert.strictEqual(isProtectedDashboardRoute("/employee/dashboard"), true);
      assert.strictEqual(
        isRolesAuthorizedForRoute(["PATIENT"], "PATIENT", "/employee/dashboard", { allowFrontendOnlyRoles: false }),
        false,
        "PATIENT must never enter /employee workspace",
      );
      assert.strictEqual(
        isRolesAuthorizedForRoute(["NURSE"], "NURSE", "/employee/dashboard", { allowFrontendOnlyRoles: false }),
        true,
      );

      passed++;
      console.log("[PASS] 4. Employee path inference & PATIENT exclusion verified.");
    }

    // -----------------------------------------------------------------------
    // 5. Nurse Workspace Contracts & Clinical Notes Implementation
    // -----------------------------------------------------------------------
    {
      (globalThis as any).window = undefined;
      useAuthStore.setState({
        session: {
          accessToken: "",
          refreshToken: "",
          tokenType: "bearer",
          user: {
            id: "nurse-u1",
            email: "nurse@med.org",
            fullName: "Nurse One",
            role: "NURSE",
            roles: ["NURSE"],
            emailVerified: true,
          },
        },
      });

      const calledUrls: Array<{ url: string; method: string }> = [];
      globalThis.fetch = (async (input: RequestInfo | URL, init?: RequestInit) => {
        const url = String(input);
        const method = String(init?.method || "GET").toUpperCase();
        calledUrls.push({ url, method });

        if (url.includes("/api/v1/appointments/nurse/shift")) {
          return new Response(
            JSON.stringify({
              items: [
                {
                  id: "appt-101",
                  doctor_id: "doc-1",
                  doctor_name: "Dr. Rao",
                  patient_user_id: "pat-u1",
                  patient_name: "Arun Kumar",
                  start_time: "2026-12-24T10:00:00",
                  end_time: "2026-12-24T10:30:00",
                  status: "CONFIRMED",
                },
              ],
            }),
            { status: 200, headers: { "Content-Type": "application/json" } },
          );
        }
        if (url.endsWith("/api/v1/appointments/appt-101/check-in") && method === "POST") {
          return new Response(
            JSON.stringify({ id: "appt-101", status: "CHECKED_IN" }),
            { status: 200, headers: { "Content-Type": "application/json" } },
          );
        }
        if (url.endsWith("/api/v1/patients")) {
          return new Response(
            JSON.stringify({
              items: [
                {
                  id: "pat-profile-1",
                  user_id: "pat-u1",
                  full_name: "Arun Kumar",
                  email: "arun@med.org",
                  date_of_birth: "1990-01-01",
                  gender: "Male",
                  blood_group: "B+",
                  allergies: ["Penicillin"],
                  medical_history: [],
                },
              ],
            }),
            { status: 200, headers: { "Content-Type": "application/json" } },
          );
        }
        if (url.includes("/api/v1/diagnostics/orders")) {
          return new Response(
            JSON.stringify([{ id: "ord-1", patient_id: "pat-profile-1", status: "ordered" }]),
            { status: 200, headers: { "Content-Type": "application/json" } },
          );
        }
        if (url.includes("/api/v1/prescriptions")) {
          return new Response(
            JSON.stringify({ items: [{ id: "rx-1", status: "active" }] }),
            { status: 200, headers: { "Content-Type": "application/json" } },
          );
        }
        return new Response(JSON.stringify({}), { status: 200 });
      }) as typeof fetch;

      const shiftAppts = await nurseService.getShiftAppointments({ date: "2026-12-24" });
      assert.strictEqual(shiftAppts.length, 1);
      assert.ok(calledUrls.some((c) => c.url.includes("/api/v1/appointments/nurse/shift") && c.method === "GET"));

      const checkedIn = await nurseService.updateEncounterStatus("appt-101", "CHECKED_IN");
      assert.strictEqual(checkedIn.status, "CHECKED_IN");
      assert.ok(calledUrls.some((c) => c.url.endsWith("/api/v1/appointments/appt-101/check-in") && c.method === "POST"));

      const shiftSummary = await nurseService.getShiftSummary();
      assert.strictEqual(shiftSummary.pendingLabOrdersCount, 1, "Lowercase lab order status must count accurately");
      assert.strictEqual(shiftSummary.activePrescriptionsCount, 1);

      const assignedPatients = await nurseService.getAssignedPatients();
      assert.strictEqual(assignedPatients.length, 1);
      assert.strictEqual(assignedPatients[0].id, "pat-profile-1", "Merged patient profile ID must map from PatientProfile.id");
      assert.strictEqual(assignedPatients[0].activeAppointments.length, 1);

      // Direct listShiftAppointments helper routes explicitly to /nurse/shift
      const directShift = await appointmentService.listShiftAppointments();
      assert.strictEqual(directShift.length, 1);

      // Clinical-notes source contracts: nursing-authorized APIs, never unscoped /ehr/timeline for NURSE, policy text intact
      const notesSrc = fs.readFileSync(
        path.resolve(__dirname, "../src/app/nurse/clinical-notes/page.tsx"),
        "utf-8",
      );
      assert.ok(notesSrc.includes("vitalsService.getPatientVitalsHistory"));
      assert.ok(notesSrc.includes("emarService.list"));
      assert.ok(notesSrc.includes("inpatientService.listAdmissions"));
      assert.ok(notesSrc.includes("criticalValueService.listAlerts"));
      assert.ok(notesSrc.includes("if (isPhysicianOrAdmin && !isNurseWorkspace)"));
      assert.ok(notesSrc.includes("Clinical Documentation & Write Boundary Policy"));
      assert.ok(notesSrc.includes("No assigned clinical data available."));

      passed++;
      console.log("[PASS] 5. Nurse shift, check-in, patient profile merge, lab status casing & clinical-notes contracts verified.");
    }

    console.log(`\nALL ${passed}/5 PHASE 23 STAGE 2 P0 TESTS PASSED!`);
  } finally {
    globalThis.fetch = origFetch;
    (globalThis as any).window = origWindow;
    (process.env as Record<string, string | undefined>).NODE_ENV = prevNodeEnv;
    useAuthStore.setState({ session: null });
  }
}
