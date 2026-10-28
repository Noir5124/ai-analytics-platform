import { useMutation } from "@tanstack/react-query";
import { AlertTriangle, ArrowRight } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { ApiError } from "../../lib/api";
import { buildGoal, changeText, DEFAULT_GOAL_PCT, estimateText, goalText, MAX_GOAL_PCT, noSuggestionText, SUGGESTION_NOTE_FALLBACK } from "../../lib/guided";
import { counterfactual, warningText } from "../../lib/whatif";
import type { CounterfactualResult, Goal, Inputs, SuggestedChange, WhatIfConfig } from "../../lib/whatif";
import { Badge } from "../ui/Badge";
import { Button } from "../ui/Button";

interface Props {
  runId: string;
  config: WhatIfConfig;
  inputs: Inputs;
  /** The outcomes a class target can take (empty for number targets). */
  classes: string[];
  onApply: (changes: SuggestedChange[]) => void;
}

const keyOf = (inputs: Inputs) => JSON.stringify(Object.entries(inputs).sort());

const errorText = (err: unknown): string => (err instanceof ApiError && err.status < 500 ? err.message : "Couldn't look for suggestions. Please try again.");

const FIELD = "rounded-xl border border-frost-dark bg-white px-3 py-2 text-sm text-primary-900 focus:border-primary focus:outline-none focus:ring-2 focus:ring-primary-200";

/** "How could we reach this goal?": asks the model for the smallest input changes that get there, up to three options. */
export function SuggestionCards({ runId, config, inputs, classes, onApply }: Props) {
  const classification = config.task === "classification";
  const [targetClass, setTargetClass] = useState("");
  const [direction, setDirection] = useState<"up" | "down">("up");
  const [pct, setPct] = useState(String(DEFAULT_GOAL_PCT));
  const [found, setFound] = useState<{ result: CounterfactualResult; key: string; goal: Goal } | null>(null);
  const applying = useRef(false);
  const key = keyOf(inputs);

  const chosenClass = targetClass || classes[0] || "";
  const goal = buildGoal(config.task, { targetClass: chosenClass, direction, pct: Number(pct) });
  const ask = useMutation({
    mutationFn: (g: Goal) => counterfactual(runId, inputs, g),
    onSuccess: (result, g) => setFound({ result, key: keyOf(inputs), goal: { ...g, ...result.goal } }),
  });

  // After "Try these inputs" the inputs change on purpose: that is not a reason to call the options out of date.
  useEffect(() => {
    if (applying.current) {
      applying.current = false;
      setFound((f) => (f ? { ...f, key } : f));
    }
  }, [key]);

  const stale = found !== null && found.key !== key;
  const result = found?.result;
  return (
    <div className="space-y-4">
      <div>
        <h2 className="text-base font-semibold text-primary-900">How could we reach this goal?</h2>
        <p className="text-xs text-muted-700">Pick an outcome and we search your inputs for the smallest changes that get there.</p>
      </div>
      <form
        className="flex flex-wrap items-end gap-3"
        onSubmit={(e) => {
          e.preventDefault();
          if (goal) ask.mutate(goal);
        }}
      >
        {classification ? (
          <label className="space-y-1 text-sm font-medium text-primary-900">
            <span className="block">I want {config.target} to be</span>
            <select value={chosenClass} onChange={(e) => setTargetClass(e.target.value)} className={FIELD}>
              {classes.map((c) => (
                <option key={c} value={c}>
                  {c}
                </option>
              ))}
            </select>
          </label>
        ) : (
          <>
            <label className="space-y-1 text-sm font-medium text-primary-900">
              <span className="block">I want {config.target} to</span>
              <select value={direction} onChange={(e) => setDirection(e.target.value as "up" | "down")} className={FIELD}>
                <option value="up">go up by</option>
                <option value="down">go down by</option>
              </select>
            </label>
            <label className="space-y-1 text-sm font-medium text-primary-900">
              <span className="block">Percent</span>
              <input
                type="number" min={1} max={MAX_GOAL_PCT} step={1} value={pct} onChange={(e) => setPct(e.target.value)}
                className={`${FIELD} w-24`}
              />
            </label>
          </>
        )}
        <Button type="submit" disabled={!goal || ask.isPending || (classification && classes.length === 0)}>
          {ask.isPending ? "Searching…" : "Find ways"}
        </Button>
      </form>

      {ask.isError && (
        <p role="alert" className="rounded-xl border border-danger/30 bg-danger/10 px-3 py-2 text-sm text-danger">
          {errorText(ask.error)}
        </p>
      )}

      {result && found && (
        <div data-testid="suggestions" className="space-y-3">
          <p className="text-sm font-medium text-primary-900">Goal: {goalText(found.goal, config.target ?? "value")}</p>
          {stale && <p className="text-xs font-medium text-warning">Your inputs changed since these were found. Press Find ways again for fresh options.</p>}
          {result.already_achieved || result.suggestions.length === 0 ? (
            <p data-testid="no-suggestions" className="rounded-xl border border-frost bg-frost-light/40 px-3 py-2 text-sm text-primary-900">
              {noSuggestionText(result)}
            </p>
          ) : (
            <ol className="space-y-3">
              {result.suggestions.map((s, i) => (
                <li key={s.changes.map((c) => c.driver).join("|")} data-testid="suggestion" className="space-y-2 rounded-xl border border-frost bg-white p-4 shadow-sm">
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-sm font-semibold text-primary-900">Option {i + 1}</span>
                    <Badge tone={s.achieved ? "success" : "warning"}>{s.achieved ? "Reaches the goal" : "Closest we found, does not reach it"}</Badge>
                  </div>
                  <ul aria-label={`Changes for option ${i + 1}`} className="space-y-1">
                    {s.changes.map((c) => (
                      <li key={c.driver} className="flex items-start gap-2 text-sm text-primary-900">
                        <ArrowRight className="mt-0.5 h-4 w-4 shrink-0 text-primary-600" aria-hidden="true" />
                        {changeText(config, c)}
                      </li>
                    ))}
                  </ul>
                  <p className="text-sm text-muted-700">{estimateText(config, found.goal, s.output)}</p>
                  {s.warnings.map((w) => {
                    const text = warningText(w);
                    return (
                      text && (
                        <p key={`${w.driver}-${w.kind}`} className="flex items-start gap-1.5 text-xs font-medium text-warning">
                          <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                          {text}
                        </p>
                      )
                    );
                  })}
                  <Button
                    variant="secondary"
                    onClick={() => {
                      applying.current = true;
                      onApply(s.changes);
                    }}
                  >
                    Try these inputs
                  </Button>
                </li>
              ))}
            </ol>
          )}
          <p data-testid="suggestion-note" className="text-xs text-muted-700">
            {result.note || SUGGESTION_NOTE_FALLBACK}
          </p>
        </div>
      )}
    </div>
  );
}
