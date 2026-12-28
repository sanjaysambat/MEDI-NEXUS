import { useAuthStore } from "@/store/auth-store";

export const API_BASE = (process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000")
  .replace(/\/api(?:\/v1)?\/?$/, "")
  .replace(/\/+$/, "");

export class ApiError extends Error {
  status: number;
  data?: unknown;
  constructor(message: string, status: number, data?: unknown) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.data = data;
  }
}

/**
 * Converts a camelCase string into snake_case.
 */
export function camelToSnake(str: string): string {
  return str.replace(/([a-z0-9])([A-Z])/g, "$1_$2").toLowerCase();
}

/**
 * Converts a snake_case string into camelCase.
 */
export function snakeToCamel(str: string): string {
  return str.replace(/_([a-z0-9])/g, (_, letter: string) => letter.toUpperCase());
}

/**
 * Recursively converts all object keys in a structure from camelCase to snake_case.
 * Preserves FormData, File, Blob, Date, null, and primitive values.
 */
export function toSnakeCase<T>(data: T): T {
  if (data === null || data === undefined) {
    return data;
  }
  if (typeof FormData !== "undefined" && data instanceof FormData) {
    return data;
  }
  if (typeof Blob !== "undefined" && data instanceof Blob) {
    return data;
  }
  if (typeof File !== "undefined" && data instanceof File) {
    return data;
  }
  if (data instanceof Date) {
    return data;
  }
  if (Array.isArray(data)) {
    return data.map((item) => toSnakeCase(item)) as unknown as T;
  }
  if (typeof data === "object" && data.constructor === Object) {
    const result: Record<string, unknown> = {};
    for (const [key, value] of Object.entries(data as Record<string, unknown>)) {
      result[camelToSnake(key)] = toSnakeCase(value);
    }
    return result as T;
  }
  return data;
}

/**
 * Normalizes query string parameters in a URL path so that parameter keys are snake_case.
 */
export function normalizeUrl(path: string): string {
  // In browser contexts, route through same-origin Next.js BFF proxy (`/api/v1/...`)
  // so HttpOnly cookies authenticate requests without exposing JWTs in localStorage/JS.
  const baseUrl = typeof window !== "undefined" ? "" : API_BASE;
  const url = `${baseUrl}${path}`;
  const [base, search] = url.split("?");
  if (!search) return url;
  const params = new URLSearchParams(search);
  const newParams = new URLSearchParams();
  for (const [key, val] of params.entries()) {
    newParams.append(camelToSnake(key), val);
  }
  const qs = newParams.toString();
  return qs ? `${base}?${qs}` : base;
}

/**
 * Adapts API v2 responses to satisfy both:
 * 1. Direct root access with camelCase / snake_case property aliases.
 * 2. Legacy envelope access (`res.data`, `res.success`).
 * 3. Paginated collections unwrapping (`res.data` -> `res.items`).
 */
export function adaptResponse<T>(raw: unknown): T {
  if (raw === null || raw === undefined || typeof raw !== "object") {
    return raw as T;
  }

  // Handle arrays
  if (Array.isArray(raw)) {
    const adaptedArray = raw.map((item) => adaptResponse(item));
    return new Proxy(adaptedArray, {
      get(target: any, prop: string | symbol, receiver: any) {
        if (prop === "data") return target;
        if (prop === "success") return true;
        return Reflect.get(target, prop, receiver);
      },
    }) as T;
  }

  const rawObj = raw as Record<string, any>;
  const hasDataEnvelope = "data" in rawObj && ("success" in rawObj || "message" in rawObj);

  return new Proxy(rawObj, {
    get(target: Record<string, any>, prop: string | symbol, receiver: any) {
      if (typeof prop !== "string") {
        return Reflect.get(target, prop, receiver);
      }

      // Legacy envelope unwrap requested: .data
      if (prop === "data") {
        if ("data" in target && target.data !== undefined) {
          return adaptResponse(target.data);
        }
        if ("items" in target && Array.isArray(target.items)) {
          return adaptResponse(target.items);
        }
        return receiver;
      }

      // Legacy success flag requested: .success
      if (prop === "success") {
        return "success" in target ? target.success : true;
      }

      // 1. Direct property match
      if (prop in target) {
        const val = Reflect.get(target, prop, receiver);
        return adaptResponse(val);
      }

      // 2. camelCase to snake_case lookup
      const snakeKey = camelToSnake(prop);
      if (snakeKey in target) {
        return adaptResponse(target[snakeKey]);
      }

      // 3. snake_case to camelCase lookup
      const camelKey = snakeToCamel(prop);
      if (camelKey in target) {
        return adaptResponse(target[camelKey]);
      }

      // 4. Convenience date/time extraction from start_time / scheduled_start
      const startTimeVal = target.start_time || target.startTime || target.scheduled_start || target.scheduledStart;
      if (prop === "date" && typeof startTimeVal === "string" && startTimeVal.includes("T")) {
        return startTimeVal.split("T")[0];
      }
      if (prop === "time" && typeof startTimeVal === "string" && startTimeVal.includes("T")) {
        const timePart = startTimeVal.split("T")[1];
        return timePart ? timePart.slice(0, 5) : "";
      }

      // 5. If wrapped in legacy envelope, fallback to envelope properties
      if (hasDataEnvelope && target.data && typeof target.data === "object") {
        if (prop in target.data) {
          return adaptResponse(target.data[prop]);
        }
        if (snakeKey in target.data) {
          return adaptResponse(target.data[snakeKey]);
        }
      }

      return Reflect.get(target, prop, receiver);
    },
  }) as T;
}

