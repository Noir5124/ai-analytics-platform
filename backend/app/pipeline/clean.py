"""Cleaning stage: deterministic, vectorised, fully logged. Never renames columns or removes rows
except exact duplicates; outliers are flagged, never removed."""

import pandas as pd

from app.pipeline.parsing import parse_numeric
from app.pipeline.stages import StageContext, StageResult

MISSING_FLAG_PCT = 5.0  # below: impute silently; from here: impute and add a `<col>_was_missing` flag
MISSING_DROP_PCT = 40.0  # above: the column is dropped
_IQR_FACTOR = 1.5
_EXCLUDED_TYPES = {"id", "text"}
_NO_OUTLIER_ROLES = {"latitude", "longitude"}
_TRUE_VALUES = ["true", "yes", "y", "1"]
_FALSE_VALUES = ["false", "no", "n", "0"]
_NON_PLAIN_NUMBER = r"[^0-9.+\-eE]"


def is_excluded(info: dict | None) -> bool:
    """ids and free text are only whitespace-trimmed; unknown columns are treated the same way."""
    return info is None or info.get("type") in _EXCLUDED_TYPES or info.get("usage") == "excluded"


def _action(action: str, column: str | None, rows_affected: int, detail: str) -> dict:
    return {"action": action, "column": column, "rows_affected": int(rows_affected), "detail": detail}


def _is_text_like(s: pd.Series) -> bool:
    return s.dtype == object or pd.api.types.is_string_dtype(s)


def _all_strings(s: pd.Series) -> bool:
    return _is_text_like(s) and pd.api.types.infer_dtype(s, skipna=True) in ("string", "empty")


# ---------------------------------------------------------------- trimming

def _trim(s: pd.Series, drop_empty: bool) -> tuple[pd.Series, int]:
    if not _is_text_like(s):
        return s, 0
    if _all_strings(s):
        out = s.str.strip()
    else:  # mixed object column (e.g. Excel): trim only the strings
        out = s.map(lambda v: v.strip() if isinstance(v, str) else v)
    if drop_empty:
        out = out.mask(out == "")
    changed = s.notna() & (out.isna() | (out != s))
    return out, int(changed.sum())


# ---------------------------------------------------------------- type coercion

def _coerce_numeric(s: pd.Series) -> tuple[pd.Series, int, int]:
    if pd.api.types.is_numeric_dtype(s) and not pd.api.types.is_bool_dtype(s):
        return s, 0, 0
    parsed = parse_numeric(s)
    nulled = int((s.notna() & parsed.isna()).sum())
    ok = s.notna() & parsed.notna()
    changed = int(s[ok].astype(str).str.contains(_NON_PLAIN_NUMBER, regex=True).sum())
    return parsed, changed, nulled


def _coerce_datetime(s: pd.Series) -> tuple[pd.Series, int, int]:
    if pd.api.types.is_datetime64_any_dtype(s):
        return s, 0, 0
    parsed = pd.to_datetime(s, errors="coerce", format="ISO8601", utc=True)  # vectorised fast path
    retry = parsed.isna() & s.notna()
    if retry.any():
        parsed[retry] = pd.to_datetime(s[retry], errors="coerce", format="mixed", utc=True)
    parsed = parsed.dt.tz_localize(None)
    nulled = int((s.notna() & parsed.isna()).sum())
    return parsed, int(parsed.notna().sum()), nulled


def _coerce_boolean(s: pd.Series) -> tuple[pd.Series, int, int]:
    if pd.api.types.is_bool_dtype(s):
        return s, 0, 0
    if pd.api.types.is_numeric_dtype(s):
        true_mask, false_mask = s.eq(1), s.eq(0)
        plain = pd.Series(False, index=s.index)
    else:
        text = s.astype("string").str.strip()
        key = text.str.casefold()
        true_mask, false_mask = key.isin(_TRUE_VALUES).fillna(False), key.isin(_FALSE_VALUES).fillna(False)
        plain = text.isin(["True", "False"]).fillna(False)
    out = pd.Series(pd.NA, index=s.index, dtype="boolean")
    out[true_mask] = True
    out[false_mask] = False
    nulled = int((s.notna() & out.isna()).sum())
    return out, int((out.notna() & ~plain).sum()), nulled


