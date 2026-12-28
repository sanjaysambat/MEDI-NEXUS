import { NextResponse, type NextRequest } from "next/server";
import {
  applyAuthCookies,
  clearAuthCookies,
  coalesceRefreshSession,
  getForwardedIpHeader,
  isLocalHttpOrigin,
  isValidSameOriginCsrf,
} from "@/lib/bff-auth";
import { REFRESH_TOKEN_COOKIE_NAME } from "@/lib/session-cookie";

/**
 * POST /api/auth/refresh
 * Rotates backend refresh token using the HttpOnly `medinexus_refresh_token` cookie
 * without exposing access or refresh JWTs to browser JavaScript or localStorage.
 */
export async function POST(request: NextRequest) {
  if (!isValidSameOriginCsrf(request)) {
    return NextResponse.json({ detail: "CSRF origin validation failed" }, { status: 403 });
  }

  const refreshToken = request.cookies.get(REFRESH_TOKEN_COOKIE_NAME)?.value;
  const localHttp = isLocalHttpOrigin(request);
  if (!refreshToken) {
    const res = NextResponse.json({ detail: "No active refresh session" }, { status: 401 });
    clearAuthCookies(res, localHttp);
    return res;
  }

  const forwardedFor = getForwardedIpHeader(request);
  const refreshed = await coalesceRefreshSession(refreshToken, forwardedFor);
  if (!refreshed.session) {
    const res = NextResponse.json(
      { detail: refreshed.errorDetail || "Session refresh failed" },
      { status: refreshed.status },
    );
    if (refreshed.clearCookies) {
      clearAuthCookies(res, localHttp);
    }
    return res;
  }

  const response = NextResponse.json({
    authenticated: true,
    user: refreshed.session.user,
  });
  applyAuthCookies(response, refreshed.session, localHttp);
  return response;
}
