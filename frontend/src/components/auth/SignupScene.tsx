"use client";

import Image from "next/image";
import React from "react";
import { motion, useReducedMotion } from "framer-motion";
import { Moon, Sun } from "lucide-react";

export type SignupTheme = "light" | "dark";

/**
 * 3D folded ribbon "M" logo matching the Sign-Up reference specification
 * in the exact purple/violet palette (#4B0082, #7000D8, #9400FF, #C8A2FF).
 */
export function MediNexusRibbonLogo({ className = "h-10 w-14" }: { className?: string }) {
  const uid = React.useId().replace(/:/g, "");
  return (
    <svg viewBox="0 0 88 64" fill="none" className={className} aria-hidden="true">
      <defs>
        <linearGradient id={`${uid}-left`} x1="0%" y1="100%" x2="80%" y2="0%">
          <stop offset="0%" stopColor="#4B0082" />
          <stop offset="55%" stopColor="#7000D8" />
          <stop offset="100%" stopColor="#9400FF" />
        </linearGradient>
        <linearGradient id={`${uid}-mid`} x1="0%" y1="0%" x2="100%" y2="100%">
          <stop offset="0%" stopColor="#C8A2FF" />
          <stop offset="50%" stopColor="#9400FF" />
          <stop offset="100%" stopColor="#7000D8" />
        </linearGradient>
        <linearGradient id={`${uid}-right`} x1="15%" y1="100%" x2="100%" y2="0%">
          <stop offset="0%" stopColor="#7000D8" />
          <stop offset="60%" stopColor="#9400FF" />
          <stop offset="100%" stopColor="#C8A2FF" />
        </linearGradient>
      </defs>
      {/* Left Ribbon Pillar */}
      <path
        d="M12 52C12 54.2 13.8 56 16 56H24C26.2 56 28 54.2 28 52V24L44 43L37 21C35.2 15.2 30.2 10 23.5 10C17.2 10 12 15.2 12 21.5V52Z"
        fill={`url(#${uid}-left)`}
      />
      {/* Center Ribbon Fold Highlight */}
      <path
        d="M27 16L44 37L61 16C58.8 11.8 54.2 10 49.8 12.2L44 19.5L38.2 12.2C33.8 10 29.2 11.8 27 16Z"
        fill={`url(#${uid}-mid)`}
      />
      {/* Right Ribbon Pillar */}
      <path
        d="M76 52C76 54.2 74.2 56 72 56H64C61.8 56 60 54.2 60 52V24L44 43L51 21C52.8 15.2 57.8 10 64.5 10C70.8 10 76 15.2 76 21.5V52Z"
        fill={`url(#${uid}-right)`}
      />
    </svg>
  );
}

/**
 * Animated Left-Side Medical Hologram Overlays:
 * - Subtle anatomical hologram aura drift
 * - Gentle pulsing chest heart
 * - Slow continuous rotation on orbital rings
 * - Four subtle floating medical panels (Heart+ECG, Lungs, DNA, Brain)
 * - Slow flowing background light waves
 * Hospital building and sakura branches remain visually stable.
 */
