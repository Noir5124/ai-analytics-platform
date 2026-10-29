import { deltaTone, getKpis } from "./kpis";
import { getPrediction } from "./predictions";
import { getWhatIf } from "./whatif";

const MAX_STARTERS = 3;

/** Suggested first questions, using only what this run actually computed. */
export function chatStarters(results: Record<string, unknown> | undefined): string[] {
  const out: string[] = [];

  const worst = (getKpis(results)?.kpis ?? [])
    .filter((k) => k.direction !== "neutral" && typeof k.delta_pct === "number" && deltaTone(k.direction, k.delta_pct) === "bad")
    .sort((a, b) => Math.abs(b.delta_pct ?? 0) - Math.abs(a.delta_pct ?? 0))[0];
  if (worst) out.push(`Why is ${worst.label} getting worse?`);

  const prediction = getPrediction(results);
  if (prediction) out.push(`What drives ${prediction.target}?`);

  const whatIf = getWhatIf(results);
  const target = (whatIf?.status === "ok" ? whatIf.target : undefined) ?? prediction?.target;
  if (whatIf?.status === "ok" && target) out.push(`How could we improve ${target}?`);

  if (out.length === 0) out.push("What are the main data quality issues?");
  return out.slice(0, MAX_STARTERS);
}
