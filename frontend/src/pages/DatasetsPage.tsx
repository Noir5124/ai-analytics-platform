import { Database, MoreHorizontal, Trash2 } from "lucide-react";
import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { Badge } from "../components/ui/Badge";
import { Button } from "../components/ui/Button";
import { Card } from "../components/ui/Card";
import { Menu } from "../components/ui/Menu";
import { PageHeader } from "../components/ui/PageHeader";
import { ConfirmDialog } from "../components/ui/ConfirmDialog";
import { EmptyState } from "../components/ui/EmptyState";
import { Skeleton } from "../components/ui/Skeleton";
import { useToast } from "../components/ui/Toast";
import { deleteDataset, formatBytes, listDatasets, nicheLabel, relativeTime } from "../lib/datasets";
import type { Dataset } from "../lib/datasets";

export default function DatasetsPage() {
  const { toast } = useToast();
  const [datasets, setDatasets] = useState<Dataset[] | null>(null);
  const [error, setError] = useState(false);
  const [target, setTarget] = useState<Dataset | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    listDatasets()
      .then(setDatasets)
      .catch(() => setError(true));
  }, []);

  const confirmDelete = async () => {
    if (!target) return;
    setBusy(true);
    try {
      await deleteDataset(target.id);
      setDatasets((prev) => prev?.filter((d) => d.id !== target.id) ?? null);
      toast("Dataset deleted", "success");
      setTarget(null);
    } catch {
      toast("Couldn't delete the dataset", "danger");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="mx-auto max-w-6xl space-y-6">
      <PageHeader
        title="Datasets"
        description="Files you have uploaded. Open one to review its columns and run analyses."
        actions={
          <Link to="/new">
            <Button>New analysis</Button>
          </Link>
        }
      />

      {error ? (
        <p role="alert" className="text-sm text-danger">
          Couldn't load your datasets.
        </p>
      ) : datasets === null ? (
        <div className="space-y-2" aria-busy="true">
          <Skeleton className="h-10" />
          <Skeleton className="h-10" />
          <Skeleton className="h-10" />
        </div>
      ) : datasets.length === 0 ? (
        <EmptyState
          icon={<Database className="h-10 w-10" aria-hidden="true" />}
          title="No datasets yet"
          description="Upload a CSV or Excel file to get started."
          action={
            <Link to="/new">
              <Button>Upload a dataset</Button>
            </Link>
          }
        />
      ) : (
        <Card padding="sm">
        <div className="solid-inset overflow-x-auto rounded-xl border border-line">
          <table className="min-w-full text-left text-[13px]">
            <thead className="bg-surface-2 text-xs text-ink-3">
              <tr>
                <th className="px-4 py-2 font-medium">Name</th>
                <th className="px-4 py-2 font-medium">Niches</th>
                <th className="px-4 py-2 font-medium">Rows × cols</th>
                <th className="px-4 py-2 font-medium">Size</th>
                <th className="px-4 py-2 font-medium">Uploaded</th>
                <th className="px-4 py-2 text-right font-medium">
                  <span className="sr-only">Actions</span>
                </th>
              </tr>
            </thead>
            <tbody>
              {datasets.map((d) => (
                <tr key={d.id} className="h-11 border-t border-line hover:bg-surface-2">
                  <td className="px-4 py-2 font-medium">
                    <Link
                      to={`/datasets/${d.id}/roles`}
                      aria-label={`Open ${d.original_name}`}
                      className="rounded text-ink hover:text-primary focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                    >
                      {d.original_name}
                    </Link>
                  </td>
                  <td className="px-4 py-2">
                    <div className="flex flex-wrap gap-1">
                      {d.niches.map((n, i) => (
                        <Badge key={n} tone={i === 0 ? "primary" : "neutral"}>
                          {nicheLabel(n)}
                        </Badge>
                      ))}
                    </div>
                  </td>
                  <td className="whitespace-nowrap px-4 py-2 text-ink-2">
                    {d.row_count.toLocaleString()} × {d.col_count}
                  </td>
                  <td className="whitespace-nowrap px-4 py-2 text-ink-2">{formatBytes(d.size_bytes)}</td>
                  <td className="whitespace-nowrap px-4 py-2 text-ink-2">{relativeTime(d.created_at)}</td>
                  <td className="px-4 py-2">
                    <div className="flex justify-end">
                      <Menu
                        label={`More actions for ${d.original_name}`}
                        trigger={<MoreHorizontal className="m-2 h-4 w-4" aria-hidden="true" />}
                        items={[{ id: "delete", label: "Delete dataset...", icon: Trash2, tone: "danger", onSelect: () => setTarget(d) }]}
                      />
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        </Card>
      )}

      <ConfirmDialog
        open={target !== null}
        title="Delete dataset?"
        description={`"${target?.original_name ?? ""}" and its stored file will be permanently deleted.`}
        confirmLabel="Delete"
        danger
        busy={busy}
        onConfirm={confirmDelete}
        onCancel={() => setTarget(null)}
      />
    </div>
  );
}