function HologramInteractiveLayers({ isDark }: { isDark: boolean }) {
  const prefersReduced = useReducedMotion();

  const panelClass = isDark
    ? "border-[#C8A2FF]/45 bg-[#17132B]/70 shadow-[0_8px_30px_rgba(148,0,255,0.35),inset_0_0_16px_rgba(200,162,255,0.22)]"
    : "border-[#FFFFFF]/80 bg-[#EDE2FF]/45 shadow-[0_8px_28px_rgba(112,0,216,0.22),inset_0_0_16px_rgba(255,255,255,0.65)]";

  return (
    <div className="pointer-events-none absolute inset-0 overflow-hidden" aria-hidden="true">
      {/* 1. Slow Flowing Background Light Waves */}
      <motion.svg
        viewBox="0 0 1440 756"
        preserveAspectRatio="none"
        className="absolute inset-0 h-full w-full opacity-55"
        animate={prefersReduced ? undefined : { x: [0, -18, 0], y: [0, 4, 0] }}
        transition={{ duration: 11, repeat: Infinity, ease: "easeInOut" }}
      >
        <defs>
          <linearGradient id="signupWaveGrad1" x1="0%" y1="0%" x2="100%" y2="0%">
            <stop offset="0%" stopColor="#C8A2FF" stopOpacity="0" />
            <stop offset="45%" stopColor="#FFFFFF" stopOpacity="0.65" />
            <stop offset="80%" stopColor="#9400FF" stopOpacity="0.45" />
            <stop offset="100%" stopColor="#EDE2FF" stopOpacity="0" />
          </linearGradient>
        </defs>
        <path
          d="M-60 95 C 240 20, 460 175, 760 110 C 1030 50, 1240 160, 1500 95"
          fill="none"
          stroke="url(#signupWaveGrad1)"
          strokeWidth="2.2"
        />
        <path
          d="M-60 440 C 220 380, 480 490, 790 420 C 1070 360, 1280 470, 1500 410"
          fill="none"
          stroke="url(#signupWaveGrad1)"
          strokeWidth="1.6"
          opacity="0.7"
        />
      </motion.svg>

      {/* 2. Subtle Floating Holographic Aura Around Anatomical Figure */}
      <motion.div
        className="absolute -translate-x-1/2 -translate-y-1/2 rounded-full"
        style={{
          left: "31.5%",
          top: "46%",
          width: "22%",
          height: "42%",
          background:
            "radial-gradient(ellipse at center, rgba(148,0,255,0.22) 0%, rgba(200,162,255,0.12) 48%, transparent 74%)",
        }}
        animate={prefersReduced ? undefined : { y: [-4, 4, -4], opacity: [0.65, 0.95, 0.65] }}
        transition={{ duration: 5.4, repeat: Infinity, ease: "easeInOut" }}
      />

      {/* 3. Gentle Heartbeat Pulse Over Chest Heart */}
      <motion.div
        className="absolute -translate-x-1/2 -translate-y-1/2 rounded-full"
        style={{
          left: "33.5%",
          top: "44.5%",
          width: "6.5%",
          height: "11%",
          background:
            "radial-gradient(circle, rgba(255,255,255,0.75) 0%, rgba(148,0,255,0.68) 42%, rgba(112,0,216,0) 75%)",
        }}
        animate={
          prefersReduced
            ? undefined
            : {
                scale: [0.92, 1.18, 0.98, 1.24, 0.92],
                opacity: [0.45, 0.95, 0.55, 1, 0.45],
              }
        }
        transition={{ duration: 2.8, repeat: Infinity, ease: "easeInOut" }}
      />

      {/* 4. Slow Continuously Rotating Luminous Orbital Rings */}
      <div
        className="absolute -translate-x-1/2 -translate-y-1/2"
        style={{ left: "31.5%", top: "55.5%", width: "26%", height: "15%" }}
      >
        <svg viewBox="0 0 360 120" className="h-full w-full overflow-visible">
          <defs>
            <linearGradient id="orbitRingGrad" x1="0%" y1="0%" x2="100%" y2="0%">
              <stop offset="0%" stopColor="#EDE2FF" stopOpacity="0.2" />
              <stop offset="35%" stopColor="#FFFFFF" stopOpacity="0.95" />
              <stop offset="70%" stopColor="#9400FF" stopOpacity="0.9" />
              <stop offset="100%" stopColor="#C8A2FF" stopOpacity="0.25" />
            </linearGradient>
          </defs>
          <motion.ellipse
            cx="180"
            cy="60"
            rx="145"
            ry="34"
            fill="none"
            stroke="url(#orbitRingGrad)"
            strokeWidth="2.2"
            strokeDasharray="24 10 140 12"
            animate={prefersReduced ? undefined : { strokeDashoffset: [0, -372] }}
            transition={{ duration: 14, repeat: Infinity, ease: "linear" }}
          />
          <motion.ellipse
            cx="180"
            cy="62"
            rx="168"
            ry="44"
            fill="none"
            stroke="url(#orbitRingGrad)"
            strokeWidth="1.5"
            strokeDasharray="90 18 45 14"
            opacity="0.82"
            animate={prefersReduced ? undefined : { strokeDashoffset: [0, 334] }}
            transition={{ duration: 19, repeat: Infinity, ease: "linear" }}
          />
          <motion.ellipse
            cx="180"
            cy="56"
            rx="118"
            ry="24"
            fill="none"
            stroke="#FFFFFF"
            strokeWidth="1.3"
            strokeDasharray="60 16"
            opacity="0.72"
            animate={prefersReduced ? undefined : { strokeDashoffset: [0, -228] }}
            transition={{ duration: 11, repeat: Infinity, ease: "linear" }}
          />
        </svg>
      </div>

      {/* 5. Four Floating Frosted Medical Information Panels */}
      {/* Top-Left: Heart & ECG */}
      <motion.div
        className={`absolute -translate-x-1/2 -translate-y-1/2 rounded-xl border backdrop-blur-md p-2 ${panelClass}`}
        style={{ left: "17.5%", top: "41.5%", width: "10.6%", height: "11.2%" }}
        animate={prefersReduced ? undefined : { y: [0, -5, 0] }}
        transition={{ duration: 4.8, repeat: Infinity, ease: "easeInOut" }}
      >
        <div className="mb-1 flex items-center justify-between px-0.5">
          <span className="h-1 w-5 rounded-full bg-[#FFFFFF]/70" />
          <span className="h-1 w-1.5 rounded-full bg-[#9400FF]/70" />
        </div>
        <svg viewBox="0 0 110 54" className="h-[80%] w-full">
          <path
            d="M24 38C24 38 11 29.5 11 20.5C11 15.8 14.7 12.5 18.8 12.5C21.3 12.5 23.2 13.8 24 15.6C24.8 13.8 26.7 12.5 29.2 12.5C33.3 12.5 37 15.8 37 20.5C37 29.5 24 38 24 38Z"
            fill="#9400FF"
            fillOpacity="0.85"
            stroke="#FFFFFF"
            strokeWidth="1.4"
          />
          <motion.path
            d="M42 27 H54 L59 13 L65 40 L71 19 L76 31 L81 27 H102"
            fill="none"
            stroke="#FFFFFF"
            strokeWidth="2.1"
            strokeLinecap="round"
            strokeLinejoin="round"
            strokeDasharray="110"
            animate={prefersReduced ? undefined : { strokeDashoffset: [110, 0] }}
            transition={{ duration: 2.6, repeat: Infinity, ease: "easeInOut" }}
          />
        </svg>
      </motion.div>

      {/* Bottom-Left: DNA Helix */}
      <motion.div
        className={`absolute -translate-x-1/2 -translate-y-1/2 rounded-xl border backdrop-blur-md p-2 ${panelClass}`}
        style={{ left: "17.5%", top: "55.8%", width: "8.8%", height: "11.5%" }}
        animate={prefersReduced ? undefined : { y: [0, 5, 0] }}
        transition={{ duration: 5.4, repeat: Infinity, ease: "easeInOut", delay: 0.8 }}
      >
        <div className="mb-1 flex items-center justify-between px-0.5">
          <span className="h-1 w-4 rounded-full bg-[#FFFFFF]/70" />
          <span className="h-1 w-1 rounded-full bg-[#7000D8]/70" />
        </div>
        <svg viewBox="0 0 70 60" className="h-[82%] w-full">
          <path
            d="M22 6 C48 16, 48 28, 22 38 C8 44, 18 52, 46 56"
            fill="none"
            stroke="#FFFFFF"
            strokeWidth="2.2"
            strokeLinecap="round"
          />
          <path
            d="M48 6 C22 16, 22 28, 48 38 C62 44, 52 52, 24 56"
            fill="none"
            stroke="#7000D8"
            strokeWidth="2.2"
            strokeLinecap="round"
          />
          <line x1="26" y1="14" x2="44" y2="14" stroke="#EDE2FF" strokeWidth="1.6" />
          <line x1="25" y1="22" x2="45" y2="22" stroke="#EDE2FF" strokeWidth="1.6" />
          <line x1="25" y1="31" x2="45" y2="31" stroke="#EDE2FF" strokeWidth="1.6" />
          <line x1="22" y1="45" x2="48" y2="45" stroke="#EDE2FF" strokeWidth="1.6" />
        </svg>
      </motion.div>

      {/* Top-Right of Figure: Lungs */}
      <motion.div
        className={`absolute -translate-x-1/2 -translate-y-1/2 rounded-xl border backdrop-blur-md p-2 ${panelClass}`}
        style={{ left: "44.8%", top: "40.5%", width: "9.8%", height: "11.5%" }}
        animate={prefersReduced ? undefined : { y: [0, -5, 0] }}
        transition={{ duration: 5.0, repeat: Infinity, ease: "easeInOut", delay: 0.4 }}
      >
        <div className="mb-1 flex items-center justify-between px-0.5">
          <span className="h-1 w-5 rounded-full bg-[#FFFFFF]/70" />
          <span className="h-1 w-1.5 rounded-full bg-[#9400FF]/70" />
        </div>
        <svg viewBox="0 0 90 60" className="h-[82%] w-full">
          <path d="M45 8 V24 M45 20 L33 28 M45 20 L57 28" stroke="#FFFFFF" strokeWidth="2.2" strokeLinecap="round" />
          <path
            d="M41 18 C32 18, 22 28, 19 42 C17 49, 25 53, 35 50 C40 48, 42 42, 42 30 Z"
            fill="#9400FF"
            fillOpacity="0.32"
            stroke="#FFFFFF"
            strokeWidth="1.8"
          />
          <path
            d="M49 18 C58 18, 68 28, 71 42 C73 49, 65 53, 55 50 C50 48, 48 42, 48 30 Z"
            fill="#9400FF"
            fillOpacity="0.32"
            stroke="#FFFFFF"
            strokeWidth="1.8"
          />
        </svg>
      </motion.div>

      {/* Bottom-Right of Figure: Brain */}
      <motion.div
        className={`absolute -translate-x-1/2 -translate-y-1/2 rounded-xl border backdrop-blur-md p-2 ${panelClass}`}
        style={{ left: "45.2%", top: "55%", width: "10.2%", height: "11.5%" }}
        animate={prefersReduced ? undefined : { y: [0, 4, 0] }}
        transition={{ duration: 4.6, repeat: Infinity, ease: "easeInOut", delay: 1.1 }}
      >
        <div className="mb-1 flex items-center justify-between px-0.5">
          <span className="h-1 w-5 rounded-full bg-[#FFFFFF]/70" />
          <span className="h-1 w-1.5 rounded-full bg-[#7000D8]/70" />
        </div>
        <svg viewBox="0 0 96 60" className="h-[82%] w-full">
          <path
            d="M48 12 C34 10, 22 18, 22 30 C22 39, 28 45, 36 46 C38 50, 44 51, 47 47 V12 Z"
            fill="#9400FF"
            fillOpacity="0.35"
            stroke="#FFFFFF"
            strokeWidth="1.8"
          />
          <path
            d="M49 12 C63 10, 74 18, 74 30 C74 39, 68 45, 60 46 C58 50, 52 51, 49 47 V12 Z"
            fill="#7000D8"
            fillOpacity="0.35"
            stroke="#FFFFFF"
            strokeWidth="1.8"
          />
          <path
            d="M30 25 C34 22, 39 24, 41 28 M31 35 C36 33, 40 35, 42 38 M66 25 C62 22, 57 24, 55 28 M65 35 C60 33, 56 35, 54 38"
            fill="none"
            stroke="#EDE2FF"
            strokeWidth="1.5"
            strokeLinecap="round"
          />
        </svg>
      </motion.div>
    </div>
  );
}