/**
 * Core HTTP client.
 * Performs request serialization, error parsing, and response envelope adaptation.
 */
export async function api<T>(path: string, init?: RequestInit): Promise<T> {
  const headers = new Headers(init?.headers);
  let body = init?.body;
  const isFormData = typeof FormData !== "undefined" && body instanceof FormData;

  if (!headers.has("Content-Type") && !isFormData) {
    headers.set("Content-Type", "application/json");
  }

  // Centralized recursive payload serialization: camelCase -> snake_case
  if (typeof body === "string" && headers.get("Content-Type")?.includes("application/json")) {
    try {
      const parsed = JSON.parse(body);
      const snakeBody = toSnakeCase(parsed);
      body = JSON.stringify(snakeBody);
    } catch {
      // Non-JSON string payload: leave unchanged
    }
  } else if (body && typeof body === "object" && !isFormData && !(body instanceof Blob)) {
    const snakeBody = toSnakeCase(body);
    body = JSON.stringify(snakeBody);
    headers.set("Content-Type", "application/json");
  }

  const finalUrl = normalizeUrl(path);

  const res = await fetch(finalUrl, {
    credentials: "include",
    ...init,
    headers,
    body,
  });

  if (!res.ok) {
    let message = `API ${res.status}`;
    let errorData: any = null;
    try {
      errorData = await res.json();
      if (errorData?.error?.message) {
        message = errorData.error.message;
      } else if (errorData?.detail) {
        if (typeof errorData.detail === "string") {
          message = errorData.detail;
        } else if (Array.isArray(errorData.detail)) {
          message = errorData.detail
            .map((e: any) => {
              const field = Array.isArray(e.loc) ? e.loc.slice(1).join(".") : "";
              return field ? `${field}: ${e.msg}` : e.msg;
            })
            .join("; ");
        } else {
          message = JSON.stringify(errorData.detail);
        }
      }
    } catch {
      message = res.statusText || `HTTP ${res.status}`;
    }
    throw new ApiError(message, res.status, errorData);
  }

  if (res.status === 204) {
    return null as unknown as T;
  }

  const payload = await res.json();
  return adaptResponse<T>(payload);
}

let isRefreshing = false;
let refreshPromise: Promise<boolean> | null = null;

async function tryRefreshToken(): Promise<boolean> {
  const currentSession = useAuthStore.getState().session;
  if (!currentSession?.user) return false;

  if (currentSession.accessToken?.startsWith("dev-demo-")) {
    return false;
  }

  if (typeof window !== "undefined") {
    try {
      const res = await fetch("/api/auth/refresh", {
        method: "POST",
        credentials: "include",
        headers: { "Content-Type": "application/json" },
      });
      if (res.ok) {
        const payload = await res.json().catch(() => null);
        if (payload?.user) {
          useAuthStore.getState().setSession({
            ...currentSession,
            accessToken: "",
            refreshToken: "",
            user: {
              ...currentSession.user,
              ...payload.user,
            },
          });
        }
        return true;
      }
    } catch {
      // Refresh failed
    }
  } else if (currentSession.refreshToken) {
    try {
      const res = await fetch(`${API_BASE}/api/v1/auth/refresh`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ refresh_token: currentSession.refreshToken }),
      });
      if (res.ok) {
        const payload = await res.json();
        const accessToken = payload.access_token || payload.accessToken;
        const refreshToken = payload.refresh_token || payload.refreshToken || currentSession.refreshToken;
        if (accessToken) {
          useAuthStore.getState().setSession({
            ...currentSession,
            accessToken,
            refreshToken,
          });
          return true;
        }
      }
    } catch {
      // Refresh failed
    }
  }

  useAuthStore.getState().clearSession();
  if (typeof window !== "undefined") {
    void fetch("/api/auth/session", { method: "DELETE", credentials: "include" }).catch(() => {});
  }
  return false;
}

