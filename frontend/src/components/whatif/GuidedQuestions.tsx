import { guidedQuestions } from "../../lib/guided";
import { inputOf } from "../../lib/whatif";
import type { InputValue, Inputs, WhatIfConfig } from "../../lib/whatif";

interface Props {
  config: WhatIfConfig;
  inputs: Inputs;
  onApply: (name: string, value: InputValue) => void;
}

/** One-click "what if" questions on the biggest drivers. A click moves that input; the outcome panel shows the result. */
export function GuidedQuestions({ config, inputs, onApply }: Props) {
  const questions = guidedQuestions(config);
  if (questions.length === 0) return null;
  return (
    <div className="space-y-4">
      <div>
        <h2 className="text-base font-semibold text-primary-900">Try a quick what-if</h2>
        <p className="text-xs text-muted-700">One click moves that input; everything else stays as it is. Click again to undo.</p>
      </div>
      {questions.map((q) => (
        <div key={q.driver.name} role="group" aria-label={q.prompt} className="space-y-2">
          <p className="text-sm font-medium text-primary-900">{q.prompt}</p>
          <div className="flex flex-wrap gap-2">
            {q.presets.map((p) => {
              const active = String(inputOf(config, inputs, q.driver.name)) === String(p.value);
              return (
                <button
                  key={p.id}
                  type="button"
                  aria-pressed={active}
                  title={p.description}
                  onClick={() => onApply(q.driver.name, active ? (config.baseline_inputs[q.driver.name] ?? p.value) : p.value)}
                  className={`rounded-full border px-3 py-1.5 text-sm font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary-300 ${
                    active ? "border-primary bg-primary text-white" : "border-frost bg-white text-primary-700 hover:bg-frost-light"
                  }`}
                >
                  {p.label}
                </button>
              );
            })}
          </div>
        </div>
      ))}
    </div>
  );
}
