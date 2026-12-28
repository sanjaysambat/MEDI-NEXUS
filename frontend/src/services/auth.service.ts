import { api, authApi } from "@/lib/api";
import {
  ALL_BACKEND_ROLES,
  isSupportedBackendRole,
  type AppRole,
} from "@/constants/roles";
import { useAuthStore, type AuthRole, type AuthSession, type AuthUser } from "@/store/auth-store";

const ALL_QA_ALLOWED_ROLES = new Set<string>([...ALL_BACKEND_ROLES]);

export type RegisterPayload = {
  fullName?: string;
  firstName?: string;
  lastName?: string;
  email: string;
  password: string;
  phone?: string;
  role: "PATIENT" | "DOCTOR";
};

export type LoginPayload = {
  email: string;
  password: string;
};

export type AuthApiResponse<T> = {
  success: boolean;
  data: T;
  message: string;
};

interface TokenResponse {
  access_token: string;
  refresh_token: string;
  token_type: string;
}

interface UserMeResponse {
  id: string;
  email: string;
  full_name: string;
  role?: string;
  roles: string[];
  is_active: boolean;
  email_verified: boolean;
  phone?: string | null;
  qa_unified?: boolean;
  qaUnified?: boolean;
}

function extractAuthoritativeRoles(me: UserMeResponse): {
  primaryRole: AppRole;
  roles: string[];
  qaUnified: boolean;
} {
  const qaUnified = Boolean(me.qa_unified ?? me.qaUnified);
  const rawList = Array.isArray(me.roles) ? me.roles : [];
  const canonicalRoles = rawList
    .map((r) => String(r).toUpperCase().trim())
    .filter((r) => (qaUnified ? ALL_QA_ALLOWED_ROLES.has(r) : isSupportedBackendRole(r)));

  const explicitPrimary = me.role ? String(me.role).toUpperCase().trim() : "";
  const primaryRole = isSupportedBackendRole(explicitPrimary)
    ? explicitPrimary
    : (canonicalRoles.find((r) => isSupportedBackendRole(r)) as AppRole | undefined);

  if (!primaryRole) {
    throw new Error("Authentication failed: Account has no authorized platform role.");
  }

  const orderedRoles = canonicalRoles.includes(primaryRole)
    ? canonicalRoles
    : [primaryRole, ...canonicalRoles];

  return { primaryRole, roles: orderedRoles, qaUnified };
}

export async function syncServerHttpOnlySession(
  accessToken: string,
  refreshToken?: string,
): Promise<{
  accessToken?: string;
  refreshToken?: string;
  user?: UserMeResponse;
} | void> {
  if (typeof window === "undefined") return;
  const res = await fetch("/api/auth/session", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ accessToken, refreshToken }),
  });
  if (!res.ok) {
    let detail = "Failed to establish verified server session cookie.";
    try {
      const errData = (await res.json()) as { detail?: string };
      if (errData?.detail) detail = errData.detail;
    } catch {
      // keep default detail
    }
    throw new Error(detail);
  }
  try {
    return (await res.json()) as {
      accessToken?: string;
      refreshToken?: string;
      user?: UserMeResponse;
    };
  } catch {
    return;
  }
}

export async function registerUser(payload: RegisterPayload): Promise<AuthUser> {
  const resolvedFullName =
    payload.fullName?.trim() ||
    `${payload.firstName ?? ""} ${payload.lastName ?? ""}`.trim();

  const body = {
    email: payload.email.trim(),
    password: payload.password,
    full_name: resolvedFullName,
    phone: payload.phone?.trim() || null,
    role: payload.role || "PATIENT",
  };

  const raw = await api<any>("/api/v1/auth/register", {
    method: "POST",
    body: JSON.stringify(body),
  });

  const res = raw?.data !== undefined ? raw.data : raw;
  const roleStr = String(res.role || "PATIENT").toUpperCase().trim();
  if (!isSupportedBackendRole(roleStr)) {
    throw new Error("Registration failed: Server returned an unsupported role.");
  }

  return {
    id: String(res.id),
    email: res.email,
    fullName: res.full_name || res.fullName || "",
    role: roleStr,
    roles: [roleStr],
    emailVerified: Boolean(res.email_verified ?? res.emailVerified ?? false),
    isDemo: false,
  };
}

