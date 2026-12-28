import { useId } from "react";
import { cn } from "@/lib/utils";

/**
 * MediNexus Hospital architectural footer visual for the unified sidebar.
 * Mirrors the purple-lavender hospital artwork at the base of the sidebar reference
 * and adapts cleanly to both Light and Dark themes without blocking navigation.
 */
export function SidebarHospitalVisual({
  dark = false,
  className,
}: {
  dark?: boolean;
  className?: string;
}) {
  const uid = useId().replace(/:/g, "");

  return (
    <div
      aria-hidden="true"
      className={cn(
        "relative w-full shrink-0 overflow-hidden select-none pointer-events-none",
        className,
      )}
    >
      {/* Top feather fade into the sidebar surface */}
      <div
        className={cn(
          "pointer-events-none absolute inset-x-0 top-0 z-10 h-6 bg-gradient-to-b to-transparent",
          dark ? "from-[#311066]" : "from-[#F2E9FF]",
        )}
      />

      <svg
        viewBox="0 0 268 104"
        fill="none"
        xmlns="http://www.w3.org/2000/svg"
        className="block h-[86px] w-full object-cover"
        preserveAspectRatio="xMidYMax slice"
      >
        <defs>
          <linearGradient id={`sky-${uid}`} x1="0" y1="0" x2="0" y2="104" gradientUnits="userSpaceOnUse">
            <stop offset="0%" stopColor={dark ? "#311066" : "#F2E9FF"} stopOpacity="0" />
            <stop offset="55%" stopColor={dark ? "#220A4B" : "#E4D1FF"} stopOpacity="0.8" />
            <stop offset="100%" stopColor={dark ? "#160634" : "#D3B3FF"} />
          </linearGradient>
          <linearGradient id={`bldg-${uid}`} x1="60" y1="24" x2="210" y2="92" gradientUnits="userSpaceOnUse">
            <stop offset="0%" stopColor={dark ? "#5B16B8" : "#6A0AD2"} />
            <stop offset="100%" stopColor={dark ? "#360A7A" : "#4B0082"} />
          </linearGradient>
          <linearGradient id={`wing-${uid}`} x1="20" y1="48" x2="248" y2="92" gradientUnits="userSpaceOnUse">
            <stop offset="0%" stopColor={dark ? "#43128C" : "#9E6BFF"} />
            <stop offset="100%" stopColor={dark ? "#2D0B63" : "#7B3FE4"} />
          </linearGradient>
          <linearGradient id={`glow-${uid}`} x1="134" y1="16" x2="134" y2="98" gradientUnits="userSpaceOnUse">
            <stop offset="0%" stopColor="#D8B4FE" stopOpacity="0.45" />
            <stop offset="100%" stopColor="#9400FF" stopOpacity="0" />
          </linearGradient>
          <linearGradient id={`ground-${uid}`} x1="0" y1="88" x2="0" y2="104" gradientUnits="userSpaceOnUse">
            <stop offset="0%" stopColor={dark ? "#2B0C5E" : "#8F4DFF"} stopOpacity="0.55" />
            <stop offset="100%" stopColor={dark ? "#140530" : "#5B0BA3"} stopOpacity="0.92" />
          </linearGradient>
        </defs>

        {/* Soft atmospheric backdrop & hills */}
        <rect width="268" height="104" fill={`url(#sky-${uid})`} />
        <ellipse cx="134" cy="64" rx="115" ry="42" fill={`url(#glow-${uid})`} />
        <path
          d="M0 78C38 66 78 66 118 76C162 86 212 64 268 74V104H0V78Z"
          fill={dark ? "#250B52" : "#DFCAFF"}
          opacity="0.7"
        />

        {/* Side Hospital Wings */}
        <rect x="26" y="54" width="44" height="36" rx="3" fill={`url(#wing-${uid})`} opacity="0.9" />
        <rect x="198" y="54" width="44" height="36" rx="3" fill={`url(#wing-${uid})`} opacity="0.9" />
        {/* Side Wing Windows */}
        <g fill={dark ? "#C8A2FF" : "#EDE2FF"} opacity="0.72">
          <rect x="32" y="61" width="6" height="8" rx="1" />
          <rect x="42" y="61" width="6" height="8" rx="1" />
          <rect x="52" y="61" width="6" height="8" rx="1" />
          <rect x="32" y="73" width="6" height="8" rx="1" />
          <rect x="42" y="73" width="6" height="8" rx="1" />
          <rect x="52" y="73" width="6" height="8" rx="1" />
          <rect x="206" y="61" width="6" height="8" rx="1" />
          <rect x="216" y="61" width="6" height="8" rx="1" />
          <rect x="226" y="61" width="6" height="8" rx="1" />
          <rect x="206" y="73" width="6" height="8" rx="1" />
          <rect x="216" y="73" width="6" height="8" rx="1" />
          <rect x="226" y="73" width="6" height="8" rx="1" />
        </g>

        {/* Central MediNexus Hospital Building */}
        <rect x="64" y="28" width="140" height="62" rx="6" fill={`url(#bldg-${uid})`} />
        <rect x="64" y="28" width="140" height="2.5" rx="1.25" fill="#E9D5FF" opacity="0.9" />

        {/* Facade Glass Grid */}
        <g fill={dark ? "#C084FC" : "#D8B4FE"} opacity="0.45">
          <rect x="74" y="50" width="16" height="14" rx="2" />
          <rect x="95" y="50" width="16" height="14" rx="2" />
          <rect x="116" y="50" width="36" height="14" rx="2" fill="#F3E8FF" opacity="0.55" />
          <rect x="157" y="50" width="16" height="14" rx="2" />
          <rect x="178" y="50" width="16" height="14" rx="2" />
        </g>

        {/* Illuminated Medical Cross + Sign */}
        <rect x="85" y="34" width="11" height="11" rx="2.5" fill="#FFFFFF" opacity="0.95" />
        <path d="M90.5 36.4V42.6M87.4 39.5H93.6" stroke="#7000D8" strokeWidth="2.1" strokeLinecap="round" />
        <text
          x="101"
          y="42.5"
          fill="#FFFFFF"
          fontSize="8.8"
          fontWeight="700"
          fontFamily="system-ui, -apple-system, sans-serif"
          letterSpacing="0.15"
        >
          MediNexus Hospital
        </text>

        {/* Lobby Canopy & Warm Entrance Glow */}
        <rect x="96" y="68" width="76" height="5" rx="2.5" fill="#C084FC" />
        <rect x="108" y="73" width="52" height="17" rx="2" fill="#FDE68A" opacity="0.72" />
        <rect x="122" y="75" width="24" height="15" rx="1.5" fill="#FFFBEB" opacity="0.9" />

        {/* Purple Blossom Trees Framing Left & Right */}
        <g>
          <rect x="15" y="74" width="2.4" height="16" rx="1" fill="#4B0082" />
          <circle cx="16.2" cy="68" r="10.5" fill="#9400FF" opacity="0.88" />
          <circle cx="10.5" cy="72" r="7" fill="#C026D3" opacity="0.82" />
          <circle cx="21.5" cy="71" r="7.5" fill="#C8A2FF" opacity="0.85" />

          <rect x="247" y="76" width="2.2" height="14" rx="1" fill="#4B0082" />
          <circle cx="248" cy="71" r="8.5" fill="#9400FF" opacity="0.85" />
          <circle cx="243" cy="74" r="5.5" fill="#C8A2FF" opacity="0.82" />
        </g>

        {/* Glossy Reflective Courtyard */}
        <rect x="0" y="89" width="268" height="15" fill={`url(#ground-${uid})`} />
        <ellipse cx="134" cy="95" rx="34" ry="3.2" fill="#FDE68A" opacity="0.32" />
      </svg>
    </div>
  );
}
