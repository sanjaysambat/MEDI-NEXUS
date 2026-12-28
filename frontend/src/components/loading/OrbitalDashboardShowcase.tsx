"use client";

import React, { useEffect, useState } from "react";
import { WORKSPACE_OPTIONS, type WorkspaceOption } from "@/constants/workspaces";

export interface OrbitalDashboardShowcaseProps {
  /** Timeline seconds mapped to 19s choreography (Stages 03 & 04 span 4.3s -> 15.6s) */
  timelineSec: number;
  visible: boolean;
  reducedMotion?: boolean;
}

function getCardTitle(ws: WorkspaceOption): string {
  return ws.shortLabel ?? ws.name;
}

/** Normalize angle into [-PI, PI] so angular distance to front center (0 rad) is exact */
function wrapAngleRad(rad: number): number {
  let a = (rad + Math.PI) % (Math.PI * 2);
  if (a < 0) a += Math.PI * 2;
  return a - Math.PI;
}

/**
 * Exact Sequential Front-to-Back 360-Degree 15-Card Elliptical Orbital System:
 *  - Shared single orbital clock across 4.3s -> 15.6s (cycleT: 0.0 -> 1.0 = exact 360° = 2π rad)
 *  - Strictly sequential 1 -> 2 -> 3 -> ... -> 15 front presentation order (`theta = 2π * cycleT - idx * 2π / 15`):
 *      1. Card 01 (Doctor) enters foreground spotlight -> moves right/side/rear along ellipse
 *      2. Card 02 (Patient) enters foreground spotlight -> moves along ellipse
 *      ...
 *      15. Card 15 (Super Admin) completes front presentation -> finishes full 360° orbital cycle
 *  - Cards enter progressively just before reaching front presentation and remain in the continuous ring afterwards.
 */
