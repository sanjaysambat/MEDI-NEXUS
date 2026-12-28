"use client";

import React, { useEffect, useId, useState } from "react";
import Link from "next/link";
import { motion, AnimatePresence } from "framer-motion";
import {
  AlertCircle,
  CheckCircle2,
  Eye,
  EyeOff,
  Lock,
  LogIn,
  Mail,
} from "lucide-react";
import type { LoginTheme } from "./HospitalLoginScene";

const REMEMBER_EMAIL_STORAGE_KEY = "medinexus-remember-email";

export interface LoginFormProps {
  theme: LoginTheme;
  workspaceName: string;
  isSubmitting: boolean;
  error: string;
  registeredSuccess?: boolean;
  loginSuccess?: boolean;
  forgotPasswordHref?: string;
  signupHref?: string;
  onClearError: () => void;
  onSubmitCredentials: (credentials: { email: string; password: string; rememberMe: boolean }) => Promise<void>;
  onGoogleUnavailableNotice: () => void;
}

/**
 * Functional, accessible Sign In form matching the exact Light Lavender/Purple
 * MediNexus Hospital reference layout and its Dark Cosmic companion theme.
 */
export function LoginForm({
  theme,
  workspaceName,
  isSubmitting,
  error,
  registeredSuccess = false,
  loginSuccess = false,
  forgotPasswordHref = "/forgot-password",
  signupHref = "/signup",
  onClearError,
  onSubmitCredentials,
  onGoogleUnavailableNotice,
}: LoginFormProps) {
  const isDark = theme === "dark";
  const uid = useId();

  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [rememberMe, setRememberMe] = useState(true);
  const [showPassword, setShowPassword] = useState(false);

  useEffect(() => {
    try {
      const remembered = window.localStorage.getItem(REMEMBER_EMAIL_STORAGE_KEY);
      if (remembered) {
        setEmail(remembered);
        setRememberMe(true);
      }
    } catch {
      // Ignore storage access errors
    }
  }, []);

  async function handleFormSubmit(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (isSubmitting) {
      return;
    }
    onClearError();

    try {
      if (rememberMe && email.trim()) {
        window.localStorage.setItem(REMEMBER_EMAIL_STORAGE_KEY, email.trim());
      } else {
        window.localStorage.removeItem(REMEMBER_EMAIL_STORAGE_KEY);
      }
    } catch {
      // Ignore storage errors
    }

    await onSubmitCredentials({ email, password, rememberMe });
  }

  return (
    <div className="space-y-2.5">
      <AnimatePresence>
        {registeredSuccess && (
          <motion.div
            initial={{ opacity: 0, height: 0 }}
            animate={{ opacity: 1, height: "auto" }}
            exit={{ opacity: 0, height: 0 }}
            role="status"
            className={`flex items-center gap-2 rounded-xl border px-3 py-2 text-xs ${
              isDark
                ? "border-emerald-400/40 bg-emerald-950/60 text-emerald-200"
                : "border-emerald-300 bg-emerald-50 text-emerald-800"
            }`}
          >
            <CheckCircle2 className="h-4 w-4 shrink-0" aria-hidden="true" />
            <span>Account created successfully. Please sign in to continue.</span>
          </motion.div>
        )}

        {error && (
          <motion.div
            initial={{ opacity: 0, height: 0 }}
            animate={{ opacity: 1, height: "auto" }}
            exit={{ opacity: 0, height: 0 }}
            role="alert"
            className={`flex items-start gap-2 rounded-xl border px-3 py-2 text-xs ${
              isDark
                ? "border-rose-400/50 bg-rose-950/70 text-rose-200"
                : "border-rose-300 bg-rose-50 text-rose-800"
            }`}
          >
            <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
            <span>{error}</span>
          </motion.div>
        )}

        {loginSuccess && !error && (
          <motion.div
            initial={{ opacity: 0, height: 0 }}
            animate={{ opacity: 1, height: "auto" }}
            role="status"
            className={`flex items-center gap-2 rounded-xl border px-3 py-2 text-xs ${
              isDark
                ? "border-purple-400/40 bg-purple-950/70 text-purple-200"
                : "border-purple-300 bg-purple-50 text-purple-900"
            }`}
          >
            <CheckCircle2 className="h-4 w-4 shrink-0" aria-hidden="true" />
            <span>Authenticated. Opening {workspaceName}...</span>
          </motion.div>
        )}
      </AnimatePresence>

      <form
        onSubmit={handleFormSubmit}
        noValidate
        aria-label="Sign in form"
        className="space-y-2.5"
      >
        {/* Email Field (Persistent Accessible Label + Pill Input) */}
        <div>
          <label
            htmlFor={`${uid}-email`}
            className={`mb-1 block px-3 text-[11px] font-semibold tracking-tight ${
              isDark ? "text-purple-100/90" : "text-slate-700"
            }`}
          >
            Email address
          </label>
          <div className="relative">
            <Mail
              className={`pointer-events-none absolute left-4 top-1/2 h-4 w-4 -translate-y-1/2 ${
                isDark ? "text-purple-200/80" : "text-slate-500"
              }`}
              aria-hidden="true"
            />
            <input
              id={`${uid}-email`}
              aria-label="Email address"
              type="email"
              autoComplete="email"
              value={email}
              onChange={(e) => {
                if (error) onClearError();
                setEmail(e.target.value);
              }}
              placeholder="Enter your email address"
              className={`w-full rounded-full border pl-10 pr-4 py-2.5 text-[13px] transition focus:outline-none focus-visible:ring-2 ${
                isDark
                  ? "border-purple-400/35 bg-[#12062d]/80 text-white placeholder:text-purple-200/60 hover:border-purple-300/70 focus:border-purple-300 focus-visible:ring-purple-400/40"
                  : "border-purple-200/95 bg-white/95 text-slate-900 placeholder:text-slate-500 hover:border-purple-400 focus:border-purple-600 focus-visible:ring-purple-500/30"
              }`}
              required
            />
          </div>
        </div>

        {/* Password Field + Persistent Label + Visibility Toggle */}
        <div>
          <label
            htmlFor={`${uid}-password`}
            className={`mb-1 block px-3 text-[11px] font-semibold tracking-tight ${
              isDark ? "text-purple-100/90" : "text-slate-700"
            }`}
          >
            Password
          </label>
          <div className="relative">
            <Lock
              className={`pointer-events-none absolute left-4 top-1/2 h-4 w-4 -translate-y-1/2 ${
                isDark ? "text-purple-200/80" : "text-slate-500"
              }`}
              aria-hidden="true"
            />
            <input
              id={`${uid}-password`}
              aria-label="Password"
              type={showPassword ? "text" : "password"}
              autoComplete="current-password"
              value={password}
              onChange={(e) => {
                if (error) onClearError();
                setPassword(e.target.value);
              }}
              placeholder="Enter your password"
              className={`w-full rounded-full border pl-10 pr-10 py-2.5 text-[13px] transition focus:outline-none focus-visible:ring-2 ${
                isDark
                  ? "border-purple-400/35 bg-[#12062d]/80 text-white placeholder:text-purple-200/60 hover:border-purple-300/70 focus:border-purple-300 focus-visible:ring-purple-400/40"
                  : "border-purple-200/95 bg-white/95 text-slate-900 placeholder:text-slate-500 hover:border-purple-400 focus:border-purple-600 focus-visible:ring-purple-500/30"
              }`}
              required
            />
            <button
              type="button"
              onClick={() => setShowPassword((v) => !v)}
              aria-label={showPassword ? "Hide password" : "Show password"}
              aria-pressed={showPassword}
              className={`absolute right-3.5 top-1/2 -translate-y-1/2 rounded-full p-1 transition focus-visible:outline-2 focus-visible:outline-offset-1 focus-visible:outline-purple-500 ${
                isDark
                  ? "text-purple-200/80 hover:text-white"
                  : "text-slate-500 hover:text-purple-700"
              }`}
            >
              {showPassword ? (
                <EyeOff className="h-4 w-4" aria-hidden="true" />
              ) : (
                <Eye className="h-4 w-4" aria-hidden="true" />
              )}
            </button>
          </div>
        </div>

        {/* Remember Me & Forgot Password */}
        <div
          className={`flex items-center justify-between px-1 text-[11.5px] ${
            isDark ? "text-purple-100" : "text-slate-800"
          }`}
        >
          <label className="flex cursor-pointer select-none items-center gap-2 font-medium">
            <input
              type="checkbox"
              checked={rememberMe}
              onChange={(e) => setRememberMe(e.target.checked)}
              className="h-3.5 w-3.5 rounded accent-[#7c3aed] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-purple-500"
            />
            <span>Remember me</span>
          </label>

          <Link
            href={forgotPasswordHref}
            className={`inline-flex min-h-[24px] items-center rounded font-semibold transition hover:underline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-purple-500 ${
              isDark ? "text-purple-300 hover:text-purple-200" : "text-[#6d28d9] hover:text-purple-900"
            }`}
          >
            Forgot password?
          </Link>
        </div>

        {/* Purple Gradient Sign In Pill CTA matching reference screenshot */}
        <motion.button
          type="submit"
          disabled={isSubmitting}
          whileHover={isSubmitting ? undefined : { y: -1 }}
          whileTap={isSubmitting ? undefined : { scale: 0.99 }}
          className="mt-1 flex w-full items-center justify-center gap-2 rounded-full bg-gradient-to-r from-[#7c3aed] via-[#9333ea] to-[#c026d3] py-2.5 px-6 text-[13.5px] font-bold text-white shadow-[0_8px_22px_rgba(147,51,234,0.38)] transition-all duration-300 hover:shadow-[0_12px_28px_rgba(168,85,247,0.52)] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-purple-500 disabled:cursor-not-allowed disabled:opacity-60"
        >
          <LogIn className="h-4 w-4 stroke-[2.2]" aria-hidden="true" />
          <span>{isSubmitting ? "Signing in..." : "Sign In"}</span>
        </motion.button>

        {/* "or" Divider */}
        <div className="relative flex items-center justify-center py-0.5">
          <div
            className={`w-full border-t ${
              isDark ? "border-purple-400/20" : "border-purple-200/80"
            }`}
          />
          <span
            className={`px-3 text-[11px] font-medium ${
              isDark ? "text-purple-200/80" : "text-slate-600"
            }`}
          >
            or
          </span>
          <div
            className={`w-full border-t ${
              isDark ? "border-purple-400/20" : "border-purple-200/80"
            }`}
          />
        </div>

        {/* Continue with Google */}
        <button
          type="button"
          aria-disabled="true"
          title="Google OAuth is not configured on this backend deployment"
          onClick={onGoogleUnavailableNotice}
          className={`flex w-full items-center justify-center gap-2.5 rounded-full border py-2.5 px-5 text-[12.5px] font-semibold transition ${
            isDark
              ? "border-purple-400/35 bg-[#12062d]/80 text-white hover:border-purple-300/65 hover:bg-[#1b0b42]"
              : "border-purple-200/95 bg-white/95 text-slate-900 hover:bg-purple-50/70 shadow-2xs"
          }`}
        >
          <svg className="h-4 w-4 shrink-0" viewBox="0 0 24 24" aria-hidden="true">
            <path
              fill="#4285F4"
              d="M23.745 12.27c0-.7-.06-1.4-.19-2.07H12v4.51h6.6c-.29 1.52-1.14 2.82-2.4 3.68v3.05h3.88c2.27-2.09 3.665-5.17 3.665-9.17z"
            />
            <path
              fill="#34A853"
              d="M12 24c3.3 0 6.08-1.09 8.1-2.96l-3.88-3.05c-1.1.74-2.51 1.18-4.22 1.18-3.25 0-6-2.19-6.98-5.14H1.01v3.14C3.02 21.18 7.21 24 12 24z"
            />
            <path
              fill="#FBBC05"
              d="M5.02 14.03c-.25-.74-.39-1.54-.39-2.36 0-.82.14-1.62.39-2.36V6.17H1.01C.37 7.45 0 8.89 0 10.67c0 1.78.37 3.22 1.01 4.5l4.01-3.14z"
            />
            <path
              fill="#EA4335"
              d="M12 4.75c1.8 0 3.41.62 4.68 1.84l3.51-3.51C18.07 1.19 15.3 0 12 0 7.21 0 3.02 2.82 1.01 6.83l4.01 3.14C6 6.94 8.75 4.75 12 4.75z"
            />
          </svg>
          <span>Continue with Google</span>
        </button>

        {/* Create Account Navigation */}
        <p
          className={`pt-0.5 text-center text-[11.5px] ${
            isDark ? "text-purple-100/90" : "text-slate-700"
          }`}
        >
          Don&apos;t have an account?{" "}
          <Link
            href={signupHref}
            className={`font-bold underline-offset-2 transition hover:underline ${
              isDark ? "text-purple-300 hover:text-purple-200" : "text-[#6d28d9] hover:text-purple-900"
            }`}
          >
            Create account
          </Link>
        </p>
      </form>
    </div>
  );
}
