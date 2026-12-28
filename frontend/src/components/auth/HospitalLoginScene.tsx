"use client";

import Image from "next/image";
import React, { useEffect, useRef } from "react";
import { Moon, Sun } from "lucide-react";

export type LoginTheme = "light" | "dark";

/**
 * Purple-violet sculptural MediNexus AI medical plus + cosmic orbit swoosh logo
 * matching the approved Light & Dark Hospital reference designs.
 */
export function MediNexusHospitalLogo({ className = "h-7 w-7" }: { className?: string }) {
  return (
    <svg viewBox="0 0 64 64" fill="none" className={className} aria-hidden="true">
      <defs>
        <linearGradient id="mnxHospCrossGrad" x1="15%" y1="10%" x2="85%" y2="90%">
          <stop offset="0%" stopColor="#a855f7" />
          <stop offset="55%" stopColor="#7c3aed" />
          <stop offset="100%" stopColor="#c026d3" />
        </linearGradient>
        <linearGradient id="mnxHospSwooshGrad" x1="0%" y1="60%" x2="100%" y2="20%">
          <stop offset="0%" stopColor="#e879f9" stopOpacity="0.3" />
          <stop offset="50%" stopColor="#ffffff" stopOpacity="0.95" />
          <stop offset="100%" stopColor="#a855f7" stopOpacity="0.8" />
        </linearGradient>
      </defs>
      {/* Smooth Rounded Medical Cross */}
      <path
        d="M25 11C25 8.79 26.79 7 29 7H35C37.21 7 39 8.79 39 11V25H53C55.21 25 57 26.79 57 29V35C57 37.21 55.21 39 53 39H39V53C39 55.21 37.21 57 35 57H29C26.79 57 25 55.21 25 53V39H11C8.79 39 7 37.21 7 35V29C7 26.79 8.79 25 11 25H25V11Z"
        fill="url(#mnxHospCrossGrad)"
      />
      {/* Orbiting Lavender-White Swoosh Ring */}
      <path
        d="M8 38C18 47 46 39 58 22"
        stroke="url(#mnxHospSwooshGrad)"
        strokeWidth="4.4"
        strokeLinecap="round"
      />
    </svg>
  );
}

const FLOATING_CARD_GLOWS = [
  { label: "Hospital Management", left: "30.6%", top: "31.8%", w: "8.8%", h: "9.5%", delay: "0s" },
  { label: "Patient Care", left: "19.5%", top: "36.2%", w: "7.8%", h: "9.5%", delay: "0.6s" },
  { label: "Clinical Operations", left: "42.5%", top: "36.2%", w: "8.2%", h: "9.5%", delay: "1.2s" },
  { label: "Appointments", left: "15.8%", top: "47.6%", w: "7.8%", h: "9.5%", delay: "1.8s" },
  { label: "Analytics", left: "46.8%", top: "47.6%", w: "7.6%", h: "9.5%", delay: "2.4s" },
  { label: "Pharmacy", left: "19.5%", top: "58.6%", w: "7.8%", h: "9.5%", delay: "3.0s" },
  { label: "Security & Compliance", left: "43.2%", top: "58.6%", w: "8.4%", h: "9.8%", delay: "3.6s" },
] as const;

const SKY_PARTICLES = [
  { left: "11%", top: "28%", size: 4, dur: "8s", delay: "0s" },
  { left: "23%", top: "24%", size: 3, dur: "9.5s", delay: "1.2s" },
  { left: "38%", top: "23%", size: 4, dur: "7.5s", delay: "0.6s" },
  { left: "51%", top: "32%", size: 3.5, dur: "8.8s", delay: "2.1s" },
  { left: "58%", top: "64%", size: 4, dur: "9.2s", delay: "1.5s" },
  { left: "66%", top: "26%", size: 3, dur: "10s", delay: "2.8s" },
] as const;

/**
 * Subtle, medically-refined animated overlays calibrated cleanly to the 16:9 Hospital reference:
 * - Slow realistic heartbeat expansion & synchronized purple glow over central heart
 * - Smooth traveling light beam along the ECG waveform
 * - Gentle sky/cloud shimmer, flowing purple bottom waves & subtle floating ecosystem cards
 * Keeps the MediNexus Hospital building crisp and stationary.
 */