/**
 * Top-Left MediNexus AI Branding Header Matching Reference Composition
 */
function LeftBrandingHeader({ isDark }: { isDark: boolean }) {
  return (
    <div className="pointer-events-none select-none flex flex-col items-center text-center">
      <div className="flex flex-col items-center">
        <MediNexusRibbonLogo className="h-11 w-16 sm:h-12 sm:w-20 drop-shadow-[0_6px_18px_rgba(112,0,216,0.35)]" />
        <h2 className="mt-1 text-2xl sm:text-3xl xl:text-[34px] font-extrabold tracking-tight leading-none">
          <span className={isDark ? "text-[#FFFFFF]" : "text-[#17132B]"}>MediNexus </span>
          <span className={isDark ? "text-[#C8A2FF]" : "text-[#7000D8]"}>AI</span>
        </h2>
        <p
          className={`mt-1 text-xs sm:text-sm font-semibold tracking-tight ${
            isDark ? "text-[#EDE2FF]" : "text-[#17132B]"
          }`}
        >
          Integrated Hospital Management Platform
        </p>
        <p
          className={`mt-1 text-[11px] sm:text-xs font-medium ${
            isDark ? "text-[#C8A2FF]" : "text-[#17132B]/90"
          }`}
        >
          Smarter Insights &nbsp;•&nbsp; Connected Care &nbsp;•&nbsp; Healthier Tomorrows
        </p>
      </div>
    </div>
  );
}

