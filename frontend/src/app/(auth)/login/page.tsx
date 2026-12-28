"use client";

import { motion } from "framer-motion";
import { useRouter, useSearchParams } from "next/navigation";
import { Lock } from "lucide-react";
import { Suspense, useEffect, useMemo, useRef, useState } from "react";
import { loginUser, recordQaWorkspaceAccess } from "@/services/auth.service";
import { useAuthStore, type AuthRole } from "@/store/auth-store";
import {
  isRolesAuthorizedForRoute,
  resolveAuthorizedDashboardRoute,
  resolveDashboardRoute,
  sanitizeRedirectPath,
} from "@/constants/roles";
import { isDevDemoAllowed, isStagingQaAllowed } from "@/lib/session-cookie";
import {
  HospitalLoginScene,
  MediNexusHospitalLogo,
  type LoginTheme,
} from "@/components/auth/HospitalLoginScene";
import { WorkspaceSelector } from "@/components/auth/WorkspaceSelector";
import { LoginForm } from "@/components/auth/LoginForm";
import { WORKSPACE_OPTIONS, type WorkspaceOption } from "@/constants/workspaces";

const LOGIN_THEME_STORAGE_KEY = "medinexus-login-theme";

// Preserved Development Demo Matrix for regression & dev testing parity (strictly disabled in production)
const DEV_DEMO_ROLES = [
  { label: "Doctor", role: "DOCTOR" },
  { label: "Patient", role: "PATIENT" },
  { label: "Nurse", role: "NURSE" },
  { label: "Radiology", role: "RADIOLOGIST" },
  { label: "Paramedic", role: "PARAMEDIC" },
  { label: "Hospital", role: "HOSPITAL_ADMIN" },
  { label: "Admin", role: "SYSTEM_ADMIN" },
  { label: "Pharmacy", role: "PHARMACY_ADMIN" },
  { label: "Laboratory", role: "LAB_ADMIN" },
  { label: "Insurance", role: "INSURANCE_AGENT" },
  { label: "Quality", role: "QUALITY_ADMIN" },
  { label: "HR Staff", role: "HR_ADMIN" },
] as const;