function HospitalSceneMotionLayers({ isDark }: { isDark: boolean }) {
  return (
    <div className="pointer-events-none absolute inset-0 overflow-hidden" aria-hidden="true">
      {/* 1. Upper-Sky Atmospheric Cloud Drift (Only top sky band, never touching building) */}
      <div
        className="mnx-hosp-cloud-drift absolute inset-x-0 top-0 h-[38%] opacity-55"
        style={{
          background: isDark
            ? "radial-gradient(ellipse 45% 55% at 68% 35%, rgba(168,85,247,0.18), transparent 72%)"
            : "radial-gradient(ellipse 45% 55% at 68% 35%, rgba(255,255,255,0.42), transparent 72%)",
        }}
      />

      {/* 2. Central Heart Rhythmic Realistic Heartbeat Glow + Subtle Pulsing Rings */}
      <div
        className="mnx-hosp-heartbeat absolute -translate-x-1/2 -translate-y-1/2 rounded-full"
        style={{
          left: "30.6%",
          top: "50.0%",
          width: "18%",
          height: "31%",
          background: isDark
            ? "radial-gradient(circle, rgba(217,70,239,0.42) 0%, rgba(139,92,246,0.22) 48%, transparent 72%)"
            : "radial-gradient(circle, rgba(192,38,211,0.34) 0%, rgba(147,51,234,0.18) 48%, transparent 72%)",
          mixBlendMode: isDark ? "screen" : "normal",
        }}
      />

      {/* Subtle Orbital Ring Halo around Heart */}
      <div
        className="mnx-hosp-heart-ring absolute -translate-x-1/2 -translate-y-1/2 rounded-full border"
        style={{
          left: "30.6%",
          top: "50.0%",
          width: "19.5%",
          height: "34.5%",
          borderColor: isDark ? "rgba(232,121,249,0.48)" : "rgba(168,85,247,0.38)",
          boxShadow: isDark
            ? "0 0 28px rgba(192,38,211,0.35)"
            : "0 0 22px rgba(168,85,247,0.25)",
        }}
      />

      {/* 3. Continuous Traveling Purple Light Along Central ECG Waveform */}
      <div
        className="absolute -translate-x-1/2 -translate-y-1/2 overflow-hidden"
        style={{ left: "30.6%", top: "53.2%", width: "20.5%", height: "10%" }}
      >
        <svg viewBox="0 0 260 64" className="h-full w-full">
          <defs>
            <linearGradient id="mnxHospEcgPulseGrad" x1="0%" y1="0%" x2="100%" y2="0%">
              <stop offset="0%" stopColor="#c026d3" stopOpacity="0" />
              <stop offset="45%" stopColor="#f0abfc" stopOpacity="0.95" />
              <stop offset="80%" stopColor="#ffffff" stopOpacity="1" />
              <stop offset="100%" stopColor="#a855f7" stopOpacity="0" />
            </linearGradient>
          </defs>
          <path
            d="M0,34 L62,34 L74,25 L82,40 L92,8 L102,54 L111,29 L118,34 L154,34 L165,24 L173,41 L183,11 L193,52 L202,29 L210,34 L260,34"
            fill="none"
            stroke="url(#mnxHospEcgPulseGrad)"
            strokeWidth="2.4"
            strokeLinecap="round"
            strokeDasharray="78 182"
            className="mnx-hosp-ecg-sweep"
          />
        </svg>
      </div>

      {/* 4. Surrounding 7 Medical Ecosystem Cards Subtle Floating Aura */}
      {FLOATING_CARD_GLOWS.map((card) => (
        <div
          key={card.label}
          className="mnx-hosp-card-float absolute -translate-x-1/2 -translate-y-1/2 rounded-2xl border"
          style={
            {
              left: card.left,
              top: card.top,
              width: card.w,
              height: card.h,
              borderColor: isDark ? "rgba(217,70,239,0.34)" : "rgba(168,85,247,0.3)",
              boxShadow: isDark
                ? "0 0 18px rgba(168,85,247,0.22)"
                : "0 0 14px rgba(147,51,234,0.16)",
              "--mnx-c-delay": card.delay,
            } as React.CSSProperties
          }
        />
      ))}

      {/* 5. Smooth Bottom Flowing Purple Waves (Hospital Building Remains Static & Crisp) */}
      <div className="mnx-hosp-wave-flow absolute bottom-0 left-0 right-0 h-[14%] opacity-80">
        <svg viewBox="0 0 1600 140" className="h-full w-full" preserveAspectRatio="none">
          <defs>
            <linearGradient id="mnxHospBottomWave" x1="0%" y1="0%" x2="100%" y2="0%">
              <stop offset="0%" stopColor="#c084fc" stopOpacity="0.2" />
              <stop offset="45%" stopColor="#a855f7" stopOpacity={isDark ? "0.7" : "0.52"} />
              <stop offset="85%" stopColor="#f0abfc" stopOpacity={isDark ? "0.6" : "0.45"} />
              <stop offset="100%" stopColor="#9333ea" stopOpacity="0.15" />
            </linearGradient>
          </defs>
          <path
            d="M0,90 Q280,35 560,90 T1120,90 T1600,90"
            fill="none"
            stroke="url(#mnxHospBottomWave)"
            strokeWidth="2.4"
          />
          <path
            d="M0,115 Q340,68 680,115 T1360,115 T1600,115"
            fill="none"
            stroke={isDark ? "rgba(232,121,249,0.4)" : "rgba(147,51,234,0.28)"}
            strokeWidth="1.6"
          />
        </svg>
      </div>

      {/* 6. Tiny Gentle Sky & Atmosphere Bokeh Particles */}
      <div className="mnx-hosp-parallax absolute inset-0">
        {SKY_PARTICLES.map((p, idx) => (
          <span
            key={idx}
            className="mnx-hosp-particle absolute rounded-full"
            style={
              {
                left: p.left,
                top: p.top,
                width: `${p.size}px`,
                height: `${p.size}px`,
                backgroundColor: isDark ? "#e879f9" : "#ffffff",
                boxShadow: isDark
                  ? "0 0 10px rgba(232,121,249,0.9)"
                  : "0 0 8px rgba(168,85,247,0.75)",
                "--mnx-p-dur": p.dur,
                "--mnx-p-delay": p.delay,
              } as React.CSSProperties
            }
          />
        ))}
      </div>
    </div>
  );
}

