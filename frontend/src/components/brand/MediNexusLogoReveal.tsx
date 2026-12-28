"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import { motion, useReducedMotion } from "framer-motion";

import { LogoMark } from "@/components/brand/logo";

type MediNexusLogoRevealProps = {
  duration?: number;
  onComplete?: () => void;
  onSkip?: () => void;
};

export function MediNexusLogoReveal({
  duration = 12000,
  onComplete,
  onSkip,
}: MediNexusLogoRevealProps) {
  const reduceMotion = useReducedMotion();
  const [progress, setProgress] = useState(0);
  const [showSkip, setShowSkip] = useState(false);
  const startRef = useRef<number | null>(null);

  const particles = useMemo(
    () =>
      Array.from({ length: 72 }, (_, index) => ({
        id: index,
        left: (index * 13.7) % 100,
        top: (index * 17.4 + 7) % 100,
        size: 2 + (index % 5),
        delay: index * 0.11,
      })),
    [],
  );

  const nodes = useMemo(
    () =>
      Array.from({ length: 18 }, (_, index) => ({
        id: index,
        x: 18 + (index * 7.2) % 64,
        y: 18 + ((index * 11.7) % 64),
      })),
    [],
  );

  useEffect(() => {
    if (reduceMotion) {
      setProgress(1);
      onComplete?.();
      return;
    }

    const tick = (timestamp: number) => {
      if (startRef.current === null) {
        startRef.current = timestamp;
      }

      const nextProgress = Math.min((timestamp - startRef.current) / duration, 1);
      setProgress(nextProgress);

      if (nextProgress >= 1) {
        onComplete?.();
        return;
      }

      requestAnimationFrame(tick);
    };

    const rafId = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(rafId);
  }, [duration, onComplete, reduceMotion]);

  useEffect(() => {
    const timeoutId = window.setTimeout(() => setShowSkip(true), 2200);
    return () => window.clearTimeout(timeoutId);
  }, []);

  const ecgOpacity = Math.min(Math.max((progress - 0.03) / 0.2, 0), 1);
  const networkOpacity = Math.min(Math.max((progress - 0.17) / 0.22, 0), 1);
  const humanOpacity = Math.min(Math.max((progress - 0.33) / 0.22, 0), 1);
  const nexusOpacity = Math.min(Math.max((progress - 0.5) / 0.18, 0), 1);
  const logoOpacity = Math.min(Math.max((progress - 0.68) / 0.2, 0), 1);
  const textOpacity = Math.min(Math.max((progress - 0.8) / 0.14, 0), 1);

  return (
    <motion.div
      className="fixed inset-0 z-50 overflow-hidden bg-[#071426]"
      initial={{ opacity: 0 }}
      animate={{ opacity: 1 }}
      exit={{ opacity: 0 }}
      transition={{ duration: 1.2, ease: [0.22, 1, 0.36, 1] }}
      aria-live="polite"
      aria-label="MediNexus AI brand introduction"
    >
      <div className="absolute inset-0 bg-[radial-gradient(circle_at_center,_rgba(34,211,238,0.18),transparent_28%),radial-gradient(circle_at_50%_68%,_rgba(22,119,255,0.18),transparent_32%),linear-gradient(180deg,#020b16_0%,#071426_45%,#0b1e31_100%)]" />

      <div className="absolute inset-0 opacity-60">
        {particles.map((particle) => (
          <motion.span
            key={particle.id}
            className="absolute rounded-full bg-cyan-300/80 shadow-[0_0_22px_rgba(34,211,238,0.9)]"
            style={{
              left: `${particle.left}%`,
              top: `${particle.top}%`,
              width: `${particle.size * 1.5}px`,
              height: `${particle.size * 1.5}px`,
            }}
            animate={{
              opacity: [0.1, 0.9, 0.25],
              scale: [0.4, 1.35, 0.72],
            }}
            transition={{
              duration: 3 + (particle.id % 5) * 0.8,
              repeat: Infinity,
              delay: particle.delay,
              ease: "easeInOut",
            }}
          />
        ))}
      </div>

      <div className="pointer-events-none absolute inset-0 overflow-hidden">
        <motion.svg
          viewBox="0 0 1200 700"
          className="absolute inset-0 h-full w-full opacity-80"
          initial={{ opacity: 0 }}
          animate={{ opacity: ecgOpacity }}
          transition={{ duration: 0.6 }}
        >
          <motion.path
            d="M0 350 H180 L220 350 L260 350 L330 200 L380 500 L420 350 L470 350 L540 350 L610 250 L700 450 L760 350 L820 350 H1200"
            fill="none"
            stroke="url(#ecgGradient)"
            strokeWidth="2.2"
            strokeLinecap="round"
            strokeLinejoin="round"
            style={{ filter: "drop-shadow(0 0 8px rgba(34,211,238,0.85))" }}
            initial={{ pathLength: 0 }}
            animate={{ pathLength: ecgOpacity }}
            transition={{ duration: 1.8, ease: "easeInOut" }}
          />
          <defs>
            <linearGradient id="ecgGradient" x1="0" x2="1">
              <stop offset="0%" stopColor="#cfe8ff" stopOpacity="0.1" />
              <stop offset="40%" stopColor="#78e7ff" />
              <stop offset="100%" stopColor="#44d2ff" />
            </linearGradient>
          </defs>
        </motion.svg>

        <motion.svg
          viewBox="0 0 1200 700"
          className="absolute inset-0 h-full w-full"
          initial={{ opacity: 0 }}
          animate={{ opacity: networkOpacity }}
          transition={{ duration: 0.8 }}
        >
          {nodes.map((node) => (
            <g key={node.id}>
              <circle
                cx={node.x * 10}
                cy={node.y * 7.2}
                r={networkOpacity > 0.4 ? 2.4 : 0.8}
                fill="#a5f3fc"
                opacity={0.6 + (node.id % 3) * 0.15}
              />
              <circle
                cx={node.x * 10}
                cy={node.y * 7.2}
                r={14 + (node.id % 5) * 4}
                fill="none"
                stroke="#5eead4"
                strokeOpacity={0.2}
              />
            </g>
          ))}
        </motion.svg>
      </div>

      <motion.div
        initial={{ opacity: 0 }}
        animate={{ opacity: networkOpacity }}
        transition={{ duration: 0.8 }}
        className="absolute left-1/2 top-1/2 h-[360px] w-[360px] -translate-x-1/2 -translate-y-1/2 rounded-full border border-cyan-400/20"
        style={{ boxShadow: "0 0 100px rgba(34,211,238,0.22)" }}
      />

      <motion.div
        initial={{ opacity: 0 }}
        animate={{ opacity: humanOpacity }}
        transition={{ duration: 0.8 }}
        className="absolute left-1/2 top-1/2 h-[260px] w-[260px] -translate-x-1/2 -translate-y-1/2"
      >
        <svg viewBox="0 0 200 200" className="h-full w-full overflow-visible">
          <path d="M96 48 L96 96 M76 78 L96 70 L116 78 M68 112 L96 94 L124 112" stroke="#b9f7ff" strokeWidth="2.6" fill="none" opacity="0.9" />
          <path d="M60 162 C72 132, 88 125, 96 125 C104 125, 120 132, 140 162" stroke="#8be9ff" strokeWidth="2.8" fill="none" />
          <circle cx="96" cy="60" r="22" fill="none" stroke="#8be9ff" strokeWidth="2.4" opacity="0.8" />
          <path d="M24 96 H48 M152 96 H176 M96 0 V24" stroke="#4dd9ff" strokeWidth="2.2" opacity="0.45" />
        </svg>
      </motion.div>

      <motion.div
        initial={{ opacity: 0 }}
        animate={{ opacity: nexusOpacity }}
        transition={{ duration: 0.7 }}
        className="absolute left-1/2 top-1/2 h-[260px] w-[260px] -translate-x-1/2 -translate-y-1/2"
      >
        <svg viewBox="0 0 260 260" className="h-full w-full">
          <g>
            <circle cx="130" cy="130" r="76" fill="none" stroke="#69e9ff" strokeWidth="1.5" opacity="0.8" />
            <circle cx="130" cy="130" r="54" fill="none" stroke="#4cc9f0" strokeWidth="1.2" opacity="0.75" />
            <circle cx="130" cy="130" r="18" fill="url(#coreGlow)" opacity="0.9" />
            <path d="M130 36 L130 224 M36 130 L224 130 M70 70 L190 190 M190 70 L70 190" stroke="#9ae7ff" strokeWidth="1.1" strokeOpacity="0.7" />
            <path d="M130 86 L144 130 L130 174 L116 130 Z" fill="none" stroke="#dffaff" strokeWidth="2" opacity="0.8" />
          </g>
          <defs>
            <radialGradient id="coreGlow" cx="50%" cy="50%" r="50%">
              <stop offset="0%" stopColor="#dffaff" />
              <stop offset="30%" stopColor="#7ce8ff" />
              <stop offset="100%" stopColor="#1677FF" />
            </radialGradient>
          </defs>
        </svg>
      </motion.div>

      <motion.div
        className="absolute left-1/2 top-1/2 flex -translate-x-1/2 -translate-y-1/2 flex-col items-center"
        style={{
          opacity: logoOpacity,
          scale: 0.72 + progress * 0.9,
          filter: `drop-shadow(0 0 ${26 + progress * 30}px rgba(56, 189, 248, 0.5))`,
          transformOrigin: "center center",
        }}
        initial={{ y: 18, opacity: 0 }}
        animate={{ y: 0, opacity: logoOpacity }}
        transition={{ duration: 1.4, ease: [0.22, 1, 0.36, 1] }}
      >
        <div className="rounded-[2rem] border border-cyan-300/30 bg-white/5 px-6 py-4 shadow-[0_0_60px_rgba(34,211,238,0.22)] backdrop-blur-sm">
          <LogoMark className="h-24 w-24" />
        </div>
        <motion.h1
          initial={{ opacity: 0, y: 12 }}
          animate={{ opacity: textOpacity, y: 0 }}
          transition={{ duration: 1.3, ease: [0.22, 1, 0.36, 1] }}
          className="mt-9 text-center text-4xl font-black tracking-[0.2em] text-white md:text-5xl"
        >
          MEDINEXUS <span className="text-cyan-300">AI</span>
        </motion.h1>
        <motion.p
          initial={{ opacity: 0, y: 16 }}
          animate={{ opacity: textOpacity, y: 0 }}
          transition={{ duration: 1.4, delay: 0.12, ease: [0.22, 1, 0.36, 1] }}
          className="mt-5 text-center text-xs uppercase tracking-[0.45em] text-slate-300 md:text-sm"
        >
          Your Health. Our Intelligence. A Better Tomorrow.
        </motion.p>
      </motion.div>

      {showSkip && (
        <button
          type="button"
          onClick={() => {
            onSkip?.();
            onComplete?.();
          }}
          className="absolute bottom-8 right-8 z-20 rounded-full border border-cyan-400/40 bg-[#0b1e31]/80 px-4 py-2 text-xs font-medium uppercase tracking-[0.24em] text-cyan-100 shadow-[0_0_24px_rgba(34,211,238,0.22)] transition hover:bg-[#102a41]"
        >
          Skip Intro
        </button>
      )}
    </motion.div>
  );
}
