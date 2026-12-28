import { AlertTriangle, SearchX } from "lucide-react";
import { Button } from "./button";

export function EmptyState({
  title,
  body,
  action,
}: {
  title: string;
  body: string;
  action?: React.ReactNode;
}) {
  return (
    <div className="surface flex flex-col items-center gap-3 px-6 py-12 text-center">
      <span className="grid h-12 w-12 place-items-center rounded-2xl bg-purple-100/80 text-[#7000D8]">
        <SearchX aria-hidden className="h-6 w-6" />
      </span>
      <h3 className="text-lg font-semibold text-[#17132B]">{title}</h3>
      <p className="max-w-sm text-sm text-[#5F5282]">{body}</p>
      {action}
    </div>
  );
}

export function ErrorState({
  title = "We couldn't load this",
  body = "Check your connection and try again.",
  onRetry,
}: {
  title?: string;
  body?: string;
  onRetry?: () => void;
}) {
  return (
    <div role="alert" className="surface flex flex-col items-center gap-3 px-6 py-12 text-center">
      <span className="grid h-12 w-12 place-items-center rounded-2xl bg-red-50 text-danger">
        <AlertTriangle aria-hidden className="h-6 w-6" />
      </span>
      <h3 className="text-lg font-semibold text-[#17132B]">{title}</h3>
      <p className="max-w-sm text-sm text-[#5F5282]">{body}</p>
      {onRetry && (
        <Button variant="secondary" onClick={onRetry}>
          Try again
        </Button>
      )}
    </div>
  );
}
