"""Time axis for KPI trends: which date column to use, the period size, and per-period values."""
import pandas as pd

from app.core.rules import MIN_GROUP_ROWS, valid_date_mask
from app.kpis.formula import Formula, FormulaError, evaluate, matched_rows

TIME_ROLE_ORDER = (
    "date", "ship_date", "pickup_date", "delivery_date", "admission_date", "discharge_date",
)  # hire_date / due_date describe one-off events (a hire, a deadline), so counts per month would mislead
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


def _parsed(df: pd.DataFrame, time_col: str) -> pd.Series:
    t = df[time_col]
    return t if pd.api.types.is_datetime64_any_dtype(t) else pd.to_datetime(t, errors="coerce")


def parse_times(df: pd.DataFrame, time_col: str) -> pd.Series:
    """Parsed dates; unparseable ones and those outside the valid range (see `valid_date_mask`) become NaT."""
    t = _parsed(df, time_col)
    return t.where(valid_date_mask(t))


def excluded_dates(df: pd.DataFrame, columns: dict) -> int:
    """Parsed dates of the time column dropped for lying outside the valid range."""
    col = pick_time_column({n: c for n, c in columns.items() if n in df.columns})
    if col is None:
        return 0
    t = _parsed(df, col)
    return int((t.notna() & ~valid_date_mask(t)).sum())


def granularity_for(times: pd.Series) -> str | None:
    valid = times.dropna()
    if valid.empty:
        return None
    span = (valid.max() - valid.min()).days
    if span <= 90:
        return "week"
    return "month" if span <= 3 * 365 else "quarter"


TimeAxis = tuple[str | None, str | None]


def resolve_time_axis(df: pd.DataFrame, columns: dict) -> TimeAxis:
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


def period_series(df: pd.DataFrame, time_col: str, formula: Formula, role_columns: dict[str, str],
                  max_periods: int | None = MAX_PERIODS) -> dict | None:
    """Formula value per period (last `max_periods`, default `MAX_PERIODS`; None keeps them all) and the change between the last two comparable periods.

    Periods backed by fewer than `MIN_GROUP_ROWS` rows are left out. When the data's last period is only partly
    covered, the change compares the last two COMPLETE periods (`delta_periods` names them); a complete last period
    left out for lack of data is flagged `skipped_last_period` and nothing is compared. None when there is no usable
    time axis. `last_point_partial` is true only when the final returned point is that partial period."""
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
    for period in sorted(periods.unique())[-max_periods if max_periods else None:]:
        subset = dated.loc[(periods == period).to_numpy()]
        try:
            if matched_rows(formula, subset, role_columns) < MIN_GROUP_ROWS:
                continue  # too few rows to show on their own
            rows.append((period, evaluate(formula, subset, role_columns)))
        except FormulaError:
            continue  # a period with nothing to measure is left out, not zero-filled
    if not rows:
        return None
    out = {
        "granularity": granularity,
        "periods": [{"label": period_label(p, granularity), "value": v} for p, v in rows],
        "period_keys": [p for p, _ in rows],  # pd.Period per point, for callers that need period arithmetic (not JSON)
        "delta": None, "delta_pct": None, "delta_periods": None,
        "last_period_partial": False, "last_point_partial": False, "skipped_last_period": False,
    }
    start, end = last_in_data.start_time.normalize(), last_in_data.end_time.normalize()
    covered = (min(data_end, end) - start).days + 1
    out["last_period_partial"] = covered / ((end - start).days + 1) < PARTIAL_THRESHOLD
    has_last = rows[-1][0] == last_in_data
    # only true when the partial period is actually among the points returned (it may have been left out as too thin)
    out["last_point_partial"] = has_last and out["last_period_partial"]
    # a complete last period with nothing to show is a gap worth flagging; an incomplete one is just early data
    out["skipped_last_period"] = not has_last and not out["last_period_partial"]
    if out["skipped_last_period"]:
        return out
    comparable = rows[:-1] if has_last and out["last_period_partial"] else rows
    if len(comparable) >= 2 and comparable[-2][0] == comparable[-1][0] - 1:  # adjacent only
        (prev_period, prev), (last_period, last) = comparable[-2], comparable[-1]
        out["delta"] = last - prev
        out["delta_pct"] = (last - prev) / abs(prev) * 100 if prev != 0 else None
        out["delta_periods"] = [period_label(prev_period, granularity), period_label(last_period, granularity)]
    return out


def coverage_fraction(period: pd.Period, data_start: pd.Timestamp, data_end: pd.Timestamp) -> float:
    """Share of `period`'s days that the data's date range covers (1.0 for a period inside the range)."""
    start, end = period.start_time.normalize(), period.end_time.normalize()
    covered = (min(data_end.normalize(), end) - max(data_start.normalize(), start)).days + 1
    return max(covered, 0) / ((end - start).days + 1)
