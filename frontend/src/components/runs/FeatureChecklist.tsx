import { Check, Lock } from "lucide-react";
import type { ReactNode } from "react";
import type { FeatureOut } from "../../lib/runs";
import { Badge } from "../ui/Badge";
import { Button } from "../ui/Button";

const GROUPS: { id: string; label: string }[] = [
  { id: "quality", label: "Quality" },
  { id: "kpis", label: "KPIs" },
  { id: "descriptive", label: "Descriptive analytics" },
  { id: "predictive", label: "Predictive" },
];

export const isSelectable = (f: FeatureOut) => f.available && f.supported;

interface Props {
  features: FeatureOut[];
  selected: string[];
  onChange: (selected: string[]) => void;
  /** Extra controls shown under a feature's card while it is checked (e.g. the column to predict). */
  renderOptions?: (featureId: string) => ReactNode;
}

export function FeatureChecklist({ features, selected, onChange, renderOptions }: Props) {
  const selectable = features.filter(isSelectable).map((f) => f.id);
  const toggle = (id: string) => onChange(selected.includes(id) ? selected.filter((s) => s !== id) : [...selected, id]);

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <h2 className="text-sm font-semibold text-primary-900">Choose analyses</h2>
        <Button variant="ghost" onClick={() => onChange(selectable)} disabled={selectable.length === 0}>
          Select all available
        </Button>
      </div>

      <label className="flex items-start gap-3 rounded-xl border border-frost bg-frost-light/60 p-4">
        <input type="checkbox" checked disabled readOnly aria-describedby="cleaning-note" className="mt-1 h-4 w-4 accent-primary" />
        <span className="flex-1">
          <span className="flex items-center gap-2 text-sm font-medium text-primary-900">
            Cleaning &amp; preprocessing
            <Lock className="h-3.5 w-3.5 text-muted-600" aria-hidden="true" />
          </span>
          <span id="cleaning-note" className="block text-xs text-muted-700">
            Always runs first
          </span>
        </span>
        <Check className="h-4 w-4 text-success" aria-hidden="true" />
      </label>

      {GROUPS.map((group) => {
        const items = features.filter((f) => f.group === group.id);
        if (items.length === 0) return null;
        return (
          <fieldset key={group.id}>
            <legend className="mb-2 text-xs font-semibold uppercase tracking-wide text-muted-700">{group.label}</legend>
            <div className="grid gap-3 sm:grid-cols-2">
              {items.map((f) => {
                const enabled = isSelectable(f);
                const checked = selected.includes(f.id) && enabled;
                const note = f.reason ?? (!f.available ? "Coming in a later update" : null);
                const noteId = `feature-${f.id}-note`;
                const options = checked ? renderOptions?.(f.id) : null;
                return (
                  <div
                    key={f.id}
                    className={`rounded-xl border p-4 transition-colors ${options ? "sm:col-span-2" : ""} ${
                      !enabled
                        ? "border-frost bg-muted-100/50 opacity-75"
                        : checked
                          ? "border-primary bg-primary-50"
                          : "border-frost bg-white hover:border-primary-300"
                    }`}
                  >
                    <label className={`flex items-start gap-3 ${enabled ? "cursor-pointer" : "cursor-not-allowed"}`}>
                      <input
                        type="checkbox"
                        checked={checked}
                        disabled={!enabled}
                        onChange={() => toggle(f.id)}
                        aria-describedby={note ? noteId : undefined}
                        className="mt-1 h-4 w-4 accent-primary"
                      />
                      <span className="flex-1 space-y-0.5">
                        <span className="flex flex-wrap items-center gap-2 text-sm font-medium text-primary-900">
                          {f.label}
                          {!f.available && <Badge tone="neutral">Coming soon</Badge>}
                        </span>
                        <span className="block text-xs text-muted-700">{f.description}</span>
                        {note && (
                          <span id={noteId} className={`block text-xs ${f.supported ? "text-muted-600" : "font-medium text-warning"}`}>
                            {note}
                          </span>
                        )}
                      </span>
                    </label>
                    {options && <div className="mt-3 border-t border-primary-100 pt-3 sm:pl-7">{options}</div>}
                  </div>
                );
              })}
            </div>
          </fieldset>
        );
      })}
    </div>
  );
}
