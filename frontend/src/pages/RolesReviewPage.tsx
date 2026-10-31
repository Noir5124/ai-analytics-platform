import { useCallback, useEffect, useMemo, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { DataPreviewTable } from "../components/DataPreviewTable";
import { RoleSuggestions } from "../components/RoleSuggestions";
import { RoleTable, USAGE_SECTIONS } from "../components/RoleTable";
import { Badge } from "../components/ui/Badge";
import { Button } from "../components/ui/Button";
import { EmptyState } from "../components/ui/EmptyState";
import { Skeleton } from "../components/ui/Skeleton";
import { useToast } from "../components/ui/Toast";
import { getDataset, getPreview, nicheLabel, rolesErrorMessage, updateRoles } from "../lib/datasets";
import { isMultiRole } from "../lib/roles";
import type { Capabilities, ColumnProfile, Dataset, DatasetPreview } from "../lib/datasets";

const CAPABILITY_LABELS: [keyof Capabilities, string][] = [
  ["has_datetime", "Date column"],
  ["has_numeric_target", "Numeric target"],
  ["has_categorical_target", "Categorical target"],
  ["has_segments", "Segments"],
  ["min_rows_for_ml", "Enough rows for ML"],
];

export default function RolesReviewPage() {
  const { id = "" } = useParams();
  const { toast } = useToast();
  const [dataset, setDataset] = useState<Dataset | null>(null);
  const [preview, setPreview] = useState<DatasetPreview | null>(null);
  const [overrides, setOverrides] = useState<Record<string, string | null>>({});
  const [loadError, setLoadError] = useState(false);
  const [saving, setSaving] = useState(false);

  const load = useCallback(() => {
    setLoadError(false);
    setDataset(null);
    setPreview(null);
    setOverrides({});
    Promise.all([getDataset(id), getPreview(id)])
      .then(([d, p]) => {
        setDataset(d);
        setPreview(p);
      })
      .catch(() => setLoadError(true));
  }, [id]);

  useEffect(load, [load]);

  const columns = useMemo(() => {
    const base = dataset?.profile?.columns ?? {};
    const out: Record<string, ColumnProfile> = {};
    for (const [name, col] of Object.entries(base)) {
      out[name] = name in overrides ? { ...col, role: overrides[name], source: "user" } : col;
    }
    return out;
  }, [dataset, overrides]);

  const usageSummary = useMemo(() => {
    const counts: Record<string, number> = {};
    for (const col of Object.values(dataset?.profile?.columns ?? {})) counts[col.usage] = (counts[col.usage] ?? 0) + 1;
    return USAGE_SECTIONS.map((s) => `${counts[s.usage] ?? 0} ${s.summary}`).join(" · ");
  }, [dataset]);

  const dirty = Object.keys(overrides).length > 0;

  const save = async () => {
    setSaving(true);
    try {
      const updated = await updateRoles(id, overrides);
      setDataset(updated);
      setOverrides({});
      toast("Roles saved", "success");
    } catch (err) {
      toast(rolesErrorMessage(err), "danger");
    } finally {
      setSaving(false);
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

  if (!dataset || !preview) {
    return (
      <div className="mx-auto max-w-6xl space-y-4">
        <Skeleton className="h-8 w-64" />
        <Skeleton className="h-64" />
        <Skeleton className="h-64" />
      </div>
    );
  }

  const caps = dataset.profile?.capabilities;

  return (
    <div className="mx-auto max-w-6xl space-y-6">
      <header className="space-y-1">
        <h1 className="text-xl font-semibold text-primary-900">Review column roles</h1>
        <p className="text-sm text-muted-700">
          {dataset.original_name} · {dataset.niches.map(nicheLabel).join(" + ")} · {dataset.row_count.toLocaleString()} rows ×{" "}
          {dataset.col_count} columns
        </p>
      </header>

      {caps && (
        <div className="flex flex-wrap gap-2" aria-label="Dataset capabilities">
          {CAPABILITY_LABELS.map(([key, label]) => (
            <Badge key={key} tone={caps[key] ? "success" : "neutral"}>
              {label}: {caps[key] ? "yes" : "no"}
            </Badge>
          ))}
        </div>
      )}

      <section className="space-y-2">
        <h2 className="text-sm font-semibold text-primary-900">Data preview (first 20 rows)</h2>
        <DataPreviewTable preview={preview} />
      </section>

      <section className="space-y-2">
        <h2 className="text-sm font-semibold text-primary-900">Detected roles</h2>
        <p className="text-xs text-muted-700">
          Correct any role we got wrong. KPIs are only computed from confidently mapped roles.
        </p>
        <p
          aria-label="Column usage summary"
          className="rounded-xl border border-frost bg-frost-light px-3 py-2 text-sm font-medium text-primary-800"
        >
          {usageSummary}
        </p>
        <RoleSuggestions
          datasetId={id}
          onAccept={(col, role) => setOverrides((o) => ({ ...o, [col]: role }))}
          heldBy={(col, role) =>
            isMultiRole(role) ? undefined : Object.keys(columns).find((n) => n !== col && columns[n].role === role)
          }
        />
        <RoleTable columns={columns} onChange={(col, role) => setOverrides((o) => ({ ...o, [col]: role }))} />
      </section>

      <div className="flex justify-end gap-2">
        <Button variant="secondary" onClick={save} disabled={!dirty || saving}>
          {saving ? "Saving…" : "Save roles"}
        </Button>
        <Link to={`/datasets/${id}/analyze`}>
          <Button>Continue</Button>
        </Link>
      </div>
    </div>
  );
}
