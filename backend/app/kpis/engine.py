"""Computes the KPIs of the selected niches on a cleaned frame. Every number comes from `evaluate`; a KPI whose
roles are not confidently mapped is reported unavailable, never estimated."""
import pandas as pd

from app.core.rules import MIN_GROUP_ROWS
from app.kpis.formula import FormulaError, evaluate, is_pure_count, matched_mask
from app.kpis.templates import KpiDef, load_kpis
from app.kpis.timeaxis import TimeAxis, period_series, resolve_time_axis

MAX_GROUPS = 200
TOP_GROUP_ITEMS = 10
OTHER = "Other"


def round_sig(value: float, digits: int = 6) -> float:
    return float(f"{value:.{digits}g}")


def _holders(df: pd.DataFrame, columns: dict) -> dict[str, list[str]]:
    holders: dict[str, list[str]] = {}
    for name, info in columns.items():
        if info.get("role") and name in df.columns:
            holders.setdefault(info["role"], []).append(name)
    return holders


def _blocked_reason(roles: frozenset[str], holders: dict[str, list[str]]) -> str | None:
    missing = sorted(r for r in roles if r not in holders)
    if missing:
        return f"missing {', '.join(missing)}"
    ambiguous = [
        f"ambiguous: {len(holders[r])} {r} columns ({', '.join(holders[r])}) — keep one in roles review"
        for r in sorted(roles) if len(holders[r]) > 1
    ]
    return "; ".join(ambiguous) or None


def _base(kpi: KpiDef) -> dict:
    return {
        "id": kpi.id, "label": kpi.label, "description": kpi.description, "unit": kpi.unit,
        "direction": kpi.direction, "formula": kpi.formula,
    }


def _target_status(kpi: KpiDef, value: float) -> str | None:
    if kpi.target is None or kpi.direction == "neutral":
        return None
    met = value >= kpi.target if kpi.direction == "higher_is_better" else value <= kpi.target
    return "on_track" if met else "off_track"


def _grouped(kpi: KpiDef, df: pd.DataFrame, holders: dict[str, list[str]], role_columns: dict[str, str]) -> dict | None:
    """Value per group. Groups backed by fewer than MIN_GROUP_ROWS rows are pooled into one "Other" (merged with a
    real "Other" category); a pool still under the floor is dropped."""
    cols = holders.get(kpi.group_by or "")
    if not cols or len(cols) != 1:
        return None
    labels = df[cols[0]]
    if labels.nunique() > MAX_GROUPS:
        return None
    names = labels.astype("object").map(lambda v: None if pd.isna(v) else str(v))

    def backing(subset: pd.DataFrame) -> int:
        return int(matched_mask(kpi.parsed, subset, role_columns).sum())

    small = set()
    for label, subset in df.groupby(names):
        try:
            if label != OTHER and backing(subset) < MIN_GROUP_ROWS:
                small.add(label)
        except FormulaError:
            small.add(label)
    pooled = names.where(~names.isin(small), OTHER)
    items = []
    for label, subset in df.groupby(pooled):
        try:
            if backing(subset) >= MIN_GROUP_ROWS:
                items.append({"label": label, "value": round_sig(evaluate(kpi.parsed, subset, role_columns))})
        except FormulaError:
            continue
    items.sort(key=lambda i: i["value"], reverse=True)
    return {"by": kpi.group_by, "items": items[:TOP_GROUP_ITEMS]} if items else None


def _imputed_values(df: pd.DataFrame, used: list[str], mask: pd.Series, impute_counts: dict[str, int]) -> int:
    """Filled-in cells among the used columns. A column with a `<col>_was_missing` flag is counted exactly within
    the rows backing the value; one cleaning filled without a flag (under 5% missing) can only be counted
    column-wide, from cleaning's own log."""
    total = 0
    for col in used:
        flag = df.get(f"{col}_was_missing")
        if flag is not None:
            total += int((flag.fillna(False).astype(bool) & mask).sum())
        else:
            total += int(impute_counts.get(col, 0))
    return total


def _compute(kpi: KpiDef, df: pd.DataFrame, holders: dict[str, list[str]], time_col: str | None,
             impute_counts: dict[str, int]) -> dict:
    out = _base(kpi)
    reason = _blocked_reason(kpi.parsed.roles, holders)
    if reason:
        return {**out, "status": "unavailable", "reason": reason}
    role_columns = {r: holders[r][0] for r in kpi.parsed.roles}
    try:
        value = evaluate(kpi.parsed, df, role_columns)
        mask = matched_mask(kpi.parsed, df, role_columns)
    except FormulaError as exc:
        return {**out, "status": "unavailable", "reason": f"not computable: {exc.message}"}
    used = list(dict.fromkeys(role_columns[r] for r in sorted(kpi.parsed.roles)))
    row_count = int(mask.sum())
    if row_count == 0 and not is_pure_count(kpi.parsed):
        return {**out, "status": "unavailable", "reason": "not computable: no data"}
    out.update(status="ok", value=round_sig(value), columns_used=used, row_count=row_count,
               imputed_values=_imputed_values(df, used, mask, impute_counts))
    if kpi.target is not None:
        out["target"] = kpi.target
        status = _target_status(kpi, value)
        if status:
            out["target_status"] = status
    series = period_series(df, time_col, kpi.parsed, role_columns) if time_col else None
    if series and len(series["periods"]) >= 2:
        out["sparkline"] = [round_sig(p["value"]) for p in series["periods"]]
        out["period_labels"] = [p["label"] for p in series["periods"]]
        out["granularity"] = series["granularity"]
        out["last_period_partial"] = series["last_period_partial"]
        out["last_point_partial"] = series["last_point_partial"]
        if series["skipped_last_period"]:
            out["skipped_last_period"] = True
        if series["delta"] is not None:
            out["delta"] = round_sig(series["delta"])
            out["delta_periods"] = series["delta_periods"]
            if series["delta_pct"] is not None:
                out["delta_pct"] = round_sig(series["delta_pct"])
    group = _grouped(kpi, df, holders, role_columns) if kpi.group_by else None
    if group:
        out["group"] = group
    return out


def _safe_compute(kpi: KpiDef, df: pd.DataFrame, holders: dict[str, list[str]], time_col: str | None,
                  impute_counts: dict[str, int]) -> dict:
    try:
        return _compute(kpi, df, holders, time_col, impute_counts)
    except Exception:  # one KPI must never take the whole stage down
        return {**_base(kpi), "status": "unavailable", "reason": "not computable: evaluation error"}


def compute_kpis(df: pd.DataFrame, columns: dict, niches: list[str], time_axis: TimeAxis | None = None,
                 impute_counts: dict[str, int] | None = None) -> list[dict]:
    """`time_axis` is (column, granularity) from `resolve_time_axis`; computed here when the caller has none."""
    holders = _holders(df, columns)
    time_col = (time_axis if time_axis is not None else resolve_time_axis(df, columns))[0]
    counts = impute_counts or {}
    return [_safe_compute(kpi, df, holders, time_col, counts) for kpi in load_kpis(niches)]
