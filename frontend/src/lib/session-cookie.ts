import { isSupportedBackendRole } from "@/constants/roles";

export const SESSION_COOKIE_NAME = "medinexus_session";
export const ACCESS_TOKEN_COOKIE_NAME = "medinexus_token";
export const REFRESH_TOKEN_COOKIE_NAME = "medinexus_refresh_token";

export interface SealedSessionPayload {
  sub: string;
  email: string;
  fullName: string;
  role: string;
  roles: string[];
  isDemo: boolean;
  qaUnified?: boolean;
  exp: number;
}

const DEV_SESSION_SIGNING_SECRET = "medinexus-dev-only-hmac-session-key-do-not-use-in-prod";

/**
 * Returns whether development demo access is permitted in the current runtime.
 * Demo access is strictly forbidden in production builds/environments.
 */
export function isDevDemoAllowed(nodeEnv: string | undefined = process.env.NODE_ENV): boolean {
  if (nodeEnv === "production") {
    return false;
  }
  // Explicitly disallow if production override flag disables demo
  if (process.env.DISABLE_DEV_DEMO === "true") {
    return false;
  }
  return true;
}

/**
 * Returns whether server-verified Staging/Dev Unified QA access is permitted.
 * Strictly blocked whenever APP_ENV or MEDINEXUS_ENV is "production" OR opt-in flag is off.
 */
export function isStagingQaAllowed(): boolean {
  const appEnv = (
    process.env.APP_ENV ||
    process.env.MEDINEXUS_ENV ||
    process.env.NEXT_PUBLIC_APP_ENV ||
    ""
  )
    .toLowerCase()
    .trim();
  if (appEnv === "production") {
    return false;
  }
  return (
    process.env.ENABLE_STAGING_QA_ACCESS === "true" ||
    process.env.NEXT_PUBLIC_STAGING_QA_ACCESS === "true"
  );
}

function getSigningSecret(explicitSecret?: string): string | null {
  const minLength = process.env.NODE_ENV === "production" ? 32 : 16;
  if (explicitSecret && explicitSecret.trim().length >= minLength) {
    return explicitSecret.trim();
  }
  const envSecret = process.env.AUTH_SESSION_SECRET || process.env.SESSION_SECRET;
  if (envSecret && envSecret.trim().length >= minLength) {
    return envSecret.trim();
  }
  if (process.env.NODE_ENV === "production") {
    return null;
  }
  return DEV_SESSION_SIGNING_SECRET;
}

function toBase64Url(bytes: Uint8Array): string {
  let binary = "";
  for (let i = 0; i < bytes.length; i += 1) {
    binary += String.fromCharCode(bytes[i]);
  }
  return btoa(binary).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
}

function fromBase64Url(input: string): Uint8Array {
  const normalized = input.replace(/-/g, "+").replace(/_/g, "/");
  const pad = normalized.length % 4 === 0 ? "" : "=".repeat(4 - (normalized.length % 4));
  const binary = atob(normalized + pad);
  const bytes = new Uint8Array(binary.length);
  for (let i = 0; i < binary.length; i += 1) {
    bytes[i] = binary.charCodeAt(i);
  }
  return bytes;
}

async function importHmacKey(secret: string): Promise<CryptoKey> {
  const enc = new TextEncoder();
  return globalThis.crypto.subtle.importKey(
    "raw",
    enc.encode(secret),
    { name: "HMAC", hash: "SHA-256" },
    false,
    ["sign", "verify"],
  );
}

/**
 * Signs a server-authoritative session payload for storage in an HttpOnly cookie.
 */
export async function signSessionCookie(
  payload: SealedSessionPayload,
  explicitSecret?: string,
): Promise<string> {
  const secret = getSigningSecret(explicitSecret);
  if (!secret) {
    throw new Error("AUTH_SESSION_SECRET is required in production to sign HttpOnly session cookies.");
  }

  const enc = new TextEncoder();
  const payloadBytes = enc.encode(JSON.stringify(payload));
  const encodedPayload = toBase64Url(payloadBytes);
  const key = await importHmacKey(secret);
  const signature = await globalThis.crypto.subtle.sign("HMAC", key, enc.encode(encodedPayload));
  const encodedSig = toBase64Url(new Uint8Array(signature));
  return `${encodedPayload}.${encodedSig}`;
}

/**
 * Verifies an HttpOnly session cookie signature, expiration, and role integrity.
 * Returns null (failing closed) on invalid signatures, expired tokens, unknown roles,
 * or demo cookies when in production.
 */
export async function verifySessionCookie(
  rawCookie: string | undefined | null,
  options?: { allowDemo?: boolean; allowQaUnified?: boolean; secret?: string; nowMs?: number },
): Promise<SealedSessionPayload | null> {
  if (!rawCookie || typeof rawCookie !== "string") {
    return null;
  }
  const parts = rawCookie.split(".");
  if (parts.length !== 2 || !parts[0] || !parts[1]) {
    return null;
  }

  const secret = getSigningSecret(options?.secret);
  if (!secret) {
    return null;
  }

  try {
    const [encodedPayload, encodedSig] = parts;
    const key = await importHmacKey(secret);
    const enc = new TextEncoder();
    const sigBytes = fromBase64Url(encodedSig);
    const sigBuffer = sigBytes.buffer.slice(sigBytes.byteOffset, sigBytes.byteOffset + sigBytes.byteLength) as ArrayBuffer;
    const validSig = await globalThis.crypto.subtle.verify(
      "HMAC",
      key,
      sigBuffer,
      enc.encode(encodedPayload),
    );
    if (!validSig) {
      return null;
    }

    const decodedJson = new TextDecoder().decode(fromBase64Url(encodedPayload));
    const parsed = JSON.parse(decodedJson) as Partial<SealedSessionPayload>;

    if (
      !parsed ||
      typeof parsed.sub !== "string" ||
      !parsed.sub.trim() ||
      typeof parsed.role !== "string" ||
      !parsed.role.trim() ||
      !Array.isArray(parsed.roles) ||
      typeof parsed.exp !== "number"
    ) {
      return null;
    }

    const nowSec = Math.floor((options?.nowMs ?? Date.now()) / 1000);
    if (parsed.exp <= nowSec) {
      return null;
    }

    const isDemo = Boolean(parsed.isDemo);
    const demoPermitted = options?.allowDemo ?? isDevDemoAllowed();
    if (isDemo && !demoPermitted) {
      return null;
    }

    const qaUnified = Boolean(parsed.qaUnified);
    const qaPermitted = options?.allowQaUnified ?? isStagingQaAllowed();
    if (qaUnified && !qaPermitted) {
      return null;
    }

    // Real non-demo sessions MUST carry at least one authoritative backend-supported role
    if (!isDemo) {
      const hasSupportedRole =
        isSupportedBackendRole(parsed.role) ||
        parsed.roles.some((r) => typeof r === "string" && isSupportedBackendRole(r));
      if (!hasSupportedRole) {
        return null;
      }
    }

    return {
      sub: parsed.sub,
      email: typeof parsed.email === "string" ? parsed.email : "",
      fullName: typeof parsed.fullName === "string" ? parsed.fullName : "",
      role: parsed.role.toUpperCase().trim(),
      roles: parsed.roles.map((r) => String(r).toUpperCase().trim()).filter(Boolean),
      isDemo,
      qaUnified: qaUnified && qaPermitted,
      exp: parsed.exp,
    };
  } catch {
    return null;
  }
}
