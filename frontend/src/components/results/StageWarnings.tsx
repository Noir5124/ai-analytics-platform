import { TriangleAlert } from "lucide-react";

/** Notes a stage attached to its results (for example that cleaning failed and raw data was used). */
export function StageWarnings({ warnings }: { warnings: string[] }) {
  if (warnings.length === 0) return null;
  return (
    <div role="status" className="space-y-1 rounded-xl border border-warning/40 bg-warning/10 px-4 py-3 text-sm text-primary-900">
      {warnings.map((w) => (
        <p key={w} className="flex items-start gap-2">
          <TriangleAlert className="mt-0.5 h-4 w-4 shrink-0 text-warning" aria-hidden="true" />
          <span>{w.charAt(0).toUpperCase() + w.slice(1)}</span>
        </p>
      ))}
    </div>
  );
}
