import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { RotateCcw } from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import { ApiError } from "../../lib/api";
import { getKpis } from "../../lib/kpis";
import type { KpiDirection } from "../../lib/kpis";
import {
  changedCount, createScenario, DEBOUNCE_MS, deleteScenario, getWhatIf, inputOf, listScenarios, MAX_COMPARE, NO_DRIVERS_NOTE, simulate,
} from "../../lib/whatif";
import type { InputValue, Inputs, WhatIfConfig } from "../../lib/whatif";
import { Button } from "../ui/Button";
import { Card } from "../ui/Card";
import { EmptyState } from "../ui/EmptyState";
import { DriverControl } from "./DriverControl";
import { OutcomePanel } from "./OutcomePanel";
import { ScenarioCompare } from "./ScenarioCompare";
import { ScenarioList } from "./ScenarioList";

function useDebounced<T>(value: T, ms: number): T {
  const [debounced, setDebounced] = useState(value);
  useEffect(() => {
    const t = setTimeout(() => setDebounced(value), ms);
    return () => clearTimeout(t);
  }, [value, ms]);
  return debounced;
}

const errorText = (err: unknown): string | null => {
  if (!err) return null;
  return err instanceof ApiError && err.status < 500 ? err.message : "Couldn't calculate this estimate. Please try again.";
};

const intro = (config: WhatIfConfig): string =>
  config.mode === "formula"
    ? "Change a quantity by a percentage and see how your KPIs would move. Everything else stays as it is in your data."
    : `Change the inputs and see how the model's estimate of ${config.target} moves. Inputs you leave alone stay at their usual value.`;

function Simulator({ runId, config, results }: { runId: string; config: WhatIfConfig; results: Record<string, unknown> }) {
  const client = useQueryClient();
  // Only the inputs the user moved; everything else is the baseline.
  const [inputs, setInputs] = useState<Inputs>({});
  const [selected, setSelected] = useState<string[]>([]);
  const debounced = useDebounced(inputs, DEBOUNCE_MS);
  const settled = debounced === inputs;

  const sim = useQuery({
    queryKey: ["whatif", runId, "simulate", JSON.stringify(Object.entries(debounced).sort())],
    queryFn: () => simulate(runId, debounced),
    placeholderData: keepPreviousData,
    retry: false,
    staleTime: 60_000,
  });
  const scenarios = useQuery({ queryKey: ["whatif", runId, "scenarios"], queryFn: () => listScenarios(runId) });
  const save = useMutation({
    mutationFn: (name: string) => createScenario(runId, name, inputs),
    onSuccess: () => client.invalidateQueries({ queryKey: ["whatif", runId, "scenarios"] }),
  });
  const remove = useMutation({
    mutationFn: (id: string) => deleteScenario(runId, id),
    onSuccess: (_d, id) => {
      setSelected((s) => s.filter((x) => x !== id));
      return client.invalidateQueries({ queryKey: ["whatif", runId, "scenarios"] });
    },
  });

  const directions = useMemo(() => {
    const out: Record<string, KpiDirection> = {};
    getKpis(results)?.kpis.forEach((k) => {
      out[k.id] = k.direction;
    });
    return out;
  }, [results]);

  const change = (name: string, value: InputValue) =>
    setInputs((cur) => {
      const next = { ...cur };
      if (value === config.baseline_inputs[name]) delete next[name];
      else next[name] = value;
      return next;
    });

  const changed = changedCount(config, inputs);
  const list = scenarios.data ?? [];
  const compared = selected.map((id) => list.find((s) => s.id === id)).filter((s): s is NonNullable<typeof s> => s !== undefined);
  const toggle = (id: string) => setSelected((s) => (s.includes(id) ? s.filter((x) => x !== id) : s.length < MAX_COMPARE ? [...s, id] : s));

  return (
    <div className="space-y-6">
      <p className="text-sm text-muted-700">{intro(config)}</p>
      <div className="grid gap-6 lg:grid-cols-2">
        <Card className="space-y-5">
          <header className="flex items-center justify-between gap-2">
            <h2 className="text-base font-semibold text-primary-900">Inputs</h2>
            <Button variant="ghost" onClick={() => setInputs({})} disabled={changed === 0}>
              <RotateCcw className="h-4 w-4" aria-hidden="true" />
              Reset to baseline
            </Button>
          </header>
          {config.drivers_from_importance === false && <p className="text-xs text-muted-700">{NO_DRIVERS_NOTE}</p>}
          {config.drivers.map((d) => (
            <DriverControl key={d.name} driver={d} value={inputOf(config, inputs, d.name)} onChange={(v) => change(d.name, v)} />
          ))}
        </Card>
        <Card className="h-fit space-y-4 lg:sticky lg:top-4">
          <h2 className="text-base font-semibold text-primary-900">Estimated outcome</h2>
          <OutcomePanel
            config={config}
            result={sim.isError ? undefined : sim.data}
            loading={sim.isFetching || !settled}
            error={sim.isError ? errorText(sim.error) : null}
            directions={directions}
          />
        </Card>
      </div>

      <Card className="space-y-4">
        <h2 className="text-base font-semibold text-primary-900">Scenarios</h2>
        <ScenarioList
          scenarios={list}
          selected={selected}
          onToggle={toggle}
          onDelete={(id) => remove.mutate(id)}
          onSave={(name) =>
            save.mutateAsync(name).then(
              () => true,
              () => false,
            )
          }
          saving={save.isPending}
          canSave={changed > 0}
          error={errorText(save.error) ?? errorText(remove.error)}
        />
        {compared.length > 0 && <ScenarioCompare config={config} baselineOutput={sim.data?.baseline_output} scenarios={compared} />}
      </Card>
    </div>
  );
}

export function WhatIfTab({ runId, results }: { runId: string; results: Record<string, unknown> }) {
  const state = getWhatIf(results);
  if (!state) return <EmptyState title="What-if not available" description="The what-if step did not produce a simulator for this run." />;
  if (state.status === "unavailable") return <EmptyState title="What-if isn't available for this run" description={state.reason} />;
  return <Simulator runId={runId} config={state} results={results} />;
}
