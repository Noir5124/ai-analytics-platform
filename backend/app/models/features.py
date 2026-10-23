"""Turn the cleaned frame into a training matrix: pick inputs, derive date parts, drop rows that cannot be trusted."""
import numpy as np
import pandas as pd

from app.core.errors import AppError
from app.models.targets import MAX_CLASSES, Task, target_rejection, target_task

MIN_ROWS = 100
MIN_CLASS_ROWS = 10
MAX_CATEGORY_DISTINCT = 200  # beyond this (or over half the rows) a column identifies rows rather than grouping them
MAX_CATEGORY_SHARE = 0.5
CLEANING_FLAG_PREFIXES = ("is_outlier_",)
CLEANING_FLAG_SUFFIXES = ("_was_missing",)


class PredictionError(AppError):
    """A target or dataset that cannot be modelled; the message is shown to the user, so it never holds data values."""

    def __init__(self, message: str):
        super().__init__("prediction_unavailable", message, 422)


def _label(value) -> str:
    if isinstance(value, (bool, np.bool_)):
        return "true" if value else "false"
    if isinstance(value, (float, np.floating)) and float(value).is_integer():
        return str(int(value))
    return str(value)


def _labels(s: pd.Series) -> pd.Series:
    """Values as strings (booleans as "true"/"false"), with real NaN for missing."""
    return s.astype(object).map(lambda v: v if v is None or v is pd.NA else _label(v)).where(s.notna(), np.nan)


def imputed_target_mask(df: pd.DataFrame, raw_df: pd.DataFrame | None, columns: dict, target: str) -> pd.Series:
    """True for rows of the cleaned frame `df` whose target was missing before cleaning (and so was filled in).

    1. A `<target>_was_missing` flag (added by cleaning at >= 5% missing) is exact and is used when present.
    2. Otherwise the raw frame is re-read the way cleaning reads it (blank text -> missing, types coerced) and its
       missing target cells are mapped to cleaned rows by index label. Cleaning keeps the raw index labels of the rows
       it keeps (it only ever removes exact duplicates), so this is exact. If a label of `df` is not in the raw frame
       the rows cannot be matched and training is refused rather than risk learning from filled-in targets.
    With no raw frame at all (direct callers) nothing can be known and no row is treated as imputed."""
    from app.pipeline.clean import blank_to_nan, coerce_types  # lazy: app.pipeline imports this package

    flag = f"{target}_was_missing"
    if flag in df.columns:
        return df[flag].fillna(False).astype(bool)
    if raw_df is None or target not in raw_df.columns:
        return pd.Series(False, index=df.index)
    if not df.index.isin(raw_df.index).all():
        raise PredictionError("Could not tell which values of the target column were filled in during cleaning, "
                              "so it cannot be used for prediction.")
    reread, _, _ = coerce_types(blank_to_nan(raw_df, columns), columns)
    return reread[target].isna().loc[df.index].astype(bool)


def _exclusion(name: str, info: dict | None, s: pd.Series) -> str | None:
    if name.startswith(CLEANING_FLAG_PREFIXES) or name.endswith(CLEANING_FLAG_SUFFIXES):
        return "added by cleaning"
    if info is None:
        return "not profiled"
    if info.get("type") == "id":
        return "identifier"
    if info.get("type") == "text" or info.get("usage") == "excluded":
        return "free text or excluded column"
    if info.get("type") == "datetime":
        return "date column (only the time axis is used)"
    if s.nunique(dropna=True) < 2:
        return "constant"
    if info.get("type") in ("categorical", "boolean"):
        distinct = s.nunique(dropna=True)
        if distinct > MAX_CATEGORY_DISTINCT or distinct > MAX_CATEGORY_SHARE * len(s):
            return "too many distinct values"
    return None


