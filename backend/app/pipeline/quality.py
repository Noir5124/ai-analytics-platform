"""Data quality stage: deterministic scores (0-100) per dimension, before and after cleaning."""

import pandas as pd

from app.niches.roles import ROLES
from app.pipeline.clean import (
    blank_to_nan,
    coerce_series,
    coerce_types,
    is_excluded,
    is_text_like,
    outlier_mask,
)
from app.pipeline.stages import StageContext, StageResult
from app.pipeline.variants import variant_row_count

WEIGHTS = {"completeness": 0.30, "validity": 0.25, "uniqueness": 0.20, "consistency": 0.15, "timeliness": 0.10}
_MIN_DATE = pd.Timestamp("1900-01-01")
CLEANING_FAILED_WARNING = "cleaning failed — scored raw data"


def _severity(pct: float) -> str:
    return "low" if pct < 5 else "medium" if pct <= 20 else "high"


def _score(good: int, total: int) -> float | None:
    """None when there is nothing to score: that dimension is then omitted, never reported as 100."""
    return round(100.0 * good / total, 1) if total else None


def _role_violations(values: pd.Series, role: str | None) -> pd.Series:
    spec = ROLES.get(role) if role else None
    bad = pd.Series(False, index=values.index)
    if spec is None:
        return bad
    if spec.non_negative:
        bad |= values < 0
    if spec.value_range is not None:
        lo, hi = spec.value_range
        bad |= (values < lo) | (values > hi)
    return bad


def _column_stats(s: pd.Series, info: dict, unparsed: int, max_date: pd.Timestamp,
                  outlier_flag: pd.Series | None = None) -> dict:
    """Counts for one column. `unparsed` cells are NaN in a coerced view but were present (and invalid) in the raw data."""
    kind = info["type"]
    missing = max(int(s.isna().sum()) - unparsed, 0)
    nonnull = len(s) - missing
    stats = {"missing": missing, "nonnull": nonnull, "invalid": unparsed, "variants": 0, "outliers": 0,
             "dates": 0, "dates_in_range": 0}
    if kind in ("numeric", "datetime", "boolean"):
        values, _, failed = coerce_series(s, kind)
        stats["invalid"] += failed
        if kind == "numeric":
            stats["invalid"] += int(_role_violations(values, info.get("role")).sum())
            # a cleaned frame carries cleaning's own flags (computed from pre-imputation values); recomputing
            # on imputed data would collapse the IQR
            mask = outlier_flag if outlier_flag is not None else outlier_mask(values, info)
            stats["outliers"] = 0 if mask is None else int(mask.sum())
        elif kind == "datetime":
            present = values.dropna()
            stats["dates"] = len(present)
            stats["dates_in_range"] = int(((present >= _MIN_DATE) & (present <= max_date)).sum())
    elif kind == "categorical" and is_text_like(s):
        if pd.api.types.infer_dtype(s, skipna=True) == "string":
            stats["variants"] = variant_row_count(s)
    return stats


def quality_scores(df: pd.DataFrame, columns: dict, unparsed: dict[str, int] | None = None,
                   cleaned: bool = False) -> dict:
    """Score `df`. Only columns in `columns` that are not ids/text are scored, so columns added by cleaning
    (flags) and columns it dropped never count. `unparsed` is {column: values that failed coercion in a coerced view}."""
    unparsed = unparsed or {}
    rows = len(df)
    max_date = pd.Timestamp.today().normalize() + pd.DateOffset(days=1)
    scored = [c for c in df.columns if c in columns and not is_excluded(columns[c])]
    def flag_for(c: str) -> pd.Series | None:
        if not cleaned:
            return None
        flag = df.get(f"is_outlier_{c}")
        return flag if flag is not None else pd.Series(False, index=df.index)

    stats = {c: _column_stats(df[c], columns[c], unparsed.get(c, 0), max_date, flag_for(c)) for c in scored}

    def total(key: str) -> int:
        return sum(s[key] for s in stats.values())

    categorical = [c for c in scored if columns[c]["type"] == "categorical"]
    dimensions = {
        "completeness": _score(rows * len(scored) - total("missing"), rows * len(scored)),
        "uniqueness": _score(rows - int(df.duplicated().sum()), rows),
        "validity": _score(total("nonnull") - total("invalid"), total("nonnull")),
        "consistency": _score(
            sum(stats[c]["nonnull"] - stats[c]["variants"] for c in categorical),
            sum(stats[c]["nonnull"] for c in categorical),
        ),
    }
    dimensions["timeliness"] = _score(total("dates_in_range"), total("dates"))
    dimensions = {d: v for d, v in dimensions.items() if v is not None}

    issues = []
    for c in scored:
        for issue, key in (("missing", "missing"), ("invalid", "invalid"), ("inconsistent", "variants"),
                           ("outliers", "outliers")):
            count = stats[c][key]
            if count:
                pct = 100.0 * count / rows
                issues.append({"column": c, "issue": issue, "count": int(count), "pct": round(pct, 2),
                               "severity": _severity(pct)})

    weight = sum(WEIGHTS[d] for d in dimensions)
    overall = round(sum(WEIGHTS[d] * v for d, v in dimensions.items()) / weight, 1) if dimensions else None
    return {"overall": overall, "dimensions": dimensions, "issues": issues,
            "row_count": int(rows), "col_count": int(df.shape[1])}


def quality_stage(df: pd.DataFrame, ctx: StageContext) -> StageResult:
    """`df` is the cleaned frame; before-scores come from the raw frame with type coercion only."""
    raw = ctx.raw_df if ctx.raw_df is not None else df
    coerced, unparsed, _ = coerce_types(blank_to_nan(raw, ctx.columns), ctx.columns)  # returns a new frame; raw is shared and stays untouched
    before = quality_scores(coerced, ctx.columns, unparsed)
    if "cleaning" in ctx.warnings_from:
        return StageResult(payload={"before": before, "after": None, "delta": None},
                           warnings=[CLEANING_FAILED_WARNING])
    after = quality_scores(df, ctx.columns, cleaned=True)
    delta = None if after["overall"] is None or before["overall"] is None else round(after["overall"] - before["overall"], 1)
    return StageResult(payload={"before": before, "after": after, "delta": delta})
