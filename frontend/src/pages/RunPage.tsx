import { AlertTriangle, MessageSquare, RotateCw } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { Link, useParams, useSearchParams } from "react-router-dom";
import { ChatDrawer } from "../components/chat/ChatDrawer";
import { ResultsTabs } from "../components/results/ResultsTabs";
import { RunProgress } from "../components/runs/RunProgress";
import { Button } from "../components/ui/Button";
import { Card } from "../components/ui/Card";
import { PageHeader } from "../components/ui/PageHeader";
import { usePalette } from "../components/palette/PaletteProvider";
import { EmptyState } from "../components/ui/EmptyState";
import { Skeleton } from "../components/ui/Skeleton";
import { nicheLabel } from "../lib/datasets";
import { isActive, isFinished, useRun, useRunResults } from "../lib/runs";

const STATUS_LABEL: Record<string, string> = {
  queued: "Queued",
  running: "Running",
  done: "Done",
  partial: "Finished with some steps missing",
  failed: "Failed",
};

export default function RunPage() {
  const { id = "" } = useParams();
  const { data: run, isError } = useRun(id);
  const results = useRunResults(id, isFinished(run?.status));
  const [params, setParams] = useSearchParams();
  const [chatOpen, setChatOpen] = useState(params.get("chat") === "1");
  const wantsChat = params.get("chat") === "1";
  useEffect(() => {
    if (wantsChat) setChatOpen(true);
  }, [wantsChat]);
  const closeChat = useCallback(() => {
    setChatOpen(false);
    setParams(
      (prev) => {
        const next = new URLSearchParams(prev);
        next.delete("chat");
        return next;
      },
      { replace: true },
    );
  }, [setParams]);
  const { registerAssistant, registerTabs } = usePalette();
  const finished = isFinished(run?.status);
  useEffect(() => {
    if (!finished) return;
    registerAssistant(() => setChatOpen(true));
    return () => registerAssistant(null);
  }, [finished, registerAssistant]);
  useEffect(() => () => registerTabs(null), [registerTabs]);
  const openTab = (tab: string) => {
    // below md the drawer covers the whole screen, so close it first to reveal the tab
    if (typeof window.matchMedia === "function" && window.matchMedia("(max-width: 767px)").matches) setChatOpen(false);
    setParams({ tab }, { replace: true });
  };

  if (isError && !run) {
    return (
      <EmptyState
        title="Run not found"
        description="It may have been deleted, or couldn't be loaded."
        action={
          <Link to="/datasets">
            <Button variant="secondary">Back to datasets</Button>
          </Link>
        }
      />
    );
  }

  if (!run) {
    return (
      <div className="mx-auto max-w-4xl space-y-4">
        <Skeleton className="h-8 w-64" />
        <Skeleton className="h-48" />
      </div>
    );
  }

  const meta = [run.niches.map(nicheLabel).join(" + "), STATUS_LABEL[run.status] ?? run.status, run.finished_at ? `finished ${new Date(run.finished_at).toLocaleString()}` : null]
    .filter(Boolean)
    .join(" · ");

  return (
    <div className="mx-auto max-w-5xl space-y-6">
      <PageHeader
        eyebrow={
          <nav aria-label="Breadcrumb">
            <Link to="/datasets" className="hover:text-ink">Datasets</Link> / <span>{run.dataset_name}</span>
          </nav>
        }
        title={run.dataset_name}
        description={meta}
        actions={
          finished && (
            <>
              <Link to={`/datasets/${run.dataset_id}/analyze`}>
                <Button variant="secondary">
                  <RotateCw className="h-4 w-4" aria-hidden="true" /> Run again
                </Button>
              </Link>
              <Button
                variant="secondary"
                className="!border-primary !text-primary"
                onClick={() => setChatOpen(true)}
              >
                <MessageSquare className="h-4 w-4" aria-hidden="true" /> Ask the assistant
              </Button>
            </>
          )
        }
      />

      {isFinished(run.status) && (
        <ChatDrawer runId={run.id} open={chatOpen} results={results.data} onClose={closeChat} onCite={openTab} />
      )}

      {isActive(run.status) && (
        <Card className="max-w-xl">
          <RunProgress run={run} />
        </Card>
      )}

      {run.status === "failed" && (
        <EmptyState
          icon={<AlertTriangle className="h-10 w-10 text-danger" aria-hidden="true" />}
          title="This analysis failed"
          description={run.error ?? "Something went wrong while running the analysis."}
          action={
            <Link to={`/datasets/${run.dataset_id}/analyze`}>
              <Button variant="secondary">Back to dataset</Button>
            </Link>
          }
        />
      )}

      {run.status === "partial" && (
        <div role="alert" className="rounded-xl bg-warning-soft p-4 text-sm text-ink">
          <p className="mb-1 flex items-center gap-2 font-medium text-warning">
            <AlertTriangle className="h-4 w-4" aria-hidden="true" /> Some steps didn&apos;t complete
          </p>
          <ul className="list-disc pl-5">
            {Object.entries(run.stage_errors).map(([stage, message]) => (
              <li key={stage}>
                <span className="font-medium">{run.stages.find((s) => s.module === stage)?.label ?? stage}</span>: {message}
              </li>
            ))}
          </ul>
        </div>
      )}

      {isFinished(run.status) &&
        (results.data ? (
          <ResultsTabs onTabsChange={registerTabs} results={results.data} features={run.features} datasetId={run.dataset_id} runId={run.id} />
        ) : results.isError ? (
          <EmptyState title="Couldn't load results" description="Please refresh the page to try again." />
        ) : (
          <Skeleton className="h-64" />
        ))}
    </div>
  );
}
