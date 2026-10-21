import { compareColumns, compareRows, MAX_COMPARE } from "../../lib/whatif";
import type { Outcome, Scenario, WhatIfConfig } from "../../lib/whatif";

interface Props {
  config: WhatIfConfig;
  /** What the model says with every input at baseline (the first column). */
  baselineOutput: Outcome | undefined;
  scenarios: Scenario[];
}

/** Baseline and up to four scenarios side by side: the inputs that were set, then what each one leads to. */
export function ScenarioCompare({ config, baselineOutput, scenarios }: Props) {
  const cols = compareColumns(config, baselineOutput, scenarios);
  const rows = compareRows(config, cols);
  if (scenarios.length === 0) return null;
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-left text-sm">
        <caption className="sr-only">
          Comparison of baseline and {Math.min(scenarios.length, MAX_COMPARE)} scenarios
        </caption>
        <thead>
          <tr className="border-b border-frost text-xs text-muted-700">
            <th scope="col" className="py-2 pr-4 font-semibold uppercase tracking-wide">
              &nbsp;
            </th>
            {cols.map((c) => (
              <th key={c.key} scope="col" className="max-w-[10rem] truncate px-3 py-2 text-right font-semibold text-primary-900" title={c.title}>
                {c.title}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((r, i) => (
            <tr
              key={`${r.group}-${r.label}`}
              data-group={r.group}
              className={`border-b border-frost/70 last:border-0 ${r.group === "output" ? "bg-primary-50/60 font-semibold text-primary-900" : "text-primary-900"} ${
                r.group === "output" && rows[i - 1]?.group === "input" ? "border-t-2 border-t-frost" : ""
              }`}
            >
              <th scope="row" className="py-2 pr-4 font-medium">
                {r.label}
              </th>
              {r.cells.map((cell, j) => (
                <td key={cols[j].key} className="whitespace-nowrap px-3 py-2 text-right tabular-nums">
                  {cell}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
