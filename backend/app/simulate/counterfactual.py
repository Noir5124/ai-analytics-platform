"""Counterfactual suggestions: which small input changes would move the model's prediction toward a goal.

A fixed, ordered search over the what-if drivers: every single-driver change on a grid inside the observed range, then
pairs built from the best few single changes of each driver. Deterministic, at most MAX_EVALUATIONS model evaluations,
and every suggested value lies within the driver's observed [min, max]. Suggestions carry the model's own conformal
range / likely set; they are estimates from the trained model, not promises about the real world."""
import numpy as np

from app.core.errors import AppError
from app.simulate import model_whatif
from app.simulate.inputs import validate_inputs

MAX_EVALUATIONS = 300
GRID = 21  # numeric values tried per driver, evenly spaced over its observed range
PAIR_POOL = 3  # best single changes per driver that are combined into pairs
MAX_SUGGESTIONS = 3
NOTE = "Suggestions show associations in your data, not proven causes."


def _bad(code: str, message: str, details: dict | None = None) -> AppError:
    return AppError(code, message, 400, details or {})


def parse_goal(entry: model_whatif.ModelEntry, goal: dict) -> dict:
    """Validated goal: {target_class} for a class prediction, {change_pct} (non-zero, within +-1000) for a number."""
    if entry.task == "classification":
        target = goal.get("target_class")
        classes = [str(c) for c in entry.pipeline.classes_]
        if "change_pct" in goal or not isinstance(target, str):
            raise _bad("invalid_goal", "Pick the outcome you want with target_class.", {"classes": classes})
        if target not in classes:
            raise _bad("unknown_class", f"{target} is not an outcome of this model.", {"classes": classes})
        return {"target_class": target}
    pct = goal.get("change_pct")
    if "target_class" in goal or isinstance(pct, bool) or not isinstance(pct, (int, float)):
        raise _bad("invalid_goal", "Pick a percentage change with change_pct.")
    if not np.isfinite(pct) or pct == 0 or abs(pct) > 1000:
        raise _bad("invalid_goal", "change_pct must be a non-zero percentage between -1000 and 1000.")
    return {"change_pct": float(pct)}


class _Evaluator:
    """Counts every row the model scores and refuses to go past MAX_EVALUATIONS."""

    def __init__(self, entry: model_whatif.ModelEntry):
        self.entry, self.count = entry, 0

    def score(self, rows: list[dict]) -> list[dict]:
        rows = rows[: max(0, MAX_EVALUATIONS - self.count)]
        self.count += len(rows)
        return model_whatif.score_many(self.entry, rows) if rows else []


def _grid(driver: dict, current) -> list:
    if driver["kind"] == "categorical":
        return [c for c in driver["categories"] if c != current]
    lo, hi = driver["min"], driver["max"]
    values = np.linspace(lo, hi, GRID)
    if all(float(driver[k]).is_integer() for k in ("min", "max", "p5", "p95", "baseline")):
        values = np.round(values)
    out: list[float] = []
    for v in np.clip(values, lo, hi):
        v = float(v)
        if abs(v - float(current)) > 1e-12 and v not in out:
            out.append(v)
    return out


def _distance(driver: dict, old, new) -> float:
    if driver["kind"] == "categorical":
        return 1.0
    span = driver["p95"] - driver["p5"] or driver["max"] - driver["min"]  # typical spread; full range if p5 == p95
    return abs(new - old) / span if span > 0 else 0.0


def suggest(entry: model_whatif.ModelEntry, drivers: list[dict], inputs: dict, goal: dict) -> dict:
    """Suggestions that reach `goal` (already parsed) starting from `inputs` (validated; drivers not given are at
    their baseline). `found` is False when none reaches it; the closest attempt is then returned, flagged unachieved."""
    ev = _Evaluator(entry)
    current_values = {d["name"]: inputs.get(d["name"], d["baseline"]) for d in drivers}
    current = ev.score([dict(current_values)])[0]
    if entry.task == "classification" and current["predicted_class"] == goal["target_class"]:
        return {"goal": goal, "current": current, "found": False, "already_achieved": True, "suggestions": [],
                "evaluations": ev.count, "note": NOTE}
    if entry.task == "regression" and current["value"] == 0:
        raise _bad("goal_needs_nonzero_base", "A percentage change needs a non-zero current estimate")

    if entry.task == "classification":
        target = goal["target_class"]
        score = lambda out: out["probabilities"][target]  # noqa: E731
        achieved = lambda out: out["predicted_class"] == target  # noqa: E731
    else:
        sign = 1.0 if goal["change_pct"] > 0 else -1.0
        goal_value = current["value"] + goal["change_pct"] / 100 * abs(current["value"])
        score = lambda out: sign * out["value"]  # noqa: E731
        achieved = lambda out: sign * (out["value"] - goal_value) >= 0  # noqa: E731
        goal = {**goal, "target_value": goal_value}

    # single changes, driver by driver in config order
    singles = [(i, v) for i, d in enumerate(drivers) for v in _grid(d, current_values[d["name"]])]
    outs = ev.score([{**current_values, drivers[i]["name"]: v} for i, v in singles])
    candidates = [([(i, v)], out) for (i, v), out in zip(singles, outs)]

    # pairs from the best few single changes of each driver (only those that move the score the right way)
    pool: dict[int, list] = {}
    for (i, v), out in zip(singles, outs):
        if score(out) > score(current):
            pool.setdefault(i, []).append((v, out))
    for i in pool:
        pool[i] = sorted(pool[i], key=lambda t: -score(t[1]))[:PAIR_POOL]  # stable: ties keep grid order
    pairs = [[(i, v), (j, w)] for i in sorted(pool) for j in sorted(pool) if i < j
             for v, _ in pool[i] for w, _ in pool[j]]
    pair_outs = ev.score([{**current_values, **{drivers[i]["name"]: v for i, v in pair}} for pair in pairs])
    candidates += list(zip(pairs, pair_outs))

    def change_list(changes):
        return [{"driver": drivers[i]["name"], "from": current_values[drivers[i]["name"]], "to": v} for i, v in changes]

    def distance(changes):
        return sum(_distance(drivers[i], current_values[drivers[i]["name"]], v) for i, v in changes)

    hits = [(len(ch), distance(ch), n, ch, out) for n, (ch, out) in enumerate(candidates) if achieved(out)]
    hits.sort(key=lambda t: t[:3])
    chosen, used = [], set()
    for hit in hits:  # best first, but each suggestion must change a different set of drivers
        key = frozenset(i for i, _ in hit[3])
        if key not in used:
            used.add(key)
            chosen.append(hit)
        if len(chosen) == MAX_SUGGESTIONS:
            break
    found = bool(chosen)
    if not found and candidates:
        n, (ch, out) = max(enumerate(candidates), key=lambda t: (score(t[1][1]), -t[0]))
        chosen = [(len(ch), 0.0, n, ch, out)]
    suggestions = []
    for *_, ch, out in chosen:
        _, warnings = validate_inputs(drivers, {drivers[i]["name"]: v for i, v in ch})
        suggestions.append({"changes": change_list(ch), "output": out, "achieved": found, "warnings": warnings})
    return {"goal": goal, "current": current, "found": found, "already_achieved": False, "suggestions": suggestions,
            "evaluations": ev.count, "note": NOTE}
