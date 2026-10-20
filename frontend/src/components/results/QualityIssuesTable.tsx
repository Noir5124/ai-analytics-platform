import type { QualityIssue, Severity } from "../../lib/results";
import { Badge } from "../ui/Badge";

const ORDER: Record<Severity, number> = { high: 0, medium: 1, low: 2 };
const TONE = { low: "neutral", medium: "warning", high: "danger" } as const;
const ISSUE_LABEL: Record<string, string> = {
  missing: "Missing values",
  invalid: "Invalid values",
  inconsistent: "Inconsistent spelling",
  outliers: "Outliers",
};

export function QualityIssuesTable({
  issues,
  emptyMessage = "No data quality issues remain after cleaning.",
}: {
  issues: QualityIssue[];
  emptyMessage?: string;
}) {
  if (issues.length === 0) {
    return <p className="text-sm text-muted-700">{emptyMessage}</p>;
  }
  const sorted = [...issues].sort((a, b) => ORDER[a.severity] - ORDER[b.severity] || b.pct - a.pct);
  return (
    <div className="overflow-x-auto rounded-xl border border-frost">
      <table className="w-full text-left text-sm">
        <thead className="bg-frost-light text-xs uppercase tracking-wide text-muted-700">
          <tr>
            <th scope="col" className="px-4 py-2 font-medium">Column</th>
            <th scope="col" className="px-4 py-2 font-medium">Issue</th>
            <th scope="col" className="px-4 py-2 text-right font-medium">Count</th>
            <th scope="col" className="px-4 py-2 text-right font-medium">% of rows</th>
            <th scope="col" className="px-4 py-2 font-medium">Severity</th>
          </tr>
        </thead>
        <tbody className="divide-y divide-frost">
          {sorted.map((i) => (
            <tr key={`${i.column}-${i.issue}`}>
              <td className="px-4 py-2 font-medium text-primary-900">{i.column}</td>
              <td className="px-4 py-2 text-primary-800">{ISSUE_LABEL[i.issue] ?? i.issue}</td>
              <td className="px-4 py-2 text-right tabular-nums">{i.count.toLocaleString()}</td>
              <td className="px-4 py-2 text-right tabular-nums">{i.pct.toFixed(1)}%</td>
              <td className="px-4 py-2">
                <Badge tone={TONE[i.severity]}>{i.severity[0].toUpperCase() + i.severity.slice(1)}</Badge>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