/**
 * Full-screen MediNexus Hospital Login Stage preserving exact reference Light appearance
 * (default) and cohesive cosmic Purple-Violet Dark adaptation with Light/Dark theme switching.
 */
export function HospitalLoginScene({
  theme,
  onThemeChange,
  children,
}: {
  theme: LoginTheme;
  onThemeChange: (next: LoginTheme) => void;
  children: React.ReactNode;
}) {
  const isDark = theme === "dark";
  const stageRef = useRef<HTMLDivElement | null>(null);

  // Subtle ambient lighting parallax (zero React re-renders, disabled on reduced motion / coarse touch)
  useEffect(() => {
    const el = stageRef.current;
    if (!el || typeof window === "undefined") return;
    if (window.matchMedia?.("(prefers-reduced-motion: reduce)").matches) return;
    if (window.matchMedia?.("(pointer: coarse)").matches) return;

    let rafId = 0;
    let targetX = 0;
    let targetY = 0;
    let curX = 0;
    let curY = 0;

    const tick = () => {
      curX += (targetX - curX) * 0.08;
      curY += (targetY - curY) * 0.08;
      el.style.setProperty("--mnx-px", `${curX.toFixed(2)}px`);
      el.style.setProperty("--mnx-py", `${curY.toFixed(2)}px`);
      if (Math.abs(targetX - curX) > 0.05 || Math.abs(targetY - curY) > 0.05) {
        rafId = window.requestAnimationFrame(tick);
      } else {
        rafId = 0;
      }
    };

    const onPointerMove = (e: PointerEvent) => {
      const w = window.innerWidth || 1440;
      const h = window.innerHeight || 900;
      targetX = (e.clientX / w - 0.5) * 10;
      targetY = (e.clientY / h - 0.5) * 8;
      if (!rafId) rafId = window.requestAnimationFrame(tick);
    };

    window.addEventListener("pointermove", onPointerMove, { passive: true });
    return () => {
      if (rafId) window.cancelAnimationFrame(rafId);
      window.removeEventListener("pointermove", onPointerMove);
    };
  }, []);

  return (
    <div
      ref={stageRef}
      data-login-theme={theme}
      className={`relative min-h-screen w-full max-w-full overflow-x-clip transition-colors duration-500 ${
        isDark
          ? "bg-[#09021c] text-slate-100 selection:bg-purple-500 selection:text-white"
          : "bg-[#ede5fb] text-slate-900 selection:bg-purple-600 selection:text-white"
      }`}
    >
      <style>{`
        @keyframes mnxHospHeartbeat {
          0%, 62%, 100% {
            transform: translate(-50%, -50%) scale(0.98);
            opacity: 0.42;
          }
          16% {
            transform: translate(-50%, -50%) scale(1.06);
            opacity: 0.88;
          }
          30% {
            transform: translate(-50%, -50%) scale(1.0);
            opacity: 0.52;
          }
          45% {
            transform: translate(-50%, -50%) scale(1.08);
            opacity: 0.94;
          }
        }
        @keyframes mnxHospRingPulse {
          0%, 100% { transform: translate(-50%, -50%) scale(0.985); opacity: 0.45; }
          50% { transform: translate(-50%, -50%) scale(1.03); opacity: 0.85; }
        }
        @keyframes mnxHospEcgSweep {
          0% { stroke-dashoffset: 260; }
          100% { stroke-dashoffset: 0; }
        }
        @keyframes mnxHospCardFloat {
          0%, 100% { transform: translate(-50%, -50%) translateY(0px); opacity: 0.55; }
          50% { transform: translate(-50%, -50%) translateY(-4px); opacity: 0.92; }
        }
        @keyframes mnxHospCloudDrift {
          0%, 100% { transform: translate3d(-12px, 0, 0); opacity: 0.45; }
          50% { transform: translate3d(14px, -3px, 0); opacity: 0.72; }
        }
        @keyframes mnxHospWaveFlow {
          0%, 100% { transform: translate3d(0, 0, 0); opacity: 0.72; }
          50% { transform: translate3d(-14px, -2px, 0); opacity: 0.95; }
        }
        @keyframes mnxHospParticleFloat {
          0%, 100% { transform: translate3d(0, 0, 0) scale(0.85); opacity: 0.25; }
          50% { transform: translate3d(6px, -16px, 0) scale(1.15); opacity: 0.9; }
        }

        @media (prefers-reduced-motion: no-preference) {
          .mnx-hosp-heartbeat {
            animation: mnxHospHeartbeat 3.6s cubic-bezier(0.4, 0, 0.2, 1) infinite;
          }
          .mnx-hosp-heart-ring {
            animation: mnxHospRingPulse 3.6s ease-in-out infinite;
          }
          .mnx-hosp-ecg-sweep {
            animation: mnxHospEcgSweep 2.8s linear infinite;
          }
          .mnx-hosp-card-float {
            animation: mnxHospCardFloat 5.2s ease-in-out var(--mnx-c-delay, 0s) infinite;
          }
          .mnx-hosp-cloud-drift {
            animation: mnxHospCloudDrift 16s ease-in-out infinite;
          }
          .mnx-hosp-wave-flow {
            animation: mnxHospWaveFlow 7.5s ease-in-out infinite;
          }
          .mnx-hosp-particle {
            animation: mnxHospParticleFloat var(--mnx-p-dur, 8s) ease-in-out var(--mnx-p-delay, 0s) infinite;
          }
          .mnx-hosp-parallax {
            transform: translate3d(var(--mnx-px, 0px), var(--mnx-py, 0px), 0);
          }
        }

        [data-login-theme="light"] input:-webkit-autofill,
        [data-login-theme="light"] input:-webkit-autofill:hover,
        [data-login-theme="light"] input:-webkit-autofill:focus {
          -webkit-text-fill-color: #1e1b4b !important;
          -webkit-box-shadow: 0 0 0px 1000px #ffffff inset !important;
          caret-color: #1e1b4b !important;
          transition: background-color 5000s ease-in-out 0s !important;
        }
        [data-login-theme="dark"] input:-webkit-autofill,
        [data-login-theme="dark"] input:-webkit-autofill:hover,
        [data-login-theme="dark"] input:-webkit-autofill:focus {
          -webkit-text-fill-color: #f8fafc !important;
          -webkit-box-shadow: 0 0 0px 1000px #12062d inset !important;
          caret-color: #f8fafc !important;
          transition: background-color 5000s ease-in-out 0s !important;
        }
      `}</style>

      {/* ── DESKTOP (lg+): ASPECT-LOCKED 16:9 HOSPITAL SCENE + SYNCHRONIZED MOTION ── */}
      <div className="pointer-events-none fixed inset-0 hidden lg:block overflow-hidden" aria-hidden="true">
        <div
          className="relative h-full min-w-full"
          style={{
            width: "max(100vw, calc(100vh * 16 / 9))",
            height: "max(100vh, calc(100vw * 9 / 16))",
          }}
        >
          {/* Default Light Theme Hospital Environment */}
          <Image
            src="/images/hospital-login-light.webp"
            alt=""
            fill
            unoptimized
            priority
            className={`object-cover object-left transition-opacity duration-500 ${
              !isDark ? "opacity-100" : "opacity-0"
            }`}
          />

          {/* Cosmic Purple Dark Theme Hospital Adaptation */}
          <Image
            src="/images/hospital-login-dark.webp"
            alt=""
            fill
            unoptimized
            className={`object-cover object-left transition-opacity duration-500 ${
              isDark ? "opacity-100" : "opacity-0"
            }`}
          />

          {/* Heartbeat, ECG Pulse, Floating Ecosystem Cards, Cloud & Wave Motion Layers */}
          <HospitalSceneMotionLayers isDark={isDark} />
        </div>
      </div>

      {/* ── TABLET & MOBILE (< lg): FULL-HEIGHT RESPONSIVE HERO SHOWCASE WITHOUT CLIPPING ── */}
      <div className="pointer-events-none fixed inset-0 lg:hidden overflow-hidden" aria-hidden="true">
        <div className="relative h-full w-full pt-12 sm:pt-0">
          <div className="relative h-full w-full overflow-hidden">
            <Image
              src="/images/hospital-login-light.webp"
              alt=""
              fill
              unoptimized
              priority
              className={`object-cover object-[22%_top] sm:object-[25%_center] transition-opacity duration-500 ${
                !isDark ? "opacity-100" : "opacity-0"
              }`}
            />
            <Image
              src="/images/hospital-login-dark.webp"
              alt=""
              fill
              unoptimized
              className={`object-cover object-[22%_top] sm:object-[25%_center] transition-opacity duration-500 ${
                isDark ? "opacity-100" : "opacity-0"
              }`}
            />
            <HospitalSceneMotionLayers isDark={isDark} />
            <div
              className="absolute inset-0"
              style={{
                background: isDark
                  ? "linear-gradient(180deg, rgba(9,2,28,0.18) 0%, rgba(9,2,28,0.42) 55%, rgba(9,2,28,0.88) 100%)"
                  : "linear-gradient(180deg, rgba(237,229,251,0.16) 0%, rgba(237,229,251,0.38) 55%, rgba(237,229,251,0.84) 100%)",
              }}
            />
          </div>
        </div>
      </div>

      {/* ── TOP-RIGHT THEME TOGGLE SWITCH MATCHING REFERENCE IMAGE PILL DESIGN ── */}
      <header className="relative z-30 mx-auto flex w-full max-w-[1680px] items-center justify-end gap-2 px-3 pt-3 pb-1 sm:px-8 sm:pt-4 sm:pb-0">
        <div
          role="group"
          aria-label="Theme switcher"
          className="inline-flex items-center gap-1.5 sm:gap-2"
        >
          <button
            type="button"
            onClick={() => onThemeChange("light")}
            aria-pressed={!isDark}
            className={`inline-flex items-center gap-1.5 rounded-full px-3 py-1 text-[11px] sm:px-4 sm:py-1.5 sm:text-xs font-semibold transition-all focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-purple-500 ${
              !isDark
                ? "bg-gradient-to-r from-[#7c3aed] via-[#9333ea] to-[#a855f7] text-white shadow-[0_6px_18px_rgba(124,58,237,0.38)]"
                : "border border-purple-400/35 bg-[#140833]/80 text-purple-100 hover:bg-[#1e0d4a]"
            }`}
          >
            <Sun className="h-3.5 w-3.5" aria-hidden="true" />
            <span>Light</span>
          </button>

          <button
            type="button"
            onClick={() => onThemeChange("dark")}
            aria-pressed={isDark}
            className={`inline-flex items-center gap-1.5 rounded-full px-3 py-1 text-[11px] sm:px-4 sm:py-1.5 sm:text-xs font-semibold transition-all focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-purple-500 ${
              isDark
                ? "bg-gradient-to-r from-[#7c3aed] via-[#a855f7] to-[#d946ef] text-white shadow-[0_0_20px_rgba(168,85,247,0.45)]"
                : "border border-purple-200/90 bg-white/95 text-slate-800 shadow-sm hover:bg-purple-50"
            }`}
          >
            <Moon className="h-3.5 w-3.5" aria-hidden="true" />
            <span>Dark</span>
          </button>
        </div>
      </header>

      {/* ── MAIN CONTENT: RIGHT-SIDE LOGIN CARD ── */}
      <main className="relative z-20 mx-auto flex min-h-[calc(100vh-56px)] w-full max-w-[1680px] flex-col items-center justify-end px-3 pb-6 pt-28 sm:px-6 sm:pt-36 md:pt-44 lg:flex-row lg:items-center lg:justify-end lg:px-8 lg:py-3 xl:px-12">
        {children}
      </main>
    </div>
  );
}
