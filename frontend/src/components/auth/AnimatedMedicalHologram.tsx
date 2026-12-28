"use client";

import Image from "next/image";
import React, { useEffect, useRef } from "react";
import { Moon, Sun } from "lucide-react";

export type LoginTheme = "light" | "dark";

export function MediNexusBrandMark({ className = "h-8 w-10" }: { className?: string }) {
  return (
    <svg viewBox="0 0 64 48" fill="none" className={className} aria-hidden="true">
      <defs>
        <linearGradient id="mnxHoloBrandGrad" x1="0%" y1="100%" x2="100%" y2="0%">
          <stop offset="0%" stopColor="#00e5ff" />
          <stop offset="48%" stopColor="#2563eb" />
          <stop offset="100%" stopColor="#c026d3" />
        </linearGradient>
      </defs>
      <path
        d="M9 40V12L25.5 29.5C27.5 31.6 30.8 31.6 32.8 29.5L49 12V40"
        stroke="url(#mnxHoloBrandGrad)"
        strokeWidth="8.5"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
      <path
        d="M36.5 14L49 12L55 24"
        stroke="#38bdf8"
        strokeWidth="4.2"
        strokeLinecap="round"
        strokeLinejoin="round"
        opacity="0.95"
      />
    </svg>
  );
}

const HOLOGRAM_PARTICLES = [
  { left: "14%", bottom: "18%", size: 4, dur: "7.0s", delay: "0s", dx: "8px", dy: "-145px", hue: "cyan" },
  { left: "26%", bottom: "26%", size: 3.5, dur: "8.2s", delay: "1.1s", dx: "-10px", dy: "-160px", hue: "violet" },
  { left: "34%", bottom: "58%", size: 3.5, dur: "6.6s", delay: "0.4s", dx: "6px", dy: "-105px", hue: "cyan" },
  { left: "40%", bottom: "32%", size: 4.5, dur: "7.4s", delay: "1.8s", dx: "-6px", dy: "-140px", hue: "blue" },
  { left: "47%", bottom: "55%", size: 3.5, dur: "8.6s", delay: "0.9s", dx: "12px", dy: "-120px", hue: "violet" },
  { left: "53%", bottom: "22%", size: 4, dur: "6.9s", delay: "1.6s", dx: "-8px", dy: "-155px", hue: "cyan" },
  { left: "61%", bottom: "16%", size: 3.5, dur: "9.0s", delay: "2.2s", dx: "9px", dy: "-135px", hue: "blue" },
] as const;

/**
 * Crisp high-DPI 3D CSS + SVG hologram projection layers aligned to the 16:9 composition.
 * Uses true `preserve-3d` multi-axis gyroscope rings, rotating emitter/pedestal turntables,
 * sharp laser ECG traces, and GPU-only transforms without blurring the underlying medical anatomy.
 */
