import { useId } from "react";
import { cn } from "@/lib/utils";

export function LogoMark({ className }: { className?: string }) {
  const gradId = useId();
  return (
    <svg
      viewBox="0 0 36 36"
      fill="none"
      aria-hidden="true"
      className={cn("h-7 w-7 shrink-0", className)}
    >
      <defs>
        <linearGradient id={gradId} x1="0%" y1="0%" x2="100%" y2="100%">
          <stop offset="0%" stopColor="#4B0082" />
          <stop offset="55%" stopColor="#7000D8" />
          <stop offset="100%" stopColor="#9400FF" />
        </linearGradient>
      </defs>
      <rect width="36" height="36" rx="10" fill={`url(#${gradId})`} />
      <path
        d="M8.5 25V12.5C8.5 11.4 9.7 10.8 10.6 11.5L18 17.8L25.4 11.5C26.3 10.8 27.5 11.4 27.5 12.5V25"
        stroke="white"
        strokeWidth="3.2"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  );
}

export function Logo({ onDark = false, className }: { onDark?: boolean; className?: string }) {
  return (
    <span className={cn("inline-flex items-center gap-2.5", className)}>
      <LogoMark className="h-7 w-7" />
      <span
        className={cn(
          "font-display text-lg font-bold tracking-tight",
          onDark ? "text-white" : "text-[#17132B]",
        )}
      >
        MediNexus{" "}
        <span
          className={
            onDark
              ? "text-[#DFC4FF]"
              : "bg-gradient-to-r from-[#7000D8] to-[#9400FF] bg-clip-text text-transparent"
          }
        >
          AI
        </span>
      </span>
    </span>
  );
}
