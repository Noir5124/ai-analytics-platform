import re

import pandas as pd

from app.niches.registry import load_exact_only, load_synonyms
from app.pipeline.capabilities import compute_capabilities
from app.pipeline.parsing import normalize_name, parse_numeric
from app.pipeline.roles import detect_roles
from app.pipeline.usage import column_usage

_BOOLEAN_VALUES = {"true", "false", "yes", "no", "0", "1", "y", "n"}
_PARSE_THRESHOLD = 0.95
_ID_NAME_RE = re.compile(r"(^|_)(id|code|number|no)$")
_ID_MIN_DISTINCT_RATIO = 0.05
_ID_MIN_DISTINCT_COUNT = 20


def _looks_like_identifier(non_null: pd.Series) -> bool:
    """Integer-like numbers or whitespace-free code strings (not decimals or free text)."""
    parsed = parse_numeric(non_null)
    if parsed.notna().mean() >= _PARSE_THRESHOLD:
        return bool((parsed.dropna() % 1 == 0).all())
    return not non_null.astype(str).str.contains(r"\s", regex=True).any()


def _parses_as_datetime(non_null: pd.Series) -> bool:
    if pd.api.types.is_datetime64_any_dtype(non_null):
        return True
    parsed = pd.to_datetime(non_null.astype(str).str.strip(), errors="coerce", format="mixed")
    return parsed.notna().mean() >= _PARSE_THRESHOLD


def infer_column_type(s: pd.Series) -> str:
    non_null = s.dropna()
    if non_null.empty:
        return "text"

    if {str(v).strip().lower() for v in non_null.unique()} <= _BOOLEAN_VALUES:
        return "boolean"

    n = len(non_null)
    unique_count = non_null.nunique()
    unique_ratio = unique_count / n
    if _ID_NAME_RE.search(normalize_name(s.name)):
        # Foreign keys repeat, so a name like customer_id is an id even when far from unique.
        if unique_ratio >= 0.95:
            return "id"
        if (
            (unique_ratio > _ID_MIN_DISTINCT_RATIO or unique_count >= _ID_MIN_DISTINCT_COUNT)
            and _looks_like_identifier(non_null)
        ):
            return "id"

    if parse_numeric(non_null).notna().mean() >= _PARSE_THRESHOLD:
        return "numeric"

    if _parses_as_datetime(non_null):
        return "datetime"

    # Unique non-numeric strings only count as ids when they could not be categories anyway.
    if unique_ratio == 1 and unique_count > max(20, 0.05 * len(s)):
        return "id"

    if unique_count <= max(20, 0.05 * len(s)):
        return "categorical"
    return "text"


def _sample_values(s: pd.Series) -> list[str]:
    return [str(v) for v in s.dropna().drop_duplicates().head(5)]


def profile_dataframe(df: pd.DataFrame, niches: list[str]) -> dict:
    synonyms = load_synonyms(niches)
    types = {c: infer_column_type(df[c]) for c in df.columns}
    roles = detect_roles(df, types, synonyms, load_exact_only(niches))
    rows = len(df)

    columns: dict[str, dict] = {}
    for c in df.columns:
        s = df[c]
        columns[str(c)] = {
            "type": types[c],
            "role": roles[c]["role"],
            "confidence": float(roles[c]["confidence"]),
            "usage": column_usage(types[c], roles[c]["role"]),
            "missing_pct": round(float(s.isna().mean()) * 100, 2) if rows else 0.0,
            "unique_count": int(s.nunique()),
            "sample_values": _sample_values(s),
        }
    return {
        "row_count": int(rows),
        "col_count": int(df.shape[1]),
        "columns": columns,
        "capabilities": compute_capabilities(columns, rows),
    }
