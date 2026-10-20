import { Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { chartColor, DIMENSION_LABEL, DIMENSIONS } from "../../lib/results";
import type { QualityScores } from "../../lib/results";

interface Props {
  before: QualityScores;
  after: QualityScores;
}

export function QualityDimensions({ before, after }: Props) {
  const present = DIMENSIONS.filter((d) => before.dimensions[d] !== undefined || after.dimensions[d] !== undefined);
  const missing = DIMENSIONS.filter((d) => !present.includes(d));
  const data = present.map((d) => ({
    name: DIMENSION_LABEL[d],
    Before: before.dimensions[d],
    After: after.dimensions[d],
  }));

  if (present.length === 0) {
    return <p className="text-sm text-muted-700">Not enough data to score any quality dimension.</p>;
  }

  return (
    <div className="space-y-3">
      <div role="img" aria-label="Quality score by dimension, before and after cleaning" className="h-[280px] w-full">
        <ResponsiveContainer width="100%" height="100%" minWidth={200} minHeight={200}>
          <BarChart data={data} layout="vertical" margin={{ left: 8, right: 24 }} barGap={4}>
            <CartesianGrid horizontal={false} stroke={chartColor("frost")} />
            <XAxis type="number" domain={[0, 100]} tickLine={false} axisLine={false} fontSize={12} />
            <YAxis type="category" dataKey="name" width={100} tickLine={false} axisLine={false} fontSize={12} />
            <Tooltip cursor={{ fill: chartColor("frost"), opacity: 0.4 }} formatter={(v) => (typeof v === "number" ? v.toFixed(1) : v)} />
            <Legend iconType="circle" wrapperStyle={{ fontSize: 12 }} />
            <Bar dataKey="Before" fill={chartColor("muted")} radius={[0, 4, 4, 0]} barSize={12} />
            <Bar dataKey="After" fill={chartColor("primary")} radius={[0, 4, 4, 0]} barSize={12} />
          </BarChart>
        </ResponsiveContainer>
      </div>
      {missing.length > 0 && (
        <p className="text-xs text-muted-700">
          Not enough data to score: {missing.map((d) => DIMENSION_LABEL[d]).join(", ")}.
        </p>
      )}
    </div>
  );
}
