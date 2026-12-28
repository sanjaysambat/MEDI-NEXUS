"use client";

import React from "react";
import { motion } from "framer-motion";

export interface MediNexusLogoRevealProps {
  /** Progress percentage from 0 to 100 matching actual 19s launch cycle */
  progress: number;
  /** True during Stage 05 (16s – 19s) matching Frame 05 */
  showFinalBranding: boolean;
}

/**
 * Custom sculpted MediNexus AI medical-technology monolith mark (`M` fused with an orbiting
 * lavender-white cosmic ring swoosh and luminous `+` crown accent) matching Frame 05.
 */
export function MediNexusCosmicEmblem({ className = "h-20 w-24 sm:h-24 sm:w-28" }: { className?: string }) {
  return (
    <svg viewBox="0 0 120 96" fill="none" className={className} aria-hidden="true">
      <defs>
        <linearGradient id="mnxCosmicMGrad" x1="15%" y1="100%" x2="85%" y2="0%">
          <stop offset="0%" stopColor="#9B35FF" />
          <stop offset="50%" stopColor="#F5EFFF" />
          <stop offset="100%" stopColor="#E500FF" />
        </linearGradient>
        <linearGradient id="mnxPlusGrad" x1="0%" y1="0%" x2="100%" y2="100%">
          <stop offset="0%" stopColor="#FFFFFF" />
          <stop offset="100%" stopColor="#FF35DC" />
        </linearGradient>
      </defs>

      <path
        d="M20 78V26L49 55C51.5 57.5 55.5 57.5 58 55L87 26V78"
        stroke="#FFFFFF"
        strokeWidth="14"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
      <path
        d="M20 78V26L49 55C51.5 57.5 55.5 57.5 58 55L87 26V78"
        stroke="url(#mnxCosmicMGrad)"
        strokeWidth="10"
        strokeLinecap="round"
        strokeLinejoin="round"
      />

      <path
        d="M6 62C30 80 80 58 110 22"
        stroke="#F5EFFF"
        strokeOpacity="0.96"
        strokeWidth="5.4"
        strokeLinecap="round"
      />

      <path
        d="M89 7V23M81 15H97"
        stroke="#FFFFFF"
        strokeWidth="6.4"
        strokeLinecap="round"
      />
      <path
        d="M89 7V23M81 15H97"
        stroke="url(#mnxPlusGrad)"
        strokeWidth="4.2"
        strokeLinecap="round"
      />
    </svg>
  );
}

/**
 * Concluding MediNexus AI Stage 05 reveal & glowing progress bar (16s – 19s) strictly graded to reference palette.
 */
export function MediNexusLogoReveal({
  progress,
  showFinalBranding,
}: MediNexusLogoRevealProps) {
  const pct = Math.min(100, Math.max(0, Math.round(progress)));

  return (
    <div
      className={`pointer-events-none fixed inset-0 z-30 flex flex-col items-center px-4 transition-all duration-700 ${
        showFinalBranding ? "justify-center" : "justify-end pb-5 sm:pb-7"
      }`}
    >
      {showFinalBranding && (
        <motion.div
          initial={{ opacity: 0, scale: 0.92, y: 18 }}
          animate={{ opacity: 1, scale: 1, y: 0 }}
          transition={{ duration: 0.7, ease: [0.22, 1, 0.36, 1] }}
          className="mb-8 flex flex-col items-center text-center"
        >
          <div className="flex flex-col sm:flex-row items-center gap-3.5 sm:gap-5">
            <MediNexusCosmicEmblem className="h-20 w-24 sm:h-24 sm:w-28 drop-shadow-[0_0_32px_rgba(229,0,255,0.78)]" />

            <div className="text-center sm:text-left">
              <h1 className="text-4xl sm:text-5xl md:text-[58px] font-black tracking-tight leading-none drop-shadow-[0_4px_24px_rgba(7,0,15,0.95)]">
                <span className="text-[#FFFFFF]">MediNexus </span>
                <span className="bg-gradient-to-r from-[#9B35FF] via-[#E500FF] to-[#FF35DC] bg-clip-text text-transparent">
                  AI
                </span>
              </h1>
            </div>
          </div>

          <div className="mt-4 flex max-w-[92vw] items-center justify-center gap-2.5 sm:gap-4">
            <span className="h-[1px] w-6 sm:w-16 shrink-0 bg-gradient-to-r from-transparent to-[#F5EFFF]/85" />
            <p className="text-[11px] sm:text-sm md:text-base font-semibold tracking-wide text-[#FFFFFF] drop-shadow-[0_2px_12px_rgba(7,0,15,0.95)]">
              Integrated Hospital Management Platform
            </p>
            <span className="h-[1px] w-6 sm:w-16 shrink-0 bg-gradient-to-l from-transparent to-[#F5EFFF]/85" />
          </div>
        </motion.div>
      )}

      {/* Bright Glowing Purple-Magenta Progress Track matching Frame 05 */}
      <div
        className={`w-full text-center transition-all duration-500 ${
          showFinalBranding
            ? "max-w-[90vw] sm:max-w-[540px]"
            : "max-w-[260px] sm:max-w-[360px] opacity-85"
        }`}
      >
        <div
          role="progressbar"
          aria-label="Platform initialization progress"
          aria-valuemin={0}
          aria-valuemax={100}
          aria-valuenow={pct}
          className={`relative w-full overflow-hidden rounded-full border border-[#E500FF]/80 bg-[#16002E]/92 p-0.5 shadow-[0_0_34px_rgba(229,0,255,0.58)] ${
            showFinalBranding ? "h-4" : "h-2"
          }`}
        >
          <div
            className="h-full rounded-full bg-gradient-to-r from-[#7000FF] via-[#9B35FF] via-[#E500FF] to-[#F5EFFF] shadow-[0_0_22px_rgba(255,53,220,0.95)] transition-all duration-100"
            style={{ width: `${pct}%` }}
          />
        </div>

        <p
          className={`mt-2.5 font-semibold tracking-wider text-[#F5EFFF] drop-shadow-[0_2px_10px_rgba(7,0,15,0.95)] ${
            showFinalBranding ? "text-xs sm:text-sm" : "text-[10.5px]"
          }`}
        >
          Loading Platform ... <span className="font-bold text-[#FFFFFF]">{pct}%</span>
        </p>
      </div>
    </div>
  );
}
