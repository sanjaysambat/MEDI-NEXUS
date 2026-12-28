"use client";

import React, { useEffect, useRef } from "react";
import { motion } from "framer-motion";
import {
  Activity,
  Building2,
  Lock,
  Moon,
  ShieldCheck,
  Sparkles,
  Sun,
} from "lucide-react";

export type LoginTheme = "light" | "dark";

export interface RoleAccentPalette {
  id: string;
  label: string;
  purpose: string;
  primary: string;
  secondary: string;
  glowLight: string;
  glowDark: string;
  pillText: string;
}

export function MediNexusBrandMark({ className = "h-8 w-10" }: { className?: string }) {
  return (
    <svg viewBox="0 0 64 48" fill="none" className={className} aria-hidden="true">
      <defs>
        <linearGradient id="mnxPrecisionBrandGrad" x1="0%" y1="100%" x2="100%" y2="0%">
          <stop offset="0%" stopColor="#0284c7" />
          <stop offset="50%" stopColor="#4f46e5" />
          <stop offset="100%" stopColor="#06b6d4" />
        </linearGradient>
      </defs>
      <path
        d="M9 40V12L25.5 29.5C27.5 31.6 30.8 31.6 32.8 29.5L49 12V40"
        stroke="url(#mnxPrecisionBrandGrad)"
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
        opacity="0.9"
      />
    </svg>
  );
}

/**
 * Interactive 60fps high-DPI HTML5 Canvas rendering a crisp 3D double-helix neural lattice
 * + subtle mouse parallax + smooth PQRST clinical pulse trace without any raster textures.
 */
