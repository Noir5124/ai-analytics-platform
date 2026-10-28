"""Formula mode: scale chosen additive columns of the run's cleaned frame by a percentage, recompute the run's KPIs
with the same deterministic engine, and report only the KPIs that read a moved column."""
import io

import pandas as pd

from app.kpis.engine import compute_kpis
from app.niches.roles import ADDITIVE_ROLES

PCT_MIN, PCT_MAX, PCT_STEP, LARGE_CHANGE = -50, 50, 5, 45


def build_config(kpis_payload: dict, columns: dict, df: pd.DataFrame) -> dict | None:
    """Stage payload for formula mode, or None when no available KPI reads an additive numeric column."""
    uses: dict[str, list[str]] = {}
    for k in kpis_payload.get("kpis", []):
        if k.get("status") != "ok":
            continue
        for col in k.get("columns_used", []):
            info = columns.get(col) or {}
            if (info.get("role") in ADDITIVE_ROLES and col in df.columns
                    and pd.api.types.is_numeric_dtype(df[col])):
                uses.setdefault(col, []).append(k["id"])
    if not uses:
        return None
    # No p5/p95: a percentage change has no "typical range" in the data; `large_change` only marks big what-ifs.
    drivers = [{"name": c, "kind": "percent", "min": PCT_MIN, "max": PCT_MAX, "step": PCT_STEP,
                "large_change": LARGE_CHANGE, "baseline": 0, "role": columns[c]["role"], "kpis": ids}
               for c, ids in uses.items()]
    return {"mode": "formula", "drivers": drivers, "baseline_inputs": {d["name"]: 0 for d in drivers},
            "baseline_output": None}


class FormulaEntry:
    def __init__(self, df: pd.DataFrame, columns: dict, niches: list[str]):
        self.df, self.columns, self.niches = df, columns, niches
        self.baseline = self._kpis(df)

    def _kpis(self, frame: pd.DataFrame) -> dict[str, dict]:
        # time_axis (None, None): the what-if compares totals, so period series are skipped.
        return {k["id"]: k for k in compute_kpis(frame, self.columns, self.niches, (None, None))}


def read_cleaned(raw: bytes) -> pd.DataFrame:
    return pd.read_csv(io.BytesIO(raw))


def simulate(entry: FormulaEntry, inputs: dict) -> tuple[dict, dict, dict]:
    moved = {c: pct for c, pct in inputs.items() if pct != 0}
    frame = entry.df.copy()
    for col, pct in moved.items():
        frame[col] = frame[col] * (1 + pct / 100)
    scenario = entry._kpis(frame) if moved else entry.baseline
    items, base_items, delta = [], [], {}
    for kpi_id, base in entry.baseline.items():
        new = scenario[kpi_id]
        if base.get("status") != "ok" or new.get("status") != "ok" or not (set(base["columns_used"]) & set(moved)):
            continue
        d = new["value"] - base["value"]
        items.append({"id": kpi_id, "label": new["label"], "value": new["value"], "unit": new["unit"],
                      "baseline_value": base["value"], "delta": d})
        base_items.append({"id": kpi_id, "label": base["label"], "value": base["value"], "unit": base["unit"]})
        delta[kpi_id] = d
    return {"kpis": items}, {"kpis": base_items}, delta
