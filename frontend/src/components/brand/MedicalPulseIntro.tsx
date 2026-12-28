"use client";

import { motion } from "framer-motion";
import { useMemo } from "react";

export function MedicalPulseIntro() {
  const particles = useMemo(
    () =>
      Array.from({ length: 24 }, (_, index) => ({
        id: index,
        x: ((index * 37) % 100) - 20,
        y: ((index * 53) % 100) - 20,
        size: 4 + (index % 4) * 2,
        delay: index * 0.19,
      })),
    [],
  );

  return (
    <div className="relative overflow-hidden rounded-[2rem] border border-cyan-400/20 bg-slate-950/90 p-6 shadow-[0_0_50px_rgba(34,211,238,0.18)]">
      <div className="absolute inset-0 bg-[radial-gradient(circle_at_center,_rgba(34,211,238,0.18),transparent_30%),radial-gradient(circle_at_65%_35%,_rgba(14,165,233,0.28),transparent_28%),linear-gradient(135deg,#020817,#0f172a_40%,#111827_100%)]" />

      <div className="pointer-events-none absolute inset-0 overflow-hidden">
        {particles.map((particle) => (
          <motion.span
            key={particle.id}
            className="absolute rounded-full bg-cyan-300/80"
            style={{
              left: `${50 + particle.x}%`,
              top: `${50 + particle.y}%`,
              width: `${particle.size}px`,
              height: `${particle.size}px`,
              boxShadow: "0 0 16px rgba(103, 232, 249, 0.9)",
            }}
            animate={{
              opacity: [0.2, 1, 0.35],
              scale: [0.7, 1.8, 0.8],
              x: [0, particle.x * 0.4, 0],
              y: [0, particle.y * 0.4, 0],
            }}
            transition={{
              duration: 4 + (particle.id % 5) * 0.9,
              repeat: Infinity,
              ease: "easeInOut",
              delay: particle.delay,
            }}
          />
        ))}

        <motion.div
          className="absolute left-1/2 top-1/2 h-[240px] w-[240px] -translate-x-1/2 -translate-y-1/2 rounded-full border border-cyan-300/25"
          animate={{ rotate: 360 }}
          transition={{ duration: 18, repeat: Infinity, ease: "linear" }}
        />
        <motion.div
          className="absolute left-1/2 top-1/2 h-[180px] w-[180px] -translate-x-1/2 -translate-y-1/2 rounded-full border border-teal-300/25"
          animate={{ rotate: -360 }}
          transition={{ duration: 14, repeat: Infinity, ease: "linear" }}
        />
      </div>

      <div className="relative z-10 flex min-h-[360px] flex-col items-center justify-center px-4 text-center">
        <motion.h2
          initial={{ opacity: 0, y: 14 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ delay: 0.15, duration: 0.7 }}
          className="max-w-sm text-2xl font-bold text-white md:text-3xl"
        >
          Care coordination, in one view.
        </motion.h2>

        <motion.p
          initial={{ opacity: 0, y: 12 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ delay: 0.3, duration: 0.7 }}
          className="mt-4 max-w-xs text-sm uppercase tracking-[0.32em] text-slate-300"
        >
          Appointments, records, and care teams in sync.
        </motion.p>

        <motion.div
          initial={{ opacity: 0 }}
          animate={{ opacity: 1 }}
          transition={{ delay: 0.5, duration: 0.7 }}
          className="mt-6 flex items-center gap-3 rounded-full border border-cyan-400/30 bg-white/5 px-4 py-2 text-xs font-medium uppercase tracking-[0.18em] text-cyan-100"
        >
          <span className="h-2 w-2 rounded-full bg-emerald-400 shadow-[0_0_12px_rgba(52,211,153,0.9)]" />
          Connected care workspace
        </motion.div>
      </div>
    </div>
  );
}
