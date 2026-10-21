import { actionCount, actionLabel } from "../../lib/results";
import type { CleaningPayload } from "../../lib/results";
import { Badge } from "../ui/Badge";
import { EmptyState } from "../ui/EmptyState";

function ColumnList({ label, columns }: { label: string; columns: string[] }) {
  if (columns.length === 0) return null;
  return (
    <div aria-label={label} className="space-y-1.5">
      <h3 className="text-xs font-semibold uppercase tracking-wide text-muted-700">{label}</h3>
      <div className="flex flex-wrap gap-2">
        {columns.map((c) => (
          <Badge key={c} tone="primary">{c}</Badge>
        ))}
      </div>
    </div>
  );
}

export function CleaningReport({ cleaning }: { cleaning: CleaningPayload }) {
  if (cleaning.actions.length === 0) {
    return <EmptyState title="Nothing needed cleaning" description="Your data was already tidy, so no changes were made." />;
  }
  const chips = Object.entries(cleaning.summary);
  return (
    <div className="space-y-6">
      <div aria-label="Cleaning summary" className="flex flex-wrap gap-2">
        {chips.map(([action, rows]) => (
          <span key={action} className="inline-flex items-center gap-2 rounded-full border border-frost bg-frost-light px-3 py-1 text-xs text-primary-800">
            {actionLabel(action)}
            <span className="font-semibold tabular-nums">{actionCount(cleaning, action, rows)}</span>
          </span>
        ))}
      </div>

      <div className="overflow-x-auto rounded-xl border border-frost">
        <table className="w-full text-left text-sm">
          <thead className="bg-frost-light text-xs uppercase tracking-wide text-muted-700">
            <tr>
              <th scope="col" className="px-4 py-2 font-medium">Action</th>
              <th scope="col" className="px-4 py-2 font-medium">Column</th>
              <th scope="col" className="px-4 py-2 text-right font-medium">Rows affected</th>
              <th scope="col" className="px-4 py-2 font-medium">Detail</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-frost">
            {cleaning.actions.map((a, i) => (
              <tr key={`${a.action}-${a.column ?? ""}-${i}`}>
                <td className="px-4 py-2 font-medium text-primary-900">{actionLabel(a.action)}</td>
                <td className="px-4 py-2 text-primary-800">{a.column ?? "All columns"}</td>
                <td className="px-4 py-2 text-right tabular-nums">{a.rows_affected.toLocaleString()}</td>
                <td className="px-4 py-2 text-muted-700">{a.detail}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <div className="grid gap-4 sm:grid-cols-2">
        <ColumnList label="Dropped columns" columns={cleaning.dropped_columns} />
        <ColumnList label="Added columns" columns={cleaning.added_columns} />
      </div>
    </div>
  );
}
