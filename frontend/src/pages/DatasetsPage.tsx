import { Database, Trash2 } from "lucide-react";
import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { Badge } from "../components/ui/Badge";
import { Button } from "../components/ui/Button";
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
      <header className="flex items-center justify-between">
        <h1 className="text-xl font-semibold text-primary-900">Datasets</h1>
        <Link to="/new">
          <Button>New analysis</Button>
        </Link>
      </header>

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
        <div className="overflow-x-auto rounded-xl border border-frost bg-white">
          <table className="min-w-full text-left text-sm">
            <thead className="bg-frost-light text-xs uppercase tracking-wide text-primary-800">
              <tr>
                <th className="px-4 py-2 font-semibold">Name</th>
                <th className="px-4 py-2 font-semibold">Niches</th>
                <th className="px-4 py-2 font-semibold">Rows × cols</th>
                <th className="px-4 py-2 font-semibold">Size</th>
                <th className="px-4 py-2 font-semibold">Uploaded</th>
                <th className="px-4 py-2 text-right font-semibold">Actions</th>
              </tr>
            </thead>
            <tbody>
              {datasets.map((d) => (
                <tr key={d.id} className="border-t border-frost hover:bg-frost-light/50">
                  <td className="px-4 py-3 font-medium text-primary-900">{d.original_name}</td>
                  <td className="px-4 py-3">
                    <div className="flex flex-wrap gap-1">
                      {d.niches.map((n, i) => (
                        <Badge key={n} tone={i === 0 ? "primary" : "neutral"}>
                          {nicheLabel(n)}
                        </Badge>
                      ))}
                    </div>
                  </td>
                  <td className="whitespace-nowrap px-4 py-3 text-muted-700">
                    {d.row_count.toLocaleString()} × {d.col_count}
                  </td>
                  <td className="whitespace-nowrap px-4 py-3 text-muted-700">{formatBytes(d.size_bytes)}</td>
                  <td className="whitespace-nowrap px-4 py-3 text-muted-700">{relativeTime(d.created_at)}</td>
                  <td className="px-4 py-3">
                    <div className="flex justify-end gap-1">
                      <Link to={`/datasets/${d.id}/roles`} aria-label={`Open ${d.original_name}`}>
                        <Button variant="ghost" tabIndex={-1}>
                          Open
                        </Button>
                      </Link>
                      <Button variant="ghost" aria-label={`Delete ${d.original_name}`} onClick={() => setTarget(d)}>
                        <Trash2 className="h-4 w-4 text-danger" aria-hidden="true" />
                      </Button>
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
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
