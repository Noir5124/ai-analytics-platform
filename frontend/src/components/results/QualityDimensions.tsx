import { Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { chartColor, DIMENSION_LABEL, DIMENSIONS } from "../../lib/results";
import type { QualityScores } from "../../lib/results";

interface Props {
  before: QualityScores;
  /** null when cleaning failed: only the before scores are shown. */
  after: QualityScores | null;
}

export function QualityDimensions({ before, after }: Props) {
  const afterDims = after?.dimensions ?? {};
  const present = DIMENSIONS.filter((d) => before.dimensions[d] !== undefined || afterDims[d] !== undefined);
  const missing = DIMENSIONS.filter((d) => !present.includes(d));
  const oneSided = after
    ? present.flatMap((d) => [
        ...(before.dimensions[d] === undefined ? [`${DIMENSION_LABEL[d]} — Before: not enough data`] : []),
        ...(afterDims[d] === undefined ? [`${DIMENSION_LABEL[d]} — After: not enough data`] : []),
      ])
    : [];
  const data = present.map((d) => ({
    name: DIMENSION_LABEL[d],
    Before: before.dimensions[d],
    After: afterDims[d],
  }));

  if (present.length === 0) {
    return <p className="text-sm text-muted-700">Not enough data to score any quality dimension.</p>;
  }

  return (
    <div className="space-y-3">
      <div role="img" aria-label={after ? "Quality score by dimension, before and after cleaning" : "Quality score by dimension, before cleaning"} className="h-[280px] w-full">
        <ResponsiveContainer width="100%" height="100%" minWidth={200} minHeight={200}>
          <BarChart data={data} layout="vertical" margin={{ left: 8, right: 24 }} barGap={4}>
            <CartesianGrid horizontal={false} stroke={chartColor("frost")} />
            <XAxis type="number" domain={[0, 100]} tickLine={false} axisLine={false} fontSize={12} />
            <YAxis type="category" dataKey="name" width={100} tickLine={false} axisLine={false} fontSize={12} />
            <Tooltip cursor={{ fill: chartColor("frost"), opacity: 0.4 }} formatter={(v) => (typeof v === "number" ? v.toFixed(1) : v)} />
            <Legend iconType="circle" wrapperStyle={{ fontSize: 12 }} />
            <Bar dataKey="Before" fill={chartColor("muted")} radius={[0, 4, 4, 0]} barSize={12} />
            {after && <Bar dataKey="After" fill={chartColor("primary")} radius={[0, 4, 4, 0]} barSize={12} />}
          </BarChart>
        </ResponsiveContainer>
      </div>
      {oneSided.length > 0 && (
        <ul className="text-xs text-muted-700">
          {oneSided.map((note) => (
            <li key={note}>{note}.</li>
          ))}
        </ul>
      )}
      {missing.length > 0 && (
        <p className="text-xs text-muted-700">
          Not enough data to score: {missing.map((d) => DIMENSION_LABEL[d]).join(", ")}.
        </p>
      )}
    </div>
  );
}
