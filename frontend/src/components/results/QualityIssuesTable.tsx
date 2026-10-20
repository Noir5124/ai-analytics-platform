import { issueLabel, sortIssues } from "../../lib/results";
import type { QualityIssue } from "../../lib/results";
import { Badge } from "../ui/Badge";

const TONE = { low: "neutral", medium: "warning", high: "danger" } as const;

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
  const sorted = sortIssues(issues);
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
              <td className="px-4 py-2 text-primary-800">{issueLabel(i.issue)}</td>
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
