import { DIMENSION_LABEL, DIMENSIONS } from "../../lib/results";
import type { Dimension, QualityScores } from "../../lib/results";

interface Props {
  before: QualityScores;
  /** null when cleaning failed: only the before scores are shown. */
  after: QualityScores | null;
}

const CAPTION: Record<Dimension, string> = {
  completeness: "Cells that are filled in",
  validity: "Values of the right type and range",
  uniqueness: "Rows that aren't duplicates",
  consistency: "Categories spelled one way",
  timeliness: "Dates that are realistic",
};

/** Axis range zoomed to the data: 2 points of headroom below the lowest score, snapped down to a multiple of 5. */
export function scoreDomain(values: number[]): [number, number] {
  if (values.length === 0) return [0, 100];
  const min = Math.min(...values);
  if (min >= 100) return [90, 100];
  return [Math.max(0, Math.floor((min - 2) / 5) * 5), 100];
}

export function axisTicks([lo, hi]: [number, number]): number[] {
  const range = hi - lo;
  const n = [4, 5, 3, 2].find((c) => range % c === 0) ?? 4;
  return Array.from({ length: n + 1 }, (_, i) => lo + (i * range) / n);
}

const f1 = (v: number) => v.toFixed(1);

function formatDelta(d: number): string {
  if (d > 0) return `+${f1(d)}`;
  if (d < 0) return `−${f1(-d)}`;
  return "No change";
}

type Trend = "up" | "down" | "same";

const LINE_CLASS: Record<Trend, string> = { up: "bg-success", down: "bg-danger", same: "bg-muted" };
const TEXT_CLASS: Record<Trend, string> = { up: "text-success", down: "text-danger", same: "text-muted-700" };
const DOT_CLASS: Record<Trend, string> = { up: "fill-success", down: "fill-danger", same: "fill-primary" };

function Dot({ x, filled, title, tone }: { x: number; filled: boolean; title: string; tone: string }) {
  return (
    <svg
      viewBox="0 0 16 16"
      className="absolute top-1/2 h-4 w-4 -translate-x-1/2 -translate-y-1/2"
      style={{ left: `${x}%` }}
    >
      <title>{title}</title>
      {filled ? (
        <circle cx="8" cy="8" r="6" className={tone} stroke="white" strokeWidth="2" />
      ) : (
        <circle cx="8" cy="8" r="5" className="fill-white stroke-muted-600" strokeWidth="2" />
      )}
    </svg>
  );
}

const GRID =
  "grid grid-cols-[minmax(5.5rem,1fr)_minmax(160px,2.4fr)_5.5rem] items-center gap-x-3 sm:grid-cols-[minmax(10rem,1fr)_minmax(160px,2.4fr)_8.5rem] sm:gap-x-4";

