import { Badge } from "./ui/Badge";
import { isMultiRole, roleLabel, rolesForType } from "../lib/roles";
import type { ColumnProfile, ColumnUsage } from "../lib/datasets";

interface RoleTableProps {
  columns: Record<string, ColumnProfile>;
  onChange: (column: string, role: string | null) => void;
}

export const USAGE_SECTIONS: { usage: ColumnUsage; title: string; description: string; summary: string }[] = [
  { usage: "kpi_role", title: "KPI roles", description: "Columns mapped to a role that KPI formulas rely on", summary: "KPI roles" },
  { usage: "measure", title: "Measures", description: "Numeric columns used in analysis, trends and predictions", summary: "measures" },
  { usage: "dimension", title: "Dimensions", description: "Categories used to slice and compare results", summary: "dimensions" },
  { usage: "flag", title: "Flags", description: "Yes/no columns used for rates and classification", summary: "flags" },
  { usage: "time", title: "Time", description: "Date columns used for trends and forecasting", summary: "time" },
  { usage: "excluded", title: "Excluded", description: "Identifiers and free text — not analysed", summary: "excluded" },
];

const ANALYSED: ColumnUsage[] = ["measure", "dimension", "flag", "time"];

function ConfidenceBadge({ col }: { col: ColumnProfile }) {
  if (col.role && col.confidence >= 0.85) return <Badge tone="success">High</Badge>;
  if (col.role && col.confidence >= 0.6) return <Badge tone="warning">Medium</Badge>;
  if (ANALYSED.includes(col.usage)) return <Badge tone="primary">Used in analysis</Badge>;
  return <Badge tone="neutral">Low / unmapped</Badge>;
}

function RoleSelect({
  name,
  col,
  onChange,
}: {
  name: string;
  col: ColumnProfile;
  onChange: RoleTableProps["onChange"];
}) {
  const groups = rolesForType(col.type);
  const offered = groups.some((g) => g.roles.some((r) => r.id === col.role));
  return (
    <select
      aria-label={`Role for ${name}`}
      value={col.role ?? ""}
      onChange={(e) => onChange(name, e.target.value === "" ? null : e.target.value)}
      className="rounded-lg border border-frost-dark bg-white px-2 py-1 text-sm text-primary-900 focus:border-primary focus:outline-none focus:ring-2 focus:ring-primary-200"
    >
      <option value="">— No role —</option>
      {col.role && !offered && <option value={col.role}>{roleLabel(col.role)}</option>}
      {groups.map((g) => (
        <optgroup key={g.group} label={g.label}>
          {g.roles.map((r) => (
            <option key={r.id} value={r.id}>
              {r.label}
              {r.multi ? " (multi)" : ""}
            </option>
          ))}
        </optgroup>
      ))}
    </select>
  );
}

/** The other column that saving this user-picked single-column role would unmap, if any. */
function replacedColumn(name: string, col: ColumnProfile, columns: Record<string, ColumnProfile>): string | null {
  if (col.source !== "user" || !col.role || isMultiRole(col.role)) return null;
  return Object.entries(columns).find(([other, c]) => other !== name && c.role === col.role)?.[0] ?? null;
}

export function RoleTable({ columns, onChange }: RoleTableProps) {
  const entries = Object.entries(columns);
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
        {USAGE_SECTIONS.map((section) => {
          const rows = entries.filter(([, c]) => c.usage === section.usage);
          if (rows.length === 0) return null;
          return (
            <tbody key={section.usage} aria-label={section.title}>
              <tr className="border-t border-frost bg-frost-light/60">
                <td colSpan={5} className="px-3 py-2">
                  <h3 className="text-sm font-semibold text-primary-900">
                    {section.title} <span className="font-normal text-muted-700">({rows.length})</span>
                  </h3>
                  <p className="text-xs text-muted-700">{section.description}</p>
                </td>
              </tr>
              {rows.map(([name, col]) => (
                <tr key={name} className="border-t border-frost">
                    <td className="whitespace-nowrap px-3 py-2 font-medium text-primary-900">{name}</td>
                    <td className="px-3 py-2 text-muted-700">{col.type}</td>
                    <td className="px-3 py-2">
                      <div className="flex items-center gap-2">
                        <RoleSelect name={name} col={col} onChange={onChange} />
                        {col.source === "user" && <Badge tone="primary">edited</Badge>}
                      </div>
                      {replacedColumn(name, col, columns) && (
                        <p className="mt-1 text-xs text-warning">Will replace {replacedColumn(name, col, columns)}</p>
                      )}
                    </td>
                    <td className="px-3 py-2">
                      {col.source === "user" ? <Badge tone="primary">Manual</Badge> : <ConfidenceBadge col={col} />}
                    </td>
                    <td className="max-w-xs truncate px-3 py-2 text-xs text-muted-700">
                      {col.sample_values.slice(0, 3).join(", ")}
                    </td>
                </tr>
              ))}
            </tbody>
          );
        })}
      </table>
    </div>
  );
}
