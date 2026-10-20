import re

import pandas as pd

_CURRENCY_CHARS = "$€£₹"
_STRIP_RE = re.compile(r"[\$€£₹,%]")


def normalize_name(name: object) -> str:
    """snake_case: split camelCase, lowercase, non-alphanumerics -> `_`, repeats collapsed, ends stripped."""
    text = str(name)
    text = re.sub(r"([A-Z]+)([A-Z][a-z])", lambda m: f"{m.group(1)}_{m.group(2)}", text)
    text = re.sub(r"([a-z0-9])([A-Z])", lambda m: f"{m.group(1)}_{m.group(2)}", text)
    return re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_")


def parse_numeric(s: pd.Series) -> pd.Series:
    """Numeric view of a series (NaN where a value does not parse, including inf/-inf);
    tolerates `$1,200` and `45%`."""
    if pd.api.types.is_bool_dtype(s):
        return pd.to_numeric(s.astype("float64"), errors="coerce")
    if pd.api.types.is_numeric_dtype(s):
        parsed = pd.to_numeric(s, errors="coerce")
    else:
        cleaned = s.astype("string").str.strip().str.replace(_STRIP_RE, "", regex=True).str.strip()
        parsed = pd.to_numeric(cleaned.astype(object), errors="coerce")
    return parsed.mask(parsed.isin([float("inf"), float("-inf")]))