export function QualityDimensions({ before, after }: Props) {
  const afterDims = after?.dimensions ?? {};
  const rows = DIMENSIONS.map((d) => ({ d, b: before.dimensions[d], a: afterDims[d] }));
  const all = rows.flatMap((r) => [r.b, r.a]).filter((v): v is number => typeof v === "number");
  if (all.length === 0) {
    return <p className="text-sm text-muted-700">Not enough data to score any quality dimension.</p>;
  }
  const domain = scoreDomain(all);
  const [lo, hi] = domain;
  const ticks = axisTicks(domain);
  const pos = (v: number) => Math.min(100, Math.max(0, ((v - lo) / (hi - lo)) * 100));

  return (
    <div className="space-y-3">
      {!after && <p className="text-xs text-muted-700">Cleaning failed — showing original data only</p>}
      <div className={`${GRID} text-[11px] text-muted-700`} aria-hidden="true">
        <span />
        <div className="relative mx-2 h-4">
          {ticks.map((t) => (
            <span key={t} className="absolute -translate-x-1/2 tabular-nums" style={{ left: `${pos(t)}%` }}>
              {Number.isInteger(t) ? t : t.toFixed(1)}
            </span>
          ))}
        </div>
        <span className="text-right">Change</span>
      </div>
      <ul
        aria-label={after ? "Quality score by dimension, before and after cleaning" : "Quality score by dimension, before cleaning"}
        className="divide-y divide-frost/70"
      >
        {rows.map(({ d, b, a }) => {
          const label = DIMENSION_LABEL[d];
          const hasB = b !== undefined;
          const hasA = a !== undefined;
          let trend: Trend = "same";
          let change: string;
          if (!after) change = "—";
          else if (!hasB && !hasA) change = "Not enough data";
          else if (!hasB) change = "Not enough data before";
          else if (!hasA) change = "Not enough data after";
          else {
            const delta = Math.round((a - b) * 10) / 10;
            trend = delta > 0 ? "up" : delta < 0 ? "down" : "same";
            change = formatDelta(delta);
          }
          let aria: string;
          if (!hasB && !hasA) aria = `${label}: not enough data`;
          else if (!after) aria = `${label}: before ${f1(b as number)}, cleaning failed`;
          else if (hasB && hasA) aria = `${label}: before ${f1(b)}, after ${f1(a)}, change ${change === "No change" ? "none" : change}`;
          else if (hasB) aria = `${label}: before ${f1(b)}, after not enough data`;
          else aria = `${label}: before not enough data, after ${f1(a as number)}`;
          const joined = hasB && hasA && trend !== "same";
          const from = joined ? Math.min(pos(b), pos(a)) : 0;
          const to = joined ? Math.max(pos(b), pos(a)) : 0;
          const showBefore = hasB && !(hasA && trend === "same");
          return (
            <li key={d} aria-label={aria} className={`${GRID} rounded-lg px-1 py-3 transition-colors hover:bg-frost/30`}>
              <div className="min-w-0">
                <div className="text-sm font-medium text-primary-900">{label}</div>
                <div className="hidden truncate text-xs text-muted-700 sm:block">{CAPTION[d]}</div>
              </div>
              <div className="relative mx-2 h-6">
                <div className="absolute inset-x-0 top-1/2 h-px -translate-y-1/2 bg-frost" />
                {ticks.map((t) => (
                  <div key={t} className="absolute inset-y-0 w-px bg-frost/60" style={{ left: `${pos(t)}%` }} />
                ))}
                {!hasB && !hasA && (
                  <span className="absolute inset-0 flex items-center justify-center text-xs text-muted-700">No score</span>
                )}
                {joined && (
                  <div
                    data-testid={`line-${d}`}
                    className={`absolute top-1/2 h-0.5 -translate-y-1/2 rounded-full ${LINE_CLASS[trend]}`}
                    style={{ left: `${from}%`, width: `${to - from}%` }}
                  />
                )}
                {showBefore && <Dot x={pos(b as number)} filled={false} tone="" title={`Before: ${f1(b as number)}`} />}
                {hasA && <Dot x={pos(a)} filled tone={DOT_CLASS[trend]} title={`After: ${f1(a)}`} />}
              </div>
              <div className="text-right text-xs">
                <span className={`font-semibold ${TEXT_CLASS[trend]}`}>{change}</span>
                {hasA && <span className="ml-1.5 tabular-nums text-muted-700">{f1(a)}</span>}
              </div>
            </li>
          );
        })}
      </ul>
      <div className="flex items-center gap-4 pt-1 text-xs text-muted-700">
        <span className="inline-flex items-center gap-1.5">
          <svg viewBox="0 0 16 16" className="h-3.5 w-3.5" aria-hidden="true">
            <circle cx="8" cy="8" r="5" className="fill-white stroke-muted-600" strokeWidth="2" />
          </svg>
          Before
        </span>
        {after && (
          <span className="inline-flex items-center gap-1.5">
            <svg viewBox="0 0 16 16" className="h-3.5 w-3.5" aria-hidden="true">
              <circle cx="8" cy="8" r="6" className="fill-primary" />
            </svg>
            After
          </span>
        )}
      </div>
    </div>
  );
}
