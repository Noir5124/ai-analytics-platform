import { Sparkline } from "../components/kpis/Sparkline";
import { Badge } from "../components/ui/Badge";

const SCORE = 92;
const R = 26;
const C = 2 * Math.PI * R;

function Tile({ label, value, delta, values, colour }: { label: string; value: string; delta: string; values: number[]; colour: "success" | "primary" }) {
  return (
    <div className="solid-inset rounded-lg border border-line p-3">
      <p className="text-xs text-ink-3">{label}</p>
      <p className="mt-0.5 text-xl font-semibold tabular-nums text-ink">{value}</p>
      <p className="text-xs tabular-nums text-ink-2">{delta}</p>
      <div className="mt-1">
        <Sparkline values={values} label={`${label} trend`} size="compact" colour={colour} />
      </div>
    </div>
  );
}

/** Static, decorative mini-dashboard with hard-coded demo numbers. */
export function AuthPreview() {
  return (
    <div aria-hidden="true" className="solid-inset relative rounded-xl border border-line p-4 shadow-card">
      <span className="absolute right-3 top-3 rounded-md bg-surface-2 px-2 py-0.5 text-xs text-ink-3">Example</span>
      <div className="flex items-center gap-4">
        <svg viewBox="0 0 64 64" className="h-16 w-16 shrink-0 -rotate-90">
          <circle cx="32" cy="32" r={R} fill="none" strokeWidth="6" className="stroke-surface-3" />
          <circle cx="32" cy="32" r={R} fill="none" strokeWidth="6" strokeLinecap="round" className="stroke-primary" strokeDasharray={`${(SCORE / 100) * C} ${C}`} />
        </svg>
        <div className="space-y-1">
          <p className="text-sm font-medium text-ink">Sales orders</p>
          <Badge tone="success">Data quality {SCORE}</Badge>
        </div>
      </div>
      <div className="mt-3 grid grid-cols-2 gap-3">
        <Tile label="Revenue" value="$1.24M" delta="+8.2% vs Aug" values={[4, 5, 4.6, 6, 6.4, 7.2, 8]} colour="success" />
        <Tile label="On-time delivery" value="94%" delta="+1.1 pts vs Aug" values={[6, 5.5, 6.2, 6.8, 6.5, 7.1, 7.4]} colour="primary" />
      </div>
    </div>
  );
}
