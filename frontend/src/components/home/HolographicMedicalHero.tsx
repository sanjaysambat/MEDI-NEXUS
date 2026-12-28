"use client";

import Image from "next/image";
import { Activity, Heart, ShieldCheck, Zap, Sparkles } from "lucide-react";
import React from "react";

export function HolographicMedicalHero() {
  return (
    <div className="relative mx-auto flex w-full max-w-[560px] flex-col items-center justify-center select-none">
      {/* ── Keyframe Animations for Smooth 60FPS GPU Motion ── */}
      <style>{`
        /* Anatomical Lub-Dub Heartbeat (Pure Cyan/Blue, Zero Red Circles) */
        @keyframes mnx-hero-heart-bump {
          0% {
            transform: translate(-50%, -50%) scale(1.0);
            filter: drop-shadow(0 0 8px rgba(34,211,238,0.5));
            opacity: 0.85;
          }
          10% {
            transform: translate(-50%, -50%) scale(1.32);
            filter: drop-shadow(0 0 20px rgba(34,211,238,1.0)) drop-shadow(0 0 28px rgba(14,165,233,0.9));
            opacity: 1.0;
          }
          20% {
            transform: translate(-50%, -50%) scale(1.08);
            filter: drop-shadow(0 0 10px rgba(34,211,238,0.6));
            opacity: 0.9;
          }
          32% {
            transform: translate(-50%, -50%) scale(1.52);
            filter: drop-shadow(0 0 26px rgba(34,211,238,1.0)) drop-shadow(0 0 36px rgba(56,189,248,1.0));
            opacity: 1.0;
          }
          48% {
            transform: translate(-50%, -50%) scale(1.0);
            filter: drop-shadow(0 0 8px rgba(34,211,238,0.5));
            opacity: 0.85;
          }
          100% {
            transform: translate(-50%, -50%) scale(1.0);
            filter: drop-shadow(0 0 8px rgba(34,211,238,0.5));
            opacity: 0.85;
          }
        }

        /* Ambient Chest Glow */
        @keyframes mnx-hero-chest-glow {
          0%, 48%, 100% {
            opacity: 0.25;
            transform: translate(-50%, -50%) scale(0.95);
          }
          10%, 32% {
            opacity: 0.85;
            transform: translate(-50%, -50%) scale(1.35);
          }
        }

        /* Laser Scan Sweep */
        @keyframes mnx-hero-laser {
          0% {
            top: 14%;
            opacity: 0;
          }
          12% {
            opacity: 0.9;
          }
          88% {
            opacity: 0.9;
          }
          100% {
            top: 86%;
            opacity: 0;
          }
        }

        /* Live ECG Pulse Dash Animation */
        @keyframes mnx-hero-ecg {
          0% {
            stroke-dashoffset: 400;
          }
          100% {
            stroke-dashoffset: 0;
          }
        }

        /* Floating HUD Sway */
        @keyframes mnx-hero-float-1 {
          0%, 100% {
            transform: translateY(0px) rotate(0deg);
          }
          50% {
            transform: translateY(-8px) rotate(0.5deg);
          }
        }

        @keyframes mnx-hero-float-2 {
          0%, 100% {
            transform: translateY(0px) rotate(0deg);
          }
          50% {
            transform: translateY(8px) rotate(-0.5deg);
          }
        }

        @keyframes mnx-hero-particle-rise {
          0% {
            transform: translateY(0) scale(0.8);
            opacity: 0;
          }
          20% {
            opacity: 0.85;
          }
          80% {
            opacity: 0.85;
          }
          100% {
            transform: translateY(-160px) scale(1.2);
            opacity: 0;
          }
        }

        .mnx-hero-heart-beat {
          animation: mnx-hero-heart-bump 1.35s ease-in-out infinite;
          will-change: transform, filter, opacity;
        }

        .mnx-hero-ripple-1 {
          animation: mnx-hero-shockwave 1.35s cubic-bezier(0.15, 0.85, 0.35, 1) infinite;
          will-change: transform, opacity;
        }

        .mnx-hero-ripple-2 {
          animation: mnx-hero-shockwave 1.35s cubic-bezier(0.15, 0.85, 0.35, 1) infinite;
          animation-delay: 0.22s;
          will-change: transform, opacity;
        }

        .mnx-hero-flare {
          animation: mnx-hero-chest-glow 1.35s ease-in-out infinite;
          will-change: transform, opacity;
        }

        .mnx-hero-scanner {
          animation: mnx-hero-laser 3.6s ease-in-out infinite;
          will-change: top, opacity;
        }

        .mnx-hero-ecg-path {
          stroke-dasharray: 400;
          animation: mnx-hero-ecg 2.8s linear infinite;
        }

        .mnx-hero-hud-card-1 {
          animation: mnx-hero-float-1 5s ease-in-out infinite;
        }

        .mnx-hero-hud-card-2 {
          animation: mnx-hero-float-2 6s ease-in-out infinite;
        }
      `}</style>

      {/* ── Background Radial Glow Behind Hologram ── */}
      <div className="pointer-events-none absolute inset-0 -z-10 flex items-center justify-center">
        <div className="h-[360px] w-[360px] rounded-full bg-gradient-to-tr from-cyan-400/20 via-sky-300/25 to-blue-500/15 blur-3xl sm:h-[460px] sm:w-[460px]" />
        <div className="absolute h-[260px] w-[260px] rounded-full bg-cyan-300/20 blur-2xl" />
      </div>

      {/* ── Main Holographic Torso Stage ── */}
      <div className="relative flex h-[480px] w-full items-center justify-center sm:h-[560px]">
        {/* Holographic Torso Image */}
        <div className="relative h-full w-full max-w-[420px] transition-transform duration-700 hover:scale-[1.02]">
          <Image
            src="/images/hologram-transparent.webp"
            alt="MediNexus AI Holographic Human Torso"
            fill
            priority
            className="object-contain drop-shadow-[0_0_25px_rgba(34,211,238,0.35)] drop-shadow-[0_0_50px_rgba(14,165,233,0.2)]"
            sizes="(max-width: 768px) 100vw, 420px"
          />

          {/* ── Anatomical Glowing Heart (Zero Red Circles, Realistic Cyan Cardiac Pumping) ── */}
          <div className="absolute left-[54.5%] top-[39.5%] z-20">
            {/* Ambient Chest Illumination Flare (pure cyan/sky glow) */}
            <div className="mnx-hero-flare absolute left-0 top-0 h-36 w-36 -translate-x-1/2 -translate-y-1/2 rounded-full bg-cyan-400/20 blur-xl" />

            {/* Core Lub-Dub Beating Anatomical Heart */}
            <div className="mnx-hero-heart-beat absolute left-0 top-0 flex items-center justify-center">
              {/* Outer Cyan Coronary Halo */}
              <div className="h-12 w-12 rounded-full bg-cyan-400/25 blur-sm" />

              {/* Glowing Anatomical Heart SVG Model */}
              <svg
                viewBox="0 0 100 100"
                className="absolute h-12 w-12 overflow-visible drop-shadow-[0_0_14px_rgba(34,211,238,0.9)]"
              >
                <defs>
                  <radialGradient id="heroCardiacGrad" cx="50%" cy="50%" r="50%">
                    <stop offset="0%" stopColor="#E0F2FE" stopOpacity="0.95" />
                    <stop offset="40%" stopColor="#22D3EE" stopOpacity="0.8" />
                    <stop offset="85%" stopColor="#0284C7" stopOpacity="0.6" />
                    <stop offset="100%" stopColor="#0369A1" stopOpacity="0.3" />
                  </radialGradient>
                </defs>
                {/* Superior Vena Cava & Aorta Arches */}
                <path
                  d="M44 20 C44 10, 50 6, 56 6 C62 6, 66 12, 64 22"
                  stroke="#38BDF8"
                  strokeWidth="3.2"
                  fill="none"
                  strokeLinecap="round"
                />
                <path
                  d="M38 22 C36 14, 34 12, 30 12"
                  stroke="#0EA5E9"
                  strokeWidth="2.8"
                  fill="none"
                  strokeLinecap="round"
                />
                {/* Cardiac Chambers (Ventricles & Atria) */}
                <path
                  d="M34 24 C24 22, 18 30, 20 40 C22 52, 34 66, 46 72 C56 66, 68 50, 66 36 C64 26, 54 24, 48 28 C44 32, 40 32, 36 24 Z"
                  fill="url(#heroCardiacGrad)"
                  stroke="#67E8F9"
                  strokeWidth="2"
                  strokeLinejoin="round"
                />
                {/* Coronary Conduction Arteries */}
                <path
                  d="M44 30 Q40 43 46 56 M46 40 Q50 46 54 50 M38 44 Q34 48 32 54"
                  stroke="#FFFFFF"
                  strokeWidth="1.2"
                  strokeLinecap="round"
                  opacity="0.9"
                />
                {/* Sinoatrial Pacemaker Spark */}
                <circle cx="36" cy="28" r="2.5" fill="#FFFFFF" />
              </svg>
            </div>
          </div>

          {/* ── Traversing Laser Scan Beam ── */}
          <div className="mnx-hero-scanner pointer-events-none absolute left-[12%] right-[12%] z-15">
            <div className="h-7 w-full bg-gradient-to-t from-cyan-400/20 via-cyan-400/5 to-transparent blur-[1px]" />
            <div className="h-[2px] w-full bg-gradient-to-r from-transparent via-cyan-400 to-transparent shadow-[0_0_12px_#22D3EE,0_0_24px_#38BDF8]" />
          </div>

          {/* ── Subtle Live ECG Waveform Overlay ── */}
          <div className="pointer-events-none absolute bottom-[18%] left-[8%] right-[8%] z-20">
            <svg
              viewBox="0 0 400 40"
              className="h-8 w-full overflow-visible opacity-90"
              preserveAspectRatio="none"
            >
              <defs>
                <linearGradient id="heroEcgGrad" x1="0%" y1="0%" x2="100%" y2="0%">
                  <stop offset="0%" stopColor="#0EA5E9" stopOpacity="0.2" />
                  <stop offset="50%" stopColor="#06B6D4" stopOpacity="0.95" />
                  <stop offset="100%" stopColor="#38BDF8" stopOpacity="0.3" />
                </linearGradient>
              </defs>
              <path
                d="M0,20 L60,20 L68,16 L74,22 L80,20 L90,20 L96,4 L104,34 L110,14 L116,22 L122,20 L140,20 L148,16 L156,20 L200,20 L208,16 L214,22 L220,20 L230,20 L236,4 L244,34 L250,14 L256,22 L262,20 L280,20 L288,16 L296,20 L400,20"
                fill="none"
                stroke="url(#heroEcgGrad)"
                strokeWidth="2.2"
                strokeLinecap="round"
                strokeLinejoin="round"
                className="mnx-hero-ecg-path"
              />
            </svg>
          </div>
        </div>

        {/* ── Floating Medical HUD Element 1: Vitals Telemetry (Top Left) ── */}
        <div className="mnx-hero-hud-card-1 absolute -left-2 top-8 z-30 max-w-[210px] rounded-[22px] border border-white/95 bg-white/90 p-3.5 shadow-[0_16px_40px_-10px_rgba(2,11,29,0.12)] backdrop-blur-xl sm:-left-6 sm:top-12">
          <div className="flex items-center justify-between gap-2">
            <span className="flex items-center gap-1.5 text-[10px] font-bold uppercase tracking-wider text-[#0284C7]">
              <span className="h-2 w-2 rounded-full bg-emerald-500 shadow-[0_0_8px_#10B981]" />
              Telemetry
            </span>
            <span className="rounded-full bg-sky-50 px-2 py-0.5 text-[9px] font-semibold text-sky-700">
              Live
            </span>
          </div>

          <div className="mt-2.5 flex items-baseline gap-2">
            <div className="flex h-7 w-7 items-center justify-center rounded-xl bg-rose-50 text-rose-500 shadow-sm">
              <Heart className="h-4 w-4 fill-rose-500 text-rose-500" />
            </div>
            <div>
              <div className="flex items-baseline gap-1">
                <span className="text-xl font-black tracking-tight text-slate-900">72</span>
                <span className="text-[10px] font-bold uppercase text-slate-400">BPM</span>
              </div>
              <p className="text-[10px] font-medium text-slate-500">Sinus Rhythm · Normal</p>
            </div>
          </div>

          <div className="mt-2.5 flex items-center justify-between border-t border-slate-100 pt-2 text-[10px] text-slate-600">
            <span>SpO2 Oxygen</span>
            <span className="font-bold text-cyan-600">99%</span>
          </div>
        </div>

        {/* ── Floating Medical HUD Element 2: AI Clinical Intelligence (Bottom Right) ── */}
        <div className="mnx-hero-hud-card-2 absolute -right-2 bottom-6 z-30 max-w-[220px] rounded-[22px] border border-white/95 bg-white/90 p-3.5 shadow-[0_16px_40px_-10px_rgba(2,11,29,0.12)] backdrop-blur-xl sm:-right-4 sm:bottom-10">
          <div className="flex items-center justify-between gap-2">
            <span className="flex items-center gap-1.5 text-[10px] font-bold uppercase tracking-wider text-cyan-600">
              <Activity className="h-3.5 w-3.5" />
              Digital Twin
            </span>
            <span className="rounded-full bg-emerald-50 px-2 py-0.5 text-[9px] font-bold text-emerald-700">
              Optimal
            </span>
          </div>

          <div className="mt-2.5">
            <div className="flex items-center justify-between text-xs">
              <span className="font-bold text-slate-800">Biometric Sync</span>
              <span className="font-black text-slate-900">99.8%</span>
            </div>
            {/* Visual Progress Bar */}
            <div className="mt-1.5 h-1.5 w-full overflow-hidden rounded-full bg-slate-100">
              <div className="h-full w-[99.8%] rounded-full bg-gradient-to-r from-[#0284C7] via-[#06B6D4] to-emerald-400 shadow-[0_0_8px_#22D3EE]" />
            </div>
          </div>

          <div className="mt-2.5 flex items-center gap-1.5 text-[10px] font-medium text-slate-500">
            <ShieldCheck className="h-3 w-3 text-[#0284C7]" />
            <span>Encrypted Longitudinal Audit</span>
          </div>
        </div>

        {/* ── Floating Status Pill (Top Right) ── */}
        <div className="absolute right-0 top-2 z-30 hidden rounded-full border border-white/90 bg-white/80 px-3 py-1 shadow-sm backdrop-blur-md sm:inline-flex items-center gap-2">
          <span className="relative flex h-2 w-2">
            <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-cyan-400 opacity-75" />
            <span className="relative inline-flex h-2 w-2 rounded-full bg-cyan-500" />
          </span>
          <span className="text-[10px] font-bold uppercase tracking-wider text-slate-700">
            Holographic HUD Active
          </span>
        </div>
      </div>
    </div>
  );
}
