import { StatusBadge } from "@/components/ui/badge";

export function Verification({ status }: { status: string }) {
  const tones: Record<string, "ok" | "warn" | "danger" | "info"> = {
    VERIFIED: "ok",
    NEEDS_REVIEW: "warn",
    OUTDATED: "danger",
    UNVERIFIED: "info",
  };
  return (
    <StatusBadge tone={tones[status] ?? "info"}>
      {status.replaceAll("_", " ")}
    </StatusBadge>
  );
}

export function SourceLink({ url }: { url: string | null }) {
  return url ? (
    <a
      href={url}
      target="_blank"
      rel="noopener noreferrer"
      className="mt-3 inline-flex text-sm font-semibold text-medical-700 underline underline-offset-2"
    >
      Official source (opens in new tab)
    </a>
  ) : (
    <p className="mt-3 text-sm text-amber-800">Official source not configured</p>
  );
}

export function VerifiedAt({ date }: { date: string | null }) {
  return (
    <p className="mt-2 text-xs text-slate-500">
      Last verified: {date ? new Date(date).toLocaleDateString() : "Not recorded"}
    </p>
  );
}
