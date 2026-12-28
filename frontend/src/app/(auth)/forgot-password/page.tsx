"use client";

import Link from "next/link";
import { motion } from "framer-motion";
import { ArrowLeft, ShieldAlert, Mail, Headphones, Lock } from "lucide-react";
import { TranslucentMedicalBackground } from "@/components/auth/TranslucentMedicalBackground";

export default function ForgotPasswordPage() {
  return (
    <TranslucentMedicalBackground>
      <motion.div
        initial={{ opacity: 0, y: 20, scale: 0.98 }}
        animate={{ opacity: 1, y: 0, scale: 1 }}
        transition={{ duration: 0.48, ease: [0.22, 1, 0.36, 1] }}
        className="relative rounded-[28px] border border-cyan-500/35 bg-[#081126]/85 p-7 sm:p-9 shadow-[0_0_50px_-10px_rgba(6,182,212,0.28)] backdrop-blur-2xl ring-1 ring-white/10"
      >
        <Link
          href="/login"
          className="inline-flex items-center gap-2 text-xs font-semibold text-cyan-400 hover:text-cyan-300 transition-colors"
        >
          <ArrowLeft className="h-4 w-4" />
          Back to sign in
        </Link>

        <div className="mt-5">
          <div className="inline-flex items-center gap-2 rounded-full border border-cyan-500/35 bg-cyan-950/60 px-3 py-1 text-[11px] font-bold tracking-wider uppercase text-cyan-300 shadow-[0_0_12px_rgba(6,182,212,0.2)]">
            <span className="h-1.5 w-1.5 rounded-full bg-cyan-400 animate-pulse shadow-[0_0_6px_#22D3EE]" />
            ACCOUNT RECOVERY
          </div>
          <h1 className="mt-2.5 text-2xl font-black tracking-tight text-white sm:text-[28px]">
            Password assistance
          </h1>
          <p className="mt-1 text-xs text-slate-300 sm:text-sm">
            Secure account recovery and credential management.
          </p>
        </div>

        {/* Honest Security & Status Banner */}
        <div className="mt-5 rounded-2xl border border-amber-500/40 bg-amber-950/30 p-4 text-xs text-amber-200">
          <div className="flex items-start gap-3">
            <div className="rounded-lg bg-amber-900/60 p-2 text-amber-300 border border-amber-500/30">
              <ShieldAlert className="h-5 w-5 shrink-0" />
            </div>
            <div className="space-y-1">
              <h2 className="font-bold text-amber-100">
                Self-Service Reset Unavailable
              </h2>
              <p className="text-amber-200/90 leading-relaxed">
                Automated email password reset is not enabled in this deployment.
                To protect confidential healthcare records and safeguard patient privacy,
                password resets require verification by an authorized system administrator.
              </p>
            </div>
          </div>
        </div>

        {/* Administrative Support Information */}
        <div className="mt-5 space-y-3 rounded-2xl border border-cyan-500/25 bg-[#050c1e]/90 p-5 shadow-[inset_0_0_15px_rgba(6,182,212,0.06)]">
          <h2 className="text-xs font-bold uppercase tracking-wider text-cyan-300 flex items-center gap-2">
            <Headphones className="h-4 w-4 text-cyan-400" />
            How to Reset Your Credentials
          </h2>
          <p className="text-xs text-slate-300 leading-relaxed">
            Please contact your clinical coordinator or system administrator with your
            account details:
          </p>
          <ul className="text-xs text-slate-300 space-y-1.5 list-disc pl-5">
            <li>Registered email address</li>
            <li>Full legal name and account role (Patient, Doctor, Staff)</li>
            <li>Associated hospital, clinic, or practice facility</li>
          </ul>

          <div className="pt-2 border-t border-cyan-500/20 flex items-center justify-between text-xs">
            <span className="font-medium text-slate-400">Administrator Support:</span>
            <a
              href="mailto:support@medinexus.health?subject=Password%20Reset%20Request"
              className="font-bold text-cyan-400 hover:text-cyan-300 flex items-center gap-1.5 transition"
            >
              <Mail className="h-3.5 w-3.5" />
              support@medinexus.health
            </a>
          </div>
        </div>

        {/* Action Buttons */}
        <div className="mt-6 space-y-3">
          <Link
            href="/login"
            className="flex w-full items-center justify-center gap-2 rounded-xl bg-gradient-to-r from-blue-600 via-cyan-600 to-cyan-500 py-3.5 text-center text-sm font-bold text-white shadow-[0_0_24px_rgba(6,182,212,0.4)] transition-all hover:from-blue-500 hover:via-cyan-500 hover:to-cyan-400 hover:shadow-[0_0_35px_rgba(6,182,212,0.65)] active:scale-[0.99]"
          >
            <Lock className="h-4 w-4" />
            Return to Sign In
          </Link>

          <p className="text-center text-[11px] text-slate-400">
            MediNexus Healthcare AI • Zero-Trust Clinical Access Control
          </p>
        </div>
      </motion.div>
    </TranslucentMedicalBackground>
  );
}
