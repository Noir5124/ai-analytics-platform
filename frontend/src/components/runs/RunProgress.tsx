import { Check, X } from "lucide-react";
import type { RunOut, StageOut } from "../../lib/runs";

function StageIcon({ stage }: { stage: StageOut }) {
  const label = `${stage.label}: ${stage.status}`;
  const base = "flex h-6 w-6 items-center justify-center rounded-full";
  switch (stage.status) {
    case "done":
      return (
        <span role="img" aria-label={label} className={`${base} bg-success-soft text-success`}>
          <Check className="h-3.5 w-3.5" aria-hidden="true" />
        </span>
      );
    case "failed":
      return (
        <span role="img" aria-label={label} className={`${base} bg-danger-soft text-danger`}>
          <X className="h-3.5 w-3.5" aria-hidden="true" />
        </span>
      );
    case "running":
      return (
        <span role="img" aria-label={label} className={`${base} bg-primary-soft`}>
          <span className="h-2.5 w-2.5 animate-pulse rounded-full bg-primary" />
        </span>
      );
    default:
      return (
        <span role="img" aria-label={label} className={`${base} border border-line-strong bg-surface`}>
          <span className="h-1.5 w-1.5 rounded-full bg-line-strong" />
        </span>
      );
  }
}

const TEXT: Record<StageOut["status"], string> = {
  pending: "text-ink-3",
  running: "font-medium text-primary",
  done: "text-ink",
  failed: "font-medium text-danger",
};

export function RunProgress({ run }: { run: RunOut }) {
  return (
    <div className="space-y-6">
      <div className="space-y-2">
        <div className="flex items-center justify-between text-sm">
          <span className="font-medium text-ink">{run.status === "queued" ? "Waiting to start…" : "Analysing your data…"}</span>
          <span className="tabular-nums text-ink-2">{run.progress}%</span>
        </div>
        <div
          role="progressbar"
          aria-label="Run progress"
          aria-valuemin={0}
          aria-valuemax={100}
          aria-valuenow={run.progress}
          className="h-2 overflow-hidden rounded-full bg-surface-3"
        >
          <div className="h-full rounded-full bg-primary transition-[width] duration-500" style={{ width: `${run.progress}%` }} />
        </div>
      </div>

      <ol className="space-y-0">
        {run.stages.map((stage, i) => (
          <li key={stage.module} data-status={stage.status} className="relative flex items-center gap-3 pb-5 last:pb-0">
            {i < run.stages.length - 1 && (
              <span aria-hidden="true" className="absolute left-3 top-6 -ml-px h-[calc(100%-1.5rem)] w-px bg-surface-3" />
            )}
            <StageIcon stage={stage} />
            <span className={`text-sm ${TEXT[stage.status]}`}>{stage.label}</span>
          </li>
        ))}
      </ol>
    </div>
  );
}
