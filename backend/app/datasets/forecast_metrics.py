"""What a dataset can be forecast on: the niche KPIs whose roles are mapped, and additive measure columns, using the
effective columns (user role overrides included)."""
import pandas as pd

from app.kpis.timeaxis import granularity_for, parse_times, pick_time_column
from app.niches.roles import ADDITIVE_ROLES


def _kpi_options(columns: dict, niches: list[str]) -> list[dict]:
    from app.kpis.templates import load_kpis  # lazy: the KPI engine imports app.niches, which imports app.pipeline

    holders: dict[str, int] = {}
    for info in columns.values():
        if info.get("role"):
            holders[info["role"]] = holders.get(info["role"], 0) + 1
    return [{"value": k.id, "label": k.label} for k in load_kpis(niches)
            if all(holders.get(r) == 1 for r in k.parsed.roles)]


def _column_options(columns: dict) -> list[dict]:
    return [{"value": name, "label": name} for name, info in columns.items()
            if info.get("type") == "numeric" and info.get("role") in ADDITIVE_ROLES]


def granularity(df: pd.DataFrame, columns: dict) -> str | None:
    """Period size the forecast would use (week / month / quarter), or None without a usable date column."""
    col = pick_time_column({n: c for n, c in columns.items() if n in df.columns})
    return granularity_for(parse_times(df, col)) if col else None


def forecast_metrics(columns: dict, niches: list[str], df: pd.DataFrame | None) -> dict:
    kpis = _kpi_options(columns, niches)
    taken = {o["value"] for o in kpis}
    cols = [o for o in _column_options(columns) if o["value"] not in taken]
    return {"metrics": kpis + cols, "granularity": granularity(df, columns) if df is not None else None}
