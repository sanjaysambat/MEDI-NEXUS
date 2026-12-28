import * as React from "react";
import { cn } from "@/lib/utils";

type FieldProps = { label: string; error?: string; hint?: string; id: string; children: React.ReactNode };

export function Field({ label, error, hint, id, children }: FieldProps) {
  return (
    <div className="space-y-1.5">
      <label htmlFor={id} className="text-sm font-semibold text-navy-800">{label}</label>
      {children}
      {hint && !error && <p className="text-xs text-mist-600">{hint}</p>}
      {error && <p id={`${id}-error`} role="alert" className="text-xs font-medium text-danger">{error}</p>}
    </div>
  );
}

export const inputClass = (invalid?: boolean) =>
  cn("h-11 w-full rounded-control border bg-white px-3 text-sm text-navy-900 placeholder:text-mist-400 transition-colors duration-base",
    invalid ? "border-danger" : "border-mist-200 hover:border-mist-400");

export const Input = React.forwardRef<HTMLInputElement, React.InputHTMLAttributes<HTMLInputElement> & { invalid?: boolean }>(
  function Input({ className, invalid, ...p }, ref) {
    return <input ref={ref} aria-invalid={invalid || undefined} className={cn(inputClass(invalid), className)} {...p} />;
  },
);

export const Select = React.forwardRef<HTMLSelectElement, React.SelectHTMLAttributes<HTMLSelectElement> & { invalid?: boolean }>(
  function Select({ className, invalid, children, ...p }, ref) {
    return <select ref={ref} aria-invalid={invalid || undefined} className={cn(inputClass(invalid), className)} {...p}>{children}</select>;
  },
);
