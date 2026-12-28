"use client";
import { useEffect, useState } from "react";
import { AnimatePresence, motion, useReducedMotion } from "framer-motion";
import { LogoMark } from "@/components/brand/logo";
import { ease } from "@/lib/motion";

const KEY = "mnx-splash-seen";
// Deterministic particle ring so server/client markup matches.
const particles = Array.from({ length: 14 }, (_, i) => {
  const a = (i / 14) * Math.PI * 2;
  return { x: Math.cos(a) * 110, y: Math.sin(a) * 110, start: { x: Math.cos(a + 1) * 260, y: Math.sin(a + 1) * 260 } };
});

export function Splash() {
  const reduce = useReducedMotion();
  const [show, setShow] = useState(false);

  useEffect(() => {
    let seen = false;
    try { seen = sessionStorage.getItem(KEY) === "1"; } catch { /* storage unavailable */ }
    if (seen) return;
    setShow(true);
    const t = setTimeout(() => {
      setShow(false);
      try { sessionStorage.setItem(KEY, "1"); } catch { /* ignore */ }
    }, reduce ? 700 : 2800);
    return () => clearTimeout(t);
  }, [reduce]);

  return (
    <AnimatePresence>
      {show && (
        <motion.div
          role="status" aria-label="Loading MediNexus AI"
          className="fixed inset-0 z-[100] grid place-items-center overflow-hidden bg-navy-950"
          exit={{ opacity: 0, transition: { duration: 0.5, ease } }}
        >
          {!reduce && (
            <svg aria-hidden viewBox="0 0 800 120" className="absolute left-0 top-1/2 w-full -translate-y-1/2" preserveAspectRatio="none">
              <motion.path d="M0 60H280l20-10 20 40 25-70 25 60 15-20H800" fill="none" stroke="#1FD3E8" strokeWidth="1.5" strokeOpacity=".5"
                initial={{ pathLength: 0 }} animate={{ pathLength: 1 }} transition={{ duration: 1.6, delay: 0.7, ease: "easeInOut" }} />
            </svg>
          )}
          <div className="relative flex flex-col items-center">
            <div className="relative grid h-56 w-56 place-items-center">
              {!reduce && particles.map((p, i) => (
                <motion.span key={i} className="absolute h-1.5 w-1.5 rounded-full bg-cyan-400"
                  initial={{ x: p.start.x, y: p.start.y, opacity: 0 }} animate={{ x: p.x, y: p.y, opacity: [0, 1, 0.5] }}
                  transition={{ duration: 1.1, delay: 0.3 + i * 0.02, ease }} />
              ))}
              <motion.div initial={{ opacity: 0, scale: 0.8 }} animate={{ opacity: 1, scale: 1 }} transition={{ duration: 0.7, ease }}
                className="rounded-full p-6 shadow-[0_0_60px_-10px_rgba(31,211,232,.55)]">
                <LogoMark className="h-20 w-20" />
              </motion.div>
            </div>
            <motion.h1 initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: 1.1, duration: 0.5, ease }}
              className="font-display text-3xl font-bold text-white">MediNexus <span className="text-cyan-300">AI</span></motion.h1>
            <motion.p initial={{ opacity: 0 }} animate={{ opacity: 1 }} transition={{ delay: 1.5, duration: 0.5 }}
              className="mt-2 max-w-xs text-center text-sm text-mist-200">Your Health. Our Intelligence. A Better Tomorrow.</motion.p>
            <div className="mt-8 h-0.5 w-40 overflow-hidden rounded-full bg-white/10">
              <motion.div className="h-full bg-cyan-400" initial={{ width: 0 }} animate={{ width: "100%" }} transition={{ delay: 1.7, duration: 1, ease: "easeInOut" }} />
            </div>
          </div>
        </motion.div>
      )}
    </AnimatePresence>
  );
}
