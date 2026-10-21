"""Shared column selection and aggregation rules for the descriptive analytics stages."""
import pandas as pd

from app.niches.roles import ADDITIVE_ROLES, ROLES

MAX_DIMENSIONS = 6
MAX_DISTINCT = 200  # beyond this a column is near-identifying, not a grouping
MAX_DISTINCT_SHARE = 0.5
MIN_GROUP_ROWS = 5  # smaller groups could point at individual rows
_CURRENCY_ROLES = frozenset({"revenue", "price", "cost", "profit", "balance", "salary"})
PREFERRED_CARDINALITY = (2, 50)
_CLEANING_PREFIXES = ("is_outlier_",)
_CLEANING_SUFFIXES = ("_was_missing",)


def _usable(name: str, df: pd.DataFrame, columns: dict) -> dict | None:
    """Column info when `name` is a real analysis column: profiled, present, not cleaning-added, not excluded."""
    info = columns.get(name)
    if info is None or name not in df.columns:
        return None
    if name.startswith(_CLEANING_PREFIXES) or name.endswith(_CLEANING_SUFFIXES):
        return None
    if info.get("usage") == "excluded" or info.get("type") in ("id", "text"):
        return None
    return info


def role_group(info: dict) -> str | None:
    spec = ROLES.get(info.get("role") or "")
    return spec.group if spec else None


def numeric_columns(df: pd.DataFrame, columns: dict) -> list[str]:
    """Numeric measure / KPI-role columns with at least 3 distinct values; role columns first, then by variance."""
    found = []
    for name in df.columns:
        info = _usable(name, df, columns)
        if info is None or info.get("type") != "numeric" or info.get("usage") not in ("measure", "kpi_role"):
            continue
        if not pd.api.types.is_numeric_dtype(df[name]) or pd.api.types.is_bool_dtype(df[name]):
            continue
        values = df[name].dropna()
        if values.nunique() < 3:
            continue
        found.append((info["usage"] != "kpi_role", -float(values.var()), len(found), name))
    return [name for *_, name in sorted(found)]


def dimension_columns(df: pd.DataFrame, columns: dict, limit: int = MAX_DIMENSIONS) -> list[str]:
    """Categorical columns to group by: cardinality 2-50 first (in column order), then up to 200.
    Near-unique columns (over 200 distinct, or over half the rows) are never used."""
    lo, hi = PREFERRED_CARDINALITY
    found = []
    for name in df.columns:
        info = _usable(name, df, columns)
        if info is None or info.get("type") != "categorical":
            continue
        card = df[name].nunique(dropna=False)
        if card < 2 or card > MAX_DISTINCT or card > MAX_DISTINCT_SHARE * len(df):
            continue
        found.append((not lo <= card <= hi, len(found), name))
    return [name for *_, name in sorted(found)][:limit]


def primary_measure(df: pd.DataFrame, columns: dict, numeric: list[str] | None = None) -> str | None:
    """Revenue-role column, else the first money-role column, else the first measure column."""
    numeric = numeric_columns(df, columns) if numeric is None else numeric
    for pick in (lambda i: i.get("role") == "revenue", lambda i: role_group(i) == "money",
                 lambda i: i.get("usage") == "measure"):
        for name in (c for c in df.columns if c in numeric):  # dataset order
            if pick(columns[name]):
                return name
    return None


def aggregation(info: dict) -> str:
    """sum for additive roles (ADDITIVE_ROLES), mean for everything else (unmapped measures included)."""
    return "sum" if info.get("role") in ADDITIVE_ROLES else "mean"


def aggregation_phrase(name: str, info: dict) -> str:
    return f"{'Sum' if aggregation(info) == 'sum' else 'Average'} of {name}"


def category_labels(series: pd.Series) -> pd.Series:
    """Category values as strings; a missing value becomes "(missing)"."""
    return series.astype("object").where(series.notna(), "(missing)").astype(str)



def unit_for(info: dict) -> str | None:
    return "currency" if info.get("role") in _CURRENCY_ROLES else None
