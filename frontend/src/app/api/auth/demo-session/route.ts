import { NextResponse, type NextRequest } from "next/server";
import { ALL_BACKEND_ROLES } from "@/constants/roles";
import {
  cookieFlags,
  isLocalHttpOrigin,
  isValidSameOriginCsrf,
} from "@/lib/bff-auth";
import {
  ACCESS_TOKEN_COOKIE_NAME,
  REFRESH_TOKEN_COOKIE_NAME,
  SESSION_COOKIE_NAME,
  isDevDemoAllowed,
  signSessionCookie,
} from "@/lib/session-cookie";

const ALLOWED_DEMO_ROLES = new Set<string>([...ALL_BACKEND_ROLES]);

/**
 * POST /api/auth/demo-session
 * Development-only isolated preview session endpoint.
 * Strictly disabled in production (`NODE_ENV === "production"` returns 403).
 * Never issues real backend JWTs and cannot access backend clinical/patient endpoints.
 */
export async function POST(request: NextRequest) {
  if (!isDevDemoAllowed()) {
    return NextResponse.json(
      { detail: "Development demo sessions are disabled in production." },
      { status: 403 },
    );
  }
  if (!isValidSameOriginCsrf(request)) {
    return NextResponse.json(
      { detail: "CSRF origin validation failed" },
      { status: 403 },
    );
  }

  let body: { role?: string };
  try {
    body = (await request.json()) as { role?: string };
  } catch {
    return NextResponse.json({ detail: "Invalid JSON payload" }, { status: 400 });
  }

  const requestedRole = String(body.role || "").toUpperCase().trim();
  if (!ALLOWED_DEMO_ROLES.has(requestedRole)) {
    return NextResponse.json({ detail: "Unsupported demo workspace role." }, { status: 400 });
  }

  const ttlSeconds = 2 * 60 * 60; // 2 hours
  const sealedValue = await signSessionCookie({
    sub: `demo-${requestedRole.toLowerCase()}-user`,
    email: `demo.${requestedRole.toLowerCase()}@medinexus.org`,
    fullName: `Demo ${requestedRole.replace(/_/g, " ")}`,
    role: requestedRole,
    roles: [requestedRole],
    isDemo: true,
    exp: Math.floor(Date.now() / 1000) + ttlSeconds,
  });

  const response = NextResponse.json({
    authenticated: true,
    isDemo: true,
    role: requestedRole,
  });

  const localHttp = isLocalHttpOrigin(request);
  response.cookies.set(
    SESSION_COOKIE_NAME,
    sealedValue,
    cookieFlags(true, ttlSeconds, "/", localHttp),
  );
  // Clear any stale real backend token and refresh cookies when entering demo preview mode
  response.cookies.set(
    ACCESS_TOKEN_COOKIE_NAME,
    "",
    cookieFlags(true, 0, "/", localHttp),
  );
  response.cookies.set(
    REFRESH_TOKEN_COOKIE_NAME,
    "",
    cookieFlags(true, 0, "/api", localHttp),
  );
  response.cookies.set(
    REFRESH_TOKEN_COOKIE_NAME,
    "",
    cookieFlags(true, 0, "/api/auth", localHttp),
  );
  response.cookies.set("medinexus_role", "", cookieFlags(false, 0, "/", localHttp));

  return response;
}
