import { NextResponse, type NextRequest } from "next/server";
import { ALL_BACKEND_ROLES, isSupportedBackendRole } from "@/constants/roles";
import {
  ACCESS_TOKEN_COOKIE_NAME,
  REFRESH_TOKEN_COOKIE_NAME,
  SESSION_COOKIE_NAME,
  isStagingQaAllowed,
  signSessionCookie,
} from "@/lib/session-cookie";

const ALLOWED_QA_WORKSPACE_ROLES = new Set<string>([...ALL_BACKEND_ROLES]);

export const BACKEND_API_BASE = (
  process.env.INTERNAL_API_URL ||
  process.env.NEXT_PUBLIC_API_URL ||
  "http://localhost:8000"
)
  .replace(/\/api(?:\/v1)?\/?$/, "")
  .replace(/\/+$/, "");

const REFRESH_COOKIE_MAX_AGE = 7 * 24 * 60 * 60;
const ACCESS_COOKIE_MAX_AGE = 15 * 60;

export function isLocalHttpOrigin(request: NextRequest): boolean {
  const host = (request.nextUrl.hostname || "").toLowerCase();
  const proto = request.nextUrl.protocol;
  return proto === "http:" && (host === "localhost" || host === "127.0.0.1");
}

export function cookieFlags(
  httpOnly: boolean,
  maxAgeSeconds: number,
  path = "/",
  isLocalHttp = false,
) {
  return {
    httpOnly,
    sameSite: "lax" as const,
    secure: process.env.NODE_ENV === "production" && !isLocalHttp,
    path,
    maxAge: maxAgeSeconds,
  };
}

/**
 * Validates same-origin CSRF guarantees on state-changing requests.
 */
export function isValidSameOriginCsrf(request: NextRequest): boolean {
  const method = request.method.toUpperCase();
  if (method === "GET" || method === "HEAD" || method === "OPTIONS") {
    return true;
  }

  const secFetchSite = (request.headers.get("sec-fetch-site") || "").toLowerCase();
  if (secFetchSite === "cross-site") {
    return false;
  }

  const expectedHost = (
    request.headers.get("host") ||
    request.nextUrl.host ||
    ""
  ).toLowerCase();
  if (!expectedHost) {
    return false;
  }
  const origin = request.headers.get("origin");
  if (origin) {
    try {
      return new URL(origin).host.toLowerCase() === expectedHost;
    } catch {
      return false;
    }
  }

  const referer = request.headers.get("referer");
  if (referer) {
    try {
      return new URL(referer).host.toLowerCase() === expectedHost;
    } catch {
      return false;
    }
  }

  // Reject cross-site or null-origin requests; allow same-origin browser/server calls
  return secFetchSite !== "cross-site";
}

export interface VerifiedBackendSession {
  sealedSession: string;
  accessToken: string;
  refreshToken?: string;
  user: {
    id: string;
    email: string;
    fullName: string;
    role: string;
    roles: string[];
    emailVerified: boolean;
    qaUnified: boolean;
  };
}

export async function verifyAndBuildSession(
  accessToken: string,
  refreshToken?: string,
): Promise<{ session?: VerifiedBackendSession; errorDetail?: string; status: number }> {
  let activeAccessToken = accessToken;
  let activeRefreshToken = refreshToken;
  let me: {
    id: string;
    email: string;
    full_name?: string;
    fullName?: string;
    role?: string;
    roles?: string[];
    is_active?: boolean;
    isActive?: boolean;
    email_verified?: boolean;
    emailVerified?: boolean;
    qa_unified?: boolean;
    qaUnified?: boolean;
  } | null = null;

  let meRes: Response;
  try {
    meRes = await fetch(`${BACKEND_API_BASE}/api/v1/auth/me`, {
      method: "GET",
      headers: {
        Authorization: `Bearer ${accessToken}`,
        Accept: "application/json",
      },
      cache: "no-store",
    });
  } catch {
    return {
      status: 503,
      errorDetail: "Authentication service unavailable during session verification",
    };
  }

  if (meRes.ok) {
    const rawMe = (await meRes.json()) as any;
    me = rawMe?.data !== undefined ? rawMe.data : rawMe;
  } else {
    return { status: 401, errorDetail: "Invalid or expired backend token" };
  }

  if (!me || !me.id || me.is_active === false || me.isActive === false) {
    return { status: 401, errorDetail: "User account is inactive or unavailable" };
  }

  const qaUnified = Boolean(me.qa_unified ?? me.qaUnified) && isStagingQaAllowed();
  const rawRoles = Array.isArray(me.roles) ? me.roles : [];
  const authoritativeRoles = rawRoles
    .map((r) => String(r).toUpperCase().trim())
    .filter((r) => (qaUnified ? ALLOWED_QA_WORKSPACE_ROLES.has(r) : isSupportedBackendRole(r)));
  const primaryCandidate = me.role ? String(me.role).toUpperCase().trim() : authoritativeRoles[0];
  const authoritativePrimary =
    primaryCandidate && isSupportedBackendRole(primaryCandidate)
      ? primaryCandidate
      : authoritativeRoles[0];

  if (
    !authoritativePrimary ||
    (!authoritativeRoles.includes(authoritativePrimary) &&
      authoritativeRoles.length === 0 &&
      !isSupportedBackendRole(authoritativePrimary))
  ) {
    return { status: 403, errorDetail: "Account does not hold a valid backend role" };
  }

  if (!authoritativeRoles.includes(authoritativePrimary)) {
    authoritativeRoles.unshift(authoritativePrimary);
  }

  const sealedSession = await signSessionCookie({
    sub: String(me.id),
    email: String(me.email || ""),
    fullName: String(me.full_name || me.fullName || ""),
    role: authoritativePrimary,
    roles: authoritativeRoles,
    isDemo: false,
    qaUnified,
    exp: Math.floor(Date.now() / 1000) + REFRESH_COOKIE_MAX_AGE,
  });

  return {
    status: 200,
    session: {
      sealedSession,
      accessToken: activeAccessToken,
      refreshToken: activeRefreshToken,
      user: {
        id: String(me.id),
        email: String(me.email || ""),
        fullName: String(me.full_name || me.fullName || ""),
        role: authoritativePrimary,
        roles: authoritativeRoles,
        emailVerified: Boolean(me.email_verified ?? me.emailVerified ?? false),
        qaUnified,
      },
    },
  };
}