_COERCERS = {
    "numeric": ("numbers", _coerce_numeric),
    "datetime": ("dates", _coerce_datetime),
    "boolean": ("true/false values", _coerce_boolean),
}


def blank_to_nan(df: pd.DataFrame, columns: dict) -> pd.DataFrame:
    """New frame where empty/whitespace-only strings in non-excluded columns are missing (as cleaning treats them)."""
    series = {}
    for name in df.columns:
        s = df[name]
        if not is_excluded(columns.get(name)) and _all_strings(s):
            s = s.mask(s.str.strip() == "")
        series[name] = s
    return pd.DataFrame(series, index=df.index)


def coerce_series(s: pd.Series, type_: str) -> tuple[pd.Series, int, int]:
    """(coerced series, values that changed representation, values that could not be parsed) for one column."""
    entry = _COERCERS.get(type_)
    return entry[1](s) if entry else (s, 0, 0)


def coerce_types(df: pd.DataFrame, columns: dict) -> tuple[pd.DataFrame, dict[str, int], list[dict]]:
    """Type coercion only. Returns a new frame, {column: values that could not be parsed}, coerce_type actions."""
    series: dict[str, pd.Series] = {}
    unparsed: dict[str, int] = {}
    actions: list[dict] = []
    for name in df.columns:
        s = df[name]
        info = columns.get(name)
        entry = None if is_excluded(info) else _COERCERS.get(info["type"])
        if entry is None:
            series[name] = s
            continue
        label, fn = entry
        series[name], changed, nulled = fn(s)
        if nulled:
            unparsed[name] = nulled
        if changed or nulled:
            detail = f"Converted {changed} values to {label}"
            if nulled:
                detail += f"; {nulled} could not be parsed and became missing"
            actions.append(_action("coerce_type", name, changed + nulled, detail))
    return pd.DataFrame(series, index=df.index), unparsed, actions


# ---------------------------------------------------------------- categories

def variant_spellings(s: pd.Series) -> dict[str, str]:
    """{spelling: most frequent spelling} for values equal after strip/casefold/whitespace-collapse.
    Ties go to the alphabetically first spelling so the result is deterministic."""
    counts = s.value_counts()
    if counts.empty:
        return {}
    uniq = pd.DataFrame({"orig": counts.index.astype(str), "n": counts.to_numpy()})
    uniq["key"] = uniq["orig"].str.casefold().str.replace(r"\s+", " ", regex=True).str.strip()
    uniq = uniq.sort_values(["n", "orig"], ascending=[False, True], kind="stable")
    canonical = uniq.drop_duplicates("key").set_index("key")["orig"]
    uniq["canon"] = uniq["key"].map(canonical)
    changed = uniq[uniq["orig"] != uniq["canon"]]
    return dict(zip(changed["orig"], changed["canon"]))


def _normalize_categories(s: pd.Series) -> tuple[pd.Series, int]:
    if not _all_strings(s):
        return s, 0
    variants = variant_spellings(s)
    if not variants:
        return s, 0
    mapped = s.map(variants)
    changed = mapped.notna()
    return mapped.where(changed, s), int(changed.sum())


# ---------------------------------------------------------------- outliers

def iqr_outlier_mask(s: pd.Series) -> pd.Series | None:
    """Boolean mask of values beyond 1.5x IQR fences; None for non-numeric or binary-like columns."""
    if not pd.api.types.is_numeric_dtype(s) or pd.api.types.is_bool_dtype(s):
        return None
    values = s.dropna()
    if values.nunique() <= 2:
        return None
    q1, q3 = values.quantile(0.25), values.quantile(0.75)
    iqr = q3 - q1
    return ((s < q1 - _IQR_FACTOR * iqr) | (s > q3 + _IQR_FACTOR * iqr)).fillna(False)


def outlier_eligible(info: dict | None) -> bool:
    return (
        not is_excluded(info) and info["type"] == "numeric" and info.get("role") not in _NO_OUTLIER_ROLES
    )


# ---------------------------------------------------------------- orchestration

def _unique_name(base: str, taken: set[str]) -> str:
    name, i = base, 1
    while name in taken:
        name, i = f"{base}_{i}", i + 1
    return name


