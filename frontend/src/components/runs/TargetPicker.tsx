import { useId } from "react";
import { isRecommendedTarget, taskLabel } from "../../lib/predictions";
import type { TargetSuggestion } from "../../lib/predictions";

interface Props {
  targets: TargetSuggestion[] | null;
  value: string | null;
  onChange: (column: string) => void;
}

export function TargetPicker({ targets, value, onChange }: Props) {
  const id = useId();
  if (targets === null) return <p className="text-xs text-muted-700">Loading columns you can predict…</p>;
  if (targets.length === 0) return <p className="text-xs font-medium text-warning">No column in this dataset can be predicted.</p>;
  const recommended = targets.filter(isRecommendedTarget);
  const other = targets.filter((t) => !isRecommendedTarget(t));
  const current = targets.find((t) => t.column === value);
  const option = (t: TargetSuggestion) => (
    <option key={t.column} value={t.column}>
      {t.column} — {taskLabel(t.task)}
    </option>
  );
  return (
    <div className="space-y-1.5">
      <label htmlFor={id} className="block text-xs font-medium text-primary-800">
        Column to predict
      </label>
      <select
        id={id}
        value={value ?? ""}
        onChange={(e) => onChange(e.target.value)}
        className="block w-full rounded-xl border border-frost-dark bg-white px-3 py-2 text-sm text-primary-900 focus:border-primary focus:outline-none focus:ring-2 focus:ring-primary-200"
      >
        <option value="" disabled>
          Choose a column…
        </option>
        {recommended.length > 0 && <optgroup label="Recommended">{recommended.map(option)}</optgroup>}
        {other.length > 0 && <optgroup label="Other">{other.map(option)}</optgroup>}
      </select>
      {current && (
        <p className="text-xs text-muted-700">
          <span className="font-medium text-primary-800">{taskLabel(current.task)}.</span> {current.reason}
        </p>
      )}
    </div>
  );
}