function InteractiveClinicalCanvas({
  isDark,
  accentPrimary,
  accentSecondary,
}: {
  isDark: boolean;
  accentPrimary: string;
  accentSecondary: string;
}) {
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const pointerRef = useRef({ targetX: 0, targetY: 0, x: 0, y: 0 });
  const colorsRef = useRef({ primary: accentPrimary, secondary: accentSecondary, isDark });

  colorsRef.current = { primary: accentPrimary, secondary: accentSecondary, isDark };

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    const prefersReducedMotion =
      typeof window !== "undefined" &&
      window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;

    let frameId = 0;
    let width = 0;
    let height = 0;

    const resize = () => {
      const rect = canvas.getBoundingClientRect();
      const dpr = Math.min(window.devicePixelRatio || 1, 2);
      width = Math.max(320, rect.width);
      height = Math.max(260, rect.height);
      canvas.width = Math.floor(width * dpr);
      canvas.height = Math.floor(height * dpr);
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    };

    resize();
    window.addEventListener("resize", resize);

    const onPointerMove = (e: PointerEvent) => {
      const rect = canvas.getBoundingClientRect();
      if (!rect.width || !rect.height) return;
      const nx = ((e.clientX - rect.left) / rect.width - 0.5) * 2;
      const ny = ((e.clientY - rect.top) / rect.height - 0.5) * 2;
      pointerRef.current.targetX = Math.max(-1, Math.min(1, nx));
      pointerRef.current.targetY = Math.max(-1, Math.min(1, ny));
    };

    const onPointerLeave = () => {
      pointerRef.current.targetX = 0;
      pointerRef.current.targetY = 0;
    };

    window.addEventListener("pointermove", onPointerMove, { passive: true });
    window.addEventListener("pointerleave", onPointerLeave, { passive: true });

    let t = 0;

    // Static orbital nodes cleanly distributed for neural mesh ambiance
    const meshNodes = Array.from({ length: 18 }, (_, i) => ({
      angle: (i / 18) * Math.PI * 2,
      radiusScale: 0.28 + ((i * 37) % 19) * 0.014,
      speed: (i % 2 === 0 ? 1 : -1) * (0.002 + (i % 5) * 0.0006),
      size: 1.6 + (i % 3) * 0.9,
      phase: i * 0.7,
    }));

    const drawFrame = () => {
      const { primary, secondary, isDark: dark } = colorsRef.current;

      // Smooth pointer parallax damping
      pointerRef.current.x += (pointerRef.current.targetX - pointerRef.current.x) * 0.06;
      pointerRef.current.y += (pointerRef.current.targetY - pointerRef.current.y) * 0.06;

      const px = pointerRef.current.x * 16;
      const py = pointerRef.current.y * 12;

      ctx.clearRect(0, 0, width, height);

      const cx = width * 0.5 + px;
      const cy = height * 0.48 + py;

      // 1. Concentric Precision Telemetry Rings
      for (let rIdx = 0; rIdx < 3; rIdx++) {
        const radius = Math.min(width, height) * (0.24 + rIdx * 0.11);
        ctx.beginPath();
        ctx.arc(cx, cy, radius, 0, Math.PI * 2);
        ctx.strokeStyle = dark
          ? `rgba(148, 163, 184, ${0.12 - rIdx * 0.03})`
          : `rgba(15, 23, 42, ${0.065 - rIdx * 0.015})`;
        ctx.lineWidth = 1;
        ctx.setLineDash(rIdx === 1 ? [4, 6] : []);
        ctx.stroke();
      }
      ctx.setLineDash([]);

      // 2. Neural Lattice Constellation Connections
      const nodeCoords = meshNodes.map((n) => {
        const a = n.angle + t * n.speed * 18;
        const rx = Math.min(width, height) * n.radiusScale;
        const ry = rx * 0.68;
        return {
          x: cx + Math.cos(a) * rx + px * (n.radiusScale * 1.4),
          y: cy + Math.sin(a) * ry + py * (n.radiusScale * 1.4),
          size: n.size,
          alpha: 0.45 + 0.35 * Math.sin(t * 0.03 + n.phase),
        };
      });

      for (let i = 0; i < nodeCoords.length; i++) {
        const a = nodeCoords[i];
        const b = nodeCoords[(i + 1) % nodeCoords.length];
        const c = nodeCoords[(i + 4) % nodeCoords.length];

        ctx.beginPath();
        ctx.moveTo(a.x, a.y);
        ctx.lineTo(b.x, b.y);
        ctx.strokeStyle = dark ? "rgba(148, 163, 184, 0.12)" : "rgba(51, 65, 85, 0.08)";
        ctx.lineWidth = 0.85;
        ctx.stroke();

        ctx.beginPath();
        ctx.moveTo(a.x, a.y);
        ctx.lineTo(c.x, c.y);
        ctx.strokeStyle = dark ? `${primary}24` : `${primary}1a`;
        ctx.lineWidth = 0.75;
        ctx.stroke();
      }

      for (const n of nodeCoords) {
        ctx.beginPath();
        ctx.arc(n.x, n.y, n.size, 0, Math.PI * 2);
        ctx.fillStyle = primary;
        ctx.globalAlpha = n.alpha;
        ctx.fill();
      }
      ctx.globalAlpha = 1;

      // 3. Rotating 3D Tilted DNA Double Helix Vector Ribbon
      const helixCount = 26;
      const helixSpan = width * 0.66;
      const helixStartX = cx - helixSpan * 0.5;
      const tiltAngle = -0.18 + pointerRef.current.y * 0.05;

      const strandA: Array<{ x: number; y: number; z: number }> = [];
      const strandB: Array<{ x: number; y: number; z: number }> = [];

      for (let i = 0; i < helixCount; i++) {
        const progress = i / (helixCount - 1);
        const localX = (progress - 0.5) * helixSpan;
        const phase = progress * Math.PI * 3.1 - t * 0.028;
        const amp = Math.min(height * 0.145, 52);

        const y1 = Math.sin(phase) * amp;
        const z1 = Math.cos(phase);
        const y2 = Math.sin(phase + Math.PI) * amp;
        const z2 = Math.cos(phase + Math.PI);

        const cosT = Math.cos(tiltAngle);
        const sinT = Math.sin(tiltAngle);

        strandA.push({
          x: helixStartX + helixSpan * 0.5 + localX * cosT - y1 * sinT,
          y: cy - 10 + localX * sinT + y1 * cosT,
          z: z1,
        });
        strandB.push({
          x: helixStartX + helixSpan * 0.5 + localX * cosT - y2 * sinT,
          y: cy - 10 + localX * sinT + y2 * cosT,
          z: z2,
        });
      }

      // Base-pair rungs
      for (let i = 0; i < helixCount; i += 2) {
        const a = strandA[i];
        const b = strandB[i];
        const depthAlpha = 0.14 + Math.abs(a.z) * 0.22;
        ctx.beginPath();
        ctx.moveTo(a.x, a.y);
        ctx.lineTo(b.x, b.y);
        ctx.strokeStyle = dark ? `rgba(226, 232, 240, ${depthAlpha})` : `rgba(15, 23, 42, ${depthAlpha * 0.7})`;
        ctx.lineWidth = 1;
        ctx.stroke();
      }

      // Strand A Curve
      ctx.beginPath();
      strandA.forEach((p, idx) => {
        if (idx === 0) ctx.moveTo(p.x, p.y);
        else ctx.lineTo(p.x, p.y);
      });
      const gradA = ctx.createLinearGradient(cx - helixSpan * 0.5, cy, cx + helixSpan * 0.5, cy);
      gradA.addColorStop(0, primary);
      gradA.addColorStop(1, secondary);
      ctx.strokeStyle = gradA;
      ctx.lineWidth = 2.4;
      ctx.stroke();

      // Strand B Curve
      ctx.beginPath();
      strandB.forEach((p, idx) => {
        if (idx === 0) ctx.moveTo(p.x, p.y);
        else ctx.lineTo(p.x, p.y);
      });
      ctx.strokeStyle = dark ? "rgba(226, 232, 240, 0.48)" : "rgba(51, 65, 85, 0.34)";
      ctx.lineWidth = 1.8;
      ctx.stroke();

      // Luminous beads along strands
      for (let i = 0; i < helixCount; i++) {
        const a = strandA[i];
        const b = strandB[i];

        ctx.beginPath();
        ctx.arc(a.x, a.y, 2.2 + (a.z + 1) * 1.15, 0, Math.PI * 2);
        ctx.fillStyle = primary;
        ctx.globalAlpha = 0.55 + (a.z + 1) * 0.22;
        ctx.fill();

        ctx.beginPath();
        ctx.arc(b.x, b.y, 1.8 + (b.z + 1) * 1.0, 0, Math.PI * 2);
        ctx.fillStyle = secondary;
        ctx.globalAlpha = 0.45 + (b.z + 1) * 0.22;
        ctx.fill();
      }
      ctx.globalAlpha = 1;

      // 4. Clean Flowing Clinical Pulse Wave (Bottom Track)
      const waveY = height * 0.84;
      const waveW = width * 0.86;
      const waveStart = width * 0.07;

      ctx.beginPath();
      for (let x = 0; x <= waveW; x += 2) {
        const u = x / waveW;
        const envelope = Math.sin(u * Math.PI);
        const shift = (u * 3 - t * 0.016) % 1;
        const pos = shift < 0 ? shift + 1 : shift;

        // Clean synthetic P-QRS-T envelope curve (pure visual wave, not biometric data)
        let spike = 0;
        if (pos > 0.38 && pos < 0.43) spike = -Math.sin(((pos - 0.38) / 0.05) * Math.PI) * 5;
        else if (pos >= 0.43 && pos < 0.49) spike = Math.sin(((pos - 0.43) / 0.06) * Math.PI) * 26;
        else if (pos >= 0.49 && pos < 0.54) spike = -Math.sin(((pos - 0.49) / 0.05) * Math.PI) * 9;
        else if (pos >= 0.59 && pos < 0.68) spike = Math.sin(((pos - 0.59) / 0.09) * Math.PI) * 7;

        const y = waveY - spike * envelope;
        if (x === 0) ctx.moveTo(waveStart + x, y);
        else ctx.lineTo(waveStart + x, y);
      }
      const waveGrad = ctx.createLinearGradient(waveStart, waveY, waveStart + waveW, waveY);
      waveGrad.addColorStop(0, "transparent");
      waveGrad.addColorStop(0.2, primary);
      waveGrad.addColorStop(0.8, secondary);
      waveGrad.addColorStop(1, "transparent");
      ctx.strokeStyle = waveGrad;
      ctx.lineWidth = 2;
      ctx.stroke();

      if (!prefersReducedMotion) {
        t += 1;
        frameId = window.requestAnimationFrame(drawFrame);
      }
    };

    drawFrame();

    return () => {
      window.cancelAnimationFrame(frameId);
      window.removeEventListener("resize", resize);
      window.removeEventListener("pointermove", onPointerMove);
      window.removeEventListener("pointerleave", onPointerLeave);
    };
  }, []);

  return (
    <canvas
      ref={canvasRef}
      aria-hidden="true"
      className="h-full w-full block"
    />
  );
}