export function OrbitalDashboardShowcase({
  timelineSec,
  visible,
  reducedMotion = false,
}: OrbitalDashboardShowcaseProps) {
  const [viewport, setViewport] = useState({ w: 1440, h: 900 });

  useEffect(() => {
    const sync = () =>
      setViewport({
        w: window.innerWidth || 1440,
        h: window.innerHeight || 900,
      });
    sync();
    window.addEventListener("resize", sync, { passive: true });
    return () => window.removeEventListener("resize", sync);
  }, []);

  if (!visible) return null;

  const totalDashboards = WORKSPACE_OPTIONS.length; // 15
  const cycleStart = 4.3;
  const cycleDuration = 11.3; // 4.3s -> 15.6s completes full 360° cycle across all 15 cards (~753ms per front turn)

  const cycleT = Math.min(1, Math.max(0, (timelineSec - cycleStart) / cycleDuration));
  const sharedOrbitAngle = reducedMotion ? 0 : cycleT * Math.PI * 2;

  const ringExpandProgress = Math.min(1, Math.max(0, (timelineSec - 4.0) / 1.4));
  const ringScale = 0.78 + 0.22 * (1 - Math.pow(1 - ringExpandProgress, 2));
  const fadeOut = timelineSec > 15.6 ? Math.max(0, 1 - (timelineSec - 15.6) / 0.7) : 1;

  // Determine the single card currently closest to front center (theta = 0)
  let spotlightIdx = 0;
  let minFrontDist = Infinity;
  for (let i = 0; i < totalDashboards; i++) {
    const theta = wrapAngleRad(sharedOrbitAngle - (i / totalDashboards) * Math.PI * 2);
    const d = Math.abs(theta);
    if (d < minFrontDist) {
      minFrontDist = d;
      spotlightIdx = i;
    }
  }

  const { w: vw, h: vh } = viewport;
  const isMobile = vw < 640;
  const isTablet = vw >= 640 && vw < 1100;

  let rx = 610;
  let ry = 278;
  let centerY = -8;
  if (isMobile) {
    rx = Math.min(vw * 0.4, 152);
    ry = Math.min(vh * 0.28, 224);
    centerY = -6;
  } else if (isTablet) {
    rx = Math.min(vw * 0.39, 305);
    ry = 204;
    centerY = 0;
  } else if (vw < 1550) {
    rx = Math.min(vw * 0.37, 495);
    ry = Math.min(vh * 0.275, 212);
    centerY = -6;
  } else {
    rx = Math.min(vw * 0.34, 610);
    ry = Math.min(vh * 0.272, 286);
    centerY = -10;
  }

  return (
    <div
      data-orbital-stage="active"
      data-orbital-total={totalDashboards}
      data-spotlight-index={spotlightIdx + 1}
      data-spotlight-name={getCardTitle(WORKSPACE_OPTIONS[spotlightIdx])}
      data-orbit-degrees={Math.round(cycleT * 360)}
      className="pointer-events-none fixed inset-0 z-20 flex items-center justify-center overflow-hidden"
      style={{
        opacity: fadeOut,
        perspective: "1450px",
      }}
    >
      {/* Large 3D Elliptical Violet & Magenta Orbital Energy Rings */}
      <div
        aria-hidden="true"
        className="absolute left-1/2 top-1/2 -translate-x-1/2 -translate-y-1/2 rounded-[50%] border-2 border-[#E500FF]/75 shadow-[0_0_58px_rgba(229,0,255,0.58),inset_0_0_34px_rgba(112,0,255,0.42)]"
        style={{
          width: `${Math.round(rx * 2.06 * ringScale)}px`,
          height: `${Math.round(ry * 2.08 * ringScale)}px`,
          marginTop: `${centerY}px`,
          opacity: Math.min(1, ringExpandProgress * 1.6) * fadeOut,
        }}
      />
      <div
        aria-hidden="true"
        className="absolute left-1/2 top-1/2 -translate-x-1/2 -translate-y-1/2 rounded-[50%] border border-[#9B35FF]/45"
        style={{
          width: `${Math.round(rx * 2.2 * ringScale)}px`,
          height: `${Math.round(ry * 2.22 * ringScale)}px`,
          marginTop: `${centerY}px`,
          opacity: Math.min(1, ringExpandProgress * 1.4) * fadeOut,
        }}
      />

      {/* Sequential Entry into Shared 360° Elliptical Orbit */}
      <div className="relative h-full w-full" style={{ transformStyle: "preserve-3d" }}>
        {WORKSPACE_OPTIONS.map((ws, idx) => {
          const Icon = ws.icon;
          const label = getCardTitle(ws);

          // Card idx enters smoothly slightly before its first front spotlight turn (approx. -24° approach)
          const launchTime = cycleStart + Math.max(0, (idx - 0.65) / totalDashboards) * cycleDuration;
          const entryDur = 0.55;
          const rawEntry = (timelineSec - launchTime) / entryDur;
          if (rawEntry <= 0) return null;

          const entryT = Math.min(1, Math.max(0, rawEntry));
          const easeEntry = 1 - Math.pow(1 - entryT, 3);

          const theta = sharedOrbitAngle - (idx / totalDashboards) * Math.PI * 2;
          const cosA = Math.cos(theta); // +1 front presentation, -1 rear arc
          const sinA = Math.sin(theta); // -1 left, +1 right
          const depthNorm = (cosA + 1) * 0.5; // 0 (rear) -> 1 (front)

          const x = sinA * rx * ringScale;
          const y = cosA * ry * ringScale + centerY;

          const isSpotlight = idx === spotlightIdx;
          const baseScale = isMobile
            ? 0.58 + depthNorm * 0.24
            : isTablet
              ? 0.66 + depthNorm * 0.28
              : 0.66 + depthNorm * 0.34;
          const spotlightBoost = isSpotlight ? (isMobile ? 1.14 : 1.24) : 1.0;
          const cardScale = baseScale * spotlightBoost * (0.35 + 0.65 * easeEntry);

          const tiltY = -sinA * (isMobile ? 14 : 22);
          const zDepth = depthNorm * 140 + (isSpotlight ? 60 : 0) - (1 - easeEntry) * 240;
          const zIndex = Math.round(depthNorm * 50) + (isSpotlight ? 30 : 0);

          // Front spotlight bright & crisp; side/rear cards stay visible along ring with reduced brightness
          const cardOpacity =
            entryT *
            (isSpotlight ? 1.0 : 0.44 + depthNorm * 0.42) *
            fadeOut;

          return (
            <div
              key={ws.id}
              data-orbital-card={idx + 1}
              data-orbital-name={label}
              data-is-spotlight={isSpotlight ? "true" : "false"}
              className="absolute left-1/2 top-1/2"
              style={{
                zIndex,
                opacity: Math.max(0, Math.min(1, cardOpacity)),
                transform: `translate(-50%, -50%) translate3d(${x.toFixed(1)}px, ${y.toFixed(1)}px, ${zDepth.toFixed(1)}px) rotateY(${tiltY.toFixed(1)}deg) scale(${cardScale.toFixed(3)})`,
                willChange: "transform, opacity",
              }}
            >
              <div
                className={`relative flex flex-col items-center justify-center rounded-xl border text-center backdrop-blur-md transition-colors ${
                  isMobile
                    ? "w-[50px] min-h-[38px] px-0.5 py-1"
                    : isTablet
                      ? "w-[82px] min-h-[52px] px-1.5 py-1.5"
                      : "w-[96px] xl:w-[114px] min-h-[58px] xl:min-h-[64px] px-1.5 py-1.5 xl:px-2 xl:py-2"
                } ${
                  isSpotlight
                    ? "border-[#FF35DC] shadow-[0_0_40px_rgba(255,53,220,0.95),inset_0_0_18px_rgba(155,53,255,0.48)]"
                    : "border-[#9B35FF]/70 shadow-[0_0_18px_rgba(112,0,255,0.48),inset_0_0_10px_rgba(36,0,68,0.35)]"
                }`}
                style={{
                  background: isSpotlight
                    ? "linear-gradient(155deg, rgba(112, 0, 255, 0.88) 0%, rgba(155, 53, 255, 0.56) 50%, rgba(22, 0, 46, 0.94) 100%)"
                    : "linear-gradient(155deg, rgba(36, 0, 68, 0.88) 0%, rgba(22, 0, 46, 0.94) 100%)",
                }}
              >
                <Icon
                  className={`${
                    isMobile
                      ? "h-3.5 w-3.5"
                      : isTablet
                        ? "h-4 w-4"
                        : isSpotlight
                          ? "h-6 w-6"
                          : "h-5 w-5"
                  } text-[#FFFFFF] drop-shadow-[0_0_10px_rgba(245,239,255,0.9)]`}
                  aria-hidden="true"
                />
                <span
                  className={`mt-1 block w-full font-semibold leading-tight text-[#FFFFFF] ${
                    isMobile
                      ? "text-[7.5px] line-clamp-2"
                      : isTablet
                        ? "text-[9px] line-clamp-2"
                        : isSpotlight
                          ? "text-[11px] font-extrabold line-clamp-2"
                          : "text-[10px] line-clamp-2"
                  }`}
                >
                  {label}
                </span>
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}
