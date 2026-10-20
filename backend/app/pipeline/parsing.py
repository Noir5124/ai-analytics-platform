import re

import pandas as pd

_CURRENCY_CHARS = "$€£₹"
_STRIP_RE = re.compile(r"[\$€£₹,%]")


def normalize_name(name: object) -> str:
    """snake_case: lowercase, non-alphanumerics -> `_`, repeats collapsed, ends stripped."""
    return re.sub(r"[^a-z0-9]+", "_", str(name).lower()).strip("_")


def parse_numeric(s: pd.Series) -> pd.Series:
    """Numeric view of a series (NaN where a value does not parse); tolerates `$1,200` and `45%`."""
    if pd.api.types.is_bool_dtype(s):
        return pd.to_numeric(s.astype("float64"), errors="coerce")
    if pd.api.types.is_numeric_dtype(s):
        return pd.to_numeric(s, errors="coerce")
    cleaned = s.astype("string").str.strip().str.replace(_STRIP_RE, "", regex=True).str.strip()
    return pd.to_numeric(cleaned.astype(object), errors="coerce")
