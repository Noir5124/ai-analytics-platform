"""Cleaning stage: deterministic, vectorised, fully logged. Never renames columns or removes rows
except exact duplicates (surviving rows keep their raw index labels); outliers are flagged, never removed."""

import pandas as pd

from app.pipeline.parsing import parse_numeric
from app.pipeline.stages import StageContext, StageResult
from app.pipeline.variants import variant_spellings

MISSING_FLAG_PCT = 5.0  # below: impute silently; from here: impute and add a `<col>_was_missing` flag
MISSING_DROP_PCT = 40.0  # above: the column is dropped
_IQR_FACTOR = 1.5
_EXCLUDED_TYPES = {"id", "text"}
_NO_OUTLIER_ROLES = {"latitude", "longitude", "rating", "satisfaction", "performance_score"}
_MAX_ORDINAL_DISTINCT = 10  # numeric columns with this few distinct values are scales/codes, not measurements
_TRUE_VALUES = ["true", "yes", "y", "1"]
_FALSE_VALUES = ["false", "no", "n", "0"]
_NON_PLAIN_NUMBER = r"[^0-9.+\-eE]"
_ISO_DATE = r"^\d{4}-\d{2}-\d{2}(?:[T ]\d{2}:\d{2}(?::\d{2}(?:\.\d+)?)?(?:Z|[+-]\d{2}:?\d{2})?)?$"
_WORDY_BOOLEANS = ["yes", "no", "y", "n"]  # the only spellings that change when read as true/false


def is_excluded(info: dict | None) -> bool:
    """ids and free text are only whitespace-trimmed; unknown columns are treated the same way."""
    return info is None or info.get("type") in _EXCLUDED_TYPES or info.get("usage") == "excluded"


def _action(action: str, column: str | None, rows_affected: int, detail: str) -> dict:
    return {"action": action, "column": column, "rows_affected": int(rows_affected), "detail": detail}


def is_text_like(s: pd.Series) -> bool:
    return s.dtype == object or pd.api.types.is_string_dtype(s)


def _all_strings(s: pd.Series) -> bool:
    return is_text_like(s) and pd.api.types.infer_dtype(s, skipna=True) in ("string", "empty")


# ---------------------------------------------------------------- trimming

def _strip_strings(s: pd.Series) -> pd.Series:
    """Strip surrounding whitespace; in a mixed object column (e.g. Excel) only the strings are touched."""
    if _all_strings(s):
        return s.str.strip()
    return s.map(lambda v: v.strip() if isinstance(v, str) else v)


def _trim(s: pd.Series, drop_empty: bool) -> tuple[pd.Series, int]:
    if not is_text_like(s):
        return s, 0
    out = _strip_strings(s)
    if drop_empty:
        out = out.mask(out == "")
    changed = s.notna() & (out.isna() | (out != s))
    return out, int(changed.sum())


# ---------------------------------------------------------------- type coercion

def _coerce_numeric(s: pd.Series) -> tuple[pd.Series, int, int]:
    """Changed = text values that held symbols/separators/surrounding text; plain numbers don't count."""
    if pd.api.types.is_numeric_dtype(s) and not pd.api.types.is_bool_dtype(s):
        parsed = parse_numeric(s)  # non-finite values become missing
        return parsed, 0, int((s.notna() & parsed.isna()).sum())
    parsed = parse_numeric(s)
    nulled = int((s.notna() & parsed.isna()).sum())
    ok = s.notna() & parsed.notna()
    changed = int(s[ok].astype(str).str.contains(_NON_PLAIN_NUMBER, regex=True).sum())
    return parsed, changed, nulled


def _coerce_datetime(s: pd.Series) -> tuple[pd.Series, int, int]:
    """Changed = parsed values that were not already ISO-8601 (YYYY-MM-DD, optional time)."""
    if pd.api.types.is_datetime64_any_dtype(s):
        return s, 0, 0
    parsed = pd.to_datetime(s, errors="coerce", format="ISO8601", utc=True)  # vectorised fast path
    retry = parsed.isna() & s.notna()
    if retry.any():
        parsed[retry] = pd.to_datetime(s[retry], errors="coerce", format="mixed", utc=True)
    parsed = parsed.dt.tz_localize(None)
    nulled = int((s.notna() & parsed.isna()).sum())
    iso = s.astype("string").str.strip().str.match(_ISO_DATE).fillna(False).astype(bool)
    return parsed, int((parsed.notna() & ~iso).sum()), nulled