function HologramMotionOverlays({ isDark }: { isDark: boolean }) {
  return (
    <div
      className="pointer-events-none absolute inset-0 overflow-hidden"
      style={{ perspective: "1200px" }}
      aria-hidden="true"
    >
      {/* 1. 3D Parallax Projection Chamber */}
      <div
        className="mnx-holo-3d-stage absolute inset-0"
        style={{ transformStyle: "preserve-3d" }}
      >
        {/* 2. Subtle Palm Upward Specular Light Cone (Sharp clarity, preserves palm & fingers) */}
        <div
          className="mnx-holo-palm-ray absolute -translate-x-1/2 -translate-y-full"
          style={{
            left: "40.6%",
            top: "66.6%",
            width: "14%",
            height: "23%",
            background: isDark
              ? "conic-gradient(from 158deg at 50% 100%, transparent 0deg, rgba(34,211,238,0.22) 22deg, rgba(168,85,247,0.14) 36deg, transparent 54deg)"
              : "conic-gradient(from 158deg at 50% 100%, transparent 0deg, rgba(2,132,199,0.18) 22deg, rgba(124,58,237,0.1) 36deg, transparent 54deg)",
            mixBlendMode: isDark ? "screen" : "normal",
          }}
        />

        {/* 3. Anatomical Heart Crisp Pulsing Ring & Coronary Core Glint */}
        <div
          className="mnx-holo-heart-pulse absolute -translate-x-1/2 -translate-y-1/2 rounded-full"
          style={{
            left: "40.8%",
            top: "40.2%",
            width: "16%",
            height: "28%",
            background: isDark
              ? "radial-gradient(circle, rgba(56,189,248,0.26) 0%, rgba(192,132,252,0.16) 46%, transparent 70%)"
              : "radial-gradient(circle, rgba(37,99,235,0.18) 0%, rgba(139,92,246,0.1) 46%, transparent 70%)",
            mixBlendMode: isDark ? "screen" : "normal",
          }}
        />

        {/* 4. True 3D Multi-Axis Holographic Gyroscope Rings Around Heart */}
        <div
          className="absolute -translate-x-1/2 -translate-y-1/2"
          style={{
            left: "40.8%",
            top: "44.5%",
            width: "30%",
            height: "26%",
            transformStyle: "preserve-3d",
          }}
        >
          {/* Tilted 3D Ring 1 (Cyan Electric) */}
          <div
            className="mnx-holo-gyro-a absolute inset-0"
            style={{ transformStyle: "preserve-3d" }}
          >
            <svg viewBox="0 0 360 360" className="h-full w-full overflow-visible">
              <defs>
                <linearGradient id="mnxGyroCyanGrad" x1="0%" y1="0%" x2="100%" y2="100%">
                  <stop offset="0%" stopColor="#00e5ff" stopOpacity="0.95" />
                  <stop offset="50%" stopColor="#3b82f6" stopOpacity="0.25" />
                  <stop offset="100%" stopColor="#c084fc" stopOpacity="0.95" />
                </linearGradient>
              </defs>
              <circle
                cx="180"
                cy="180"
                r="168"
                fill="none"
                stroke="url(#mnxGyroCyanGrad)"
                strokeWidth="2.4"
                strokeDasharray="190 55 85 95"
                className="mnx-holo-orbit-cw"
                style={{ transformOrigin: "180px 180px" }}
              />
              {/* Bright orbiting light node */}
              <circle cx="348" cy="180" r="4.5" fill="#22d3ee" opacity="0.95" />
            </svg>
          </div>

          {/* Orthogonal Tilted 3D Ring 2 (Violet Blue) */}
          <div
            className="mnx-holo-gyro-b absolute inset-[8%]"
            style={{ transformStyle: "preserve-3d" }}
          >
            <svg viewBox="0 0 360 360" className="h-full w-full overflow-visible">
              <defs>
                <linearGradient id="mnxGyroVioletGrad" x1="100%" y1="0%" x2="0%" y2="100%">
                  <stop offset="0%" stopColor="#e879f9" stopOpacity="0.9" />
                  <stop offset="50%" stopColor="#38bdf8" stopOpacity="0.2" />
                  <stop offset="100%" stopColor="#22d3ee" stopOpacity="0.9" />
                </linearGradient>
              </defs>
              <circle
                cx="180"
                cy="180"
                r="166"
                fill="none"
                stroke="url(#mnxGyroVioletGrad)"
                strokeWidth="2"
                strokeDasharray="140 60 110 80"
                className="mnx-holo-orbit-ccw"
                style={{ transformOrigin: "180px 180px" }}
              />
              <circle cx="14" cy="180" r="4" fill="#c084fc" opacity="0.95" />
            </svg>
          </div>
        </div>

        {/* 5. Overhead Holographic Emitter Spinning 3D Turntable Ring */}
        <div
          className="mnx-holo-emitter-glow absolute -translate-x-1/2 -translate-y-1/2"
          style={{
            left: "40.7%",
            top: "9.4%",
            width: "18%",
            height: "14%",
            transformStyle: "preserve-3d",
          }}
        >
          <div className="mnx-holo-turntable-top h-full w-full">
            <svg viewBox="0 0 240 240" className="h-full w-full overflow-visible">
              <circle
                cx="120"
                cy="120"
                r="108"
                fill="none"
                stroke={isDark ? "#38bdf8" : "#0284c7"}
                strokeWidth="2.4"
                strokeDasharray="48 24 18 24"
                opacity={isDark ? "0.78" : "0.55"}
              />
            </svg>
          </div>
        </div>

        {/* 6. Scanning Pedestal Spinning 3D Energy Ring */}
        <div
          className="mnx-holo-pedestal-ripple absolute -translate-x-1/2 -translate-y-1/2"
          style={{
            left: "40.7%",
            top: "81.8%",
            width: "26%",
            height: "20%",
            transformStyle: "preserve-3d",
          }}
        >
          <div className="mnx-holo-turntable-base h-full w-full">
            <svg viewBox="0 0 300 300" className="h-full w-full overflow-visible">
              <circle
                cx="150"
                cy="150"
                r="138"
                fill="none"
                stroke={isDark ? "#22d3ee" : "#0284c7"}
                strokeWidth="2.6"
                strokeDasharray="70 30 35 30"
                opacity={isDark ? "0.8" : "0.55"}
              />
              <circle
                cx="150"
                cy="150"
                r="116"
                fill="none"
                stroke={isDark ? "#c084fc" : "#7c3aed"}
                strokeWidth="1.8"
                strokeDasharray="24 20"
                opacity={isDark ? "0.65" : "0.45"}
              />
            </svg>
          </div>
        </div>

        {/* 7. Crisp Floating HUD Panel Rim Shimmers & Live Scans */}
        {/* Brain Panel: Subtle 3D Hover Luminance */}
        <div
          className="mnx-holo-panel-float absolute -translate-x-1/2 -translate-y-1/2 rounded-2xl border"
          style={{
            left: "24.8%",
            top: "25.0%",
            width: "12.5%",
            height: "14.5%",
            borderColor: isDark ? "rgba(56,189,248,0.28)" : "rgba(37,99,235,0.2)",
            boxShadow: isDark ? "0 0 18px rgba(56,189,248,0.16)" : "none",
          }}
        />

        {/* Lung Panel: Crisp Breathing Rim */}
        <div
          className="mnx-holo-lung-glow absolute -translate-x-1/2 -translate-y-1/2 rounded-2xl border"
          style={{
            left: "24.1%",
            top: "43.5%",
            width: "11.2%",
            height: "13.5%",
            borderColor: isDark ? "rgba(34,211,238,0.28)" : "rgba(14,165,233,0.2)",
          }}
        />

        {/* Bottom-Left ECG HUD Panel: Crisp Live Flowing ECG Trace */}
        <div
          className="absolute -translate-x-1/2 -translate-y-1/2 overflow-hidden rounded-lg"
          style={{
            left: "24.6%",
            top: "59.8%",
            width: "11.5%",
            height: "8.2%",
            transform: "translate(-50%, -50%) rotate(4deg)",
          }}
        >
          <svg viewBox="0 0 180 60" className="h-full w-full">
            <path
              d="M0,32 L34,32 L42,24 L48,36 L55,10 L62,48 L69,28 L76,32 L114,32 L122,24 L128,36 L135,12 L142,46 L149,28 L156,32 L180,32"
              fill="none"
              stroke={isDark ? "#22d3ee" : "#0284c7"}
              strokeWidth="2.4"
              strokeLinecap="round"
              strokeDasharray="65 115"
              className="mnx-holo-ecg-flow"
            />
          </svg>
        </div>

        {/* Top-Right DNA HUD Panel */}
        <div
          className="mnx-holo-panel-float-alt absolute -translate-x-1/2 -translate-y-1/2 rounded-2xl border"
          style={{
            left: "55.8%",
            top: "24.8%",
            width: "11.2%",
            height: "14.2%",
            borderColor: isDark ? "rgba(56,189,248,0.26)" : "rgba(37,99,235,0.18)",
          }}
        />

        {/* Mid-Right Human Body Scan Panel: Sharp Laser Scanline */}
        <div
          className="absolute -translate-x-1/2 -translate-y-1/2 overflow-hidden rounded-xl"
          style={{
            left: "56.2%",
            top: "42.5%",
            width: "10.6%",
            height: "15.5%",
            transform: "translate(-50%, -50%) rotate(-3deg)",
          }}
        >
          <div
            className="mnx-holo-body-scan h-[2px] w-full"
            style={{
              background: isDark
                ? "linear-gradient(90deg, transparent, #22d3ee, #e879f9, transparent)"
                : "linear-gradient(90deg, transparent, #0284c7, #7c3aed, transparent)",
              boxShadow: isDark ? "0 0 10px #22d3ee" : "0 0 8px #0284c7",
            }}
          />
        </div>
      </div>

      {/* 8. Crisp Flowing Neon Waves & Horizon ECG Pulse */}
      <div className="mnx-holo-wave-flow absolute bottom-0 left-0 right-0 h-[17%] opacity-85">
        <svg viewBox="0 0 1600 180" className="h-full w-full" preserveAspectRatio="none">
          <defs>
            <linearGradient id="mnxBottomWaveGrad" x1="0%" y1="0%" x2="100%" y2="0%">
              <stop offset="0%" stopColor="#22d3ee" stopOpacity="0.15" />
              <stop offset="40%" stopColor="#3b82f6" stopOpacity={isDark ? "0.75" : "0.48"} />
              <stop offset="75%" stopColor="#c084fc" stopOpacity={isDark ? "0.65" : "0.38"} />
              <stop offset="100%" stopColor="#22d3ee" stopOpacity="0.1" />
            </linearGradient>
          </defs>
          <path
            d="M0,115 Q260,55 520,115 T1040,115 T1600,115"
            fill="none"
            stroke="url(#mnxBottomWaveGrad)"
            strokeWidth="2.5"
          />
          <path
            d="M0,140 Q320,90 640,140 T1280,140 T1600,140"
            fill="none"
            stroke={isDark ? "rgba(192,132,252,0.45)" : "rgba(124,58,237,0.25)"}
            strokeWidth="1.8"
          />
        </svg>
      </div>

      {/* 9. Parallax Bioluminescent Particles */}
      <div className="mnx-holo-parallax-fast absolute inset-0">
        {HOLOGRAM_PARTICLES.map((p, idx) => (
          <span
            key={idx}
            className="mnx-holo-particle absolute rounded-full"
            style={
              {
                left: p.left,
                bottom: p.bottom,
                width: `${p.size}px`,
                height: `${p.size}px`,
                backgroundColor:
                  p.hue === "violet" ? "#c084fc" : p.hue === "blue" ? "#60a5fa" : "#22d3ee",
                boxShadow:
                  p.hue === "violet"
                    ? "0 0 10px rgba(192,132,252,0.9)"
                    : "0 0 10px rgba(34,211,238,0.9)",
                "--mnx-dx": p.dx,
                "--mnx-dy": p.dy,
                "--mnx-dur": p.dur,
                "--mnx-delay": p.delay,
              } as React.CSSProperties
            }
          />
        ))}
      </div>
    </div>
  );
}

