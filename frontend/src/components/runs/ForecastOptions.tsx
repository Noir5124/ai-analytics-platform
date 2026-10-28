import { useId } from "react";
import { horizonLabel, MAX_HORIZON, MIN_HORIZON } from "../../lib/predictions";

export interface MetricOption {
  value: string;
  label: string;
}

interface Props {
  metrics: MetricOption[];
  metric: string;
  horizon: number;
  granularity?: string | null;
  onMetric: (metric: string) => void;
  onHorizon: (horizon: number) => void;
}

export function ForecastOptions({ metrics, metric, horizon, granularity, onMetric, onHorizon }: Props) {
  const metricId = useId();
  const horizonId = useId();
  return (
    <div className="grid gap-4 sm:grid-cols-2">
      <div className="space-y-1.5">
        <label htmlFor={metricId} className="block text-xs font-medium text-primary-800">
          What to forecast
        </label>
        <select
          id={metricId}
          value={metric}
          onChange={(e) => onMetric(e.target.value)}
          className="block w-full rounded-xl border border-frost-dark bg-white px-3 py-2 text-sm text-primary-900 focus:border-primary focus:outline-none focus:ring-2 focus:ring-primary-200"
        >
          <option value="">Automatic (recommended)</option>
          {metrics.map((m) => (
            <option key={m.value} value={m.value}>
              {m.label}
            </option>
          ))}
        </select>
      </div>
      <div className="space-y-1.5">
        <label htmlFor={horizonId} className="flex items-baseline justify-between text-xs font-medium text-primary-800">
          <span>How far ahead</span>
          <span data-testid="horizon-label" className="font-semibold text-primary-700">
            {horizonLabel(horizon, granularity)}
          </span>
        </label>
        <input
          id={horizonId}
          type="range"
          min={MIN_HORIZON}
          max={MAX_HORIZON}
          step={1}
          value={horizon}
          onChange={(e) => onHorizon(Number(e.target.value))}
          className="w-full accent-primary"
        />
      </div>
    </div>
  );
}
