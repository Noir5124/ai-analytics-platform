import type { ReactElement } from "react";
import type { ChartSpec } from "../../lib/charts";
import { BarChart } from "./BarChart";
import { BoxPlot } from "./BoxPlot";
import { ChartCard } from "./ChartCard";
import { DonutChart } from "./DonutChart";
import { Heatmap } from "./Heatmap";
import { HistogramChart } from "./HistogramChart";
import { LineAreaChart } from "./LineAreaChart";
import { ScatterChart } from "./ScatterChart";
import { StackedBarChart } from "./StackedBarChart";

const RENDERERS: Record<string, (spec: ChartSpec) => ReactElement> = {
  line: (s) => <LineAreaChart spec={s} />,
  area: (s) => <LineAreaChart spec={s} />,
  bar: (s) => <BarChart spec={s} />,
  hbar: (s) => <BarChart spec={s} />,
  stacked_bar: (s) => <StackedBarChart spec={s} />,
  donut: (s) => <DonutChart spec={s} />,
  histogram: (s) => <HistogramChart spec={s} />,
  box: (s) => <BoxPlot spec={s} />,
  scatter: (s) => <ScatterChart spec={s} />,
  heatmap: (s) => <Heatmap spec={s} />,
};

/** Picks the chart for `spec.type`. Specs without data render nothing; unknown types render a small notice. */
export function ChartRenderer({ spec }: { spec: ChartSpec }) {
  if (!Array.isArray(spec.data) || spec.data.length === 0) return null;
  const render = Object.prototype.hasOwnProperty.call(RENDERERS, spec.type) ? RENDERERS[spec.type] : undefined;
  if (!render) {
    return (
      <div className="rounded-xl border border-dashed border-frost-dark bg-frost-light/40 p-5 text-sm">
        <p className="font-medium text-primary-900">{spec.title}</p>
        <p className="mt-0.5 text-xs text-muted-700">Chart type not supported</p>
      </div>
    );
  }
  return <ChartCard spec={spec}>{render(spec)}</ChartCard>;
}
