import { Check, X } from "lucide-react";
import type { RunOut, StageOut } from "../../lib/runs";

function StageIcon({ stage }: { stage: StageOut }) {
  const label = `${stage.label}: ${stage.status}`;
  const base = "flex h-6 w-6 items-center justify-center rounded-full";
  switch (stage.status) {
    case "done":
      return (
        <span role="img" aria-label={label} className={`${base} bg-success text-white`}>
          <Check className="h-3.5 w-3.5" aria-hidden="true" />
        </span>
      );
    case "failed":
      return (
        <span role="img" aria-label={label} className={`${base} bg-danger text-white`}>
          <X className="h-3.5 w-3.5" aria-hidden="true" />
        </span>
      );
    case "running":
      return (
        <span role="img" aria-label={label} className={`${base} bg-primary-100`}>
          <span className="h-2.5 w-2.5 animate-pulse rounded-full bg-primary" />
        </span>
      );
    default:
      return (
        <span role="img" aria-label={label} className={`${base} border border-muted-300 bg-white`}>
          <span className="h-1.5 w-1.5 rounded-full bg-muted-300" />
        </span>
      );
  }
}

const TEXT: Record<StageOut["status"], string> = {
  pending: "text-muted-600",
  running: "font-medium text-primary-700",
  done: "text-primary-900",
  failed: "font-medium text-danger",
};

export function RunProgress({ run }: { run: RunOut }) {
  return (
    <div className="space-y-6">
      <div className="space-y-2">
        <div className="flex items-center justify-between text-sm">
          <span className="font-medium text-primary-900">{run.status === "queued" ? "Waiting to start…" : "Analysing your data…"}</span>
          <span className="tabular-nums text-muted-700">{run.progress}%</span>
        </div>
        <div
          role="progressbar"
          aria-label="Run progress"
          aria-valuemin={0}
          aria-valuemax={100}
          aria-valuenow={run.progress}
          className="h-2 overflow-hidden rounded-full bg-frost"
        >
          <div className="h-full rounded-full bg-primary transition-[width] duration-500" style={{ width: `${run.progress}%` }} />
        </div>
      </div>

      <ol className="space-y-0">
        {run.stages.map((stage, i) => (
          <li key={stage.module} data-status={stage.status} className="relative flex items-center gap-3 pb-5 last:pb-0">
            {i < run.stages.length - 1 && (
              <span aria-hidden="true" className="absolute left-3 top-6 -ml-px h-[calc(100%-1.5rem)] w-px bg-frost-dark" />
            )}
            <StageIcon stage={stage} />
            <span className={`text-sm ${TEXT[stage.status]}`}>{stage.label}</span>
          </li>
        ))}
      </ol>
    </div>
  );
}
