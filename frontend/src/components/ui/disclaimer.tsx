import { ShieldCheck } from "lucide-react";
import { cn } from "@/lib/utils";

const copy = {
  ai: "AI assistance is for informational and decision-support purposes and does not replace a qualified healthcare professional.",
  xray: "AI-assisted screening — requires qualified clinical review.",
  medicine: "Medication information should be verified with a qualified doctor or pharmacist.",
};

export function Disclaimer({ kind = "ai", className }: { kind?: keyof typeof copy; className?: string }) {
  return (
    <p className={cn("flex items-start gap-2 rounded-control bg-brand-50 px-3 py-2 text-xs text-brand-700", className)}>
      <ShieldCheck aria-hidden className="mt-0.5 h-4 w-4 shrink-0" />
      <span>{copy[kind]}</span>
    </p>
  );
}
