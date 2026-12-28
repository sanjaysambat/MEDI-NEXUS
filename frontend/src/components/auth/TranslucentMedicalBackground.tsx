"use client";

import Image from "next/image";
import React from "react";

export function TranslucentMedicalBackground({
  children,
}: {
  children?: React.ReactNode;
}) {
  return (
    <div className="relative min-h-screen w-full overflow-x-hidden bg-[#020817] text-slate-100 selection:bg-cyan-500 selection:text-white">
      {/* ── CSS KEYFRAME ANIMATIONS FOR HYPER-ADVANCED 60FPS MOTION & LIVING MEDICAL AMBIENCE ── */}
      <style>{`
        /* ── 1. Anatomical Cardiac Heartbeat Pulse Aura (Living Dual-Beat Ventricular Rhythm) ── */
        @keyframes mnx-cardiac-pulse {
          0% {
            transform: translate(-50%, -50%) scale(0.92);
            opacity: 0.35;
            filter: drop-shadow(0 0 16px rgba(0, 229, 255, 0.45));
          }
          14% {
            transform: translate(-50%, -50%) scale(1.22);
            opacity: 0.90;
            filter: drop-shadow(0 0 50px rgba(0, 229, 255, 0.95)) drop-shadow(0 0 28px rgba(255, 140, 50, 0.70));
          }
          26% {
            transform: translate(-50%, -50%) scale(1.04);
            opacity: 0.55;
            filter: drop-shadow(0 0 28px rgba(0, 229, 255, 0.55));
          }
          40% {
            transform: translate(-50%, -50%) scale(1.28);
            opacity: 1.0;
            filter: drop-shadow(0 0 60px rgba(0, 229, 255, 1.0)) drop-shadow(0 0 38px rgba(255, 120, 30, 0.85));
          }
          60% {
            transform: translate(-50%, -50%) scale(0.92);
            opacity: 0.35;
            filter: drop-shadow(0 0 16px rgba(0, 229, 255, 0.45));
          }
          100% {
            transform: translate(-50%, -50%) scale(0.92);
            opacity: 0.35;
            filter: drop-shadow(0 0 16px rgba(0, 229, 255, 0.45));
          }
        }
        @media (prefers-reduced-motion: no-preference) {
          .mnx-cardiac-heartbeat {
            animation: mnx-cardiac-pulse 3.6s cubic-bezier(0.4, 0, 0.2, 1) infinite;
          }
        }

        /* ── 2. Pulmonary Respiratory Breathing Motion (Lung Wireframe Telemetry) ── */
        @keyframes mnx-pulmonary-expansion {
          0%, 100% {
            transform: translate(-50%, -50%) scale(0.96);
            opacity: 0.20;
          }
          50% {
            transform: translate(-50%, -50%) scale(1.08);
            opacity: 0.65;
            filter: drop-shadow(0 0 24px rgba(0, 212, 255, 0.75));
          }
        }
        @media (prefers-reduced-motion: no-preference) {
          .mnx-lung-breath {
            animation: mnx-pulmonary-expansion 4.2s ease-in-out infinite;
          }
        }

        /* ── 3. Neural Brain Telemetry Synaptic Pulses ── */
        @keyframes mnx-brain-fire {
          0%, 100% {
            opacity: 0.15;
            transform: translate(-50%, -50%) scale(0.95);
          }
          30% {
            opacity: 0.75;
            transform: translate(-50%, -50%) scale(1.06);
            filter: drop-shadow(0 0 18px rgba(0, 229, 255, 0.85));
          }
          38% {
            opacity: 0.35;
            transform: translate(-50%, -50%) scale(0.98);
          }
          46% {
            opacity: 0.85;
            transform: translate(-50%, -50%) scale(1.08);
            filter: drop-shadow(0 0 22px rgba(0, 229, 255, 0.95));
          }
        }
        @media (prefers-reduced-motion: no-preference) {
          .mnx-brain-synapse {
            animation: mnx-brain-fire 5.0s ease-in-out infinite;
          }
        }

        /* ── 4. Full-Body Biometric Scan Line Over Digital Twin ── */
        @keyframes mnx-twin-scan {
          0% {
            top: 20%;
            opacity: 0;
          }
          15% {
            opacity: 0.85;
          }
          85% {
            opacity: 0.85;
          }
          100% {
            top: 66%;
            opacity: 0;
          }
        }
        @media (prefers-reduced-motion: no-preference) {
          .mnx-twin-scanline {
            animation: mnx-twin-scan 4.8s cubic-bezier(0.4, 0, 0.2, 1) infinite;
          }
        }

        /* ── 5. DNA Double Helix 3D Continuous Rotating Spiral Wave ── */
        @keyframes mnx-dna-spiral {
          0% {
            transform: rotateY(0deg) scale(1);
            opacity: 0.95;
          }
          25% {
            transform: rotateY(90deg) scale(0.55);
            opacity: 0.40;
          }
          50% {
            transform: rotateY(180deg) scale(0.95);
            opacity: 0.90;
          }
          75% {
            transform: rotateY(270deg) scale(0.55);
            opacity: 0.40;
          }
          100% {
            transform: rotateY(360deg) scale(1);
            opacity: 0.95;
          }
        }
        @media (prefers-reduced-motion: no-preference) {
          .mnx-dna-spiral {
            animation: mnx-dna-spiral 3.6s ease-in-out infinite;
            transform-style: preserve-3d;
          }
        }

        /* ── DNA Helix Bio-Energy Scanner Sweep Beam ── */
        @keyframes mnx-dna-beam-sweep {
          0% {
            transform: translateY(-20px);
            opacity: 0.25;
          }
          50% {
            opacity: 0.90;
          }
          100% {
            transform: translateY(86vh);
            opacity: 0.25;
          }
        }
        @media (prefers-reduced-motion: no-preference) {
          .mnx-dna-beam-scan {
            animation: mnx-dna-beam-sweep 4.2s ease-in-out infinite alternate;
          }
        }

        /* ── DNA Helix Rising Light Sparkles ── */
        @keyframes mnx-dna-sparkle {
          0% {
            transform: translate3d(0, 25px, 0) scale(0.7);
            opacity: 0;
          }
          25% {
            opacity: 0.95;
          }
          75% {
            opacity: 0.95;
          }
          100% {
            transform: translate3d(var(--dna-x, 8px), -200px, 0) scale(1.1);
            opacity: 0;
          }
        }
        @media (prefers-reduced-motion: no-preference) {
          .mnx-dna-spark {
            animation: mnx-dna-sparkle var(--dna-dur, 6.5s) ease-in-out infinite;
          }
        }

        /* ── 6. Active Flowing Cyber Wave Ribbons (Smooth 60FPS Moving Motion) ── */
        @keyframes mnx-wave-flow-left {
          0% {
            transform: translate3d(0, 0, 0);
          }
          100% {
            transform: translate3d(-1200px, 0, 0);
          }
        }
        @keyframes mnx-wave-flow-right {
          0% {
            transform: translate3d(-1200px, 0, 0);
          }
          100% {
            transform: translate3d(0, 0, 0);
          }
        }
        @keyframes mnx-wave-undulate {
          0%, 100% {
            transform: translateY(0px) scaleY(1);
          }
          50% {
            transform: translateY(-16px) scaleY(1.12);
          }
        }
        @media (prefers-reduced-motion: no-preference) {
          .mnx-wave-stream-1 {
            animation: mnx-wave-flow-left 11s linear infinite;
          }
          .mnx-wave-stream-2 {
            animation: mnx-wave-flow-right 8.5s linear infinite;
          }
          .mnx-wave-stream-3 {
            animation: mnx-wave-flow-left 15s linear infinite;
          }
          .mnx-wave-container-undulate {
            animation: mnx-wave-undulate 5s ease-in-out infinite;
          }
        }

        /* ── 7. Floating Bioluminescent Cyan Particles ── */
        @keyframes mnx-fluid-particle {
          0% {
            transform: translate3d(0, 0, 0) scale(0.8);
            opacity: 0;
          }
          20% {
            opacity: var(--p-op, 0.85);
          }
          80% {
            opacity: var(--p-op, 0.85);
          }
          100% {
            transform: translate3d(var(--p-x, 20px), var(--p-y, -260px), 0) scale(1.2);
            opacity: 0;
          }
        }
        @media (prefers-reduced-motion: no-preference) {
          .mnx-fluid-dot {
            animation: mnx-fluid-particle var(--p-dur, 9s) ease-in-out infinite;
          }
        }

        /* ── 8. Wave Light Pulse Shimmer ── */
        @keyframes mnx-wave-sweep {
          0%, 100% {
            opacity: 0.35;
          }
          50% {
            opacity: 0.85;
          }
        }
        @media (prefers-reduced-motion: no-preference) {
          .mnx-wave-light {
            animation: mnx-wave-sweep 4.2s ease-in-out infinite;
          }
        }

        /* ── 9. STRICT BROWSER AUTOFILL OVERRIDE (Chrome, Edge, Safari, Firefox) ── */
        input:-webkit-autofill,
        input:-webkit-autofill:hover, 
        input:-webkit-autofill:focus,
        input:-webkit-autofill:active {
          -webkit-text-fill-color: #ffffff !important;
          -webkit-box-shadow: 0 0 0px 1000px #071630 inset !important;
          box-shadow: 0 0 0px 1000px #071630 inset !important;
          caret-color: #ffffff !important;
          transition: background-color 5000s ease-in-out 0s !important;
        }
        input:autofill,
        input:-moz-autofill {
          background-color: #071630 !important;
          color: #ffffff !important;
          filter: none !important;
          box-shadow: 0 0 0px 1000px #071630 inset !important;
        }
      `}</style>

      {/* ── FULLSCREEN PANORAMIC ARTWORK (100% Pristine Display Matching Laptop Photo) ── */}
      <div
        className="pointer-events-none fixed inset-0 z-0 overflow-hidden"
        aria-hidden="true"
      >
        <Image
          src="/images/medinexus-panoramic-bg.png"
          alt="MediNexus AI Connected Healthcare Intelligence"
          fill
          priority
          unoptimized
          className="object-cover object-left lg:object-center"
          sizes="100vw"
        />

        {/* ── 1. Dynamic Holographic Heartbeat Pulse Glow over Anatomical Heart (X=38.5%, Y=42.5%) ── */}
        <div
          className="mnx-cardiac-heartbeat pointer-events-none absolute hidden lg:block rounded-full mix-blend-screen"
          style={{
            left: "38.5%",
            top: "42.5%",
            width: "150px",
            height: "150px",
            background:
              "radial-gradient(circle, rgba(0,229,255,0.85) 0%, rgba(255,140,50,0.55) 45%, rgba(0,212,255,0.2) 70%, transparent 100%)",
          }}
        />

        {/* ── 2. Pulmonary Respiratory Breathing Glow over Lung Telemetry (X=48%, Y=40%) ── */}
        <div
          className="mnx-lung-breath pointer-events-none absolute hidden lg:block rounded-full mix-blend-screen"
          style={{
            left: "48%",
            top: "40%",
            width: "110px",
            height: "110px",
            background:
              "radial-gradient(circle, rgba(0,229,255,0.65) 0%, rgba(56,189,248,0.25) 50%, transparent 100%)",
          }}
        />

        {/* ── 3. Neural Synapse Firing Glow over Brain Hologram (X=47%, Y=27%) ── */}
        <div
          className="mnx-brain-synapse pointer-events-none absolute hidden lg:block rounded-full mix-blend-screen"
          style={{
            left: "47%",
            top: "27%",
            width: "90px",
            height: "90px",
            background:
              "radial-gradient(circle, rgba(0,229,255,0.7) 0%, rgba(0,166,255,0.3) 50%, transparent 100%)",
          }}
        />

        {/* ── 4. Full-Body Biometric Scan Line Sweeping over Digital Twin ── */}
        <div
          className="mnx-twin-scanline pointer-events-none absolute hidden lg:block"
          style={{
            left: "28%",
            width: "22%",
            height: "2px",
            background:
              "linear-gradient(90deg, transparent, rgba(0,229,255,0.85) 20%, #ffffff 50%, rgba(0,229,255,0.85) 80%, transparent)",
            boxShadow: "0 0 14px #00e5ff, 0 0 28px rgba(0,229,255,0.4)",
          }}
        />

        {/* ── 5. Active 3D Rotating DNA Double Helix Motion Overlay (Centered over Left Helix at X=4vw-16vw) ── */}
        <div
          className="pointer-events-none absolute hidden lg:flex flex-col justify-between"
          style={{
            left: "4.5vw",
            top: "2vh",
            width: "180px",
            height: "95vh",
            perspective: "900px",
          }}
        >
          {/* Scanning Bio-Energy Laser Beam traveling up and down the helix */}
          <div className="mnx-dna-beam-scan absolute left-0 right-0 h-36 pointer-events-none bg-gradient-to-b from-transparent via-cyan-400/50 to-transparent blur-md" />

          {/* 20 Rotating 3D Base-Pair Rungs with Staggered Delays for Continuous Spiral Wave */}
          {Array.from({ length: 20 }).map((_, idx) => (
            <div
              key={`dna-rung-${idx}`}
              className="mnx-dna-spiral relative flex items-center justify-between w-full h-4"
              style={{
                animationDelay: `${-idx * 0.18}s`,
              }}
            >
              {/* Left Nucleotide Node */}
              <div className="h-3 w-3 rounded-full bg-cyan-300 shadow-[0_0_14px_#00e5ff]" />
              {/* Hydrogen Bond Connecting Rung */}
              <div className="h-[2px] flex-1 mx-2 bg-gradient-to-r from-cyan-400 via-white/70 to-sky-400 shadow-[0_0_10px_#00e5ff]" />
              {/* Right Nucleotide Node */}
              <div className="h-3 w-3 rounded-full bg-sky-300 shadow-[0_0_14px_#00a6ff]" />
            </div>
          ))}
        </div>

        {/* Ascending DNA Bio-Energy Light Sparkles on Left Helix */}
        <div className="pointer-events-none absolute inset-0 hidden lg:block">
          {[
            { left: "5.5%", bottom: "25%", size: 3.5, dur: "5.5s", x: "10px" },
            { left: "8.5%", bottom: "35%", size: 3, dur: "7.0s", x: "-8px" },
            { left: "6.2%", bottom: "45%", size: 3.5, dur: "5.0s", x: "12px" },
            { left: "10.2%", bottom: "55%", size: 3, dur: "7.5s", x: "-10px" },
            { left: "7.8%", bottom: "65%", size: 3.5, dur: "6.0s", x: "8px" },
            { left: "11.5%", bottom: "75%", size: 2.5, dur: "8.0s", x: "-6px" },
          ].map((s, idx) => (
            <div
              key={`dna-${idx}`}
              className="mnx-dna-spark absolute rounded-full bg-cyan-200 shadow-[0_0_12px_#00e5ff]"
              style={
                {
                  left: s.left,
                  bottom: s.bottom,
                  width: `${s.size}px`,
                  height: `${s.size}px`,
                  "--dna-dur": s.dur,
                  "--dna-x": s.x,
                } as React.CSSProperties
              }
            />
          ))}
        </div>

        {/* ── 6. Active Flowing Cyber Wave Ribbons (Smooth 60FPS Moving Motion Across Screen) ── */}
        <div className="pointer-events-none absolute bottom-0 left-0 right-0 h-64 lg:h-72 overflow-hidden">
          <div className="mnx-wave-container-undulate relative h-full w-full">
            {/* Wave Stream 1: Electric Cyan Sine Wave Flowing Left to Right */}
            <div className="mnx-wave-stream-1 absolute bottom-6 left-0 w-[2400px] h-40 flex">
              <svg viewBox="0 0 2400 160" className="h-full w-full overflow-visible" preserveAspectRatio="none">
                <path
                  d="M 0,100 Q 150,40 300,100 T 600,100 T 900,100 T 1200,100 T 1500,100 T 1800,100 T 2100,100 T 2400,100"
                  fill="none"
                  stroke="#00e5ff"
                  strokeWidth="3.2"
                  className="drop-shadow-[0_0_18px_#00e5ff]"
                  opacity="0.85"
                />
              </svg>
            </div>

            {/* Wave Stream 2: Golden / Amber Laser Filament Wave Flowing */}
            <div className="mnx-wave-stream-2 absolute bottom-12 left-0 w-[2400px] h-40 flex">
              <svg viewBox="0 0 2400 160" className="h-full w-full overflow-visible" preserveAspectRatio="none">
                <path
                  d="M 0,115 Q 200,55 400,115 T 800,115 T 1200,115 T 1600,115 T 2000,115 T 2400,115"
                  fill="none"
                  stroke="#ffaa22"
                  strokeWidth="2.5"
                  className="drop-shadow-[0_0_14px_#ff8800]"
                  opacity="0.80"
                />
              </svg>
            </div>

            {/* Wave Stream 3: High-Frequency Sky-Blue Telemetry Filament */}
            <div className="mnx-wave-stream-3 absolute bottom-2 left-0 w-[2400px] h-40 flex">
              <svg viewBox="0 0 2400 160" className="h-full w-full overflow-visible" preserveAspectRatio="none">
                <path
                  d="M 0,85 Q 120,135 240,85 T 480,85 T 720,85 T 960,85 T 1200,85 T 1440,85 T 1680,85 T 1920,85 T 2160,85 T 2400,85"
                  fill="none"
                  stroke="#38bdf8"
                  strokeWidth="2"
                  className="drop-shadow-[0_0_10px_#0284c7]"
                  opacity="0.70"
                />
              </svg>
            </div>
          </div>

          {/* Ambient Wave Shimmer Across Lower Undulating Ribbons */}
          <div className="mnx-wave-light absolute bottom-0 left-0 right-0 h-44 bg-gradient-to-t from-cyan-500/15 via-cyan-400/5 to-transparent pointer-events-none" />
        </div>

        {/* ── 7. Floating Bioluminescent Cyan Particles ── */}
        <div className="pointer-events-none absolute inset-0 hidden lg:block">
          {[
            { left: "18%", bottom: "20%", size: 3.5, dur: "8s", x: "15px", y: "-240px", op: 0.85 },
            { left: "24%", bottom: "28%", size: 2.5, dur: "11s", x: "-12px", y: "-280px", op: 0.75 },
            { left: "30%", bottom: "16%", size: 3, dur: "7s", x: "10px", y: "-210px", op: 0.85 },
            { left: "44%", bottom: "22%", size: 2.5, dur: "10s", x: "-14px", y: "-260px", op: 0.75 },
            { left: "48%", bottom: "18%", size: 3.5, dur: "9s", x: "12px", y: "-230px", op: 0.8 },
            { left: "54%", bottom: "24%", size: 2.5, dur: "8.5s", x: "-10px", y: "-250px", op: 0.65 },
          ].map((p, i) => (
            <div
              key={`part-${i}`}
              className="mnx-fluid-dot absolute rounded-full bg-cyan-300 shadow-[0_0_10px_#00e5ff]"
              style={
                {
                  left: p.left,
                  bottom: p.bottom,
                  width: `${p.size}px`,
                  height: `${p.size}px`,
                  "--p-dur": p.dur,
                  "--p-x": p.x,
                  "--p-y": p.y,
                  "--p-op": p.op,
                } as React.CSSProperties
              }
            />
          ))}
        </div>
      </div>

      {/* ── FOREGROUND CONTAINER (Card positioned at exactly 14.2vw from right matching frosted panel) ── */}
      <div className="relative z-10 flex min-h-screen w-full items-center justify-center p-4 sm:p-6 lg:justify-end lg:pr-[14.2vw] xl:pr-[14.5vw] py-6 sm:py-8">
        {children}
      </div>
    </div>
  );
}