export function inferQaWorkspaceRoleFromPath(): string | null {
  if (typeof window === "undefined") return null;
  const p = window.location.pathname.toLowerCase();
  if (p === "/patient" || p.startsWith("/patient/")) return "PATIENT";
  if (
    p === "/doctor" ||
    p.startsWith("/doctor/") ||
    p === "/emergency-clinician" ||
    p.startsWith("/emergency-clinician/") ||
    p === "/consultation" ||
    p.startsWith("/consultation/")
  ) {
    return "DOCTOR";
  }
  if (p === "/nurse" || p.startsWith("/nurse/")) return "NURSE";
  if (p === "/paramedic" || p.startsWith("/paramedic/")) return "PARAMEDIC";
  if (p === "/radiology" || p.startsWith("/radiology/")) return "RADIOLOGIST";
  if (p === "/hospital" || p.startsWith("/hospital/")) return "HOSPITAL_ADMIN";
  if (p === "/laboratory" || p.startsWith("/laboratory/")) return "LAB_ADMIN";
  if (p === "/pharmacy" || p.startsWith("/pharmacy/")) return "PHARMACY_ADMIN";
  if (p === "/insurance" || p.startsWith("/insurance/")) return "INSURANCE_AGENT";
  if (p === "/hr" || p.startsWith("/hr/")) return "HR_ADMIN";
  if (p === "/quality" || p.startsWith("/quality/")) return "QUALITY_ADMIN";
  // Employee self-service uses the caller's actual authenticated backend identity (never substitute DOCTOR).
  if (p === "/employee" || p.startsWith("/employee/")) return null;
  return "SYSTEM_ADMIN";
}

/**
 * Raw authenticated fetch helper supporting multipart uploads and binary downloads
 * over HttpOnly session cookies without exposing tokens in JavaScript storage.
 */
export async function fetchWithSession(path: string, init?: RequestInit): Promise<Response> {
  const headers = new Headers(init?.headers);
  const session = useAuthStore.getState().session;

  if (session?.accessToken && typeof window === "undefined") {
    headers.set("Authorization", `${session.tokenType || "Bearer"} ${session.accessToken}`);
  }
  if (session?.user?.qaUnified && !headers.has("X-Workspace-Role")) {
    const inferred = inferQaWorkspaceRoleFromPath();
    if (inferred) {
      headers.set("X-Workspace-Role", inferred);
    }
  }

  const url = normalizeUrl(path);
  let res = await fetch(url, {
    credentials: "include",
    ...init,
    headers,
  });

  if (res.status === 401 && session?.user) {
    if (!isRefreshing) {
      isRefreshing = true;
      refreshPromise = tryRefreshToken().finally(() => {
        isRefreshing = false;
        refreshPromise = null;
      });
    }
    const refreshed = await (refreshPromise || Promise.resolve(false));
    if (refreshed) {
      res = await fetch(url, {
        credentials: "include",
        ...init,
        headers,
      });
    }
  }
  return res;
}

export async function authApi<T>(path: string, init?: RequestInit): Promise<T> {
  const headers = new Headers(init?.headers);
  const session = useAuthStore.getState().session;

  if (session?.accessToken && typeof window === "undefined") {
    headers.set(
      "Authorization",
      `${session.tokenType || "Bearer"} ${session.accessToken}`,
    );
  }
  if (session?.user?.qaUnified && !headers.has("X-Workspace-Role")) {
    const inferred = inferQaWorkspaceRoleFromPath();
    if (inferred) {
      headers.set("X-Workspace-Role", inferred);
    }
  }

  try {
    return await api<T>(path, { ...init, headers });
  } catch (err) {
    if (err instanceof ApiError && err.status === 401 && session?.user) {
      if (!isRefreshing) {
        isRefreshing = true;
        refreshPromise = tryRefreshToken().finally(() => {
          isRefreshing = false;
          refreshPromise = null;
        });
      }
      const refreshed = await (refreshPromise || Promise.resolve(false));
      if (refreshed) {
        const newSession = useAuthStore.getState().session;
        if (newSession?.accessToken && typeof window === "undefined") {
          headers.set(
            "Authorization",
            `${newSession.tokenType || "Bearer"} ${newSession.accessToken}`,
          );
        }
        return await api<T>(path, { ...init, headers });
      }
    }
    throw err;
  }
}

export const delay = (ms = 300) => new Promise((r) => setTimeout(r, ms));

export async function mock<T>(value: T): Promise<T> {
  await delay();
  return value;
}

export async function request<T>(path: string, fallback: () => Promise<T>): Promise<T> {
  try {
    return await api<T>(path);
  } catch {
    return fallback();
  }
}
