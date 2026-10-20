import type { RunStatus } from "../../lib/runs";

const DOT: Record<RunStatus, string> = {
  queued: "bg-muted",
  running: "bg-primary animate-pulse",
  done: "bg-success",
  partial: "bg-warning",
  failed: "bg-danger",
};

export function RunStatusDot({ status }: { status: RunStatus }) {
  return (
    <span role="img" aria-label={`Status: ${status}`} className={`inline-block h-2 w-2 shrink-0 rounded-full ring-2 ring-white/70 ${DOT[status]}`} />
  );
}
