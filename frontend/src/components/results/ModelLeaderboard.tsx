import { formatStat, METRIC_HELP, metricName, metricsFor, modelLabel, sortLeaderboard } from "../../lib/predictions";
import type { PredictionPayload } from "../../lib/predictions";
import { Badge } from "../ui/Badge";

/** Every candidate scored on unseen data, best first. The simple-guess row is always shown for comparison. */
export function ModelLeaderboard({ prediction }: { prediction: PredictionPayload }) {
  const metrics = metricsFor(prediction);
  const rows = sortLeaderboard(prediction);
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-left text-sm">
        <caption className="sr-only">Models compared on unseen data (mean and spread across 5 test rounds)</caption>
        <thead>
          <tr className="border-b border-frost text-xs uppercase tracking-wide text-muted-700">
            <th scope="col" className="py-2 pr-4 font-semibold">Model</th>
            {metrics.map((k) => (
              <th key={k} scope="col" className="px-3 py-2 text-right font-semibold" title={`${metricName(k)}: ${METRIC_HELP[k] ?? ""}`}>
                {metricName(k)}
                {k === prediction.primary_metric && <span className="ml-1 text-[10px] font-medium normal-case text-primary-600">(ranked by)</span>}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((r) => {
            const baseline = r.model === prediction.baseline_model;
            const best = r.model === prediction.best_model;
            return (
              <tr
                key={r.model}
                data-testid={`model-row-${r.model}`}
                className={`border-b border-frost/70 last:border-0 ${baseline ? "text-muted-700" : "text-primary-900"} ${best ? "bg-primary-50" : ""}`}
              >
                <th scope="row" className="py-2.5 pr-4 font-medium">
                  <span className="flex flex-wrap items-center gap-2">
                    {modelLabel(r.model)}
                    {best && <Badge tone="primary">Best</Badge>}
                    {baseline && <span className="text-xs font-normal">always predicts the average or most common value</span>}
                  </span>
                </th>
                {metrics.map((k) => (
                  <td key={k} className="whitespace-nowrap px-3 py-2.5 text-right tabular-nums">
                    {r.metrics[k] ? formatStat(k, r.metrics[k]) : "—"}
                  </td>
                ))}
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}