function LoginContent() {
  const router = useRouter();
  const searchParams = useSearchParams();

  // Light Theme loads by default matching the supplied MediNexus Hospital reference image
  const [theme, setTheme] = useState<LoginTheme>("light");
  const isDark = theme === "dark";

  useEffect(() => {
    try {
      const urlTheme = searchParams.get("theme");
      if (urlTheme === "light" || urlTheme === "dark") {
        setTheme(urlTheme);
        return;
      }
      const saved = window.localStorage.getItem(LOGIN_THEME_STORAGE_KEY);
      if (saved === "light" || saved === "dark") {
        setTheme(saved);
      }
    } catch {
      // Ignore storage access errors in restricted contexts
    }
  }, [searchParams]);

  function handleThemeChange(nextTheme: LoginTheme) {
    setTheme(nextTheme);
    try {
      window.localStorage.setItem(LOGIN_THEME_STORAGE_KEY, nextTheme);
    } catch {
      // Ignore storage errors
    }
  }

  // UI login-context preference; never weakens server-authoritative RBAC
  const [selectedWorkspaceId, setSelectedWorkspaceId] = useState<string>("doctor");
  const [error, setError] = useState("");
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [loginSuccess, setLoginSuccess] = useState(false);
  const submittingRef = useRef(false);

  const registeredSuccess = searchParams.get("registered") === "1";

  const currentWorkspace: WorkspaceOption = useMemo(() => {
    return (
      WORKSPACE_OPTIONS.find((w) => w.id === selectedWorkspaceId) ?? WORKSPACE_OPTIONS[0]
    );
  }, [selectedWorkspaceId]);

  async function handleSubmitCredentials({
    email,
    password,
  }: {
    email: string;
    password: string;
    rememberMe: boolean;
  }) {
    if (submittingRef.current) {
      return;
    }
    setError("");

    if (!email.trim()) {
      setError("Please enter your email address.");
      return;
    }
    if (!password) {
      setError("Please enter your password.");
      return;
    }

    submittingRef.current = true;
    setIsSubmitting(true);

    try {
      const session = await loginUser({ email: email.trim(), password });
      useAuthStore.getState().setSession(session);
      setLoginSuccess(true);

      const allowQaUnified = Boolean(session.user?.qaUnified && isStagingQaAllowed());
      const defaultDestination = resolveAuthorizedDashboardRoute(
        session.user?.roles,
        session.user?.role,
        {
          isDemo: false,
          qaUnified: allowQaUnified,
          preferredPath: currentWorkspace.dashboardPath,
        },
      );

      const rawRedirect = searchParams.get("redirect");
      const safeRedirect = sanitizeRedirectPath(rawRedirect, "");
      const preferredDestination =
        safeRedirect &&
        isRolesAuthorizedForRoute(session.user?.roles, session.user?.role, safeRedirect, {
          allowFrontendOnlyRoles: false,
          allowQaUnified,
        })
          ? safeRedirect
          : isRolesAuthorizedForRoute(
                session.user?.roles,
                session.user?.role,
                currentWorkspace.dashboardPath,
                { allowFrontendOnlyRoles: false, allowQaUnified },
              )
            ? currentWorkspace.dashboardPath
            : defaultDestination;

      if (allowQaUnified) {
        void recordQaWorkspaceAccess(currentWorkspace.id, preferredDestination);
      }

      router.push(preferredDestination);
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "Authentication failed. Please verify your email and password.",
      );
    } finally {
      submittingRef.current = false;
      setIsSubmitting(false);
    }
  }

  // Isolated development-only preview access (strictly disabled in production)
  async function handleDevDemoAccess(role: string, customPath?: string) {
    if (!isDevDemoAllowed()) {
      setError("Development demo access is disabled in production.");
      return;
    }

    try {
      const res = await fetch("/api/auth/demo-session", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ role }),
      });
      if (!res.ok) {
        setError("Development demo sessions are disabled in this environment.");
        return;
      }
    } catch {
      setError("Unable to initialize isolated development demo session.");
      return;
    }

    const demoSession = {
      accessToken: `dev-demo-${role.toLowerCase()}-token`,
      refreshToken: `dev-demo-${role.toLowerCase()}-refresh`,
      tokenType: "Bearer",
      user: {
        id: `demo-${role.toLowerCase()}-user`,
        email: `demo.${role.toLowerCase()}@medinexus.org`,
        fullName: `Demo ${role.replace(/_/g, " ")}`,
        role: role as AuthRole,
        roles: [role],
        emailVerified: true,
        isDemo: true,
      },
    };
    useAuthStore.getState().setSession(demoSession);
    setLoginSuccess(true);
    const defaultDemoDest = resolveDashboardRoute(role);
    const destination = sanitizeRedirectPath(customPath, defaultDemoDest);
    router.push(destination);
  }

  const devAllowed = isDevDemoAllowed();

  return (
    <HospitalLoginScene theme={theme} onThemeChange={handleThemeChange}>
      <style>{`
        .mnx-ws-scroll::-webkit-scrollbar {
          width: 4px;
        }
        .mnx-ws-scroll::-webkit-scrollbar-track {
          background: ${isDark ? "rgba(18, 6, 45, 0.55)" : "rgba(237, 229, 251, 0.65)"};
          border-radius: 9999px;
        }
        .mnx-ws-scroll::-webkit-scrollbar-thumb {
          background: linear-gradient(180deg, rgba(124,58,237,0.75), rgba(192,38,211,0.7));
          border-radius: 9999px;
        }
      `}</style>

      {/* Right-Side Glassmorphism Login Card matching exact reference Light & Cosmic Dark styling */}
      <motion.div
        initial={{ opacity: 0, y: 12, scale: 0.99 }}
        animate={{ opacity: 1, y: 0, scale: 1 }}
        transition={{ duration: 0.42, ease: [0.22, 1, 0.36, 1] }}
        className={`relative w-full max-w-[430px] sm:max-w-[450px] lg:max-w-[435px] xl:max-w-[465px] rounded-[26px] transition-all duration-500 ${
          isDark
            ? "shadow-[0_0_46px_rgba(168,85,247,0.34),0_0_24px_rgba(217,70,239,0.22)]"
            : "shadow-[0_24px_65px_rgba(124,58,237,0.18)]"
        }`}
      >
        {/* Crisp 1.5px Purple-Magenta Perimeter Ring Mask */}
        <span
          aria-hidden="true"
          className="pointer-events-none absolute inset-0 rounded-[26px] p-[1.5px]"
          style={{
            background: isDark
              ? "linear-gradient(135deg, #c084fc 0%, #7c3aed 50%, #e879f9 100%)"
              : "linear-gradient(135deg, #ffffff 0%, #ddd6fe 50%, #f5d0fe 100%)",
            WebkitMask:
              "linear-gradient(#fff 0 0) content-box, linear-gradient(#fff 0 0)",
            WebkitMaskComposite: "xor",
            maskComposite: "exclude",
          }}
        />

        <div
          className={`relative w-full rounded-[26px] px-5 py-4 sm:px-6 sm:py-5 backdrop-blur-2xl transition-colors duration-500 ${
            isDark ? "bg-[#0d0526]/85 text-slate-100" : "bg-[#fcfaff]/85 text-slate-900"
          }`}
        >
          {/* Card Header: MediNexus AI Logo + Secure Login Pill */}
          <div className="flex items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <MediNexusHospitalLogo className="h-7 w-7" />
              <span className="text-[18px] font-bold tracking-tight">
                <span className={isDark ? "text-white" : "text-[#0f172a]"}>MediNexus </span>
                <span className="bg-gradient-to-r from-[#7c3aed] via-[#a855f7] to-[#c026d3] bg-clip-text text-transparent">
                  AI
                </span>
              </span>
            </div>

            <div
              className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-[11px] font-medium transition-colors ${
                isDark
                  ? "border-purple-400/35 bg-[#16093a]/85 text-purple-100"
                  : "border-purple-200/90 bg-white/95 text-slate-700 shadow-2xs"
              }`}
            >
              <Lock
                className={`h-3 w-3 ${isDark ? "text-purple-300" : "text-slate-600"}`}
                aria-hidden="true"
              />
              <span>Secure Login</span>
            </div>
          </div>

          {/* Card Heading */}
          <div className="mt-3">
            <h1 className="text-[23px] sm:text-[25px] font-extrabold tracking-tight leading-tight">
              <span className={isDark ? "text-white" : "text-[#0f172a]"}>
                Sign in to your{" "}
              </span>
              <span className="bg-gradient-to-r from-[#7c3aed] via-[#9333ea] to-[#c026d3] bg-clip-text text-transparent">
                workspace
              </span>
            </h1>
            <p
              className={`mt-1 text-[12px] font-medium ${
                isDark ? "text-purple-200/85" : "text-slate-600"
              }`}
            >
              Access your authorized MediNexus AI workspace
            </p>
          </div>

          {/* Searchable 15-Workspace Selector */}
          <div className="mt-3.5">
            <WorkspaceSelector
              theme={theme}
              selectedWorkspaceId={selectedWorkspaceId}
              onSelectWorkspace={(ws) => {
                setError("");
                setSelectedWorkspaceId(ws.id);
              }}
              quickAccessAllowed={devAllowed}
              onQuickDemoAccess={(ws) =>
                void handleDevDemoAccess(ws.backendRole, ws.dashboardPath)
              }
            />
          </div>

          {/* Functional Credentials Form */}
          <div className="mt-3">
            <LoginForm
              theme={theme}
              workspaceName={currentWorkspace.shortLabel ?? currentWorkspace.name}
              isSubmitting={isSubmitting}
              error={error}
              registeredSuccess={registeredSuccess}
              loginSuccess={loginSuccess}
              forgotPasswordHref="/forgot-password"
              signupHref="/signup"
              onClearError={() => setError("")}
              onSubmitCredentials={handleSubmitCredentials}
              onGoogleUnavailableNotice={() =>
                setError(
                  "Google Sign-In is not configured in this deployment. Please sign in with your email and password.",
                )
              }
            />
          </div>

          {/* Preserved Development Role Matrix (hidden in production) */}
          {devAllowed && DEV_DEMO_ROLES.length > 0 && (
            <details className="mt-2.5 text-center">
              <summary
                className={`cursor-pointer list-none text-[10.5px] font-medium transition ${
                  isDark
                    ? "text-purple-300/75 hover:text-purple-200"
                    : "text-slate-500 hover:text-purple-700"
                }`}
              >
                • Development Demo Roles
              </summary>
              <div
                className={`mt-1.5 grid grid-cols-4 gap-1 rounded-xl border p-2 ${
                  isDark
                    ? "border-purple-400/30 bg-[#0d0524]/95"
                    : "border-purple-200 bg-purple-50/75"
                }`}
              >
                {DEV_DEMO_ROLES.map(({ label, role }) => (
                  <button
                    key={role}
                    type="button"
                    onClick={() => void handleDevDemoAccess(role)}
                    className={`truncate rounded border px-1.5 py-1 text-[9px] transition ${
                      isDark
                        ? "border-purple-500/30 bg-[#17093b] text-purple-200 hover:bg-purple-800 hover:text-white"
                        : "border-purple-200 bg-white text-slate-700 hover:bg-purple-100 hover:text-purple-800"
                    }`}
                  >
                    {label}
                  </button>
                ))}
              </div>
            </details>
          )}
        </div>
      </motion.div>
    </HospitalLoginScene>
  );
}

export default function LoginPage() {
  return (
    <Suspense fallback={<div className="min-h-screen w-full bg-[#ede5fb]" aria-busy="true" />}>
      <LoginContent />
    </Suspense>
  );
}