def _date_parts(frame: pd.DataFrame, time_column: str) -> dict[str, pd.Series]:
    t = frame[time_column]
    t = t if pd.api.types.is_datetime64_any_dtype(t) else pd.to_datetime(t, errors="coerce")
    parts = {f"{time_column}_month": t.dt.month.astype(float), f"{time_column}_dayofweek": t.dt.dayofweek.astype(float)}
    return {k: v for k, v in parts.items() if v.nunique(dropna=True) >= 2}


def _target(df: pd.DataFrame, target: str, task: Task) -> pd.Series:
    if task == "regression":
        y = pd.to_numeric(df[target], errors="coerce").astype(float)
        return y.where(np.isfinite(y))
    return _labels(df[target])


def _usable_mask(df: pd.DataFrame, y_all: pd.Series, imputed_target: pd.Series | None) -> tuple[pd.Series, int]:
    imputed = (imputed_target.reindex(df.index, fill_value=False).astype(bool) if imputed_target is not None
               else pd.Series(False, index=df.index))
    return y_all.notna() & ~imputed, int((y_all.notna() & imputed).sum())


def usable_rows(df: pd.DataFrame, columns: dict, target: str, imputed_target: pd.Series | None = None) -> pd.DataFrame:
    """The rows of `df` that `build_dataset` trains on, in the same order with the same fresh index, all columns kept.
    Used to read columns (dates, entity ids) that are not model inputs but decide how the model is validated."""
    keep, _ = _usable_mask(df, _target(df, target, target_task(columns[target])), imputed_target)
    return df.loc[keep].reset_index(drop=True)


def build_dataset(df: pd.DataFrame, columns: dict, target: str, time_column: str | None,
                  imputed_target: pd.Series | None = None):
    """(X, y, task, excluded, rows_used, rows_dropped_imputed). Never modifies `df`.

    Rows whose target is missing, or was filled in by cleaning (`imputed_target`), are dropped. Date columns become
    month and day-of-week parts of the time axis column only. Raises PredictionError for unusable targets/data."""
    if target not in df.columns or target not in columns:
        raise PredictionError("The chosen target column is not in the cleaned data.")
    task = target_task(columns[target])
    if task is None:
        raise PredictionError(f"This column cannot be predicted. {target_rejection(columns[target])}")
    y_all = _target(df, target, task)
    keep, rows_dropped_imputed = _usable_mask(df, y_all, imputed_target)
    y = y_all[keep].reset_index(drop=True)
    if len(y) < MIN_ROWS:
        raise PredictionError(f"Only {len(y)} rows have a real value for the target; at least {MIN_ROWS} are needed.")
    if task == "classification":
        counts = y.value_counts()
        if len(counts) > MAX_CLASSES:
            raise PredictionError(f"The target has {len(counts)} classes, too many classes to predict "
                                  f"(at most {MAX_CLASSES}).")
        if len(counts) < 2:
            raise PredictionError("The target has only one class among the usable rows.")
        rare = counts[counts < MIN_CLASS_ROWS]
        if len(rare):
            raise PredictionError(f"{len(rare)} of the target's classes have fewer than {MIN_CLASS_ROWS} rows "
                                  "(rare class), too few to learn from.")
    elif y.nunique() < 2:
        raise PredictionError("The target has no variation among the usable rows.")

    frame = df.loc[keep].reset_index(drop=True)
    series: dict[str, pd.Series] = {}
    excluded: list[dict] = []
    for name in frame.columns:
        if name == target:
            continue
        info = columns.get(name)
        if name == time_column and info is not None and info.get("type") == "datetime":
            series.update(_date_parts(frame, name))
            continue
        reason = _exclusion(str(name), info, frame[name])
        if reason:
            excluded.append({"column": str(name), "reason": reason})
        elif info["type"] == "numeric":
            num = pd.to_numeric(frame[name], errors="coerce").astype(float)
            series[name] = num.where(np.isfinite(num))
        else:
            series[name] = _labels(frame[name])
    if not series:
        raise PredictionError("No usable input columns remain after removing identifiers, text and dates.")
    return pd.DataFrame(series), y, task, excluded, int(len(y)), rows_dropped_imputed