export function AnimatedMedicalHologram({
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

  // Zero-re-render 3D pointer tilt & parallax cleanly throttled + cleaned up
  useEffect(() => {
    const el = stageRef.current;
    if (!el || typeof window === "undefined") return;

    const reducedMotion = window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;
    if (reducedMotion) return;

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
      el.style.setProperty("--mnx-ry", `${(curX * 0.25).toFixed(2)}deg`);
      el.style.setProperty("--mnx-rx", `${(-curY * 0.2).toFixed(2)}deg`);

      if (Math.abs(targetX - curX) > 0.05 || Math.abs(targetY - curY) > 0.05) {
        rafId = window.requestAnimationFrame(tick);
      } else {
        rafId = 0;
      }
    };

    const onPointerMove = (e: PointerEvent) => {
      const w = window.innerWidth || 1440;
      const h = window.innerHeight || 900;
      targetX = (e.clientX / w - 0.5) * 14;
      targetY = (e.clientY / h - 0.5) * 10;
      if (!rafId) {
        rafId = window.requestAnimationFrame(tick);
      }
    };

    const onPointerLeave = () => {
      targetX = 0;
      targetY = 0;
      if (!rafId) {
        rafId = window.requestAnimationFrame(tick);
      }
    };

    window.addEventListener("pointermove", onPointerMove, { passive: true });
    window.addEventListener("pointerleave", onPointerLeave, { passive: true });

    return () => {
      if (rafId) window.cancelAnimationFrame(rafId);
      window.removeEventListener("pointermove", onPointerMove);
      window.removeEventListener("pointerleave", onPointerLeave);
    };
  }, []);

  return (
    <div
      ref={stageRef}
      data-login-theme={theme}
      className={`relative min-h-screen w-full overflow-x-hidden transition-colors duration-500 ${
        isDark
          ? "bg-[#030b1f] text-slate-100 selection:bg-cyan-500 selection:text-white"
          : "bg-[#edf4fc] text-slate-900 selection:bg-blue-600 selection:text-white"
      }`}
    >
      <style>{`
        @keyframes mnxHeartAura {
          0%, 60%, 100% {
            transform: translate(-50%, -50%) scale(0.95);
            opacity: 0.45;
          }
          16% {
            transform: translate(-50%, -50%) scale(1.08);
            opacity: 0.9;
          }
          30% {
            transform: translate(-50%, -50%) scale(1.0);
            opacity: 0.58;
          }
          44% {
            transform: translate(-50%, -50%) scale(1.11);
            opacity: 0.96;
          }
        }
        @keyframes mnxGyroTiltA {
          0%, 100% {
            transform: rotateX(70deg) rotateY(-12deg) rotateZ(0deg);
          }
          50% {
            transform: rotateX(64deg) rotateY(8deg) rotateZ(180deg);
          }
        }
        @keyframes mnxGyroTiltB {
          0%, 100% {
            transform: rotateX(73deg) rotateY(15deg) rotateZ(360deg);
          }
          50% {
            transform: rotateX(67deg) rotateY(-10deg) rotateZ(180deg);
          }
        }
        @keyframes mnxTurntableSpin {
          0% { transform: rotateX(74deg) rotateZ(0deg); }
          100% { transform: rotateX(74deg) rotateZ(360deg); }
        }
        @keyframes mnxTurntableSpinRev {
          0% { transform: rotateX(75deg) rotateZ(360deg); }
          100% { transform: rotateX(75deg) rotateZ(0deg); }
        }
        @keyframes mnxOrbitSpinCW {
          0% { stroke-dashoffset: 0; }
          100% { stroke-dashoffset: -425; }
        }
        @keyframes mnxOrbitSpinCCW {
          0% { stroke-dashoffset: 0; }
          100% { stroke-dashoffset: 390; }
        }
        @keyframes mnxPalmBeam {
          0%, 100% { opacity: 0.62; transform: translate(-50%, -100%) scaleX(0.97); }
          50% { opacity: 0.95; transform: translate(-50%, -100%) scaleX(1.03); }
        }
        @keyframes mnxPanelFloat {
          0%, 100% { transform: translate(-50%, -50%) translateY(0px); opacity: 0.72; }
          50% { transform: translate(-50%, -50%) translateY(-4px); opacity: 1; }
        }
        @keyframes mnxLungBreath {
          0%, 100% { transform: translate(-50%, -50%) scale(0.97); opacity: 0.58; }
          50% { transform: translate(-50%, -50%) scale(1.04); opacity: 0.95; }
        }
        @keyframes mnxEcgFlow {
          0% { stroke-dashoffset: 180; }
          100% { stroke-dashoffset: 0; }
        }
        @keyframes mnxBodyScan {
          0% { transform: translateY(4px); opacity: 0; }
          15%, 85% { opacity: 0.95; }
          100% { transform: translateY(96px); opacity: 0; }
        }
        @keyframes mnxWaveDrift {
          0%, 100% { transform: translate3d(0, 0, 0); opacity: 0.72; }
          50% { transform: translate3d(-14px, -3px, 0); opacity: 0.95; }
        }
        @keyframes mnxParticleRise {
          0% { transform: translate3d(0, 0, 0) scale(0.8); opacity: 0; }
          25%, 75% { opacity: 0.9; }
          100% { transform: translate3d(var(--mnx-dx, 8px), var(--mnx-dy, -125px), 0) scale(1.1); opacity: 0; }
        }

        @media (prefers-reduced-motion: no-preference) {
          .mnx-holo-3d-stage {
            transform: rotateX(var(--mnx-rx, 0deg)) rotateY(var(--mnx-ry, 0deg));
            transition: transform 0.12s ease-out;
          }
          .mnx-holo-heart-pulse {
            animation: mnxHeartAura 3.4s cubic-bezier(0.4, 0, 0.2, 1) infinite;
          }
          .mnx-holo-gyro-a {
            animation: mnxGyroTiltA 14s linear infinite;
          }
          .mnx-holo-gyro-b {
            animation: mnxGyroTiltB 18s linear infinite;
          }
          .mnx-holo-turntable-top {
            animation: mnxTurntableSpin 10s linear infinite;
          }
          .mnx-holo-turntable-base {
            animation: mnxTurntableSpinRev 12s linear infinite;
          }
          .mnx-holo-orbit-cw {
            animation: mnxOrbitSpinCW 14s linear infinite;
          }
          .mnx-holo-orbit-ccw {
            animation: mnxOrbitSpinCCW 18s linear infinite;
          }
          .mnx-holo-palm-ray {
            animation: mnxPalmBeam 4s ease-in-out infinite;
          }
          .mnx-holo-panel-float {
            animation: mnxPanelFloat 4.8s ease-in-out infinite;
          }
          .mnx-holo-panel-float-alt {
            animation: mnxPanelFloat 5.6s ease-in-out infinite reverse;
          }
          .mnx-holo-lung-glow {
            animation: mnxLungBreath 4.2s ease-in-out infinite;
          }
          .mnx-holo-ecg-flow {
            animation: mnxEcgFlow 2.4s linear infinite;
          }
          .mnx-holo-body-scan {
            animation: mnxBodyScan 3.2s ease-in-out infinite alternate;
          }
          .mnx-holo-wave-flow {
            animation: mnxWaveDrift 7.0s ease-in-out infinite;
          }
          .mnx-holo-particle {
            animation: mnxParticleRise var(--mnx-dur, 7s) ease-in-out var(--mnx-delay, 0s) infinite;
          }
          .mnx-holo-parallax-fast {
            transform: translate3d(calc(var(--mnx-px, 0px) * 0.9), calc(var(--mnx-py, 0px) * 0.9), 0);
          }
        }

        [data-login-theme="light"] input:-webkit-autofill,
        [data-login-theme="light"] input:-webkit-autofill:hover,
        [data-login-theme="light"] input:-webkit-autofill:focus {
          -webkit-text-fill-color: #0f172a !important;
          -webkit-box-shadow: 0 0 0px 1000px #ffffff inset !important;
          caret-color: #0f172a !important;
          transition: background-color 5000s ease-in-out 0s !important;
        }
        [data-login-theme="dark"] input:-webkit-autofill,
        [data-login-theme="dark"] input:-webkit-autofill:hover,
        [data-login-theme="dark"] input:-webkit-autofill:focus {
          -webkit-text-fill-color: #f8fafc !important;
          -webkit-box-shadow: 0 0 0px 1000px #06163a inset !important;
          caret-color: #f8fafc !important;
          transition: background-color 5000s ease-in-out 0s !important;
        }
      `}</style>

      {/* ── DESKTOP (lg+): ULTRA-CRISP 2K LOCKED 16:9 3D HOLOGRAM STAGE ── */}
      <div className="pointer-events-none fixed inset-0 hidden lg:block overflow-hidden" aria-hidden="true">
        <div
          className="relative h-full min-w-full"
          style={{
            width: "max(100vw, calc(100vh * 16 / 9))",
            height: "max(100vh, calc(100vw * 9 / 16))",
          }}
        >
          {/* Dark Theme Scene (2048x1152 sharp asset, unoptimized so Next never downscales/blurs it) */}
          <Image
            src="/images/hologram-scene-dark.webp"
            alt=""
            fill
            unoptimized
            priority
            className={`object-cover object-left transition-opacity duration-500 ${
              isDark ? "opacity-100" : "opacity-0"
            }`}
          />

          {/* Light Theme Scene */}
          <Image
            src="/images/hologram-scene-light.webp"
            alt=""
            fill
            unoptimized
            className={`object-cover object-left transition-opacity duration-500 ${
              !isDark ? "opacity-100" : "opacity-0"
            }`}
          />

          {/* True 3D Perspectival Hologram & Particle Motion Layers */}
          <HologramMotionOverlays isDark={isDark} />

          {/* Subtle narrow scrim strictly under right card so 6 HUD panels stay razor sharp */}
          <div
            className="absolute inset-y-0 right-0 w-[33%] transition-colors duration-500"
            style={{
              background: isDark
                ? "linear-gradient(90deg, transparent 0%, rgba(2,10,30,0.42) 60%, rgba(2,10,30,0.68) 100%)"
                : "linear-gradient(90deg, transparent 0%, rgba(237,244,252,0.48) 60%, rgba(237,244,252,0.82) 100%)",
            }}
          />
        </div>
      </div>

      {/* ── TABLET & MOBILE (< lg): CLEAN NON-OBSTRUCTIVE TOP 3D HOLOGRAM SHOWCASE ── */}
      <div className="pointer-events-none fixed inset-x-0 top-0 h-[340px] md:h-[420px] lg:hidden overflow-hidden" aria-hidden="true">
        <div
          className="relative h-full min-w-full left-1/2 -translate-x-1/2"
          style={{
            width: "max(100vw, calc(420px * 16 / 9))",
          }}
        >
          <Image
            src="/images/hologram-scene-dark.webp"
            alt=""
            fill
            unoptimized
            priority
            className={`object-cover object-[40%_40%] transition-opacity duration-500 ${
              isDark ? "opacity-100" : "opacity-0"
            }`}
          />
          <Image
            src="/images/hologram-scene-light.webp"
            alt=""
            fill
            unoptimized
            className={`object-cover object-[40%_40%] transition-opacity duration-500 ${
              !isDark ? "opacity-100" : "opacity-0"
            }`}
          />
          <HologramMotionOverlays isDark={isDark} />
          <div
            className="absolute inset-0"
            style={{
              background: isDark
                ? "linear-gradient(180deg, rgba(3,11,31,0.18) 0%, rgba(3,11,31,0.58) 65%, #030b1f 100%)"
                : "linear-gradient(180deg, rgba(237,244,252,0.15) 0%, rgba(237,244,252,0.62) 65%, #edf4fc 100%)",
            }}
          />
        </div>
      </div>

      {/* ── TOP-RIGHT THEME TOGGLE SWITCH ── */}
      <header className="relative z-30 mx-auto flex w-full max-w-[1680px] items-center justify-end px-4 pt-3 sm:px-8 sm:pt-4">
        <div
          role="group"
          aria-label="Theme switcher"
          className={`inline-flex items-center rounded-full border p-0.5 sm:p-1 backdrop-blur-xl transition-all duration-300 ${
            isDark
              ? "border-cyan-400/45 bg-[#07183c]/85 shadow-[0_0_18px_rgba(34,211,238,0.25)]"
              : "border-slate-300/80 bg-white/90 shadow-sm"
          }`}
        >
          <button
            type="button"
            onClick={() => onThemeChange("light")}
            aria-pressed={!isDark}
            className={`inline-flex items-center gap-1.5 rounded-full px-3 sm:px-3.5 py-1 text-[11px] sm:text-xs font-semibold transition-all focus-visible:outline-2 focus-visible:outline-offset-1 ${
              !isDark
                ? "border border-blue-500/80 bg-sky-50 text-[#0369a1] shadow-xs"
                : "text-slate-300 hover:text-white"
            }`}
          >
            <Sun className="h-3.5 w-3.5" aria-hidden="true" />
            <span>Light</span>
          </button>
          <button
            type="button"
            onClick={() => onThemeChange("dark")}
            aria-pressed={isDark}
            className={`inline-flex items-center gap-1.5 rounded-full px-3 sm:px-3.5 py-1 text-[11px] sm:text-xs font-semibold transition-all focus-visible:outline-2 focus-visible:outline-offset-1 ${
              isDark
                ? "border border-cyan-400 bg-[#0d2754] text-cyan-200 shadow-[0_0_12px_rgba(34,211,238,0.38)]"
                : "text-slate-600 hover:text-slate-900"
            }`}
          >
            <Moon className="h-3.5 w-3.5" aria-hidden="true" />
            <span>Dark</span>
          </button>
        </div>
      </header>

      {/* ── MAIN CONTENT: RIGHT-ALIGNED GLASSMORPHISM LOGIN CARD ── */}
      <main className="relative z-20 mx-auto flex min-h-[calc(100vh-52px)] w-full max-w-[1680px] flex-col items-center justify-end pb-6 pt-36 sm:pt-44 md:pt-56 lg:flex-row lg:items-center lg:justify-end lg:px-8 lg:py-4 xl:px-12">
        {children}
      </main>
    </div>
  );
}
