import { NextResponse, type NextRequest } from "next/server";
import {
  BACKEND_API_BASE,
  applyAuthCookies,
  getForwardedIpHeader,
  isLocalHttpOrigin,
  isValidSameOriginCsrf,
  verifyAndBuildSession,
} from "@/lib/bff-auth";

/**
 * POST /api/auth/login
 * Exchanges credentials server-to-server with FastAPI `/api/v1/auth/login`, verifies
 * user identity via `/api/v1/auth/me`, seals tokens exclusively inside HttpOnly cookies,
 * and returns only non-secret user metadata to browser JavaScript.
 */
export async function POST(request: NextRequest) {
  if (!isValidSameOriginCsrf(request)) {
    return NextResponse.json({ detail: "CSRF origin validation failed" }, { status: 403 });
  }

  let body: { email?: string; password?: string };
  try {
    body = (await request.json()) as { email?: string; password?: string };
  } catch {
    return NextResponse.json({ detail: "Invalid JSON payload" }, { status: 400 });
  }

  const forwardedFor = getForwardedIpHeader(request);
  let loginRes: Response;
  try {
    loginRes = await fetch(`${BACKEND_API_BASE}/api/v1/auth/login`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        Accept: "application/json",
        ...(forwardedFor ? { "X-Forwarded-For": forwardedFor } : {}),
      },
      body: JSON.stringify({
        email: (body.email || "").trim(),
        password: body.password || "",
      }),
      cache: "no-store",
    });
  } catch {
    return NextResponse.json(
      { detail: "Authentication service unavailable" },
      { status: 503 },
    );
  }

  const rawPayload = await loginRes.json().catch(() => ({}));
  if (!loginRes.ok) {
    const out = NextResponse.json(rawPayload, { status: loginRes.status });
    const retryAfter = loginRes.headers.get("retry-after");
    if (retryAfter) out.headers.set("Retry-After", retryAfter);
    return out;
  }

  const accessToken = rawPayload?.access_token || rawPayload?.accessToken;
  const refreshToken = rawPayload?.refresh_token || rawPayload?.refreshToken;
  if (!accessToken) {
    return NextResponse.json(
      { detail: "Authentication service returned invalid credentials" },
      { status: 502 },
    );
  }

  const verified = await verifyAndBuildSession(accessToken, refreshToken);
  if (!verified.session) {
    return NextResponse.json(
      { detail: verified.errorDetail || "Session verification failed" },
      { status: verified.status },
    );
  }

  const response = NextResponse.json({
    authenticated: true,
    user: verified.session.user,
  });
  applyAuthCookies(response, verified.session, isLocalHttpOrigin(request));
  return response;
}
