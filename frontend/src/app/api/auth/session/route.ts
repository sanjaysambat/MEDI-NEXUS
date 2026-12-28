import { NextResponse, type NextRequest } from "next/server";
import {
  BACKEND_API_BASE,
  applyAuthCookies,
  clearAuthCookies,
  isLocalHttpOrigin,
  isValidSameOriginCsrf,
  verifyAndBuildSession,
} from "@/lib/bff-auth";
import {
  ACCESS_TOKEN_COOKIE_NAME,
  REFRESH_TOKEN_COOKIE_NAME,
  SESSION_COOKIE_NAME,
  isStagingQaAllowed,
  verifySessionCookie,
} from "@/lib/session-cookie";

/**
 * GET /api/auth/session
 * Validates the signed HttpOnly session cookie on the server without trusting client cookies.
 */
export async function GET(request: NextRequest) {
  const sealed = await verifySessionCookie(
    request.cookies.get(SESSION_COOKIE_NAME)?.value,
    { allowQaUnified: isStagingQaAllowed() },
  );
  if (!sealed) {
    return NextResponse.json({ authenticated: false, user: null }, { status: 401 });
  }
  return NextResponse.json({
    authenticated: true,
    user: {
      id: sealed.sub,
      email: sealed.email,
      fullName: sealed.fullName,
      role: sealed.role,
      roles: sealed.roles,
      isDemo: sealed.isDemo,
      qaUnified: Boolean(sealed.qaUnified && isStagingQaAllowed()),
    },
  });
}

/**
 * POST /api/auth/session
 * Verifies the user's JWT directly with FastAPI `/api/v1/auth/me` server-to-server,
 * then seals authoritative backend identity & tokens inside HttpOnly signed cookies.
 */
export async function POST(request: NextRequest) {
  if (!isValidSameOriginCsrf(request)) {
    return NextResponse.json({ detail: "CSRF origin validation failed" }, { status: 403 });
  }

  let body: { accessToken?: string; refreshToken?: string };
  try {
    body = (await request.json()) as { accessToken?: string; refreshToken?: string };
  } catch {
    return NextResponse.json({ detail: "Invalid JSON payload" }, { status: 400 });
  }

  const accessToken = body.accessToken?.trim();
  const refreshToken = body.refreshToken?.trim();

  if (!accessToken || accessToken.startsWith("dev-demo-")) {
    return NextResponse.json(
      { detail: "Valid backend access token is required" },
      { status: 401 },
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

/**
 * DELETE /api/auth/session
 * Revokes refresh token on the backend and purges all HttpOnly session cookies.
 */
export async function DELETE(request: NextRequest) {
  if (!isValidSameOriginCsrf(request)) {
    return NextResponse.json({ detail: "CSRF origin validation failed" }, { status: 403 });
  }

  let bodyRefresh: string | undefined;
  try {
    const parsed = (await request.json()) as { refreshToken?: string };
    bodyRefresh = parsed?.refreshToken;
  } catch {
    // Optional body
  }

  const refreshToken =
    bodyRefresh || request.cookies.get(REFRESH_TOKEN_COOKIE_NAME)?.value;
  const accessToken = request.cookies.get(ACCESS_TOKEN_COOKIE_NAME)?.value;

  if (refreshToken || accessToken) {
    try {
      await fetch(`${BACKEND_API_BASE}/api/v1/auth/logout`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          ...(accessToken ? { Authorization: `Bearer ${accessToken}` } : {}),
        },
        body: JSON.stringify(refreshToken ? { refresh_token: refreshToken } : {}),
        cache: "no-store",
      });
    } catch {
      // Proceed with local HttpOnly cookie purge even if backend logout request fails
    }
  }

  const response = NextResponse.json({ loggedOut: true });
  clearAuthCookies(response, isLocalHttpOrigin(request));
  return response;
}
