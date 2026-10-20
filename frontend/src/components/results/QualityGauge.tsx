import { PolarAngleAxis, RadialBar, RadialBarChart } from "recharts";
import { chartColor } from "../../lib/results";

interface Props {
  score: number | null;
  delta: number | null;
  /** Replaces the "out of 100" line, e.g. when the score is not an after-cleaning score. */
  caption?: string;
}

function DeltaChip({ delta }: { delta: number }) {
  const rounded = Math.round(delta * 10) / 10;
  if (rounded === 0) {
    return <span className="rounded-full bg-muted-100 px-2.5 py-0.5 text-xs font-medium text-muted-700">No change from before</span>;
  }
  const up = rounded > 0;
  return (
    <span
      className={`rounded-full px-2.5 py-0.5 text-xs font-medium ${up ? "bg-success/15 text-success" : "bg-danger/15 text-danger"}`}
    >
      {up ? "▲ +" : "▼ "}
      {rounded.toFixed(1)} from before
    </span>
  );
}

export function QualityGauge({ score, delta, caption }: Props) {
  if (score === null) {
    return (
      <div className="flex h-[200px] flex-col items-center justify-center gap-1 text-center">
        <p className="text-base font-semibold text-primary-900">Not enough data</p>
        <p className="text-xs text-muted-700">There was nothing to measure for a quality score.</p>
      </div>
    );
  }

  const shown = score.toFixed(1); // one decimal: 99.5 must never read as 100
  return (
    <div className="flex flex-col items-center gap-3">
      <div
        role="img"
        aria-label={`Data quality score ${shown} out of 100`}
        className="relative h-[180px] w-[180px]"
      >
        <RadialBarChart
          width={180}
          height={180}
          innerRadius="78%"
          outerRadius="100%"
          data={[{ value: score }]}
          startAngle={210}
          endAngle={-30}
          barSize={14}
        >
          <PolarAngleAxis type="number" domain={[0, 100]} tick={false} axisLine={false} />
          <RadialBar dataKey="value" cornerRadius={8} fill={chartColor("primary")} background={{ fill: chartColor("frost") }} />
        </RadialBarChart>
        <div className="pointer-events-none absolute inset-0 flex flex-col items-center justify-center">
          <span className="text-3xl font-semibold tabular-nums text-primary-900">{shown}</span>
          <span className="max-w-[110px] text-center text-xs text-muted-700">{caption ?? "out of 100"}</span>
        </div>
      </div>
      {delta !== null && <DeltaChip delta={delta} />}
    </div>
  );
}
