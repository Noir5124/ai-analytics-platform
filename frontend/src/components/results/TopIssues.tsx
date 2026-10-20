import { ArrowRight } from "lucide-react";
import { issueLabel, sortIssues } from "../../lib/results";
import type { QualityPayload } from "../../lib/results";
import { Badge } from "../ui/Badge";
import { Card } from "../ui/Card";

const TONE = { low: "neutral", medium: "warning", high: "danger" } as const;
const LIMIT = 3;

export function TopIssues({ quality, onOpen }: { quality: QualityPayload | null; onOpen: () => void }) {
  const failed = quality !== null && quality.after === null;
  const issues = quality ? sortIssues((quality.after ?? quality.before).issues) : [];
  const top = issues.slice(0, LIMIT);
  return (
    <Card className="flex h-full flex-col gap-4">
      <div>
        <h2 className="text-sm font-semibold text-primary-900">Top issues</h2>
        {failed && <p className="text-xs text-muted-700">From the original data (cleaning failed)</p>}
      </div>
      {!quality ? (
        <p className="text-sm text-muted-700">Not available</p>
      ) : top.length === 0 ? (
        <p className="text-sm text-muted-700">
          {failed ? "No data quality issues were found in the original data." : "No data quality issues remain"}
        </p>
      ) : (
        <ul className="divide-y divide-frost">
          {top.map((i) => (
            <li key={`${i.column}-${i.issue}`} className="flex items-center gap-3 py-2.5 text-sm first:pt-0">
              <span className="min-w-0 flex-1 truncate font-medium text-primary-900" title={i.column}>{i.column}</span>
              <span className="text-primary-800">{issueLabel(i.issue)}</span>
              <span className="w-12 text-right tabular-nums text-muted-700">{i.pct.toFixed(1)}%</span>
              <Badge tone={TONE[i.severity]}>{i.severity[0].toUpperCase() + i.severity.slice(1)}</Badge>
            </li>
          ))}
        </ul>
      )}
      {quality && (
        <button
          type="button"
          onClick={onOpen}
          className="mt-auto inline-flex items-center gap-1 self-start text-sm font-medium text-primary-700 hover:text-primary-900"
        >
          View all issues <ArrowRight className="h-4 w-4" aria-hidden="true" />
        </button>
      )}
    </Card>
  );
}
