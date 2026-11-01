import { ArrowRight, Check } from "lucide-react";
import { ACTION_LABEL, actionCount, actionLabel } from "../../lib/results";
import type { CleaningPayload } from "../../lib/results";
import { Card } from "../ui/Card";

function cleaningSteps(cleaning: CleaningPayload): { action: string; count: number; text: string }[] {
  const counts = new Map<string, number>(Object.entries(cleaning.summary));
  for (const a of cleaning.actions) if (!counts.has(a.action)) counts.set(a.action, (counts.get(a.action) ?? 0) + a.rows_affected);
  const known = Object.keys(ACTION_LABEL);
  const rank = (k: string) => (known.includes(k) ? known.indexOf(k) : known.length);
  return [...counts.entries()]
    .filter(([, c]) => c > 0)
    .sort((a, b) => rank(a[0]) - rank(b[0]))
    .map(([action, count]) => ({ action, count, text: actionCount(cleaning, action, count) }));
}

const linkClass = "mt-auto inline-flex items-center gap-1 self-start text-sm font-medium text-primary hover:text-ink";

export function CleaningSummary({ cleaning, onOpen }: { cleaning: CleaningPayload | null; onOpen: () => void }) {
  const steps = cleaning ? cleaningSteps(cleaning) : [];
  return (
    <Card accent="operations" className="flex h-full flex-col gap-4">
      <h2 className="text-sm font-semibold text-ink">What cleaning did</h2>
      {!cleaning ? (
        <p className="text-sm text-ink-2">Cleaning results are not available.</p>
      ) : steps.length === 0 ? (
        <p className="text-sm text-ink-2">No changes were needed — your data was already clean.</p>
      ) : (
        <ol className="space-y-2.5">
          {steps.map((s) => (
            <li key={s.action} className="flex items-center gap-3 text-sm">
              <span className="flex h-5 w-5 shrink-0 items-center justify-center rounded-full bg-success-soft text-success">
                <Check className="h-3 w-3" aria-hidden="true" />
              </span>
              <span className="flex-1 text-ink">{actionLabel(s.action)}</span>
              <span className="font-medium tabular-nums text-ink">{s.text}</span>
            </li>
          ))}
        </ol>
      )}
      {cleaning && (
        <button type="button" onClick={onOpen} className={linkClass}>
          View cleaning report <ArrowRight className="h-4 w-4" aria-hidden="true" />
        </button>
      )}
    </Card>
  );
}
