import { useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { FeatureChecklist } from "../components/runs/FeatureChecklist";
import { Button } from "../components/ui/Button";
import { EmptyState } from "../components/ui/EmptyState";
import { Skeleton } from "../components/ui/Skeleton";
import { getDataset, nicheLabel } from "../lib/datasets";
import type { Dataset } from "../lib/datasets";
import { createRun, getFeatures, runErrorMessage } from "../lib/runs";
import type { FeatureOut } from "../lib/runs";

export default function AnalyzePage() {
  const { id = "" } = useParams();
  const navigate = useNavigate();
  const [dataset, setDataset] = useState<Dataset | null>(null);
  const [features, setFeatures] = useState<FeatureOut[] | null>(null);
  const [selected, setSelected] = useState<string[]>([]);
  const [loadError, setLoadError] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    setLoadError(false);
    setDataset(null);
    setFeatures(null);
    Promise.all([getDataset(id), getFeatures(id)])
      .then(([d, f]) => {
        if (cancelled) return;
        setDataset(d);
        setFeatures(f);
        // sensible default: pre-select everything that can actually run
        setSelected(f.filter((x) => x.available && x.supported).map((x) => x.id));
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
      const created = await createRun(id, selected);
      navigate(`/runs/${created.id}`);
    } catch (err) {
      setError(runErrorMessage(err));
      setSubmitting(false);
    }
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
      <header className="space-y-1">
        <h1 className="text-xl font-semibold text-primary-900">Select analyses</h1>
        <p className="text-sm text-muted-700">
          {dataset.original_name} · {dataset.niches.map(nicheLabel).join(" + ")}
        </p>
      </header>

      <FeatureChecklist features={features} selected={selected} onChange={setSelected} />

      {error && (
        <p role="alert" className="rounded-xl border border-danger/30 bg-danger/10 px-3 py-2 text-sm text-danger">
          {error}
        </p>
      )}

      <div className="flex justify-end gap-2">
        <Link to={`/datasets/${id}/roles`}>
          <Button variant="secondary">Back</Button>
        </Link>
        <Button onClick={run} disabled={selected.length === 0 || submitting}>
          {submitting ? "Starting…" : "Run analysis"}
        </Button>
      </div>
    </div>
  );
}