export function SignupScene({
  theme,
  onThemeChange,
  children,
}: {
  theme: SignupTheme;
  onThemeChange: (next: SignupTheme) => void;
  children: React.ReactNode;
}) {
  const isDark = theme === "dark";

  return (
    <div
      data-signup-theme={theme}
      className={`relative min-h-screen w-full overflow-x-hidden transition-colors duration-500 ${
        isDark
          ? "bg-[#17132B] text-[#FFFFFF] selection:bg-[#9400FF] selection:text-[#FFFFFF]"
          : "bg-[#EDE2FF] text-[#17132B] selection:bg-[#7000D8] selection:text-[#FFFFFF]"
      }`}
    >
      <style>{`
        [data-signup-theme="light"] input:-webkit-autofill,
        [data-signup-theme="light"] input:-webkit-autofill:hover,
        [data-signup-theme="light"] input:-webkit-autofill:focus {
          -webkit-text-fill-color: #17132B !important;
          -webkit-box-shadow: 0 0 0px 1000px #EDE2FF inset !important;
          caret-color: #17132B !important;
          transition: background-color 5000s ease-in-out 0s !important;
        }
        [data-signup-theme="dark"] input:-webkit-autofill,
        [data-signup-theme="dark"] input:-webkit-autofill:hover,
        [data-signup-theme="dark"] input:-webkit-autofill:focus {
          -webkit-text-fill-color: #FFFFFF !important;
          -webkit-box-shadow: 0 0 0px 1000px #27184A inset !important;
          caret-color: #FFFFFF !important;
          transition: background-color 5000s ease-in-out 0s !important;
        }
      `}</style>

      {/* ── DESKTOP (lg+): 16:9 LAVENDER HOSPITAL & HOLOGRAM SCENE ── */}
      <div className="pointer-events-none fixed inset-0 hidden lg:block overflow-hidden" aria-hidden="true">
        <div
          className="relative h-full min-w-full"
          style={{
            width: "max(100vw, calc(100vh * 16 / 9))",
            height: "max(100vh, calc(100vw * 9 / 16))",
          }}
        >
          <Image
            src="/images/signup-hospital-light.webp"
            alt=""
            fill
            unoptimized
            priority
            className="object-cover object-left"
          />

          {/* Optional Dark Mode Atmospheric Overlay strictly using purple palette */}
          <div
            className={`absolute inset-0 transition-opacity duration-500 ${
              isDark ? "opacity-100" : "opacity-0"
            }`}
            style={{
              background:
                "linear-gradient(135deg, rgba(23,19,43,0.72) 0%, rgba(75,0,130,0.52) 55%, rgba(23,19,43,0.82) 100%)",
            }}
          />

          {/* Left Branding Header positioned directly above Anatomical Figure */}
          <div
            className="absolute -translate-x-1/2"
            style={{ left: "31.5%", top: "4.5%", width: "36%" }}
          >
            <LeftBrandingHeader isDark={isDark} />
          </div>

          <HologramInteractiveLayers isDark={isDark} />
        </div>
      </div>

      {/* ── TABLET & MOBILE (< lg): PROPORTIONAL TOP SCENE ── */}
      <div className="pointer-events-none fixed inset-x-0 top-0 h-[330px] sm:h-[390px] lg:hidden overflow-hidden" aria-hidden="true">
        <div
          className="relative left-0 top-0 aspect-[16/9]"
          style={{ width: "max(100vw, min(168vw, 960px))" }}
        >
          <Image
            src="/images/signup-hospital-light.webp"
            alt=""
            fill
            unoptimized
            priority
            className="object-cover object-left-top"
          />
          {isDark && (
            <div
              className="absolute inset-0"
              style={{
                background:
                  "linear-gradient(180deg, rgba(23,19,43,0.7) 0%, rgba(75,0,130,0.55) 70%, #17132B 100%)",
              }}
            />
          )}
          <div
            className="absolute inset-0"
            style={{
              background: isDark
                ? "linear-gradient(180deg, rgba(23,19,43,0.18) 0%, rgba(23,19,43,0.68) 72%, #17132B 100%)"
                : "linear-gradient(180deg, rgba(237,226,255,0.1) 0%, rgba(237,226,255,0.68) 72%, #EDE2FF 100%)",
            }}
          />
          <HologramInteractiveLayers isDark={isDark} />
        </div>
        <div className="absolute inset-x-0 top-12 px-4 sm:top-14">
          <LeftBrandingHeader isDark={isDark} />
        </div>
      </div>

      {/* ── TOP-RIGHT LIGHT / DARK THEME PILLS MATCHING REFERENCE ── */}
      <header className="relative z-30 mx-auto flex w-full max-w-[1680px] items-center justify-end gap-2 px-4 pt-3.5 sm:px-8 sm:pt-4">
        <div role="group" aria-label="Theme switcher" className="inline-flex items-center gap-2">
          <button
            type="button"
            onClick={() => onThemeChange("light")}
            aria-pressed={!isDark}
            className={`inline-flex items-center gap-1.5 rounded-full px-4 py-1.5 text-xs font-semibold transition-all focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#7000D8] ${
              !isDark
                ? "bg-[#FFFFFF] text-[#17132B] shadow-[0_6px_18px_rgba(75,0,130,0.22)] ring-1 ring-[#C8A2FF]"
                : "border border-[#C8A2FF]/35 bg-[#17132B]/75 text-[#EDE2FF] hover:bg-[#4B0082]/60"
            }`}
          >
            <Sun className="h-3.5 w-3.5 text-[#7000D8]" aria-hidden="true" />
            <span>Light</span>
          </button>

          <button
            type="button"
            onClick={() => onThemeChange("dark")}
            aria-pressed={isDark}
            className={`inline-flex items-center gap-1.5 rounded-full px-4 py-1.5 text-xs font-semibold transition-all focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#9400FF] ${
              isDark
                ? "bg-gradient-to-r from-[#7000D8] to-[#9400FF] text-[#FFFFFF] shadow-[0_6px_20px_rgba(148,0,255,0.45)]"
                : "bg-[#17132B]/85 text-[#FFFFFF] shadow-[0_6px_18px_rgba(23,19,43,0.28)] hover:bg-[#4B0082]"
            }`}
          >
            <Moon className="h-3.5 w-3.5 text-[#C8A2FF]" aria-hidden="true" />
            <span>Dark</span>
          </button>
        </div>
      </header>

      {/* ── MAIN CONTENT: RIGHT-ALIGNED FLOATING GLASSMORPHISM REGISTRATION CARD ── */}
      <main className="relative z-20 mx-auto flex min-h-[calc(100vh-52px)] w-full max-w-[1680px] flex-col items-center justify-end px-4 pb-8 pt-44 sm:pt-56 md:pt-60 lg:flex-row lg:items-center lg:justify-end lg:px-10 lg:py-4 xl:px-16">
        {children}
      </main>
    </div>
  );
}
