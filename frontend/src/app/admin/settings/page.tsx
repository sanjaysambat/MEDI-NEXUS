"use client";

import { useState } from "react";
import {
  Settings,
  ShieldCheck,
  Lock,
  Clock,
  Key,
  Globe,
  Database,
  CheckCircle2,
  AlertCircle,
  Save,
} from "lucide-react";

export default function AdminSettingsPage() {
  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <div className="inline-flex items-center gap-1.5 rounded-full bg-slate-100 px-3 py-1 text-xs font-semibold text-slate-800 border border-slate-300">
            <Settings className="h-3.5 w-3.5 text-slate-600" />
            Platform Constants &amp; Security Policy Reference
          </div>
          <h1 className="mt-2 text-2xl font-bold tracking-tight text-slate-900">
            Platform Settings & Governance Policies
          </h1>
          <p className="mt-1 text-sm text-slate-500">
            Read-only reference of backend security credential policies, token lifetimes, and deployment boundaries. Runtime configuration changes require server-side environment updates.
          </p>
        </div>
      </div>

      {/* Security Policies Matrix */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        {/* Token Lifetimes & Session Policy */}
        <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-xs space-y-4">
          <div className="flex items-center gap-2">
            <Key className="h-5 w-5 text-indigo-600" />
            <h2 className="text-base font-bold text-slate-900">Token & Session Policies</h2>
          </div>

          <div className="space-y-3 text-xs">
            <div className="flex items-center justify-between border-b border-slate-100 pb-2">
              <span className="text-slate-600">Access Token Lifetime (JWT)</span>
              <span className="font-mono font-semibold text-slate-900">15 minutes</span>
            </div>
            <div className="flex items-center justify-between border-b border-slate-100 pb-2">
              <span className="text-slate-600">Refresh Token Lifetime</span>
              <span className="font-mono font-semibold text-slate-900">7 days (10080 mins)</span>
            </div>
            <div className="flex items-center justify-between border-b border-slate-100 pb-2">
              <span className="text-slate-600">Refresh Token Rotation</span>
              <span className="inline-flex items-center gap-1 font-semibold text-emerald-700">
                <CheckCircle2 className="h-3.5 w-3.5 text-emerald-600" />
                Single-Use Revocation Active
              </span>
            </div>
            <div className="flex items-center justify-between">
              <span className="text-slate-600">JWT Signing Algorithm</span>
              <span className="font-mono font-semibold text-slate-900">HS256 (HMAC-SHA256)</span>
            </div>
          </div>
        </div>

        {/* Account Lockout & Brute-Force Safeguards */}
        <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-xs space-y-4">
          <div className="flex items-center gap-2">
            <Lock className="h-5 w-5 text-rose-600" />
            <h2 className="text-base font-bold text-slate-900">Account Lockout & Protection</h2>
          </div>

          <div className="space-y-3 text-xs">
            <div className="flex items-center justify-between border-b border-slate-100 pb-2">
              <span className="text-slate-600">Max Consecutive Failed Logins</span>
              <span className="font-mono font-semibold text-slate-900">5 attempts</span>
            </div>
            <div className="flex items-center justify-between border-b border-slate-100 pb-2">
              <span className="text-slate-600">Account Lockout Duration</span>
              <span className="font-mono font-semibold text-slate-900">15 minutes</span>
            </div>
            <div className="flex items-center justify-between border-b border-slate-100 pb-2">
              <span className="text-slate-600">Password Hashing Algorithm</span>
              <span className="font-mono font-semibold text-slate-900">Argon2id (argon2-cffi)</span>
            </div>
            <div className="flex items-center justify-between">
              <span className="text-slate-600">Credential Leak Prevention</span>
              <span className="inline-flex items-center gap-1 font-semibold text-emerald-700">
                <CheckCircle2 className="h-3.5 w-3.5 text-emerald-600" />
                Zero Secret Logging
              </span>
            </div>
          </div>
        </div>

        {/* Network & CORS Policies */}
        <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-xs space-y-4">
          <div className="flex items-center gap-2">
            <Globe className="h-5 w-5 text-sky-600" />
            <h2 className="text-base font-bold text-slate-900">Network & CORS Boundaries</h2>
          </div>

          <div className="space-y-3 text-xs">
            <div className="flex items-center justify-between border-b border-slate-100 pb-2">
              <span className="text-slate-600">Allowed CORS Origins</span>
              <span className="font-mono text-[11px] text-slate-700">localhost:3000, 127.0.0.1:3000</span>
            </div>
            <div className="flex items-center justify-between border-b border-slate-100 pb-2">
              <span className="text-slate-600">Allowed HTTP Methods</span>
              <span className="font-mono text-[11px] text-slate-700">GET, POST, PATCH, PUT, DELETE, OPTIONS</span>
            </div>
            <div className="flex items-center justify-between">
              <span className="text-slate-600">CORS Credentials Permitted</span>
              <span className="font-mono font-semibold text-emerald-700">true</span>
            </div>
          </div>
        </div>

        {/* Operational Maintenance Mode */}
        <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-xs space-y-4">
          <div className="flex items-center gap-2">
            <Clock className="h-5 w-5 text-amber-600" />
            <h2 className="text-base font-bold text-slate-900">Platform Operational Mode</h2>
          </div>

          <div className="space-y-3 text-xs">
            <div className="flex items-center justify-between border-b border-slate-100 pb-2">
              <span className="text-slate-600">Platform State</span>
              <span className="inline-flex items-center gap-1 font-semibold text-emerald-700">
                <CheckCircle2 className="h-3.5 w-3.5 text-emerald-600" />
                NORMAL OPERATION (Live)
              </span>
            </div>
            <div className="flex items-center justify-between border-b border-slate-100 pb-2">
              <span className="text-slate-600">Maintenance Window Control</span>
              <span className="rounded-full bg-slate-100 px-3 py-1 text-[11px] font-semibold text-slate-700">
                Managed Server-Side (Read-Only UI)
              </span>
            </div>
            <div className="flex items-center justify-between">
              <span className="text-slate-600">Active API Version</span>
              <span className="font-mono font-semibold text-slate-900">API v2 (/api/v1/)</span>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
