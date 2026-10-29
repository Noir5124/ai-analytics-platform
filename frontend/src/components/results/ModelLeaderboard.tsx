import { topModel } from "../../lib/answer";
import { distinctFormatter } from "../../lib/format";
import { fitInfo, formatMetric, METRIC_HELP, metricName, metricsFor, modelLabel, rankMetric, sortLeaderboard, TRAIN_SCORE_HELP, trainScoreHeader, trainScoreText, UNSTABLE_HELP } from "../../lib/predictions";
import type { LeaderboardRow, PredictionPayload } from "../../lib/predictions";
import { Badge } from "../ui/Badge";

function MetricHead({ k, ranked = false }: { k: string; ranked?: boolean }) {
  return (
    <th scope="col" className="px-3 py-2 text-right font-semibold" title={`${metricName(k)}: ${METRIC_HELP[k] ?? ""}`}>
      {metricName(k)}
      {ranked && <span className="ml-1 text-[10px] font-medium normal-case text-primary-600">(ranked by)</span>}
    </th>
  );
}

function MetricCell({ k, row, fmt }: { k: string; row: LeaderboardRow; fmt: (v: number) => string }) {
  const stat = row.metrics[k];
  return <td className="whitespace-nowrap px-3 py-2.5 text-right tabular-nums">{stat ? `${fmt(stat.mean)} (± ${formatMetric(k, stat.std)})` : "—"}</td>;
}

function tunedTitle(row: LeaderboardRow): string {
  return row.tuning_rows ? `Settings were searched on ${row.tuning_rows.toLocaleString()} rows inside each training round, never on the test rows.` : "Settings were searched inside each training round.";
}

function ModelChips({ row, prediction }: { row: LeaderboardRow; prediction: PredictionPayload }) {
  const inUse = row.model === prediction.best_model;
  const top = topModel(prediction);
  const byError = rankMetric(prediction) === "mae";
  const topElsewhere = !!top && top !== prediction.best_model && row.model === top;
  const topTitle = row.requires_gpu
    ? "Best result overall, but it needs the GPU backend, so it is not the model in use"
    : "Best result overall, but it is within the normal spread of the model in use, so the simpler one is used";
  return (
    <>
      {inUse && <Badge tone="primary" title="The model used for the answer, the drivers and the what-if simulator">In use</Badge>}
      {topElsewhere && <Badge tone="neutral" title={topTitle}>{byError ? "Lowest error" : "Top score"}</Badge>}
      {row.tied && (
        <Badge tone="neutral" title="Scored the same as the best model within the usual spread of results">
          Tied
        </Badge>
      )}
      {row.tuned && (
        <Badge tone="neutral" title={tunedTitle(row)}>
          Tuned
        </Badge>
      )}
      {row.requires_gpu && (
        <Badge tone="neutral" title="Runs only on the GPU backend">
          Needs GPU
        </Badge>
      )}
    </>
  );
}

function FitCell({ row }: { row: LeaderboardRow }) {
  const info = fitInfo(row);
  if (!info && !row.unstable) return <span className="text-muted-700">—</span>;
  return (
    <span className="flex flex-wrap items-center gap-1.5">
      {info && (
        <Badge tone={info.tone} title={info.help} className="whitespace-nowrap">
          {info.label}
        </Badge>
      )}
      {row.unstable && (
        <Badge tone="neutral" title={UNSTABLE_HELP} className="whitespace-nowrap">
          Unstable
        </Badge>
      )}
    </span>
  );
}

/** Every candidate scored on unseen data, best first. The simple-guess row is always shown for comparison. */
export function ModelLeaderboard({ prediction }: { prediction: PredictionPayload }) {
  const all = metricsFor(prediction);
  const ranked = rankMetric(prediction);
  const metrics = [ranked, ...all.filter((k) => k !== ranked)].filter((k) => all.includes(k));
  const [primary, ...others] = metrics;
  const rows = sortLeaderboard(prediction);
  // two models whose scores would print the same get enough digits to tell them apart
  const fmt = (k: string) => distinctFormatter(rows.flatMap((r) => (r.metrics[k] ? [r.metrics[k].mean] : [])), (v) => formatMetric(k, v));
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-left text-sm">
        <caption className="sr-only">Models compared on unseen data (mean and spread across 5 test rounds)</caption>
        <thead>
          <tr className="border-b border-frost text-xs uppercase tracking-wide text-muted-700">
            <th scope="col" className="py-2 pr-4 font-semibold">Model</th>
            {primary && <MetricHead k={primary} ranked />}
            <th scope="col" className="px-3 py-2 text-right font-semibold" title={TRAIN_SCORE_HELP}>
              {trainScoreHeader(prediction)}
            </th>
            <th scope="col" className="px-3 py-2 font-semibold">Fit</th>
            {others.map((k) => (
              <MetricHead key={k} k={k} />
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
                    <ModelChips row={r} prediction={prediction} />
                    {baseline && <span className="text-xs font-normal">always predicts the average or most common value</span>}
                  </span>
                </th>
                {primary && <MetricCell k={primary} row={r} fmt={fmt(primary)} />}
                <td className="whitespace-nowrap px-3 py-2.5 text-right tabular-nums" data-testid={`train-${r.model}`}>
                  {trainScoreText(prediction, r)}
                </td>
                <td className="px-3 py-2.5">
                  <FitCell row={r} />
                </td>
                {others.map((k) => (
                  <MetricCell key={k} k={k} row={r} fmt={fmt(k)} />
                ))}
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}
