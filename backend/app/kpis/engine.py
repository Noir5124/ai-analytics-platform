"""Computes the KPIs of the selected niches on a cleaned frame. Every number comes from `evaluate`; a KPI whose
roles are not confidently mapped is reported unavailable, never estimated."""
import pandas as pd

from app.kpis.formula import FormulaError, evaluate, matched_rows
from app.kpis.templates import KpiDef, load_kpis
from app.kpis.timeaxis import period_series, resolve_time_axis

MAX_GROUPS = 200
TOP_GROUP_ITEMS = 10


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
    cols = holders.get(kpi.group_by or "")
    if not cols or len(cols) != 1:
        return None
    labels = df[cols[0]]
    if labels.nunique() > MAX_GROUPS:
        return None
    items = []
    for label, subset in df.groupby(labels, observed=True):
        try:
            items.append({"label": str(label), "value": round_sig(evaluate(kpi.parsed, subset, role_columns))})
        except FormulaError:
            continue
    items.sort(key=lambda i: i["value"], reverse=True)
    return {"by": kpi.group_by, "items": items[:TOP_GROUP_ITEMS]} if items else None


def _compute(kpi: KpiDef, df: pd.DataFrame, holders: dict[str, list[str]], time_col: str | None) -> dict:
    out = _base(kpi)
    reason = _blocked_reason(kpi.parsed.roles, holders)
    if reason:
        return {**out, "status": "unavailable", "reason": reason}
    role_columns = {r: holders[r][0] for r in kpi.parsed.roles}
    try:
        value = evaluate(kpi.parsed, df, role_columns)
    except FormulaError as exc:
        return {**out, "status": "unavailable", "reason": f"not computable: {exc.message}"}
    used = list(dict.fromkeys(role_columns[r] for r in sorted(kpi.parsed.roles)))
    try:
        row_count = matched_rows(kpi.parsed, df, role_columns)
    except FormulaError as exc:
        return {**out, "status": "unavailable", "reason": f"not computable: {exc.message}"}
    if row_count == 0:
        return {**out, "status": "unavailable", "reason": "not computable: no data"}
    out.update(status="ok", value=round_sig(value), columns_used=used, row_count=row_count)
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
        if series["skipped_last_period"]:
            out["skipped_last_period"] = True
        if series["delta"] is not None:
            out["delta"] = round_sig(series["delta"])
            if series["delta_pct"] is not None:
                out["delta_pct"] = round_sig(series["delta_pct"])
    group = _grouped(kpi, df, holders, role_columns) if kpi.group_by else None
    if group:
        out["group"] = group
    return out


def _safe_compute(kpi: KpiDef, df: pd.DataFrame, holders: dict[str, list[str]], time_col: str | None) -> dict:
    try:
        return _compute(kpi, df, holders, time_col)
    except Exception:  # one KPI must never take the whole stage down
        return {**_base(kpi), "status": "unavailable", "reason": "not computable: evaluation error"}


def compute_kpis(df: pd.DataFrame, columns: dict, niches: list[str]) -> list[dict]:
    holders = _holders(df, columns)
    time_col, _granularity = resolve_time_axis(df, columns)
    return [_safe_compute(kpi, df, holders, time_col) for kpi in load_kpis(niches)]