def _handle_missing(
    work: pd.DataFrame, columns: dict, unparsed: dict[str, int], actions: list[dict]
) -> tuple[pd.DataFrame, dict[str, pd.Series], list[str]]:
    flags: dict[str, pd.Series] = {}
    dropped: list[str] = []
    taken = set(work.columns)
    rows = len(work)
    for name in list(work.columns):
        info = columns.get(name)
        if is_excluded(info) or rows == 0:
            continue
        s = work[name]
        missing = int(s.isna().sum())
        if missing == 0:
            continue
        pct = 100 * missing / rows
        if info["type"] == "datetime":
            actions.append(_action("report_missing_dates", name, missing,
                                   f"{pct:.1f}% of dates are missing; left as-is (dates are never imputed)"))
            continue
        if pct > MISSING_DROP_PCT:
            detail = f"{pct:.1f}% missing, above the {MISSING_DROP_PCT:g}% limit"
            if unparsed.get(name):
                detail += f"; {unparsed[name]} values could not be parsed"
            actions.append(_action("drop_column", name, rows, detail))
            dropped.append(name)
            continue
        if pct >= MISSING_FLAG_PCT:
            flag_name = _unique_name(f"{name}_was_missing", taken)
            taken.add(flag_name)
            flags[flag_name] = s.isna()
            flag_note = (flag_name,)
        else:
            flag_note = None
        if info["type"] == "numeric":
            work[name] = s.fillna(s.median())
            actions.append(_action("impute_median", name, missing, f"Filled {pct:.1f}% missing values with the median"))
        else:
            work[name] = s.fillna(s.mode().iloc[0])
            actions.append(_action("impute_mode", name, missing, f"Filled {pct:.1f}% missing values with the most common value"))
        if flag_note:
            actions.append(_action("add_missing_flag", name, missing, f"Added column {flag_note[0]} marking imputed rows"))
    return work.drop(columns=dropped), flags, dropped


def clean_dataframe(df: pd.DataFrame, columns: dict) -> tuple[pd.DataFrame, list[dict]]:
    actions: list[dict] = []
    work = df.copy()

    for name in work.columns:  # 1. trim_whitespace
        work[name], changed = _trim(work[name], drop_empty=not is_excluded(columns.get(name)))
        if changed:
            actions.append(_action("trim_whitespace", name, changed, "Trimmed surrounding whitespace"))

    work, unparsed, coerce_actions = coerce_types(work, columns)  # 2. coerce_type
    actions += coerce_actions

    for name in work.columns:  # 3. normalize_categories
        info = columns.get(name)
        if is_excluded(info) or info["type"] != "categorical":
            continue
        work[name], changed = _normalize_categories(work[name])
        if changed:
            actions.append(_action("normalize_categories", name, changed, "Unified spelling and case variants"))

    removed = len(work)  # 4. drop_duplicates
    work = work.drop_duplicates().reset_index(drop=True)
    removed -= len(work)
    if removed:
        actions.append(_action("drop_duplicates", None, removed, "Removed exact duplicate rows"))

    work, extra, dropped = _handle_missing(work, columns, unparsed, actions)  # 5. missing values

    taken = set(work.columns) | set(extra)  # 6. flag_outliers
    for name in work.columns:
        if not outlier_eligible(columns.get(name)):
            continue
        mask = iqr_outlier_mask(work[name])
        if mask is None or not mask.any():
            continue
        flag_name = _unique_name(f"is_outlier_{name}", taken)
        taken.add(flag_name)
        extra[flag_name] = mask
        actions.append(_action("flag_outliers", name, int(mask.sum()),
                               f"Flagged values beyond {_IQR_FACTOR}x IQR in {flag_name}; rows kept"))

    if extra:
        work = pd.concat([work, pd.DataFrame(extra, index=work.index)], axis=1)
    return work, actions


def cleaning_stage(df: pd.DataFrame, ctx: StageContext) -> StageResult:
    cleaned, actions = clean_dataframe(df, ctx.columns)
    summary: dict[str, int] = {}
    for a in actions:
        summary[a["action"]] = summary.get(a["action"], 0) + a["rows_affected"]
    payload = {
        "rows_before": int(len(df)),
        "rows_after": int(len(cleaned)),
        "cols_before": int(df.shape[1]),
        "cols_after": int(cleaned.shape[1]),
        "actions": actions,
        "dropped_columns": [a["column"] for a in actions if a["action"] == "drop_column"],
        "added_columns": [c for c in cleaned.columns if c not in df.columns],
        "summary": summary,
    }
    return StageResult(payload=payload, df=cleaned)
