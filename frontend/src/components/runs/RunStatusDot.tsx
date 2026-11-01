import type { RunStatus } from "../../lib/runs";

const DOT: Record<RunStatus, string> = {
  queued: "bg-ink-3",
  running: "bg-primary animate-pulse",
  done: "bg-success",
  partial: "bg-warning",
  failed: "bg-danger",
};

export function RunStatusDot({ status, active = false }: { status: RunStatus; active?: boolean }) {
  return (
    <span
      role="img"
      aria-label={`Status: ${status}`}
      className={`inline-block shrink-0 rounded-full ${DOT[status]} ${active ? "h-2.5 w-2.5 ring-2 ring-surface" : "h-2 w-2"}`}
    />
  );
}