export async function loginUser(payload: LoginPayload): Promise<AuthSession> {
  if (typeof window !== "undefined") {
    const res = await fetch("/api/auth/login", {
      method: "POST",
      credentials: "include",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        email: payload.email.trim(),
        password: payload.password,
      }),
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      const msg =
        data?.error?.message ||
        (typeof data?.detail === "string" ? data.detail : null) ||
        `Authentication failed (${res.status})`;
      throw new Error(msg);
    }
    const me = data.user as UserMeResponse | undefined;
    if (!me || !me.id) {
      throw new Error("Authentication failed: Session identity could not be verified.");
    }
    const { primaryRole, roles, qaUnified } = extractAuthoritativeRoles(me);
    return {
      accessToken: "",
      refreshToken: "",
      tokenType: "bearer",
      user: {
        id: String(me.id),
        email: me.email,
        fullName: me.full_name || (me as any).fullName || "",
        role: primaryRole,
        roles,
        emailVerified: Boolean(me.email_verified ?? (me as any).emailVerified ?? false),
        isDemo: false,
        qaUnified,
      },
    };
  }

  // Non-browser fallback
  const tokens = await api<TokenResponse & { user?: UserMeResponse }>("/api/v1/auth/login", {
    method: "POST",
    body: JSON.stringify({
      email: payload.email.trim(),
      password: payload.password,
    }),
  });

  const accessToken = tokens.access_token || (tokens as any).accessToken;
  const refreshToken = tokens.refresh_token || (tokens as any).refreshToken;
  const tokenType = tokens.token_type || (tokens as any).tokenType || "bearer";
  if (!accessToken) {
    throw new Error("Authentication failed: Access token not received from server.");
  }

  const me =
    tokens.user ||
    (await api<UserMeResponse>("/api/v1/auth/me", {
      headers: { Authorization: `Bearer ${accessToken}` },
    }));

  const { primaryRole, roles, qaUnified } = extractAuthoritativeRoles(me);
  return {
    accessToken,
    refreshToken,
    tokenType,
    user: {
      id: String(me.id),
      email: me.email,
      fullName: me.full_name || (me as any).fullName || "",
      role: primaryRole,
      roles,
      emailVerified: Boolean(me.email_verified ?? (me as any).emailVerified ?? false),
      isDemo: false,
      qaUnified,
    },
  };
}

export async function refreshUserSession(refreshToken?: string): Promise<AuthSession> {
  if (typeof window !== "undefined") {
    const res = await fetch("/api/auth/refresh", {
      method: "POST",
      credentials: "include",
      headers: { "Content-Type": "application/json" },
    });
    if (!res.ok) {
      throw new Error("Session refresh failed");
    }
    const data = await res.json();
    const me = data.user as UserMeResponse;
    const { primaryRole, roles, qaUnified } = extractAuthoritativeRoles(me);
    return {
      accessToken: "",
      refreshToken: "",
      tokenType: "bearer",
      user: {
        id: String(me.id),
        email: me.email,
        fullName: me.full_name || (me as any).fullName || "",
        role: primaryRole,
        roles,
        emailVerified: Boolean(me.email_verified ?? (me as any).emailVerified ?? false),
        isDemo: false,
        qaUnified,
      },
    };
  }

  const tokens = await api<TokenResponse & { user?: UserMeResponse }>("/api/v1/auth/refresh", {
    method: "POST",
    body: JSON.stringify({ refresh_token: refreshToken }),
  });
  const accessToken = tokens.access_token || (tokens as any).accessToken;
  const newRefreshToken = tokens.refresh_token || (tokens as any).refreshToken || refreshToken || "";
  const tokenType = tokens.token_type || (tokens as any).tokenType || "bearer";
  const me =
    tokens.user ||
    (await api<UserMeResponse>("/api/v1/auth/me", {
      headers: { Authorization: `Bearer ${accessToken}` },
    }));
  const { primaryRole, roles, qaUnified } = extractAuthoritativeRoles(me);
  return {
    accessToken,
    refreshToken: newRefreshToken,
    tokenType,
    user: {
      id: String(me.id),
      email: me.email,
      fullName: me.full_name || (me as any).fullName || "",
      role: primaryRole,
      roles,
      emailVerified: Boolean(me.email_verified ?? (me as any).emailVerified ?? false),
      isDemo: false,
      qaUnified,
    },
  };
}

export async function logoutUser(refreshToken?: string): Promise<void> {
  if (typeof window !== "undefined") {
    try {
      await fetch("/api/auth/session", {
        method: "DELETE",
        credentials: "include",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(refreshToken ? { refreshToken } : {}),
      });
    } catch {
      // Proceed to direct backend revocation attempt below if needed
    }
    return;
  }

  if (refreshToken && !refreshToken.startsWith("dev-demo-")) {
    try {
      await api("/api/v1/auth/logout", {
        method: "POST",
        body: JSON.stringify({ refresh_token: refreshToken }),
      });
    } catch {
      // Backend revocation best-effort if already invalidated
    }
  }
}

export async function logoutAndClearSession(): Promise<void> {
  const current = useAuthStore.getState().session;
  const refresh = current?.refreshToken;
  useAuthStore.getState().clearSession();
  await logoutUser(refresh);
}

export async function recordQaWorkspaceAccess(
  workspaceId: string,
  targetPath: string,
): Promise<void> {
  const current = useAuthStore.getState().session;
  if (!current?.user?.qaUnified) return;
  try {
    await authApi("/api/v1/auth/qa-workspace-audit", {
      method: "POST",
      body: JSON.stringify({
        workspace_id: workspaceId,
        target_path: targetPath,
      }),
    });
  } catch {
    // Non-blocking audit call
  }
}
