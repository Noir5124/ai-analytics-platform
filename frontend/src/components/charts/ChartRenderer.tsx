import type { ReactElement } from "react";
import type { ChartSpec } from "../../lib/charts";
import { ErrorBoundary } from "../ui/ErrorBoundary";
import { BarChart } from "./BarChart";
import { BoxPlot } from "./BoxPlot";
import { ChartCard } from "./ChartCard";
import { DonutChart } from "./DonutChart";
import { Heatmap } from "./Heatmap";
import { HistogramChart } from "./HistogramChart";
import { LollipopChart } from "./LollipopChart";
import { LineAreaChart } from "./LineAreaChart";
import { ScatterChart } from "./ScatterChart";
import { StackedBarChart } from "./StackedBarChart";

const RENDERERS: Record<string, (spec: ChartSpec) => ReactElement> = {
  line: (s) => <LineAreaChart spec={s} />,
  area: (s) => <LineAreaChart spec={s} />,
  bar: (s) => <BarChart spec={s} />,
  hbar: (s) => <BarChart spec={s} />,
  lollipop: (s) => <LollipopChart spec={s} />,
  stacked_bar: (s) => <StackedBarChart spec={s} />,
  donut: (s) => <DonutChart spec={s} />,
  histogram: (s) => <HistogramChart spec={s} />,
  box: (s) => <BoxPlot spec={s} />,
  scatter: (s) => <ScatterChart spec={s} />,
  heatmap: (s) => <Heatmap spec={s} />,
};

const notice = (title: string, message: string) => (
  <div className="rounded-xl border border-dashed border-frost-dark bg-frost-light/40 p-5 text-sm">
    <p className="font-medium text-primary-900">{title}</p>
    <p className="mt-0.5 text-xs text-muted-700">{message}</p>
  </div>
);

function Chart({ spec }: { spec: ChartSpec }) {
  if (!Array.isArray(spec.data) || spec.data.length === 0) return null;
  const render = Object.prototype.hasOwnProperty.call(RENDERERS, spec.type) ? RENDERERS[spec.type] : undefined;
  if (!render) return notice(spec.title, "Chart type not supported");
  return <ChartCard spec={spec}>{render(spec)}</ChartCard>;
}

/** Picks the chart for `spec.type`. Specs without data render nothing; unknown types and charts that fail to
 *  render show a small notice instead of taking the page down. */
export function ChartRenderer({ spec }: { spec: ChartSpec }) {
  return (
    <ErrorBoundary key={spec.id} fallback={notice(spec.title, "This chart couldn't be displayed")}>
      <Chart spec={spec} />
    </ErrorBoundary>
  );
}
