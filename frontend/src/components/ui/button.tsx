import * as React from "react";
import { cn } from "@/lib/utils";

type Props = React.ButtonHTMLAttributes<HTMLButtonElement> & {
  variant?: "primary" | "secondary" | "ghost" | "danger" | "onDark";
  size?: "sm" | "md" | "lg";
  isLoading?: boolean;
};

const variants = {
  primary:
    "bg-gradient-to-r from-[#5B0BA3] via-[#7000D8] to-[#9400FF] text-white shadow-[0_6px_18px_rgba(112,0,216,0.28)] hover:brightness-105 active:brightness-95",
  secondary:
    "bg-white/90 text-[#2E1065] border border-purple-200/90 hover:bg-purple-50/90 active:bg-purple-100/80 shadow-xs",
  ghost: "text-[#3B286B] hover:bg-purple-50 active:bg-purple-100/70",
  danger: "bg-red-600 text-white hover:bg-red-700 active:bg-red-800 shadow-xs",
  onDark: "bg-white/15 text-white border border-white/25 hover:bg-white/20 active:bg-white/25",
};
const sizes = {
  sm: "h-8 px-3 text-xs rounded-xl",
  md: "h-9 px-4 text-sm rounded-xl",
  lg: "h-11 px-5 text-sm rounded-xl",
};

export const Button = React.forwardRef<HTMLButtonElement, Props>(function Button(
  { className, variant = "primary", size = "md", isLoading = false, disabled, children, ...props },
  ref,
) {
  return (
    <button
      ref={ref}
      className={cn(
        "inline-flex items-center justify-center gap-2 rounded-control font-semibold transition-all duration-base disabled:cursor-not-allowed disabled:opacity-60",
        variants[variant],
        sizes[size],
        className,
      )}
      disabled={disabled || isLoading}
      aria-busy={isLoading || undefined}
      {...props}
    >
      {isLoading && (
        <span
          aria-hidden="true"
          className="h-4 w-4 animate-spin rounded-full border-2 border-current border-r-transparent"
        />
      )}
      {children}
    </button>
  );
});

export const linkButton = (
  variant: keyof typeof variants = "primary",
  size: keyof typeof sizes = "md",
  extra?: string,
) =>
  cn(
    "inline-flex items-center justify-center gap-2 rounded-control font-semibold transition-all duration-base",
    variants[variant],
    sizes[size],
    extra,
  );
