import { cn } from "@/lib/utils";

const tones = {
  ok: "bg-emerald-50 text-emerald-700 ring-emerald-200",
  warn: "bg-amber-50 text-amber-800 ring-amber-200",
  danger: "bg-red-50 text-red-700 ring-red-200",
  info: "bg-purple-50 text-[#7000D8] ring-purple-200",
  neutral: "bg-[#F5EEFF] text-[#4C3F72] ring-purple-200/80",
};
export type Tone = keyof typeof tones;

export function StatusBadge({
  tone = "neutral",
  children,
  status,
  className,
}: {
  tone?: Tone;
  children?: React.ReactNode;
  status?: string;
  className?: string;
}) {
  return (
    <span
      className={cn(
        "inline-flex items-center rounded-full px-2.5 py-0.5 text-xs font-semibold ring-1 ring-inset",
        tones[tone],
        className,
      )}
    >
      {children ?? status}
    </span>
  );
}

export function toneFor(status: string): Tone {
  const s = status.toLowerCase();
  if (/(confirmed|released|verified|normal|success|approved|completed|dispensed|settled|healthy|active)/.test(s)) return "ok";
  if (/(pending|waiting|processing|busy|review|collected|verification|requested|in_progress|monitoring)/.test(s)) return "warn";
  if (/(blocked|rejected|failed|critical|cancelled|expired|at_risk)/.test(s)) return "danger";
  return "neutral";
}
