import { Trash2 } from "lucide-react";
import { useState } from "react";
import type { FormEvent } from "react";
import { MAX_COMPARE, MAX_SCENARIO_NAME } from "../../lib/whatif";
import type { Scenario } from "../../lib/whatif";
import { Button } from "../ui/Button";

interface Props {
  scenarios: Scenario[];
  selected: string[];
  onToggle: (id: string) => void;
  onDelete: (id: string) => void;
  /** Resolves true when the scenario was saved. */
  onSave: (name: string) => Promise<boolean>;
  saving: boolean;
  /** False until at least one input differs from the baseline. */
  canSave: boolean;
  error: string | null;
}

export function ScenarioList({ scenarios, selected, onToggle, onDelete, onSave, saving, canSave, error }: Props) {
  const [name, setName] = useState("");
  const full = selected.length >= MAX_COMPARE;
  const submit = async (e: FormEvent) => {
    e.preventDefault();
    const trimmed = name.trim();
    if (!trimmed) return;
    if (await onSave(trimmed)) setName("");
  };
  return (
    <div className="space-y-4">
      <form onSubmit={submit} className="flex gap-2">
        <div className="min-w-0 flex-1">
          <label htmlFor="scenario-name" className="sr-only">
            Scenario name
          </label>
          <input
            id="scenario-name"
            value={name}
            maxLength={MAX_SCENARIO_NAME}
            onChange={(e) => setName(e.target.value)}
            placeholder="Name this scenario, e.g. Higher price"
            className="block w-full rounded-xl border border-frost-dark bg-white px-3 py-2 text-sm text-primary-900 placeholder:text-muted focus:border-primary focus:outline-none focus:ring-2 focus:ring-primary-200"
          />
        </div>
        <Button type="submit" variant="secondary" disabled={saving || !canSave || name.trim() === ""}>
          {saving ? "Saving…" : "Save scenario"}
        </Button>
      </form>
      {!canSave && <p className="text-xs text-muted-700">Change at least one input to save a scenario.</p>}
      {error && (
        <p role="alert" className="text-xs text-danger">
          {error}
        </p>
      )}
      {scenarios.length === 0 ? (
        <p className="text-sm text-muted-700">Saved scenarios appear here so you can compare them side by side.</p>
      ) : (
        <>
          <p className="text-xs text-muted-700">Tick up to {MAX_COMPARE} scenarios to compare.</p>
          <ul aria-label="Saved scenarios" className="divide-y divide-frost/70">
            {scenarios.map((s) => {
              const checked = selected.includes(s.id);
              return (
                <li key={s.id} className="flex items-center gap-3 py-2">
                  <input
                    id={`compare-${s.id}`}
                    type="checkbox"
                    checked={checked}
                    disabled={!checked && full}
                    onChange={() => onToggle(s.id)}
                    className="h-4 w-4 accent-primary"
                  />
                  <label htmlFor={`compare-${s.id}`} className="flex-1 truncate text-sm font-medium text-primary-900" title={s.name}>
                    {s.name}
                  </label>
                  <button
                    type="button"
                    aria-label={`Delete scenario ${s.name}`}
                    onClick={() => onDelete(s.id)}
                    className="rounded-lg p-1.5 text-muted-700 hover:bg-frost-light hover:text-danger focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary-300"
                  >
                    <Trash2 className="h-4 w-4" aria-hidden="true" />
                  </button>
                </li>
              );
            })}
          </ul>
        </>
      )}
    </div>
  );
}