const TRUST_STRIP = [
  { icon: ShieldCheck, text: "Zero-Trust RBAC & Audit" },
  { icon: Building2, text: "Multi-Hospital Isolation" },
  { icon: Lock, text: "15 Authorized Workspaces" },
] as const;

export function LoginThemeScene({
  theme,
  onThemeChange,
  roleAccent,
  children,
}: {
  theme: LoginTheme;
  onThemeChange: (next: LoginTheme) => void;
  roleAccent: RoleAccentPalette;
  children: React.ReactNode;
}) {
  const isDark = theme === "dark";

  return (
    <div
      data-login-theme={theme}
      className={`relative min-h-screen w-full overflow-x-hidden transition-colors duration-500 ${
        isDark
          ? "bg-[#030712] text-slate-100 selection:bg-sky-500 selection:text-white"
          : "bg-[#f8fafc] text-slate-900 selection:bg-blue-600 selection:text-white"
      }`}
    >
      <style>{`
        .mnx-arch-grid {
          background-image:
            linear-gradient(to right, ${isDark ? "rgba(148,163,184,0.06)" : "rgba(15,23,42,0.04)"} 1px, transparent 1px),
            linear-gradient(to bottom, ${isDark ? "rgba(148,163,184,0.06)" : "rgba(15,23,42,0.04)"} 1px, transparent 1px);
          background-size: 48px 48px;
          mask-image: radial-gradient(ellipse 80% 75% at 50% 45%, black 35%, transparent 100%);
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
          -webkit-box-shadow: 0 0 0px 1000px #0f172a inset !important;
          caret-color: #f8fafc !important;
          transition: background-color 5000s ease-in-out 0s !important;
        }
      `}</style>

      {/* ── Architectural Precision Grid + Dynamic Role-Reactive Ambient Aurora ── */}
      <div className="pointer-events-none fixed inset-0 overflow-hidden" aria-hidden="true">
        <div className="mnx-arch-grid absolute inset-0" />

        {/* Top-left ambient aurora orb reacting smoothly to selected workspace & theme */}
        <motion.div
          animate={{
            background: isDark
              ? `radial-gradient(circle at 30% 30%, ${roleAccent.glowDark}, transparent 68%)`
              : `radial-gradient(circle at 30% 30%, ${roleAccent.glowLight}, transparent 68%)`,
          }}
          transition={{ duration: 0.85, ease: "easeInOut" }}
          className="absolute -left-24 -top-24 h-[520px] w-[520px] rounded-full blur-3xl opacity-80"
        />

        {/* Bottom-right soft secondary aurora orb */}
        <motion.div
          animate={{
            background: isDark
              ? `radial-gradient(circle at 70% 70%, ${roleAccent.secondary}2e, transparent 68%)`
              : `radial-gradient(circle at 70% 70%, ${roleAccent.secondary}22, transparent 68%)`,
          }}
          transition={{ duration: 0.85, ease: "easeInOut" }}
          className="absolute -bottom-32 -right-20 h-[540px] w-[540px] rounded-full blur-3xl opacity-75"
        />
      </div>

      {/* ── Top Header: Minimal Brand Mark (Left) + Sliding Segmented Light / Dark Switch (Right) ── */}
      <header className="relative z-20 mx-auto flex w-full max-w-[1360px] items-center justify-between gap-3 px-4 pt-4 sm:px-8 sm:pt-5">
        <div className="flex items-center gap-2.5 shrink-0">
          <MediNexusBrandMark className="h-7 w-9 sm:h-8 sm:w-10" />
          <div className="flex items-baseline gap-1 text-[17px] sm:text-xl font-bold tracking-tight">
            <span className={isDark ? "text-white" : "text-slate-900"}>MediNexus</span>
            <span
              className="bg-clip-text text-transparent font-extrabold"
              style={{
                backgroundImage: `linear-gradient(90deg, ${roleAccent.primary}, ${roleAccent.secondary})`,
              }}
            >
              AI
            </span>
          </div>
        </div>

        {/* Clean Segmented Light / Dark Pill */}
        <div
          role="group"
          aria-label="Theme switcher"
          className={`relative inline-flex shrink-0 items-center rounded-full border p-1 backdrop-blur-md transition-colors ${
            isDark
              ? "border-slate-800 bg-slate-900/80 shadow-sm"
              : "border-slate-200/90 bg-white/85 shadow-xs"
          }`}
        >
          <button
            type="button"
            onClick={() => onThemeChange("light")}
            aria-pressed={!isDark}
            className={`relative z-10 inline-flex items-center gap-1.5 rounded-full px-3 py-1.5 text-xs font-semibold transition-colors ${
              !isDark ? "text-slate-900" : "text-slate-400 hover:text-slate-200"
            }`}
          >
            {!isDark && (
              <motion.span
                layoutId="mnx-theme-active-pill"
                transition={{ type: "spring", stiffness: 380, damping: 32 }}
                className="absolute inset-0 -z-10 rounded-full bg-slate-100 border border-slate-200/80 shadow-2xs"
              />
            )}
            <Sun className="h-3.5 w-3.5" />
            <span>Light</span>
          </button>

          <button
            type="button"
            onClick={() => onThemeChange("dark")}
            aria-pressed={isDark}
            className={`relative z-10 inline-flex items-center gap-1.5 rounded-full px-3 py-1.5 text-xs font-semibold transition-colors ${
              isDark ? "text-white" : "text-slate-500 hover:text-slate-900"
            }`}
          >
            {isDark && (
              <motion.span
                layoutId="mnx-theme-active-pill"
                transition={{ type: "spring", stiffness: 380, damping: 32 }}
                className="absolute inset-0 -z-10 rounded-full bg-slate-800 border border-slate-700 shadow-sm"
              />
            )}
            <Moon className="h-3.5 w-3.5" />
            <span>Dark</span>
          </button>
        </div>
      </header>

      {/* ── Architectural Split Layout: Left Interactive Clinical Stage + Right Clean Sign-In Card ── */}
      <main className="relative z-10 mx-auto grid min-h-[calc(100vh-76px)] w-full max-w-[1360px] grid-cols-1 items-center gap-8 px-4 py-6 sm:px-8 lg:grid-cols-12 lg:gap-10 lg:py-8">
        {/* Left Clinical Stage (Hidden on compact mobile to prioritize fast sign-in, prominent on lg+) */}
        <section className="hidden lg:flex lg:col-span-7 flex-col justify-between gap-6 pr-4">
          <div className="space-y-3 max-w-[580px]">
            <div
              className={`inline-flex items-center gap-2 rounded-full border px-3 py-1 text-[11.5px] font-semibold transition-colors ${
                isDark
                  ? "border-slate-800 bg-slate-900/75 text-slate-300"
                  : "border-slate-200/90 bg-white/80 text-slate-700 shadow-2xs"
              }`}
            >
              <Sparkles
                className="h-3.5 w-3.5"
                style={{ color: roleAccent.primary }}
                aria-hidden="true"
              />
              <span>Clinical Intelligence Platform</span>
            </div>

            <h2
              className={`text-4xl xl:text-[42px] font-bold tracking-tight leading-[1.12] ${
                isDark ? "text-white" : "text-slate-900"
              }`}
            >
              Connected care,{" "}
              <span
                className="bg-clip-text text-transparent transition-all duration-500"
                style={{
                  backgroundImage: `linear-gradient(95deg, ${roleAccent.primary}, ${roleAccent.secondary})`,
                }}
              >
                engineered for clarity.
              </span>
            </h2>

            <p
              className={`text-[15px] leading-relaxed ${
                isDark ? "text-slate-400" : "text-slate-600"
              }`}
            >
              One role-verified gateway uniting clinical care, diagnostics, pharmacy, and hospital governance.
            </p>
          </div>

          {/* Interactive 4K Vector Canvas Card */}
          <div
            className={`relative overflow-hidden rounded-3xl border backdrop-blur-xl transition-colors duration-500 ${
              isDark
                ? "border-slate-800/90 bg-slate-900/45 shadow-[0_24px_60px_rgba(0,0,0,0.45)]"
                : "border-slate-200/80 bg-white/65 shadow-[0_20px_50px_rgba(15,23,42,0.06)]"
            }`}
          >
            <div className="h-[310px] xl:h-[330px] w-full">
              <InteractiveClinicalCanvas
                isDark={isDark}
                accentPrimary={roleAccent.primary}
                accentSecondary={roleAccent.secondary}
              />
            </div>

            {/* Subtle Floating Workspace Preview Pill Inside Stage (Reflects User Selection) */}
            <div
              className={`flex items-center justify-between gap-4 border-t px-5 py-3 backdrop-blur-md transition-colors ${
                isDark
                  ? "border-slate-800/80 bg-slate-950/60"
                  : "border-slate-200/70 bg-white/75"
              }`}
            >
              <div className="flex items-center gap-2.5 min-w-0">
                <span
                  className="flex h-7 w-7 shrink-0 items-center justify-center rounded-lg"
                  style={{
                    backgroundColor: `${roleAccent.primary}1a`,
                    color: roleAccent.primary,
                  }}
                >
                  <Activity className="h-4 w-4" aria-hidden="true" />
                </span>
                <div className="min-w-0">
                  <p
                    className={`truncate text-xs font-semibold ${
                      isDark ? "text-slate-100" : "text-slate-900"
                    }`}
                  >
                    Selected Portal: {roleAccent.label}
                  </p>
                  <p
                    className={`truncate text-[11px] ${
                      isDark ? "text-slate-400" : "text-slate-500"
                    }`}
                  >
                    {roleAccent.purpose}
                  </p>
                </div>
              </div>

              <span
                className={`shrink-0 rounded-full px-2.5 py-0.5 text-[10.5px] font-semibold ${
                  isDark
                    ? "bg-slate-800/90 text-slate-300"
                    : "bg-slate-100 text-slate-600"
                }`}
              >
                RBAC Enforced
              </span>
            </div>
          </div>

          {/* Crisp 3-Item Security & Architecture Strip */}
          <footer className="flex flex-wrap items-center gap-x-6 gap-y-2 pt-1">
            {TRUST_STRIP.map((item) => {
              const Icon = item.icon;
              return (
                <div
                  key={item.text}
                  className={`inline-flex items-center gap-2 text-xs font-medium ${
                    isDark ? "text-slate-400" : "text-slate-600"
                  }`}
                >
                  <Icon
                    className="h-3.5 w-3.5 shrink-0"
                    style={{ color: roleAccent.primary }}
                    aria-hidden="true"
                  />
                  <span>{item.text}</span>
                </div>
              );
            })}
          </footer>
        </section>

        {/* Right Sign-In Column */}
        <section className="lg:col-span-5 flex w-full flex-col items-center justify-center">
          {children}

          {/* Mobile compact trust strip */}
          <div className="mt-6 flex flex-wrap items-center justify-center gap-x-4 gap-y-2 lg:hidden">
            {TRUST_STRIP.map((item) => {
              const Icon = item.icon;
              return (
                <div
                  key={item.text}
                  className={`inline-flex items-center gap-1.5 text-[11px] font-medium ${
                    isDark ? "text-slate-400" : "text-slate-600"
                  }`}
                >
                  <Icon
                    className="h-3.5 w-3.5 shrink-0"
                    style={{ color: roleAccent.primary }}
                    aria-hidden="true"
                  />
                  <span>{item.text}</span>
                </div>
              );
            })}
          </div>
        </section>
      </main>
    </div>
  );
}
