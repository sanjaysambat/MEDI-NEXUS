import { NextResponse, type NextRequest } from "next/server";
import {
  type CoalescedRefreshResult,
  BACKEND_API_BASE,
  applyAuthCookies,
  clearAuthCookies,
  coalesceRefreshSession,
  getForwardedIpHeader,
  isLocalHttpOrigin,
  isValidSameOriginCsrf,
} from "@/lib/bff-auth";
import {
  ACCESS_TOKEN_COOKIE_NAME,
  REFRESH_TOKEN_COOKIE_NAME,
} from "@/lib/session-cookie";

const PASSTHROUGH_RESPONSE_HEADERS = [
  "content-type",
  "content-disposition",
  "cache-control",
  "x-content-type-options",
  "content-security-policy",
  "x-content-sha256",
  "x-report-sha256",
  "x-prescription-sha256",
  "x-request-id",
  "retry-after",
];

async function forwardRequest(
  request: NextRequest,
  targetUrl: string,
  method: string,
  bodyBuffer: ArrayBuffer | null,
  accessToken?: string,
): Promise<Response> {
  const headers = new Headers();
  const contentType = request.headers.get("content-type");
  const accept = request.headers.get("accept");
  const workspaceRole = request.headers.get("x-workspace-role");
  const requestId = request.headers.get("x-request-id");
  const explicitAuth = request.headers.get("authorization");
  const forwardedFor = getForwardedIpHeader(request);

  if (contentType) headers.set("Content-Type", contentType);
  if (accept) headers.set("Accept", accept);
  if (workspaceRole) headers.set("X-Workspace-Role", workspaceRole);
  if (requestId) headers.set("X-Request-ID", requestId);
  if (forwardedFor) headers.set("X-Forwarded-For", forwardedFor);

  if (explicitAuth) {
    headers.set("Authorization", explicitAuth);
  } else if (accessToken) {
    headers.set("Authorization", `Bearer ${accessToken}`);
  }

  return fetch(targetUrl, {
    method,
    headers,
    body: bodyBuffer && bodyBuffer.byteLength > 0 ? bodyBuffer : undefined,
    cache: "no-store",
  });
}

async function handleProxy(
  request: NextRequest,
  context: { params: Promise<{ path: string[] }> },
) {
  if (!isValidSameOriginCsrf(request)) {
    return NextResponse.json({ detail: "CSRF origin validation failed" }, { status: 403 });
  }

  const { path } = await context.params;
  const subPath = (path || []).join("/");
  const search = request.nextUrl.search || "";
  const targetUrl = `${BACKEND_API_BASE}/api/v1/${subPath}${search}`;
  const method = request.method.toUpperCase();
  const localHttp = isLocalHttpOrigin(request);

  const bodyBuffer =
    method !== "GET" && method !== "HEAD" ? await request.arrayBuffer() : null;

  const accessToken = request.cookies.get(ACCESS_TOKEN_COOKIE_NAME)?.value;
  const refreshToken = request.cookies.get(REFRESH_TOKEN_COOKIE_NAME)?.value;

  let upstreamRes: Response;
  try {
    upstreamRes = await forwardRequest(request, targetUrl, method, bodyBuffer, accessToken);
  } catch {
    return NextResponse.json({ detail: "Backend API service unavailable" }, { status: 503 });
  }

  let rotatedSession: CoalescedRefreshResult["session"] | null = null;
  let shouldClearCookies = false;

  const isAuthBypassPath =
    subPath === "auth/login" ||
    subPath === "auth/refresh" ||
    subPath === "auth/logout" ||
    subPath === "auth/register";

  if (upstreamRes.status === 401 && refreshToken && !isAuthBypassPath && !request.headers.get("authorization")) {
    const refreshed = await coalesceRefreshSession(refreshToken, getForwardedIpHeader(request));
    if (refreshed.session) {
      rotatedSession = refreshed.session;
      try {
        upstreamRes = await forwardRequest(
          request,
          targetUrl,
          method,
          bodyBuffer,
          refreshed.session.accessToken,
        );
      } catch {
        return NextResponse.json({ detail: "Backend API service unavailable" }, { status: 503 });
      }
    } else if (refreshed.clearCookies) {
      shouldClearCookies = true;
    }
  }

  const resHeaders = new Headers();
  for (const h of PASSTHROUGH_RESPONSE_HEADERS) {
    const val = upstreamRes.headers.get(h);
    if (val) resHeaders.set(h, val);
  }

  const resBody =
    method !== "HEAD" && upstreamRes.status !== 204 ? await upstreamRes.arrayBuffer() : null;

  const nextResponse = new NextResponse(resBody, {
    status: upstreamRes.status,
    headers: resHeaders,
  });

  if (rotatedSession) {
    applyAuthCookies(nextResponse, rotatedSession, localHttp);
  } else if (shouldClearCookies) {
    clearAuthCookies(nextResponse, localHttp);
  }

  return nextResponse;
}

export const GET = handleProxy;
export const POST = handleProxy;
export const PUT = handleProxy;
export const PATCH = handleProxy;
export const DELETE = handleProxy;
export const HEAD = handleProxy;
export const OPTIONS = handleProxy;