export function applyAuthCookies(
  response: NextResponse,
  session: VerifiedBackendSession,
  localHttp: boolean,
): void {
  response.cookies.set(
    SESSION_COOKIE_NAME,
    session.sealedSession,
    cookieFlags(true, REFRESH_COOKIE_MAX_AGE, "/", localHttp),
  );
  response.cookies.set(
    ACCESS_TOKEN_COOKIE_NAME,
    session.accessToken,
    cookieFlags(true, ACCESS_COOKIE_MAX_AGE, "/", localHttp),
  );
  if (session.refreshToken) {
    response.cookies.set(
      REFRESH_TOKEN_COOKIE_NAME,
      session.refreshToken,
      cookieFlags(true, REFRESH_COOKIE_MAX_AGE, "/api", localHttp),
    );
  }
  response.cookies.set("medinexus_role", "", cookieFlags(false, 0, "/", localHttp));
}

export function clearAuthCookies(response: NextResponse, localHttp: boolean): void {
  response.cookies.set(SESSION_COOKIE_NAME, "", cookieFlags(true, 0, "/", localHttp));
  response.cookies.set(ACCESS_TOKEN_COOKIE_NAME, "", cookieFlags(true, 0, "/", localHttp));
  response.cookies.set(REFRESH_TOKEN_COOKIE_NAME, "", cookieFlags(true, 0, "/api", localHttp));
  response.cookies.set(REFRESH_TOKEN_COOKIE_NAME, "", cookieFlags(true, 0, "/api/auth", localHttp));
  response.cookies.set("medinexus_role", "", cookieFlags(false, 0, "/", localHttp));
}

export function getForwardedIpHeader(request: NextRequest): string | null {
  const existing = request.headers.get("x-forwarded-for")?.trim();
  if (existing) return existing;
  const realIp = request.headers.get("x-real-ip")?.trim();
  return realIp || null;
}

export interface CoalescedRefreshResult {
  status: number;
  session?: VerifiedBackendSession;
  clearCookies: boolean;
  errorDetail?: string;
}

const inFlightRefreshRequests = new Map<string, Promise<CoalescedRefreshResult>>();

/**
 * Single-flight refresh-token rotation coalescing across concurrent 401 BFF requests.
 * Prevents duplicate parallel calls to `/api/v1/auth/refresh` with the same single-use token
 * from triggering backend refresh replay revocation.
 */
export async function coalesceRefreshSession(
  refreshToken: string,
  forwardedFor?: string | null,
): Promise<CoalescedRefreshResult> {
  const existing = inFlightRefreshRequests.get(refreshToken);
  if (existing) {
    return existing;
  }

  const job = (async (): Promise<CoalescedRefreshResult> => {
    let refreshRes: Response;
    try {
      refreshRes = await fetch(`${BACKEND_API_BASE}/api/v1/auth/refresh`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          Accept: "application/json",
          ...(forwardedFor ? { "X-Forwarded-For": forwardedFor } : {}),
        },
        body: JSON.stringify({ refresh_token: refreshToken }),
        cache: "no-store",
      });
    } catch {
      return {
        status: 503,
        clearCookies: false,
        errorDetail: "Authentication service unavailable",
      };
    }

    if (!refreshRes.ok) {
      return {
        status: refreshRes.status === 429 ? 429 : 401,
        clearCookies: refreshRes.status === 401 || refreshRes.status === 403,
        errorDetail: "Session expired",
      };
    }

    const rawPayload = await refreshRes.json().catch(() => ({}));
    const newAccess = rawPayload?.access_token || rawPayload?.accessToken;
    const newRefresh = rawPayload?.refresh_token || rawPayload?.refreshToken || refreshToken;
    if (!newAccess) {
      return {
        status: 401,
        clearCookies: true,
        errorDetail: "Invalid refresh response",
      };
    }

    const verified = await verifyAndBuildSession(newAccess, newRefresh);
    if (!verified.session) {
      return {
        status: verified.status,
        clearCookies: verified.status === 401 || verified.status === 403,
        errorDetail: verified.errorDetail || "Session refresh failed",
      };
    }

    return {
      status: 200,
      session: verified.session,
      clearCookies: false,
    };
  })().finally(() => {
    inFlightRefreshRequests.delete(refreshToken);
  });

  inFlightRefreshRequests.set(refreshToken, job);
  return job;
}
