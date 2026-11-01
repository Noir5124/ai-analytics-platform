import { ArrowRight, LayoutDashboard } from "lucide-react";
import { PageHeader } from "../components/ui/PageHeader";
import { Link, useNavigate } from "react-router-dom";
import { Overview } from "../components/results/Overview";
import { Button } from "../components/ui/Button";
import { EmptyState } from "../components/ui/EmptyState";
import { Skeleton } from "../components/ui/Skeleton";
import { nicheLabel } from "../lib/datasets";
import { getKpis } from "../lib/kpis";
import { getCleaning, getQuality } from "../lib/results";
import { isFinished, useRecentRuns, useRunResults } from "../lib/runs";

function Empty() {
  return (
    <EmptyState
      icon={<LayoutDashboard className="h-10 w-10" aria-hidden="true" />}
      title="Run your first analysis"
      description="Upload a dataset and pick the analyses you want. Results will appear here."
      action={
        <Link to="/new">
          <Button>Start an analysis</Button>
        </Link>
      }
    />
  );
}

export default function DashboardPage() {
  const navigate = useNavigate();
  const runs = useRecentRuns();
  const latest = runs.data?.find((r) => isFinished(r.status));
  const results = useRunResults(latest?.id ?? "", Boolean(latest));

  if (runs.isLoading) return <Skeleton className="mx-auto h-64 max-w-6xl" />;
  if (!latest) return <Empty />;

  return (
    <div className="mx-auto max-w-6xl space-y-6">
      <PageHeader
        title="Latest analysis"
        description={`${latest.dataset_name} · ${latest.niches.map(nicheLabel).join(" + ")}`}
        actions={
          <Link to={`/runs/${latest.id}`}>
            <Button variant="secondary">
              Open full run <ArrowRight className="h-4 w-4" aria-hidden="true" />
            </Button>
          </Link>
        }
      />
      {results.data ? (
        <Overview
          quality={getQuality(results.data)}
          cleaning={getCleaning(results.data)}
          kpis={getKpis(results.data)?.kpis ?? null}
          onOpenTab={(tab) => navigate(`/runs/${latest.id}?tab=${tab}`)}
        />
      ) : results.isError ? (
        <EmptyState title="Couldn't load results" description="Open the full run to try again." />
      ) : (
        <Skeleton className="h-64" />
      )}
    </div>
  );
}
