import { DIMENSION_LABEL, DIMENSIONS } from "../../lib/results";
import type { QualityPayload } from "../../lib/results";
import { Card } from "../ui/Card";

const NO_DATA = "Not enough data";
const fmt = (v: number) => v.toFixed(1); // one decimal: 99.5 must never read as 100
const pct = (v: number) => `${Math.max(0, Math.min(100, v))}%`;

function DeltaChip({ delta }: { delta: number }) {
  const rounded = Math.round(delta * 10) / 10;
  if (rounded === 0) {
    return <span className="rounded-full bg-muted-100 px-2.5 py-0.5 text-xs font-medium text-muted-700">No change from before</span>;
  }
  const up = rounded > 0;
  return (
    <span className={`rounded-full px-2.5 py-0.5 text-xs font-medium ${up ? "bg-success/15 text-success" : "bg-danger/15 text-danger"}`}>
      {up ? "▲ +" : "▼ "}
      {fmt(rounded)} from before
    </span>
  );
}

function Value({ v, className = "" }: { v: number | undefined | null; className?: string }) {
  return v === undefined || v === null ? (
    <span title={NO_DATA} className={className}>—</span>
  ) : (
    <span className={className}>{fmt(v)}</span>
  );
}

function Track({
  fill,
  tick,
  label,
  thin = false,
}: {
  fill: number | null | undefined;
  tick: number | null | undefined;
  label?: string;
  thin?: boolean;
}) {
  return (
    <div
      role={label ? "img" : undefined}
      aria-label={label}
      className={`relative w-full rounded-full bg-frost-light ${thin ? "h-1.5" : "h-3"}`}
    >
      {fill !== null && fill !== undefined && (
        <div className="h-full rounded-full bg-primary transition-[width]" style={{ width: pct(fill) }} />
      )}
      {tick !== null && tick !== undefined && (
        <div
          data-testid="before-marker"
          className={`absolute -translate-x-1/2 rounded-full bg-muted-600 ring-2 ring-white ${thin ? "-top-0.5 h-2.5 w-0.5" : "-top-1 h-5 w-1"}`}
          style={{ left: pct(tick) }}
        />
      )}
    </div>
  );
}

export function ScoreCard({ quality, note }: { quality: QualityPayload | null; note: string[] }) {
  if (!quality) {
    return (
      <Card className="flex h-full items-center justify-center">
        <p className="text-sm text-muted-700">Not available</p>
      </Card>
    );
  }
  const failed = quality.after === null;
  const before = quality.before.overall;
  const main = failed ? before : (quality.after?.overall ?? null);

  return (
    <Card className="flex h-full flex-col gap-5">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <h2 className="text-sm font-semibold text-primary-900">Data quality score</h2>
        {!failed && quality.delta !== null && <DeltaChip delta={quality.delta} />}
      </div>

      {main === null ? (
        <div className="py-6">
          <p className="text-base font-semibold text-primary-900">{NO_DATA}</p>
          <p className="text-xs text-muted-700">There was nothing to measure for a quality score.</p>
        </div>
      ) : (
        <div className="space-y-4">
          <div className="flex flex-wrap items-baseline gap-x-3 gap-y-1">
            {failed ? (
              <>
                <span className="text-5xl font-semibold tabular-nums text-primary-900">{fmt(main)}</span>
                <span className="text-sm text-muted-700">Before cleaning — cleaning failed</span>
              </>
            ) : (
              <>
                <Value v={before} className="text-2xl font-medium tabular-nums text-muted-600" />
                <span aria-hidden="true" className="text-xl text-muted-500">→</span>
                <span className="text-5xl font-semibold tabular-nums text-primary">{fmt(main)}</span>
                <span className="text-sm text-muted-700">out of 100</span>
              </>
            )}
          </div>
          <Track
            fill={main}
            tick={failed ? null : before}
            label={`Data quality score ${fmt(main)} out of 100${failed ? " (before cleaning)" : ""}`}
          />
        </div>
      )}

      <ul aria-label="Quality by dimension" className="space-y-2.5">
        {DIMENSIONS.map((d) => {
          const b = quality.before.dimensions[d];
          const a = quality.after?.dimensions[d];
          if (b === undefined && (failed || a === undefined)) return null;
          return (
            <li key={d} className="grid grid-cols-[6.5rem_1fr_auto] items-center gap-3 text-xs">
              <span className="text-muted-700">{DIMENSION_LABEL[d]}</span>
              <Track fill={failed ? b : a} tick={failed ? null : b} thin />
              <span className="min-w-[6.5rem] text-right tabular-nums text-primary-900">
                {failed ? (
                  <Value v={b} />
                ) : (
                  <>
                    <Value v={b} className="text-muted-600" /> → <Value v={a} className="font-medium" />
                  </>
                )}
              </span>
            </li>
          );
        })}
      </ul>

      {!failed && note.length > 0 && (
        <p className="mt-auto text-xs text-muted-700">
          {[...note, `before cleaning: ${before === null ? "not enough data" : fmt(before)}`].join(" · ")}
        </p>
      )}
    </Card>
  );
}
