import { ChevronLeft } from "lucide-react";
import { useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { FeatureChecklist, isSelectable } from "../components/runs/FeatureChecklist";
import { ForecastOptions } from "../components/runs/ForecastOptions";
import { TargetPicker } from "../components/runs/TargetPicker";
import { Button } from "../components/ui/Button";
import { PageHeader } from "../components/ui/PageHeader";
import { StickyBar } from "../components/ui/StickyBar";
import { EmptyState } from "../components/ui/EmptyState";
import { Skeleton } from "../components/ui/Skeleton";
import { getDataset, nicheLabel } from "../lib/datasets";
import type { Dataset } from "../lib/datasets";
import { buildRunOptions, getForecastMetrics, getTargets, initialOptions, missingOption } from "../lib/predictions";
import type { ForecastMetrics, OptionState, TargetSuggestion } from "../lib/predictions";
import { createRun, getFeatures, runErrorMessage } from "../lib/runs";
import type { FeatureOut } from "../lib/runs";

export default function AnalyzePage() {
  const { id = "" } = useParams();
  const navigate = useNavigate();
  const [dataset, setDataset] = useState<Dataset | null>(null);
  const [features, setFeatures] = useState<FeatureOut[] | null>(null);
  const [selected, setSelected] = useState<string[]>([]);
  const [targets, setTargets] = useState<TargetSuggestion[] | null>(null);
  const [options, setOptions] = useState<OptionState>(initialOptions);
  const [forecastMetrics, setForecastMetrics] = useState<ForecastMetrics | null>(null);
  const [loadError, setLoadError] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    setLoadError(false);
    setDataset(null);
    setFeatures(null);
    setTargets(null);
    setForecastMetrics(null);
    setOptions(initialOptions);
    Promise.all([getDataset(id), getFeatures(id)])
      .then(([d, f]) => {
        if (cancelled) return;
        setDataset(d);
        setFeatures(f);
        // sensible default: pre-select everything that can actually run, except Prediction (it needs a target, so the
        // user opts in)
        setSelected(f.filter((x) => x.available && x.supported && x.id !== "prediction").map((x) => x.id));
        if (f.some((x) => x.id === "forecast" && x.available && x.supported)) {
          getForecastMetrics(id)
            .then((m) => !cancelled && setForecastMetrics(m))
            .catch(() => !cancelled && setForecastMetrics({ metrics: [], granularity: null }));
        }
        if (f.some((x) => x.id === "prediction" && x.available && x.supported)) {
          getTargets(id)
            .then((t) => {
              if (cancelled) return;
              setTargets(t);
              // the best-ranked outcome is pre-chosen; the user can change it
              setOptions((o) => ({ ...o, target: o.target ?? t[0]?.column ?? null }));
            })
            .catch(() => !cancelled && setTargets([]));
        } else {
          setTargets([]);
        }
      })
      .catch(() => !cancelled && setLoadError(true));
    return () => {
      cancelled = true;
    };
  }, [id]);

  const run = async () => {
    setSubmitting(true);
    setError(null);
    try {
      const created = await createRun(id, selected, buildRunOptions(selected, options));
      navigate(`/runs/${created.id}`);
    } catch (err) {
      setError(runErrorMessage(err));
      setSubmitting(false);
    }
  };

  const patch = (p: Partial<OptionState>) => setOptions((o) => ({ ...o, ...p }));
  const blocked = missingOption(selected, options);
  const count = features ? features.filter((f) => isSelectable(f) && selected.includes(f.id)).length : 0;

  const renderOptions = (featureId: string) => {
    if (featureId === "prediction") return <TargetPicker targets={targets} value={options.target} onChange={(target) => patch({ target })} />;
    if (featureId === "forecast")
      return (
        <ForecastOptions
          metrics={forecastMetrics?.metrics ?? []}
          granularity={forecastMetrics?.granularity}
          metric={options.metric}
          horizon={options.horizon}
          onMetric={(metric) => patch({ metric })}
          onHorizon={(horizon) => patch({ horizon })}
        />
      );
    if (featureId === "whatif") return <p className="text-xs text-ink-2">Uses the prediction model, or KPI inputs if no model.</p>;
    return null;
  };

  if (loadError) {
    return (
      <EmptyState
        title="Dataset not found"
        description="It may have been deleted, or couldn't be loaded."
        action={
          <Link to="/datasets">
            <Button variant="secondary">Back to datasets</Button>
          </Link>
        }
      />
    );
  }

  if (!dataset || !features) {
    return (
      <div className="mx-auto max-w-4xl space-y-4">
        <Skeleton className="h-8 w-64" />
        <Skeleton className="h-20" />
        <Skeleton className="h-64" />
      </div>
    );
  }

  return (
    <div className="mx-auto max-w-4xl space-y-6">
      <PageHeader
        eyebrow={
          <Link to={`/datasets/${id}/roles`} className="inline-flex items-center gap-1 hover:text-ink">
            <ChevronLeft className="h-3.5 w-3.5" aria-hidden="true" />
            Column roles
          </Link>
        }
        title="Select analyses"
        description={`${dataset.original_name} · ${dataset.niches.map(nicheLabel).join(" + ")}`}
      />

      <FeatureChecklist features={features} selected={selected} onChange={setSelected} renderOptions={renderOptions} />

      {error && (
        <p role="alert" className="rounded-xl bg-danger-soft px-3 py-2 text-[13px] text-danger">
          {error}
        </p>
      )}

      <StickyBar>
        <div className="min-w-0 flex-1">
          <p className="text-sm font-medium text-ink">
            {count} {count === 1 ? "analysis" : "analyses"} selected
          </p>
          {blocked && <p className="text-xs text-ink-2">{blocked}</p>}
        </div>
        <Link to={`/datasets/${id}/roles`}>
          <Button variant="quiet">Back</Button>
        </Link>
        <Button onClick={run} disabled={selected.length === 0 || submitting || blocked !== null} title={blocked ?? undefined}>
          {submitting ? "Starting…" : "Run analysis"}
        </Button>
      </StickyBar>
    </div>
  );
}
