import { Badge } from "./ui/Badge";
import { ROLE_OPTIONS } from "../lib/datasets";
import type { ColumnProfile } from "../lib/datasets";

interface RoleTableProps {
  columns: Record<string, ColumnProfile>;
  onChange: (column: string, role: string | null) => void;
}

function ConfidenceBadge({ role, confidence }: { role: string | null; confidence: number }) {
  if (role && confidence >= 0.85) return <Badge tone="success">High</Badge>;
  if (role && confidence >= 0.6) return <Badge tone="warning">Medium</Badge>;
  return <Badge tone="neutral">Low / unmapped</Badge>;
}

export function RoleTable({ columns, onChange }: RoleTableProps) {
  return (
    <div className="overflow-x-auto rounded-xl border border-frost">
      <table className="min-w-full text-left text-sm">
        <thead className="bg-frost-light text-xs uppercase tracking-wide text-primary-800">
          <tr>
            <th className="px-3 py-2 font-semibold">Column</th>
            <th className="px-3 py-2 font-semibold">Type</th>
            <th className="px-3 py-2 font-semibold">Detected role</th>
            <th className="px-3 py-2 font-semibold">Confidence</th>
            <th className="px-3 py-2 font-semibold">Sample values</th>
          </tr>
        </thead>
        <tbody>
          {Object.entries(columns).map(([name, col]) => (
            <tr key={name} className="border-t border-frost">
              <td className="whitespace-nowrap px-3 py-2 font-medium text-primary-900">{name}</td>
              <td className="px-3 py-2 text-muted-700">{col.type}</td>
              <td className="px-3 py-2">
                <div className="flex items-center gap-2">
                  <select
                    aria-label={`Role for ${name}`}
                    value={col.role ?? ""}
                    onChange={(e) => onChange(name, e.target.value === "" ? null : e.target.value)}
                    className="rounded-lg border border-frost-dark bg-white px-2 py-1 text-sm text-primary-900 focus:border-primary focus:outline-none focus:ring-2 focus:ring-primary-200"
                  >
                    <option value="">— No role —</option>
                    {ROLE_OPTIONS.map((r) => (
                      <option key={r} value={r}>
                        {r}
                      </option>
                    ))}
                  </select>
                  {col.source === "user" && <Badge tone="primary">edited</Badge>}
                </div>
              </td>
              <td className="px-3 py-2">
                {col.source === "user" ? (
                  <Badge tone="primary">Manual</Badge>
                ) : (
                  <ConfidenceBadge role={col.role} confidence={col.confidence} />
                )}
              </td>
              <td className="max-w-xs truncate px-3 py-2 text-xs text-muted-700">
                {col.sample_values.slice(0, 3).join(", ")}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