def _coerce_boolean(s: pd.Series) -> tuple[pd.Series, int, int]:
    """Changed = yes/no/y/n spellings; true/false text, 0/1 and bool dtype already mean true/false."""
    if pd.api.types.is_bool_dtype(s):
        return s, 0, 0
    if pd.api.types.is_numeric_dtype(s):
        true_mask, false_mask = s.eq(1), s.eq(0)
        wordy = pd.Series(False, index=s.index)
    else:
        key = s.astype("string").str.strip().str.casefold()
        true_mask, false_mask = key.isin(_TRUE_VALUES).fillna(False), key.isin(_FALSE_VALUES).fillna(False)
        wordy = key.isin(_WORDY_BOOLEANS).fillna(False)
    out = pd.Series(pd.NA, index=s.index, dtype="boolean")
    out[true_mask] = True
    out[false_mask] = False
    nulled = int((s.notna() & out.isna()).sum())
    return out, int((out.notna() & wordy).sum()), nulled


_COERCERS = {
    "numeric": ("numbers (currency, separators, %, or surrounding text removed)", _coerce_numeric),
    "datetime": ("dates (standardised to ISO format)", _coerce_datetime),
    "boolean": ("true/false (from yes/no spellings)", _coerce_boolean),
}


def blank_to_nan(df: pd.DataFrame, columns: dict) -> pd.DataFrame:
    """New frame where empty/whitespace-only strings in non-excluded columns are missing (as cleaning treats them)."""
    series = {}
    for name in df.columns:
        s = df[name]
        if not is_excluded(columns.get(name)) and is_text_like(s):
            s = s.mask((_strip_strings(s) == "").fillna(False).astype(bool))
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
            parts = []
            if changed:
                parts.append(f"Converted {changed} values to {label}")
            if nulled:
                parts.append(f"{nulled} could not be parsed and became missing")
            detail = "; ".join(parts)
            actions.append(_action("coerce_type", name, changed + nulled, detail))
    return pd.DataFrame(series, index=df.index), unparsed, actions


# ---------------------------------------------------------------- categories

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

def outlier_mask(s: pd.Series, info: dict | None, imputed: pd.Series | None = None) -> pd.Series | None:
    """Boolean mask of values beyond 1.5x IQR fences, or None when IQR flagging does not apply.

    Fences come only from cells that were present before imputation (`imputed` marks filled cells), and imputed
    cells are never flagged. Skipped: non-numeric, ids/text, latitude/longitude, rating-like roles, and
    low-cardinality (ordinal / binary) columns."""
    if not outlier_eligible(info) or not pd.api.types.is_numeric_dtype(s) or pd.api.types.is_bool_dtype(s):
        return None
    observed = s.notna() if imputed is None else s.notna() & ~imputed
    values = s[observed]
    if values.nunique() <= _MAX_ORDINAL_DISTINCT:
        return None
    q1, q3 = values.quantile(0.25), values.quantile(0.75)
    iqr = q3 - q1
    return (((s < q1 - _IQR_FACTOR * iqr) | (s > q3 + _IQR_FACTOR * iqr)) & observed).fillna(False)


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
) -> tuple[pd.DataFrame, dict[str, pd.Series], list[str], dict[str, pd.Series]]:
    flags: dict[str, pd.Series] = {}
    imputed: dict[str, pd.Series] = {}  # column -> mask of cells filled by imputation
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
        imputed[name] = s.isna()
        if info["type"] == "numeric":
            work[name] = s.fillna(s.median())
            actions.append(_action("impute_median", name, missing, f"Filled {pct:.1f}% missing values with the median"))
        else:
            work[name] = s.fillna(s.mode().iloc[0])
            actions.append(_action("impute_mode", name, missing, f"Filled {pct:.1f}% missing values with the most common value"))
        if flag_note:
            actions.append(_action("add_missing_flag", name, missing, f"Added column {flag_note[0]} marking imputed rows"))
    return work.drop(columns=dropped), flags, dropped, imputed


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
    work = work.drop_duplicates()  # keeps the original index labels so later stages can map rows back to the raw frame
    removed -= len(work)
    if removed:
        actions.append(_action("drop_duplicates", None, removed, "Removed exact duplicate rows"))

    work, extra, dropped, imputed = _handle_missing(work, columns, unparsed, actions)  # 5. missing values

    taken = set(work.columns) | set(extra)  # 6. flag_outliers
    for name in work.columns:
        mask = outlier_mask(work[name], columns.get(name), imputed.get(name))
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


def impute_counts(actions: list[dict]) -> dict[str, int]:
    """{column: cells filled in} from cleaning's action log."""
    return {a["column"]: a["rows_affected"] for a in actions if a["action"] in ("impute_median", "impute_mode")}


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
