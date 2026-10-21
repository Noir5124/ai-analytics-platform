"""Time axis for KPI trends: which date column to use, the period size, and per-period values."""
import pandas as pd

from app.kpis.formula import Formula, FormulaError, evaluate

TIME_ROLE_ORDER = (
    "date", "ship_date", "pickup_date", "delivery_date", "hire_date", "admission_date", "discharge_date", "due_date",
)
MAX_PERIODS = 12
PARTIAL_THRESHOLD = 0.8
FREQ = {"week": "W-SUN", "month": "M", "quarter": "Q"}


def pick_time_column(columns: dict) -> str | None:
    """Column holding role `date`, else the first present specific date role (in `TIME_ROLE_ORDER`)."""
    by_role = {}
    for name, info in columns.items():
        if info.get("role") in TIME_ROLE_ORDER and info.get("type") == "datetime":
            by_role.setdefault(info["role"], name)
    return next((by_role[r] for r in TIME_ROLE_ORDER if r in by_role), None)


def parse_times(df: pd.DataFrame, time_col: str) -> pd.Series:
    t = df[time_col]
    if not pd.api.types.is_datetime64_any_dtype(t):
        t = pd.to_datetime(t, errors="coerce")
    return t


def granularity_for(times: pd.Series) -> str | None:
    valid = times.dropna()
    if valid.empty:
        return None
    span = (valid.max() - valid.min()).days
    if span <= 90:
        return "week"
    return "month" if span <= 3 * 365 else "quarter"


def resolve_time_axis(df: pd.DataFrame, columns: dict) -> tuple[str | None, str | None]:
    """(time column, granularity) or (None, None) when there is no usable date column in `df`."""
    present = {n: c for n, c in columns.items() if n in df.columns}
    col = pick_time_column(present)
    if col is None:
        return None, None
    gran = granularity_for(parse_times(df, col))
    return (col, gran) if gran else (None, None)


def period_label(period: pd.Period, granularity: str) -> str:
    if granularity == "week":
        return period.start_time.strftime("%Y-%m-%d")
    if granularity == "month":
        return period.strftime("%Y-%m")
    return f"{period.year}-Q{period.quarter}"


def period_series(df: pd.DataFrame, time_col: str, formula: Formula, role_columns: dict[str, str]) -> dict | None:
    """Formula value per period (last `MAX_PERIODS`), the delta of the last period vs the one before it, and
    whether the last period is only partly covered by the data. None when there is no usable time axis."""
    times = parse_times(df, time_col)
    granularity = granularity_for(times)
    if granularity is None:
        return None
    valid = times.notna().to_numpy()
    dated = df.loc[valid]
    periods = times[valid].dt.to_period(FREQ[granularity])
    data_end = times[valid].max().normalize()
    rows = []
    last_in_data = periods.max()
    for period in sorted(periods.unique())[-MAX_PERIODS:]:
        subset = dated.loc[(periods == period).to_numpy()]
        try:
            rows.append((period, evaluate(formula, subset, role_columns)))
        except FormulaError:
            continue  # a period with nothing to measure is left out, not zero-filled
    if not rows:
        return None
    out = {
        "granularity": granularity,
        "periods": [{"label": period_label(p, granularity), "value": v} for p, v in rows],
        "delta": None, "delta_pct": None, "last_period_partial": False, "skipped_last_period": False,
    }
    last_period, last_value = rows[-1]
    out["skipped_last_period"] = last_period != last_in_data
    last_period = last_in_data  # partial-ness is judged on the data's real last period
    start, end = last_period.start_time.normalize(), last_period.end_time.normalize()
    covered = (min(data_end, end) - start).days + 1
    out["last_period_partial"] = covered / ((end - start).days + 1) < PARTIAL_THRESHOLD
    if len(rows) >= 2 and not out["skipped_last_period"] and rows[-2][0] == last_period - 1:  # adjacent only
        prev = rows[-2][1]
        out["delta"] = last_value - prev
        out["delta_pct"] = (last_value - prev) / abs(prev) * 100 if prev != 0 else None
    return out


def coverage_fraction(period: pd.Period, data_start: pd.Timestamp, data_end: pd.Timestamp) -> float:
    """Share of `period`'s days that the data's date range covers (1.0 for a period inside the range)."""
    start, end = period.start_time.normalize(), period.end_time.normalize()
    covered = (min(data_end.normalize(), end) - max(data_start.normalize(), start)).days + 1
    return max(covered, 0) / ((end - start).days + 1)
