"use client";

import React, { useCallback, useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { LOGIN_ROUTE } from "@/constants/roles";
import { CosmosGalaxyCanvas } from "./CosmosGalaxyCanvas";
import { OrbitalDashboardShowcase } from "./OrbitalDashboardShowcase";
import { MediNexusLogoReveal } from "./MediNexusLogoReveal";

/**
 * MediNexus AI — Exact 19-Second 5-Stage Cinematic Loading Experience:
 *  - Stage 01 (0–2s):   Galaxy Intro (spiral rotation, multi-depth particles, aurora waves).
 *  - Stage 02 (2–5s):   AI Human Emergence (sculpted hologram, breathing, heart glow, orbital waist ring).
 *  - Stage 03 (5–10s):  Individual 1-by-1 Dashboard Card Entrance from scene depth into orbit.
 *  - Stage 04 (10–15s): Full 15-Card 3D Elliptical Orbital Showcase around the AI human.
 *  - Stage 05 (15–19s): MediNexus AI Reveal (emblem, wordmark, subtitle, glowing 100% progress bar) -> `/login`.
 */
export function MediNexusLoadingScreen({
  durationMs = 19000,
  targetRoute = LOGIN_ROUTE,
  onComplete,
}: {
  durationMs?: number;
  targetRoute?: string;
  onComplete?: () => void;
}) {
  const router = useRouter();
  const [elapsedMs, setElapsedMs] = useState(0);
  const [progress, setProgress] = useState(0);
  const [isTransitioning, setIsTransitioning] = useState(false);
  const [reducedMotion, setReducedMotion] = useState(false);

  const elapsedRef = useRef(0);
  const hasNavigatedRef = useRef(false);
  const animIdRef = useRef(0);
  const safetyTimerRef = useRef<number | null>(null);
  const hardFallbackTimerRef = useRef<number | null>(null);

  useEffect(() => {
    if (typeof window !== "undefined" && window.matchMedia) {
      const mq = window.matchMedia("(prefers-reduced-motion: reduce)");
      setReducedMotion(mq.matches);
      const listener = (e: MediaQueryListEvent) => setReducedMotion(e.matches);
      mq.addEventListener?.("change", listener);
      return () => mq.removeEventListener?.("change", listener);
    }
  }, []);

  // Preload /login backdrops silently during the 19s intro so handoff never flashes blank/white
  useEffect(() => {
    if (typeof window === "undefined") return;
    const imgLight = new window.Image();
    imgLight.src = "/images/hospital-login-light.webp";
    const imgDark = new window.Image();
    imgDark.src = "/images/hospital-login-dark.webp";
  }, []);

  const clearScheduledTimers = useCallback(() => {
    if (animIdRef.current) {
      window.cancelAnimationFrame(animIdRef.current);
      animIdRef.current = 0;
    }
    if (safetyTimerRef.current !== null) {
      window.clearTimeout(safetyTimerRef.current);
      safetyTimerRef.current = null;
    }
    if (hardFallbackTimerRef.current !== null) {
      window.clearTimeout(hardFallbackTimerRef.current);
      hardFallbackTimerRef.current = null;
    }
  }, []);

  const navigateToDestination = useCallback(() => {
    if (hasNavigatedRef.current) return;
    hasNavigatedRef.current = true;
    clearScheduledTimers();

    elapsedRef.current = durationMs;
    setElapsedMs(durationMs);
    setProgress(100);
    setIsTransitioning(true);

    if (onComplete) {
      onComplete();
      return;
    }

    const destination = targetRoute || LOGIN_ROUTE;

    try {
      router.replace(destination);
    } catch {
      window.location.href = destination;
      return;
    }

    hardFallbackTimerRef.current = window.setTimeout(() => {
      if (typeof window !== "undefined" && !window.location.pathname.includes(destination)) {
        window.location.href = destination;
      }
    }, 1500);
  }, [clearScheduledTimers, durationMs, onComplete, router, targetRoute]);

  useEffect(() => {
    try {
      router.prefetch(targetRoute || LOGIN_ROUTE);
    } catch {
      // Prefetch failure never blocks transition
    }

    const startClockMs = typeof performance !== "undefined" ? performance.now() : Date.now();
    const transitionStartMs = Math.max(400, durationMs - 140);

    const tick = () => {
      if (hasNavigatedRef.current) return;
      const now = typeof performance !== "undefined" ? performance.now() : Date.now();
      const elapsed = Math.min(transitionStartMs, Math.max(0, now - startClockMs));
      elapsedRef.current = elapsed;

      const rawPct = Math.min(1, elapsed / transitionStartMs);
      // Smooth sweep hitting 100% by 18.2s so "Loading Platform ... 100%" displays clearly before handoff
      const easedPct =
        rawPct < 0.82
          ? (rawPct / 0.82) * 80
          : rawPct < 0.955
            ? 80 + ((rawPct - 0.82) / 0.135) * 20
            : 100;

      setElapsedMs(elapsed);
      setProgress(Math.min(100, Math.max(0, easedPct)));

      if (elapsed < transitionStartMs) {
        animIdRef.current = window.requestAnimationFrame(tick);
      } else {
        navigateToDestination();
      }
    };

    animIdRef.current = window.requestAnimationFrame(tick);

    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        navigateToDestination();
      }
    };
    window.addEventListener("keydown", handleKeyDown);

    safetyTimerRef.current = window.setTimeout(() => {
      navigateToDestination();
    }, durationMs);

    return () => {
      clearScheduledTimers();
      window.removeEventListener("keydown", handleKeyDown);
    };
  }, [clearScheduledTimers, durationMs, navigateToDestination, router, targetRoute]);

  const durScale = durationMs / 19000;
  const timelineSec = (elapsedMs / 1000) / (durScale > 0 ? durScale : 1);

  const showOrbitalShowcase = timelineSec >= 4.2 && timelineSec < 16.3;
  const showFinalBranding = timelineSec >= 16.1;

  return (
    <div
      data-loading-ready="true"
      data-loading-stage={
        timelineSec < 1.8
          ? "stage-01"
          : timelineSec < 4.3
            ? "stage-02"
            : timelineSec < 10.0
              ? "stage-03"
              : timelineSec < 16.1
                ? "stage-04"
                : "stage-05"
      }
      className="relative min-h-screen w-full overflow-hidden bg-[#07000F] text-[#F5EFFF] select-none"
    >
      {/* 1. Multi-Depth Rotating Spiral Galaxy & Heroic Animated AI Human Hologram */}
      <CosmosGalaxyCanvas
        elapsedRef={elapsedRef}
        durationMs={durationMs}
        reducedMotion={reducedMotion}
      />

      {/* Subtle Horizon & Edge Depth Vignette */}
      <div
        aria-hidden="true"
        className="pointer-events-none fixed inset-0 bg-[radial-gradient(circle_at_center,transparent_38%,rgba(7,0,15,0.52)_100%)]"
      />

      {/* 2. Staggered 1-by-1 Entry (5–10s) -> Simultaneous 15-Card 3D Orbit (10–15s) */}
      <OrbitalDashboardShowcase
        timelineSec={timelineSec}
        visible={showOrbitalShowcase}
        reducedMotion={reducedMotion}
      />

      {/* 3. Concluding MediNexus AI Stage 05 Climax & Progress Track */}
      <MediNexusLogoReveal
        progress={progress}
        showFinalBranding={showFinalBranding}
      />

      {/* 4. Deep Violet Zero-Flash Cross-Dissolve Veil during Route Handoff */}
      <div
        aria-hidden="true"
        className={`pointer-events-none fixed inset-0 z-50 transition-opacity duration-200 ${
          isTransitioning ? "opacity-100" : "opacity-0"
        }`}
        style={{
          background:
            "radial-gradient(circle at center, rgba(112, 0, 255, 0.25) 0%, rgba(22, 0, 46, 0.92) 100%)",
        }}
      />
    </div>
  );
}
