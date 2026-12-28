import { NextResponse } from "next/server";
import type { NextRequest } from "next/server";
import {
  getRequiredRolesForRoute,
  isProtectedDashboardRoute,
  isRolesAuthorizedForRoute,
  LOGIN_ROUTE,
  UNAUTHORIZED_ROUTE,
  resolveAuthorizedDashboardRoute,
  resolveDashboardRoute,
  sanitizeRedirectPath,
} from "@/constants/roles";
import {
  SESSION_COOKIE_NAME,
  isDevDemoAllowed,
  isStagingQaAllowed,
  verifySessionCookie,
} from "@/lib/session-cookie";

function generateNonce(): string {
  const bytes = new Uint8Array(16);
  crypto.getRandomValues(bytes);
  let binary = "";
  for (let i = 0; i < bytes.length; i += 1) {
    binary += String.fromCharCode(bytes[i]);
  }
  return btoa(binary);
}

function buildStrictCsp(nonce: string): string {
  return [
    "default-src 'self'",
    `script-src 'self' 'nonce-${nonce}' 'strict-dynamic'`,
    "style-src 'self' 'unsafe-inline'",
    "img-src 'self' data: blob:",
    "font-src 'self'",
    "connect-src 'self' ws: wss:",
    "media-src 'self'",
    "frame-ancestors 'none'",
    "object-src 'none'",
    "base-uri 'self'",
    "form-action 'self'",
  ].join("; ");
}

/**
 * Next.js Edge Middleware for MediNexus AI.
 *
 * Enforces per-request cryptographic CSP nonces, server-verified HttpOnly session
 * authentication, and backend-authoritative RBAC across all dashboard hierarchies.
 */
export async function middleware(request: NextRequest) {
  const { pathname } = request.nextUrl;

  if (pathname.startsWith("/_next") || pathname.startsWith("/api") || pathname.startsWith("/static")) {
    return NextResponse.next();
  }

  const nonce = generateNonce();
  const cspHeader = buildStrictCsp(nonce);
  const requestHeaders = new Headers(request.headers);
  requestHeaders.set("x-nonce", nonce);
  requestHeaders.set("Content-Security-Policy", cspHeader);

  const nextWithCsp = () => {
    const res = NextResponse.next({ request: { headers: requestHeaders } });
    res.headers.set("Content-Security-Policy", cspHeader);
    return res;
  };

  // 1. Public auth entry routes (still receive strict CSP nonce header)
  if (
    pathname === LOGIN_ROUTE ||
    pathname === UNAUTHORIZED_ROUTE ||
    pathname === "/signup" ||
    pathname === "/forgot-password"
  ) {
    return nextWithCsp();
  }

  // 2. Verify signed HttpOnly session cookie (rejects forged/expired/production-demo/prod-qa cookies)
  const qaAllowed = isStagingQaAllowed();
  const verifiedSession = await verifySessionCookie(
    request.cookies.get(SESSION_COOKIE_NAME)?.value,
    { allowDemo: isDevDemoAllowed(), allowQaUnified: qaAllowed },
  );

  // 3. Intercept root '/' for authenticated sessions via authoritative role routing
  if (pathname === "/") {
    if (verifiedSession) {
      const dest = verifiedSession.isDemo
        ? resolveDashboardRoute(verifiedSession.role)
        : resolveAuthorizedDashboardRoute(verifiedSession.roles, verifiedSession.role, {
            isDemo: false,
          });
      return NextResponse.redirect(new URL(dest, request.url));
    }
    return nextWithCsp();
  }

  // 4. Bypass unprotected non-dashboard routes
  if (!isProtectedDashboardRoute(pathname)) {
    return nextWithCsp();
  }

  // 5. Guard unauthenticated requests -> redirect safely to /login
  if (!verifiedSession) {
    const loginUrl = new URL(LOGIN_ROUTE, request.url);
    const safeRedirect = sanitizeRedirectPath(pathname, "");
    if (safeRedirect) {
      loginUrl.searchParams.set("redirect", safeRedirect);
    }
    return NextResponse.redirect(loginUrl);
  }

  // 6. Enforce authoritative backend RBAC (fail closed on unsupported/cross-role access)
  const requiredRoles = getRequiredRolesForRoute(pathname);
  if (
    requiredRoles &&
    !isRolesAuthorizedForRoute(verifiedSession.roles, verifiedSession.role, pathname, {
      allowFrontendOnlyRoles: verifiedSession.isDemo && isDevDemoAllowed(),
      allowQaUnified: Boolean(verifiedSession.qaUnified && qaAllowed),
    })
  ) {
    const unauthorizedUrl = new URL(UNAUTHORIZED_ROUTE, request.url);
    unauthorizedUrl.searchParams.set("from", sanitizeRedirectPath(pathname, "/"));
    return NextResponse.redirect(unauthorizedUrl);
  }

  return nextWithCsp();
}

export const config = {
  matcher: [
    /*
     * Match all request paths except for static files:
     * - _next/static (static assets)
     * - _next/image (image optimization files)
     * - favicon.ico (favicon file)
     * - images, fonts, icons (.svg, .png, .jpg, .jpeg, .gif, .webp, .ico)
     */
    "/((?!_next/static|_next/image|favicon.ico|.*\\.(?:svg|png|jpg|jpeg|gif|webp|ico)$).*)",
  ],
};
